"""投稿の見張り係（2026-12-11 のぼるさん「投稿日に、投稿時間にちゃんと投稿されているか確認する係を」）。

py C:/claudecode/venture-agent-sites/studio/post_watch.py
Threads の予約（cloud-sync の threads_queue.json）と、楽天ROOM の今日の掲載（room_candidates.json）を見て、
時間どおりに出ていない物だけを日本語で出す。なければ「問題なし」。予約は書きかえない。
投稿する物があと3日分を切った時、お得の日（5と0のつく日・1日・セール）の知らせや ROOM が抜けている時は【不足】も出す（1日1回。2026-12-28）。
post_watch.py sale で、お得の日を2週間先まで確かめる。
"""
import json
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
SYNC = HERE / "data" / "cloud-sync"
LATE = timedelta(minutes=60)  # クラウドの回は予定の 30〜40 分後に動くことがあるので、60 分までは待つ
from room_post import DAY_MAX as _DAY_MAX, plan_for as _plan_for  # noqa: E402


def room_plan(now):
    """この時刻を過ぎたら、今日これだけ載っているはず（日ごとの型で変わる）。"""
    p = _plan_for(now)
    return [(h, sum(n for _, n in p[:k + 1])) for k, (h, _) in enumerate(p)]
ROOM_GRACE = timedelta(minutes=90)


def parse(s):
    return datetime.fromisoformat(s).replace(tzinfo=None) if s else None


def threads(now):
    out = []
    q = json.loads((SYNC / "noborog" / "threads_queue.json").read_text(encoding="utf-8"))
    day = f"{now:%Y-%m-%d}"
    for it in q:
        t = parse(it.get("time"))
        if not t or t.date() != now.date() or t > now:
            continue
        st, label = it.get("status"), f"Threads {it['id']}（{t:%H:%M} の予定）"
        if st in ("承認済み", "失敗") and now - t > LATE:
            why = f"：{it.get('error', '')[:60]}" if it.get("error") else ""
            out.append(f"⚠ {label} がまだ出ていません（{st}{why}）")
        elif st == "期限切れ":
            out.append(f"⚠ {label} は、時間がたちすぎて出ませんでした")
        elif st == "投稿済み":
            p = parse(it.get("posted_at"))
            if p and p - t > LATE:
                out.append(f"△ {label} は {p:%H:%M} に遅れて出ました")
    long_ = [it["id"] for it in q if it.get("status") in ("承認済み", "候補", "失敗")
             and "hb.afl.rakuten" in json.dumps(it.get("parts"), ensure_ascii=False)]
    if long_:  # 12/12 の見直し：長いリンクの週はクリックが1/3。py shortlinks.py で直す
        out.append(f"⚠ 長いリンクの予約が {len(long_)}本（{' '.join(long_[:5])}…）。py shortlinks.py で短くする")
    log = SYNC / "noborog" / "threads_log.txt"
    if log.exists():
        stop = [l for l in log.read_text(encoding="utf-8").splitlines() if l.startswith(day) and "出しませんでした" in l]
        for l in stop[-5:]:
            out.append("⚠ 止めた記録：" + l[11:120])
    return out


def room(now):
    items = json.loads((SYNC / "room_candidates.json").read_text(encoding="utf-8"))
    mark = f"{now:%m/%d}"
    hours = []
    for it in items:
        for m in re.finditer(r"／ (\d\d/\d\d) (\d+)時 ROOM に掲載", it.get("why", "")):
            if m.group(1) == mark:
                hours.append(int(m.group(2)))
    wait = sum(1 for it in items if it.get("status") == "選んだ" and it.get("from", "") <= f"{now:%Y-%m-%d}")
    need = 0
    for h, n in room_plan(now):
        if now >= now.replace(hour=h, minute=0, second=0) + ROOM_GRACE:
            need = n
    have = len(hours)
    if have < need and wait:
        return [f"⚠ 楽天ROOM：今の時間までに {need}個のはずが {have}個です（選んだ物の残り {wait}個）"]
    return []


SLOTS = ("10:00", "12:00", "15:00", "18:00", "20:00", "21:00")  # 7時の◯日目は自動で作るので数えない
STOCK_DAYS = 3  # あと3日分を切ったら知らせる
TOLD = HERE / "data" / "stock_told.json"


