"""楽天ROOM の掲載係が使う、いつも同じ3つのコマンド（許可を1回ですませるため）。

py C:/claudecode/venture-agent-sites/studio/room_post.py next   今の回で次に載せる1個を出す（無ければ「今回は0個」）
py C:/claudecode/venture-agent-sites/studio/room_post.py next all   止まっていた日の取り返し：回ごとの数を見ず、1日10個まで続けて出す
py C:/claudecode/venture-agent-sites/studio/room_post.py done   next で出した1個を「掲載済み」にして保存・送信
py C:/claudecode/venture-agent-sites/studio/room_post.py skip   next で出した1個を、載せずに外す（すでにコレ！・商品ちがい・売り切れ）

py C:/claudecode/venture-agent-sites/studio/room_post.py ok M73 M74 …  のぼるさんが選んだ番号を「選んだ」にする（載せるのは選んだ物だけ）

2026-12-05 から：のぼるさんが選んだ物だけを載せる。2026-12-19 から1日10個を、7時2・9時1・12時2・14時1・17時1・20時2・22時1 の7回に分けて。2026-12-26 から1日3個。2026-12-28 から回は7時・12時・20時の3つだけ。
ROOM の画面の操作はしない。候補ファイルの読み書きと、cloud-sync への保存だけ。
"""
import json
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
SYNC = DATA / "cloud-sync"
NAME = "room_candidates.json"
NOW = DATA / "room_now.json"  # いま載せている1個
DAY_MAX = 3  # 2026-12-25 のぼるさん「一日に2個に減らしてみよう」→「やっぱり3個」：ROOM は数の問題ではないので3個でためす。
# 前： 2026-12-19 のぼるさん OK：10個に戻す（新しい数字で、4個にした後クリックが1日2.2回に下がったため）
# 2026-12-19 のぼるさん「10個でやるなら、時間をもっと分けて、いろんな時間で個別に出して」→ 同じ日「7回にしよう」：
# 1日7回に分けて10個（回ごとの個数）。回が止まった時は、次の回で遅れを取り返す（1回3個まで）。
# 2026-12-25 のぼるさん「どの時間がクリック数が伸びるか検証してみよう」：12/26〜1/8 は、日ごとに 朝・昼・夜 を順番に回す
# （楽天のクリックは日ごとの数しかないので、1日の中で時間を混ぜず、日ごとに型を変えて比べる）。
# 2026-12-28 のぼるさん「ROOMの掲載を1日3回に変えて」：Claude の使用量をおさえるため、回は 7・12・20時だけ。ためしの間は、その日の3個を1回で載せる。
PLANS = {"朝": [(7, 3)], "昼": [(12, 3)], "夜": [(20, 3)]}
TEST_START, TEST_END = date(2026, 12, 26), date(2027, 1, 8)
PLAN = [(7, 1), (12, 1), (20, 1)]  # ためしの期間の外


def plan_name(now):
    d = now.date() if hasattr(now, "date") else now
    if TEST_START <= d <= TEST_END:
        return "朝昼夜"[(d - TEST_START).days % 3]
    return ""


def plan_for(now):
    return PLANS[plan_name(now)] if plan_name(now) else PLAN


TIMES = sorted({h for p in list(PLANS.values()) + [PLAN] for h, _ in p})
PER_RUN = 3
POSTED = re.compile(r"／ (\d\d/\d\d) (?:(\d{1,2})時 )?ROOM に掲載")


def left_now(items, now, catch_up=False):
    """今の回で、あと何個載せてよいか。今の時刻までに来た回の数（1回1個）から、今日載せた数を引く。
    遅れていても1回3個まで（まとめて出さないため）。catch_up=True（止まった日の取り返し）は1日10個までだけ見る。"""
    today = 0
    for it in items:
        for day, hour in POSTED.findall(it.get("why", "")):
            today += day == now.strftime("%m/%d")
    if catch_up:
        return max(0, DAY_MAX - today)
    due = min(sum(n for h, n in plan_for(now) if h <= now.hour), DAY_MAX)
    return max(0, min(due - today, PER_RUN))


