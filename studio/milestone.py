# -*- coding: utf-8 -*-
"""「あと◯人」の投稿の人数を、出す直前の本当の数に入れかえる（2026-12-29 のぼるさん）。

予約に count_tpl を入れておく：
  {"text": "…{threads}人…あと{threads_left}人…", "reached": "届いた時の文", "goal": {"threads": 350, "room": 800}}
使える言葉：{threads} {threads_left} {room} {room_left}
数を読めなければ checked_on を付けないので、threads.py が止めて出さない。"""
import re
import subprocess
import sys
import urllib.request
from datetime import timedelta

import threads as T

ROOM_URL = "https://room.rakuten.co.jp/room_3a9dcf0b5a/items"
WINDOW = timedelta(minutes=95)
SPLIT = "\n===\n"  # 文の中のこの行で、1本目と続き（2本目…）に分ける


def room_followers():
    req = urllib.request.Request(ROOM_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        m = re.search(r'"following_users":\d+,"followers":(\d+)', r.read().decode("utf-8", "replace"))
    return int(m.group(1)) if m else None


def fill_text(tpl, now):
    """人数を入れた文。必要な数が無ければ None。目標のどれかに届いていたら reached の文。"""
    goal = tpl.get("goal") or {}
    text = tpl["text"]
    if any(now.get(k) and now[k] >= g for k, g in goal.items()):
        text = tpl.get("reached")
        if not text:
            return None
    v = {k: n for k, n in now.items() if n}
    v.update({f"{k}_left": g - v[k] for k, g in goal.items() if k in v})
    try:
        return text.format(**{k: f"{n:,}" for k, n in v.items()})
    except KeyError:
        return None


def due(items, at):
    return [it for it in items if it.get("count_tpl") and it.get("status") == "承認済み" and it.get("time")
            and not it.get("posted_ids") and at - timedelta(minutes=30) <= T.parse_time(it["time"]) <= at + WINDOW]


def make_video(it):
    """ノボ坊の動画を、今のプロフィール画面で作り直す。画面に出ている人数を返す。"""
    here = T.DATA / "work" / "nenga"
    run = lambda *a: subprocess.run([sys.executable, *map(str, a)], cwd=T.DATA.parent, capture_output=True, text=True,
                                    encoding="utf-8", timeout=150, check=True, env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"}).stdout
    n = int(re.search(r"COUNT (\d+)", run(here / "shot.py")).group(1))
    out = T.DATA / "media" / it["id"] / f"{it['id']}-nobo-{n}.mp4"  # 名前を変えて、前の動画が残って見えるのを防ぐ
    out.parent.mkdir(parents=True, exist_ok=True)
    run(here / "follow3.py", "video", "c", out)
    if out.stat().st_size < 200_000:
        raise RuntimeError("動画が小さすぎます")
    it["video"] = {"local": str(out.relative_to(T.DATA)), "url": None, "shot": True}
    return n


def fill(items, at=None, read=None, video=make_video):
    """もうすぐ出る物の人数を入れかえる。変えた物の一覧を返す（予約の保存と送信は呼ぶ側）。"""
    at = at or T.now()
    todo = due(items, at)
    if not todo:
        return []
    now = read() if read else read_now()
    done = []
    for it in todo:
        seen = now
        if it.get("count_video"):
            # 画面の人数と文の人数をそろえる。作れない時は、前に作った動画と文のまま出す
            try:
                if (it.get("count_now") or {}).get("threads") != now.get("threads"):
                    seen = {**now, "threads": video(it)}
            except Exception as e:
                T.log(f"⚠ {it['id']}：動画を作り直せないので、前の人数のまま出します: {str(e)[:150]}")
                seen = it.get("count_now") or now
        text = fill_text(it["count_tpl"], seen)
        parts = text.split(SPLIT) if text else []
        if not parts or T.check_rules(parts):
            it.pop("checked_on", None)
            T.log(f"⚠ {it['id']}：人数が読めないか、届いた時の文がないので、出さずに待ちます（{seen}）")
        else:
            # 分ける印のある型は全部入れかえる。無い型は1本目だけ（2本目より後は今のまま）
            it["parts"] = parts if SPLIT in it["count_tpl"]["text"] else parts + it["parts"][1:]
            it["checked_on"] = at.strftime("%Y-%m-%d")
            it["count_now"] = seen
        T.touch(it)
        done.append(it)
    return done


def read_now():
    import threads_learn
    out = {"threads": threads_learn.threads_followers()}
    try:
        out["room"] = room_followers()
    except Exception as e:
        out["room"] = None
        T.log(f"⚠ ROOM のフォロワー数を読めませんでした: {str(e)[:100]}")
    return out