def stock(queue, rooms, now):
    """投稿する物が足りなくなりそうなら知らせる（2026-12-28 のぼるさん「不足してきた場合は報告をして」。案づくりが週1回のため）。"""
    out, lack = [], []
    for d in range(1, STOCK_DAYS + 1):
        day = now + timedelta(days=d)
        have = {it["time"][11:16] for it in queue if it.get("status") == "承認済み" and (it.get("time") or "")[:10] == f"{day:%Y-%m-%d}"}
        empty = [s[:2].lstrip("0") + "時" for s in SLOTS if s not in have]
        if empty:
            lack.append(f"{day.month}/{day.day}の{'・'.join(empty)}")
    if lack:
        out.append("【不足】Threads：OK 済みの投稿がない枠があります（" + "、".join(lack) + "）")
    limit = f"{now + timedelta(days=STOCK_DAYS):%Y-%m-%d}"
    left = sum(1 for it in rooms if it.get("status") == "選んだ" and (it.get("from") or "") <= limit)
    need = _DAY_MAX * STOCK_DAYS
    if left < need:
        out.append(f"【不足】楽天ROOM：選んだ物があと{left}個です（1日{_DAY_MAX}個なので約{left // _DAY_MAX}日分）")
    return out


DAY_NAMES = {5: "5のつく日", 0: "0のつく日"}


def sale_names(day):
    """その日がお得の日なら [(呼び名, 文にあるはずの言葉, 前の日と当日の知らせがいる日か)]。
    5と0のつく日・1日（ワンダフルデー）・config.json のセール（知らせは始まる日だけ。商品の文には期間中ずっと入れる）。"""
    out = []
    if day.day == 1:
        out.append(("ワンダフルデー", r"ワンダフルデー", True))
    elif day.day % 5 == 0:
        n = DAY_NAMES[day.day % 10]
        out.append((n, f"[{n[0]}{'５' if n[0] == '5' else '０'}]のつく", True))
    try:
        cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    except Exception:
        cfg = {}
    for x in cfg.get("rakuten_sales", []):
        if x.get("start", "") <= f"{day:%Y-%m-%d}" <= x.get("end", ""):
            name = re.sub(r"（.*", "", x["name"])
            out.append((name, re.escape(name.replace("楽天", "")), x["start"] == f"{day:%Y-%m-%d}"))
    return out


def sale_check(queue, rooms, now, days=3):
    """お得の日の決まりが守られているか（2026-12-28 のぼるさん「それは守ってね」）：
    ①前の日と当日に知らせがある ②当日の商品の投稿に、その日の事が書いてある ③その商品が、Threads に出る前に ROOM に載る。"""
    out = []
    url = lambda u: (u or "").split("?")[0].rstrip("/")
    on = lambda d: [it for it in queue if it.get("status") in ("承認済み", "投稿済み") and (it.get("time") or "")[:10] == f"{d:%Y-%m-%d}"]
    text = lambda it: "\n".join(it.get("parts") or [])
    for n in range(0, days + 1):
        day = now + timedelta(days=n)
        names, posts = sale_names(day), on(day)
        for name, word, tell in names:
            label = f"{day.month}/{day.day}（{name}）"
            if tell and n and not any(re.search(word, text(i)) for i in on(day - timedelta(days=1))):
                out.append(f"【不足】お得の日：{label}の前の日のお知らせがありません")
            if tell and not any(re.search(word, text(i)) for i in posts if not i.get("product")):
                out.append(f"【不足】お得の日：{label}の当日のお知らせがありません")
            goods = [i for i in posts if i.get("product")]
            if not goods:
                out.append(f"【不足】お得の日：{label}に、商品の紹介がありません")
            for i in goods:
                if not re.search(word, text(i)):
                    out.append(f"【不足】お得の日：{label}の商品の投稿 {i['id']} に、その日の事が書いてありません")
        for i in posts:  # お得の日でなくても、Threads の商品は前の日までに ROOM に
            u = url((i.get("product") or {}).get("item_url"))
            if not u or i.get("status") != "承認済み":
                continue
            same = [r for r in rooms if url(r.get("item_url")) == u]
            if any(r["status"] == "掲載済み" for r in same):
                continue
            if any(r["status"] == "選んだ" and not r.get("itemcode") for r in same):
                out.append(f"【不足】楽天ROOM：{same[0]['no']} に商品番号（itemcode）がなく、載せられません")
            ready = [r for r in same if r["status"] == "選んだ"]
            if not ready:
                out.append(f"【不足】楽天ROOM：{day.month}/{day.day} に Threads で出す商品（{i['id']}）が、ROOM にありません")
            elif all((r.get("from") or "") > f"{day - timedelta(days=1):%Y-%m-%d}" for r in ready):
                out.append(f"【不足】楽天ROOM：{ready[0]['no']} は、Threads で出す前の日（{day - timedelta(days=1):%m/%d}）までに載る予定になっていません")
    return out