# 2026-12-05 のぼるさん「同一商品の貼り付けが多いのは次から直して」
# 「同じ会社じゃなくても、同じような商品のラインナップが多い」。
# 商品の種類（ヘアキャッチャー・ワゴン・圧縮袋など）は、2週間に1つまで。お店は同じ日・次の日に続けない。
KIND_WORDS = [
    ("排水口", ("ヘアキャッチャー", "ヘアーキャッチャー", "排水口")), ("布団圧縮", ("圧縮",)),
    ("布団カバー", ("布団カバー",)), ("掛け布団", ("掛け布団", "布団セット")), ("敷きパッド", ("敷きパッド",)),
    ("シーツ", ("シーツ",)), ("枕カバー", ("枕カバー", "ピローケース")), ("枕", ("枕",)),
    ("マット", ("マットレス", "ごろ寝マット")), ("毛布", ("毛布", "ブランケット", "ひざ掛け")),
    ("チェスト", ("チェスト",)), ("ワゴン", ("ワゴン", "一時置き")), ("収納ボックス", ("収納ボックス",)),
    ("収納ケース", ("収納ケース",)), ("照明", ("シーリングライト", "センサーライト", "ライト")),
    ("ラグ", ("ラグ",)), ("カーテン", ("カーテン", "ブラインド")), ("スポンジ", ("スポンジ",)), ("ふきん", ("フキン", "ふきん")),
    ("布団干し", ("布団干し",)), ("物干し", ("物干し",)), ("ごみ箱", ("ごみ箱", "ゴミ箱")), ("タオル", ("タオル",)),
    ("暖房", ("ヒーター", "ホットカーペット")), ("床ブラシ", ("床洗い", "床ブラシ")), ("すき間ブラシ", ("隙間", "すき間")),
    ("換気扇フィルター", ("換気扇",)), ("カビ取り", ("カビ取り",)), ("浄水", ("浄水",)), ("ハンガー", ("ハンガー",)), ("突っ張り棒", ("突っ張り",)),
]


def kind(it):
    if it.get("kind"):
        return it["kind"]
    name = it.get("name", "")
    return next((k for k, words in KIND_WORDS if any(w in name for w in words)), name[:10])


def rate(it):
    """料率（%）。「未確認」「不明」は None。"""
    m = re.search(r"(\d+(?:\.\d+)?)\s*[%％]", str(it.get("rate") or ""))
    return float(m.group(1)) if m else None


GOOD_RATE = 6  # 2026-12-28 の集計：クリックが付いた割合は 15%以上 51%・6〜14% 42%・5%以下 16%


