"""楽天ROOM の掲載係が使う、いつも同じ3つのコマンド（許可を1回ですませるため）。

py C:/claudecode/venture-agent-sites/studio/room_post.py next   今の回で次に載せる1個を出す（無ければ「今回は0個」）
py C:/claudecode/venture-agent-sites/studio/room_post.py done   next で出した1個を「掲載済み」にして保存・送信
py C:/claudecode/venture-agent-sites/studio/room_post.py skip   next で出した1個を、載せずに外す（すでにコレ！・商品ちがい・売り切れ）

ROOM の画面の操作はしない。候補ファイルの読み書きと、cloud-sync への保存だけ。
"""
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
SYNC = DATA / "cloud-sync"
NAME = "room_candidates.json"
NOW = DATA / "room_now.json"  # いま載せている1個
DAY_MAX = 10
# 回ごとの時間と数（始まり, 終わり, 個数）。2026-12-02 の決まり：朝3・昼2・夕2・夜3。23時台の2個は、夕方の回が止まった日の取り返し用（1日10個まで）
SLOTS = [(5, 12, 3), (12, 17, 2), (17, 21, 2), (21, 23, 3), (23, 24, 2), (0, 5, 2)]
POSTED = re.compile(r"／ (\d\d/\d\d) (?:(\d{1,2})時 )?ROOM に掲載")


def left_now(items, now):
    """今の回で、あと何個載せてよいか。"""
    start, end, quota = next(s for s in SLOTS if s[0] <= now.hour < s[1])
    today = in_slot = 0
    for it in items:
        for day, hour in POSTED.findall(it.get("why", "")):
            if day == now.strftime("%m/%d"):
                today += 1
                in_slot += bool(hour) and start <= int(hour) < end
    return max(0, min(quota - in_slot, DAY_MAX - today))


# 2026-12-05 のぼるさん「同一商品の貼り付けが多いのは次から直して」。
# 同じ日に、同じお店・同じ種類（ワゴン・ヘアキャッチャーなど）を続けない。
PLAIN = {"大掃除", "掃除用品", "掃除", "お風呂掃除", "収納", "片づけ", "日用品", "寝具",
         "冬の寝具", "インテリア", "家電", "冬じたく", "買い替え", "洗い替え", "お風呂", "洗面所"}


def kinds(it):
    tags = set(re.findall(r"#(\S+)", it.get("text", ""))) - PLAIN
    return tags | {"店:" + it["itemcode"].split(":")[0]}


def pick(wait, items, now):
    """番号の小さい順。ただし今日・きのう載せた物と、お店か種類が同じ物は後回し。"""
    days = {now.strftime("%m/%d"), (now - timedelta(days=1)).strftime("%m/%d")}
    used = set()
    for it in items:
        if any(d in days for d, _ in POSTED.findall(it.get("why", ""))):
            used |= kinds(it)
    order = sorted(wait, key=lambda i: int(i["no"][1:]))
    return next((i for i in order if not kinds(i) & used), order[0])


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
        if it["no"] == no and it["status"] == "候補":
            it["status"] = status
            it["why"] += note
    path.write_text(json.dumps(items, ensure_ascii=False, indent=indent), encoding="utf-8", newline="\n")


def show_next():
    git("pull", "-q", "--rebase", "--autostash")
    items, now = load(SYNC / NAME), datetime.now()
    wait = [it for it in items if it["status"] == "候補"]
    if NOW.exists():
        no = load(NOW)["no"]
        it = next((i for i in wait if i["no"] == no), None)
        if it:
            print("前に出した1個の記録が、まだ済んでいません。ROOM で「すでにコレ！」と出たら done、出なければ載せてから done。")
            print(json.dumps(it, ensure_ascii=False, indent=1))
            return
        NOW.unlink()
    left = left_now(items, now)
    if not left or not wait:
        print(f"今回は0個（残りの候補 {len(wait)}個）")
        return
    it = pick(wait, items, now)
    NOW.write_text(json.dumps({"no": it["no"]}), encoding="utf-8")
    print(f"今回はあと{left}個。次はこれ（残りの候補 {len(wait)}個）")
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


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) == 2 else ""
    if cmd == "next":
        show_next()
    elif cmd in ("done", "skip"):
        finish(cmd == "done")
    else:
        raise SystemExit(__doc__)