ASK_GAP = timedelta(hours=2)


def ask_gap(queue, now, days=8):
    """フォローをお願いする投稿（あと◯人・ノボ坊の動画）のあと、2時間は次の投稿を出さない（2026-12-29 のぼるさん「21時までが早すぎない？」）。"""
    import threads as T
    items = sorted((T.parse_time(i["time"]), i["id"], bool(i.get("count_tpl") or i.get("ask_follow")))
                   for i in queue if i.get("status") == "承認済み" and i.get("time"))
    out = []
    for (a, ida, ask), (b, idb, _) in zip(items, items[1:]):
        if ask and now <= a <= now + timedelta(days=days) and b - a < ASK_GAP:
            out.append(f"⚠ {a:%m/%d %H時} のフォローのお願い（{ida}）のすぐあとに {idb} があります。20時と21時を入れかえて、お願いを最後にしてください")
    return out


SALE_PAGES = {"お買い物マラソン": "https://event.rakuten.co.jp/campaign/point-up/marathon/",
              "スーパーSALE": "https://event.rakuten.co.jp/campaign/supersale/",
              "大感謝祭": "https://event.rakuten.co.jp/campaign/thanks/"}


def sale_news(now, read=None):
    """公式ページから「終了しました」が消えたら、次のセールが出たしるし。config.json にまだ無ければ知らせる。"""
    def fetch(u):
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10) as r:
            return r.read().decode("utf-8", "ignore")
    try:
        sales = json.loads((HERE / "config.json").read_text(encoding="utf-8")).get("rakuten_sales", [])
    except Exception:
        sales = []
    out = []
    for name, u in SALE_PAGES.items():
        try:
            html = (read or fetch)(u)
        except Exception:
            continue
        known = any(name in x["name"] and x.get("end", "") >= f"{now:%Y-%m-%d}" for x in sales)
        if name in html and "終了しました" not in html and not known:
            out.append(f"【不足】お得の日：{name}の公式ページが新しくなりました。日程を確かめて、config.json と前の日・当日の投稿に入れてください（{u}）")
    return out


def stock_once(now):
    """不足の知らせは1日1回だけ（同じ事を何度も送らない）。"""
    day = f"{now:%Y-%m-%d}"
    if TOLD.exists() and json.loads(TOLD.read_text(encoding="utf-8")).get("day") == day:
        return []
    q = json.loads((SYNC / "noborog" / "threads_queue.json").read_text(encoding="utf-8"))
    r = json.loads((SYNC / "room_candidates.json").read_text(encoding="utf-8"))
    out = stock(q, r, now) + sale_check(q, r, now) + ask_gap(q, now) + sale_news(now)
    if out:
        TOLD.write_text(json.dumps({"day": day}), encoding="utf-8")
    return out


def main():
    subprocess.run(["git", "-C", str(SYNC), "pull", "-q", "--rebase", "--autostash"], capture_output=True)
    now = datetime.now()
    if sys.argv[1:] == ["sale"]:  # 週の案づくりで、2週間先までお得の日の決まりを確かめる
        out = sale_check(json.loads((SYNC / "noborog" / "threads_queue.json").read_text(encoding="utf-8")),
                         json.loads((SYNC / "room_candidates.json").read_text(encoding="utf-8")), now, days=14) + sale_news(now)
        print("\n".join(out) or "お得の日：2週間先まで、知らせ・商品・ROOM ともそろっています")
        return
    out = threads(now) + room(now) + stock_once(now)
    print("\n".join(out) if out else f"問題なし（{now:%m/%d %H:%M} 時点。Threads・楽天ROOM とも時間どおり）")


if __name__ == "__main__":
    main()