def pick(wait, items, now):
    """番号の小さい順。ただし、2週間以内に載せた物と種類が同じ物、今日・きのうと同じお店の物は後回し。"""
    near = {now.strftime("%m/%d"), (now - timedelta(days=1)).strftime("%m/%d")}
    weeks = {(now - timedelta(days=d)).strftime("%m/%d") for d in range(14)}
    kinds, shops = set(), set()
    for it in items:
        days = {d for d, _ in POSTED.findall(it.get("why", ""))}
        if days & weeks:
            kinds.add(kind(it))
        if days & near:
            shops.add((it.get("itemcode") or "").split(":")[0])
    order = sorted(wait, key=lambda i: int(i["no"][1:]))
    # 2026-12-13 のぼるさん「お得な物があった時は…そちらを優先」：いまポイントアップ中の物を先に（終わりが近い順）
    try:
        import deals
        ends = {i["no"]: deals.room_deal_now(i["no"]) for i in order}
        order.sort(key=lambda i: (ends[i["no"]] is None, ends[i["no"]] or ""))
    except Exception:
        pass
    ok = lambda i: kind(i) not in kinds and (i.get("itemcode") or "-").split(":")[0] not in shops
    # 2026-12-29：動画で案内する商品は、動画の日の朝までに載せる（候補に "first": "YYYY-MM-DD" を書く。その日から一番先）
    head = [i for i in order if i.get("first") and i["first"] <= f"{now:%Y-%m-%d}"]
    if head:
        return head[0]
    # 2026-12-14 のぼるさん「それでお願い」：Threads でその商品を出す日は、ROOM でも同じ商品を一番先に載せる（種類・お店の決まりより先）
    # 2026-12-14「もしくはその前日にroomに載せて」：Threads の前の日から先に載せる（Threads を見た人が来た時に、もう ROOM にある）
    today = threads_today(now) | threads_today(now + timedelta(days=1))
    same = [i for i in order if norm(i.get("item_url", "")) in today]
    if same:
        return same[0]
    later = threads_today(now, later=True)  # Threads でこの先出す商品は、その日まで待つ（ほかに無ければ出す）
    rest = [i for i in order if norm(i.get("item_url", "")) not in later] or order
    # 2026-12-28 の集計から：料率6%以上の物を毎日1個ずつ混ぜる（まとめて出すと、時間のためしの比べがかたよるため）
    today_mark = now.strftime("%m/%d")
    had = any((rate(i) or 0) >= GOOD_RATE and any(d == today_mark for d, _ in POSTED.findall(i.get("why", ""))) for i in items)
    good = [i for i in rest if (rate(i) or 0) >= GOOD_RATE and ok(i)]
    if good and not had:
        return good[0]
    if good:  # 今日の分はもう出したので、残りは次の日のために取っておく
        rest = [i for i in rest if (rate(i) or 0) < GOOD_RATE] or rest
    return next((i for i in rest if ok(i)), rest[0])


def norm(url):
    return url.split("?")[0].rstrip("/").replace("http://", "https://")


def threads_today(now, later=False):
    """今日 Threads で出す（出した）紹介の商品ページ URL。later=True は明日〜14日先に出す物。読めなければ空。"""
    try:
        q = json.loads((SYNC / "noborog" / "threads_queue.json").read_text(encoding="utf-8"))
        q = q if isinstance(q, list) else q.get("items", [])
        day = now.strftime("%Y-%m-%d")
        return {norm((i.get("product") or {}).get("item_url", "")) for i in q
                if i.get("status") in ("承認済み", "投稿済み")
                and ((now + timedelta(days=1)).strftime("%Y-%m-%d") < (i.get("time") or "")[:10] <= (now + timedelta(days=14)).strftime("%Y-%m-%d") if later
                     else (i.get("time") or i.get("posted_at") or "")[:10] == day)
                and (i.get("product") or {}).get("item_url")}
    except Exception:
        return set()


