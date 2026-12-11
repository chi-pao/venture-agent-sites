"""楽天ROOM の候補ファイル（room_candidates.json）の見張り番。

2026-12-08・12-09 の2回、パソコンの「手元の記録」（毎朝7時）が古い中身で上書きし、
のぼるさんが「選んだ」物が「候補」に戻ったり消えたりして、ROOM の掲載が止まった。
クラウドの Threads の実行（毎時）の前にこれを動かし、上書きで後戻りした所だけを元に戻す。

使い方: python room_guard.py <データのリポジトリのフォルダー>
- 直近2日の「手元の記録」のコミットで、room_candidates.json の中身が後戻りした物を探す
  （物が消えた・「選んだ」「掲載済み」「見送り」が「候補」などに戻った）。
- 今のファイルでもまだ後戻りしたままの物だけを、上書きの前の中身に戻す。
- 何も無ければ何もしない（ファイルを書かない）。
"""
import json
import subprocess
import sys
from pathlib import Path

NAME = "room_candidates.json"
RANK = {"候補": 0, "選んだ": 1, "見送り": 2, "掲載済み": 2}
OVERWRITE = "手元の記録"


def git(repo, *a):
    return subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout


def at(repo, rev):
    try:
        return json.loads(git(repo, "show", f"{rev}:{NAME}") or "null")
    except ValueError:
        return None


def rank(it):
    return RANK.get(it.get("status"), 0)


def lost(before, after):
    """上書きで後戻りした物（番号 → 上書きの前の中身）。"""
    now = {it["no"]: it for it in after}
    out = {}
    for it in before:
        cur = now.get(it["no"])
        if cur is None or rank(cur) < rank(it):
            out[it["no"]] = it
    return out


def repair(current, damaged):
    """今の中身のうち、まだ後戻りしたままの物だけを戻す。戻した番号の一覧を返す。"""
    have = {it["no"]: i for i, it in enumerate(current)}
    fixed = []
    for no, old in damaged.items():
        if no in have:
            i = have[no]
            if rank(current[i]) < rank(old):
                current[i] = old
                fixed.append(no)
        else:
            current.append(old)
            fixed.append(no)
    current.sort(key=lambda it: int(str(it["no"])[1:]) if str(it["no"])[1:].isdigit() else 0)
    return fixed


def main(repo):
    repo = Path(repo)
    path = repo / NAME
    if not path.exists():
        return []
    log = git(repo, "log", "--since=2.days", "--format=%H %s", "--", NAME).splitlines()
    damaged = {}
    for line in reversed(log):
        sha, _, msg = line.partition(" ")
        if not msg.startswith(OVERWRITE):
            continue
        before, after = at(repo, sha + "^"), at(repo, sha)
        if isinstance(before, list) and isinstance(after, list):
            damaged.update(lost(before, after))
    if not damaged:
        return []
    raw = path.read_bytes()
    current = json.loads(raw.decode("utf-8"))
    fixed = repair(current, damaged)
    if fixed:
        text = json.dumps(current, ensure_ascii=False, indent=1)
        if b"\r\n" in raw:
            text = text.replace("\n", "\r\n")
        path.write_bytes(text.encode("utf-8"))
    return fixed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    done = main(sys.argv[1] if len(sys.argv) > 1 else ".")
    print(f"ROOM の候補：上書きで消えた {len(done)}個を元に戻しました" if done else "ROOM の候補：変わりなし")
