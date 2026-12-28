"""投稿の見張り係（2026-12-11 のぼるさん「投稿日に、投稿時間にちゃんと投稿されているか確認する係を」）。

py C:/claudecode/venture-agent-sites/studio/post_watch.py
Threads の予約（cloud-sync の threads_queue.json）と、楽天ROOM の今日の掲載（room_candidates.json）を見て、
時間どおりに出ていない物だけを日本語で出す。なければ「問題なし」。予約は書きかえない。
投稿する物があと3日分を切ったら【不足】も出す（1日1回。2026-12-28）。
"""
import json
import re
import subprocess
import sys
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


def stock_once(now):
    """不足の知らせは1日1回だけ（同じ事を何度も送らない）。"""
    day = f"{now:%Y-%m-%d}"
    if TOLD.exists() and json.loads(TOLD.read_text(encoding="utf-8")).get("day") == day:
        return []
    out = stock(json.loads((SYNC / "noborog" / "threads_queue.json").read_text(encoding="utf-8")),
                json.loads((SYNC / "room_candidates.json").read_text(encoding="utf-8")), now)
    if out:
        TOLD.write_text(json.dumps({"day": day}), encoding="utf-8")
    return out


def main():
    subprocess.run(["git", "-C", str(SYNC), "pull", "-q", "--rebase", "--autostash"], capture_output=True)
    now = datetime.now()
    out = threads(now) + room(now) + stock_once(now)
    print("\n".join(out) if out else f"問題なし（{now:%m/%d %H:%M} 時点。Threads・楽天ROOM とも時間どおり）")


if __name__ == "__main__":
    main()