def git(*a, check=True):
    r = subprocess.run(["git", "-c", "user.name=noborog-claude",
                        "-c", "user.email=noborog-claude@users.noreply.github.com", *a],
                       cwd=SYNC, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode:
        raise SystemExit("保存先とのやり取りに失敗しました: " + (r.stderr or r.stdout).strip())
    return r


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def mark(path, indent, no, status, note):
    items = load(path)
    for it in items:
        if it["no"] == no and it["status"] in ("候補", "選んだ"):
            it["status"] = status
            it["why"] += note
    path.write_text(json.dumps(items, ensure_ascii=False, indent=indent), encoding="utf-8", newline="\n")


def show_next(catch_up=False):
    git("pull", "-q", "--rebase", "--autostash")
    items, now = load(SYNC / NAME), datetime.now()
    # "from"（例 2026-12-26）がある物は、その日まで載せない（2026-12-07 のぼるさん「商戦が終わった後だったら OK」）
    wait = [it for it in items if it["status"] == "選んだ" and it.get("from", "") <= f"{now:%Y-%m-%d}"]
    rest = sum(it["status"] == "候補" for it in items)
    if NOW.exists():
        no = load(NOW)["no"]
        it = next((i for i in wait if i["no"] == no), None)
        if it:
            print("前に出した1個の記録が、まだ済んでいません。ROOM で「すでにコレ！」と出たら done、出なければ載せてから done。")
            print(json.dumps(it, ensure_ascii=False, indent=1))
            return
        NOW.unlink()
    left = left_now(items, now, catch_up)
    if not left or not wait:
        print(f"今回は0個（選んだ物の残り {len(wait)}個・まだ選んでいない候補 {rest}個）")
        return
    it = pick(wait, items, now)
    NOW.write_text(json.dumps({"no": it["no"]}), encoding="utf-8")
    # 2026-12-13 のぼるさん「今買うとお得…そんな情報があると買いやすい」：期限つきのポイントアップがあれば、紹介文に1行足す（出す直前に読む）
    try:
        import deals
        line = deals.for_room(it)
        if line:
            it = dict(it, text=f"{it['text']}\n{line}")
            deals.log({"date": f"{now:%Y-%m-%d}", "where": "room", "id": it["no"], "note": line})
    except Exception:
        pass
    print(f"今回はあと{left}個。次はこれ（選んだ物の残り {len(wait)}個）")
    print(json.dumps(it, ensure_ascii=False, indent=1))


def finish(posted):
    if not NOW.exists():
        print("記録する物はありません")
        return
    no, now = load(NOW)["no"], datetime.now()
    git("pull", "-q", "--rebase", "--autostash")
    note = f"／ {now:%m/%d} {now.hour}時 ROOM に掲載" if posted else f"／ {now:%m/%d} 載せずに外した"
    status = "掲載済み" if posted else "見送り"
    mark(DATA / NAME, 2, no, status, note)
    mark(SYNC / NAME, 1, no, status, note)
    if git("diff", "--quiet", "--", NAME, check=False).returncode:
        git("commit", "-q", "-m", f"ROOM {status} {no}", "--", NAME)
    NOW.unlink()
    if git("push", "-q", check=False).returncode:
        git("pull", "-q", "--rebase", "--autostash")
        git("push", "-q")
    print(f"{no} を「{status}」にして送りました")
    # 似た物の入れ替え（2026-12-11 のぼるさんの決まり）：前に載せた似た物より良い物を載せたら、前の物は ROOM から消す。
    # 消すのは元に戻せないので、のぼるさんに知らせてから（OK をもらってから消す。または本人が消す）。
    old = next((i.get("replaces") for i in load(SYNC / NAME) if i["no"] == no), None) if posted else None
    if old:
        print(f"入れ替え：前に載せた似た物 {old} を ROOM から消す番です。のぼるさんに知らせてください")


def choose(nos):
    """のぼるさんが選んだ番号を「選んだ」にする。"""
    git("pull", "-q", "--rebase", "--autostash")
    now = datetime.now()
    for path, indent in ((DATA / NAME, 2), (SYNC / NAME, 1)):
        items = load(path)
        for it in items:
            if it["no"] in nos and it["status"] == "候補":
                it["status"] = "選んだ"
                it["why"] += f"／ {now:%m/%d} のぼるさんが選んだ"
        path.write_text(json.dumps(items, ensure_ascii=False, indent=indent), encoding="utf-8", newline="\n")
    if git("diff", "--quiet", "--", NAME, check=False).returncode:
        git("commit", "-q", "-m", "ROOM 選んだ " + " ".join(nos), "--", NAME)
        if git("push", "-q", check=False).returncode:
            git("pull", "-q", "--rebase", "--autostash")
            git("push", "-q")
    items = load(SYNC / NAME)
    print("選んだ物：" + " ".join(i["no"] for i in items if i["status"] == "選んだ"))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) >= 2 else ""
    if cmd == "ok" and len(sys.argv) > 2:
        choose([a.upper() for a in sys.argv[2:]])
    elif cmd == "next" and len(sys.argv) == 2:
        show_next()
    elif cmd == "next" and sys.argv[2:] == ["all"]:
        show_next(catch_up=True)
    elif cmd in ("done", "skip"):
        finish(cmd == "done")
    else:
        raise SystemExit(__doc__)
