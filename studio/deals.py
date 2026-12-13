"""「今買うとお得」の事実（ポイント◯倍・いつまで）を、楽天の商品ページから読む（2026-12-13 から）。

のぼるさん「今買うとお得とか…そんな情報があると買いやすいんじゃないか」「やれる事はやってみて1週間後の変化を比べて」。
- 書くのは、商品ページに出ている事実だけ（ポイントの倍率と期限）。「最安」「今だけ」などの言い方はしない。
- 値段・ポイントはすぐ変わるので、出す直前（ROOM は next の時、Threads は出す日の朝）に読み直す。

py C:/claudecode/venture-agent-sites/studio/deals.py URL …       その商品の今のお得（確かめ用）
py C:/claudecode/venture-agent-sites/studio/deals.py threads     36時間以内に出る Threads の紹介に、期限つきのポイントアップを1行足す（クラウドへ送る）
"""
import json
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = HERE / "data" / "deals_log.json"  # 1週間後に比べるための記録（どの投稿にお得を足したか）
JST = timezone(timedelta(hours=9))
MARK = "ポイント"  # Threads の文に足した印（2回足さない）


def fetch(url, timeout=15):
    """商品ページから {price, point_rate, point_end(JST datetime か None＝ずっと)} を読む。読めなければ None。"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "replace")
    except Exception:
        return None
    price = re.search(r'itemprop="price" content="(\d+)"', html)
    out = {"price": int(price[1]) if price else None, "point_rate": None, "point_end": None, "point_start": None}
    m = re.search(r'"pointCampaign":\{"applicablePeriod":\{"start":"([^"]+)","end":"([^"]+)"\},"benefits":\{"pointRate":(\d+)', html)
    if m:
        start, end = (datetime.fromisoformat(x.replace("Z", "+00:00")).astimezone(JST) for x in (m[1], m[2]))
        out.update(point_rate=int(m[3]), point_start=start, point_end=None if end.year > 3000 else end)
    return out


def limited(info, at):
    """at の時に効いていて、期限のあるポイントアップか。"""
    return bool(info and info["point_rate"] and info["point_rate"] > 1 and info["point_end"]
                and info["point_start"] <= at < info["point_end"])


def note(info, now=None):
    """文に足す1行。期限つきのポイントアップの時だけ。調べた日を必ず付ける。"""
    now = now or datetime.now(JST)
    if not limited(info, now):
        return ""
    end = info["point_end"]
    return f"ポイント{info['point_rate']}倍は {end:%m/%d %H:%M} まで（{now:%m/%d} に商品ページで確認）"


def for_room(item):
    """ROOM の紹介文に足す1行（無ければ空）。ROOM の next から呼ぶ。失敗しても空。"""
    try:
        return note(fetch(item.get("item_url", "")))
    except Exception:
        return ""


def add_line(parts, line):
    """リンクの前に1行足す。すでに足してあれば何もしない。"""
    last = parts[-1]
    if not line or ("倍は" in last and MARK in last):
        return parts, False
    key = "\n\n▽"
    new = last.replace(key, f"\n{line}{key}", 1) if key in last else f"{last}\n{line}"
    if len(new) > 480:  # Threads は500字まで
        return parts, False
    return parts[:-1] + [new], True


def log(entry):
    data = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else []
    data.append(entry)
    LOG.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def threads(hours=36):
    import threads as T
    import threads_cloud as C
    try:
        C.pull()
    except Exception:
        pass
    items, now = T.load_queue(), datetime.now(JST)
    changed = 0
    for it in items:
        p, t = it.get("product") or {}, it.get("time")
        if it.get("status") != "承認済み" or not p.get("item_url") or not t or not it.get("parts"):
            continue
        at = datetime.fromisoformat(t)
        if not (now <= at <= now + timedelta(hours=hours)):
            continue
        info = fetch(p["item_url"])
        if not limited(info, at):
            continue
        line = note(info, now)
        parts, ok = add_line(it["parts"], line)
        if ok:
            it["parts"] = parts
            it["deal"] = line
            T.touch(it)
            changed += 1
            log({"date": f"{now:%Y-%m-%d}", "where": "threads", "id": it["id"], "time": t, "note": line})
            print(f"{it['id']} {t[5:16]} に足した：{line}")
    if changed:
        T.save_queue(items)
        C.sync()
    print(f"お得の1行を足したのは {changed} 本")


def main(args):
    if args and args[0] == "threads":
        return threads(int(args[1]) if len(args) > 1 else 36)
    for url in args:
        info = fetch(url)
        print(url, info and {k: (str(v) if v else v) for k, v in info.items()}, note(info) or "（期限つきのポイントアップなし）")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(HERE))
    main(sys.argv[1:])
