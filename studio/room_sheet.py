"""楽天ROOM の「候補」を、のぼるさんが選ぶための1枚の画像にする（2026-12-05 から）。

py C:/claudecode/venture-agent-sites/studio/room_sheet.py
→ C:/AI事業開発/noborog-room/ROOM候補_MMDD.jpg
商品の写真は、選ぶための見本として小さく並べるだけ（加工・文字のせはしない。公開しない）。
"""
import io
import json
import re
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SYNC = Path(__file__).resolve().parent / "data" / "cloud-sync" / "room_candidates.json"
OUT = Path("C:/AI事業開発/noborog-room")
FONT = "C:/Windows/Fonts/meiryo.ttc"
W, ROW, PIC = 1080, 230, 200
DAY_PICK = 4  # 2026-12-13 のぼるさん「候補選びも毎日4個に減らして」。画像に出すのは新しい4個だけ


def font(size, bold=False):
    return ImageFont.truetype("C:/Windows/Fonts/meiryob.ttc" if bold else FONT, size)


def photo(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        im = Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=15).read())).convert("RGB")
        im.thumbnail((PIC, PIC))
        return im
    except Exception:
        return None


def wrap(draw, text, f, width, lines):
    out, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=f) > width:
            out.append(cur)
            cur = ch
            if len(out) == lines:
                break
        else:
            cur += ch
    else:
        out.append(cur)
    if len(out) > lines:
        out = out[:lines]
    return out


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from room_post import kind
    items = [i for i in json.loads(SYNC.read_text(encoding="utf-8")) if i["status"] == "候補"]
    items.sort(key=lambda i: int(i["no"][1:]))
    items = items[-DAY_PICK:]
    head = 150
    H = head + ROW * len(items) + 30
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    d.text((40, 30), f"ROOMの候補 {len(items)}個（{datetime.now():%m/%d}）", font=font(48, True), fill="#17212b")
    d.text((40, 95), "載せたい番号を送ってください。選んだ物を1日4個まで載せます。", font=font(28), fill="#5a6875")
    for n, it in enumerate(items):
        y = head + ROW * n
        d.line((30, y, W - 30, y), fill="#d6dde3", width=2)
        pic = photo(it.get("image", ""))
        if pic:
            im.paste(pic, (40 + (PIC - pic.width) // 2, y + 15 + (PIC - pic.height) // 2))
        x = 40 + PIC + 30
        d.text((x, y + 14), it["no"], font=font(44, True), fill="#b5123c")
        d.text((x + 150, y + 22), f"料率 {it.get('rate', '不明')}", font=font(34, True), fill="#17212b")
        m = re.search(r"レビュー([\d,]+)件（★([\d.]+)）", it.get("why", ""))
        if m:
            d.text((x + 400, y + 26), f"レビュー{m[1]}件 ★{m[2]}", font=font(28), fill="#5a6875")
        name = re.sub(r"：[^：]*$", "", it["name"])
        for k, line in enumerate(wrap(d, name, font(28), W - x - 40, 2)):
            d.text((x, y + 80 + k * 40), line, font=font(28), fill="#17212b")
        d.text((x, y + 165), f"種類：{kind(it)}", font=font(26), fill="#1c7a4d")
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"ROOM候補_{datetime.now():%m%d}.jpg"
    im.save(path, quality=88)
    print(path)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
