"""ノボログの「今の状況」を、本当の数字だけで1枚の画像にする（Threads の経過報告の投稿用。2026-12-07 から）。

py C:/claudecode/venture-agent-sites/studio/progress_card.py [Threads の今のフォロワー数]
→ C:/AI事業開発/noborog-room/経過報告_MMDD.jpg
数字の出どころ：Threads のフォロワー（data/threads_metrics.json）、ROOM のフォロワー（data/room_progress.json。
先に room_snap.py を動かす）、楽天のクリックと売れた件数（data/cloud-sync/rakuten_report.json）。
報酬の金額は入れない（入れるかは、のぼるさんが決める）。数字を作ったり、ふくらませたりしない。
"""
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT = Path("C:/AI事業開発/noborog-room")
W, H = 1080, 1350
INK, SUB, LINE, ACC, ROOM = "#17212b", "#5a6875", "#d6dde3", "#2f6f9f", "#bf0d6e"


def font(size, bold=False):
    return ImageFont.truetype("C:/Windows/Fonts/meiryob.ttc" if bold else "C:/Windows/Fonts/meiryo.ttc", size)


def load(p, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def panel(d, y, h, title):
    d.rounded_rectangle((50, y, W - 50, y + h), 28, fill="#f5f7f9")
    d.text((90, y + 28), title, font=font(34, True), fill=INK)


def main():
    today = datetime.now()
    fol = dict(load(HERE / "data" / "threads_metrics.json", {}).get("followers", {}))
    if len(sys.argv) > 1:  # Threads のプロフィールで見た今の人数（例 py progress_card.py 36）
        fol[f"{today:%Y-%m-%d}"] = int(sys.argv[1])
    room = load(HERE / "data" / "room_progress.json", {})
    rows = load(HERE / "data" / "cloud-sync" / "rakuten_report.json", {}).get("summary", {}).get("rows", {}).get("data", [])

    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    d.text((60, 50), "ノボログの今", font=font(64, True), fill=INK)
    d.text((60, 140), f"{today:%Y年%m月%d日}時点・本当の数字です", font=font(30), fill=SUB)

    # 1. Threads のフォロワー
    y = 210
    panel(d, y, 360, "Threads のフォロワー")
    days = sorted(fol)
    if days:
        first, last = fol[days[0]], fol[days[-1]]
        d.text((90, y + 85), f"{last}人", font=font(80, True), fill=ACC)
        d.text((360, y + 115), f"{days[0][5:].replace('-', '/')} は {first}人", font=font(30), fill=SUB)
        x0, x1, gy0, gy1 = 100, W - 100, y + 215, y + 330
        top = max(fol.values()) or 1
        d0 = date.fromisoformat(days[0])
        span = max(1, (date.fromisoformat(days[-1]) - d0).days)
        pts = [(x0 + (x1 - x0) * (date.fromisoformat(k) - d0).days / span, gy1 - (gy1 - gy0) * fol[k] / top) for k in days]
        d.line((x0, gy1, x1, gy1), fill=LINE, width=2)
        d.line(pts, fill=ACC, width=6, joint="curve")
        for p in pts[-1:]:
            d.ellipse((p[0] - 9, p[1] - 9, p[0] + 9, p[1] + 9), fill=ACC)

    # 2. 楽天ROOM
    y = 600
    panel(d, y, 200, "楽天ROOM")
    if room:
        k = sorted(room)[-1]
        r = room[k]
        d.text((90, y + 85), f"フォロワー {r.get('フォロワー', '?')}人", font=font(56, True), fill=ROOM)
        d.text((640, y + 105), f"載せた商品 {r.get('商品', '?')}個", font=font(34), fill=SUB)

    # 3. 楽天のクリックと売れた件数（直近14日）
    y = 830
    panel(d, y, 440, "楽天のリンクのクリック（直近14日）")
    recent = [r for r in rows if r["date"] >= f"{today - timedelta(days=15):%Y-%m-%d}"][-14:]
    if recent:
        clicks = sum(r.get("clicks") or 0 for r in recent)
        sales = sum(r.get("sales") or 0 for r in recent)
        allsales = sum(r.get("sales") or 0 for r in rows)
        d.text((90, y + 85), f"{clicks}回", font=font(64, True), fill=INK)
        d.text((380, y + 108), f"売れた件数：この14日 {sales}件（これまで {allsales}件）", font=font(28), fill=SUB)
        x0, x1, gy0, gy1 = 100, W - 100, y + 200, y + 390
        top = max(r.get("clicks") or 0 for r in recent) or 1
        bw = (x1 - x0) / len(recent)
        for i, r in enumerate(recent):
            h = (gy1 - gy0) * (r.get("clicks") or 0) / top
            d.rectangle((x0 + i * bw + 8, gy1 - h, x0 + (i + 1) * bw - 8, gy1), fill="#7fa7c6")
            if i in (0, len(recent) - 1):
                d.text((x0 + i * bw + 4, gy1 + 8), r["date"][5:].replace("-", "/"), font=font(22), fill=SUB)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"経過報告_{today:%m%d}.jpg"
    im.save(path, quality=90)
    print(path)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
