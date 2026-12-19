"""ROOM の1枚目カード：やわらかい手描き風の説明画像（2026-12-19 のぼるさんが送った見本：困った顔→うれしい顔、真ん中に商品、
ふきだし・チェックの箱・下に値段）。room_card.py の作り直し。

- 人物・商品の絵は AI（商品は楽天の写真を AI に見せて描き直してもらう。写真そのものは使わない・文字ものせない）。
- 体験したふり（「これが一番かくれた」「リピ決定」など）は書かない。商品ページの事実だけ。
- 値段・ポイントは作った日に商品ページで読んだ事実だけ。日付を入れる。「AIイラスト」と入れる。

py C:/claudecode/venture-agent-sites/studio/room_card_info.py M81 …  説明は C:/AI事業開発/noborog-room/room_card_specs.json の "info"
"""
import json
import sys
import zlib
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import deals  # noqa: E402
import threads_media as M  # noqa: E402
from room_card import OUT, load, deal_text  # noqa: E402

S = 1080
POP = "C:/Windows/Fonts/HGRPP1.TTC"
HAND = "C:/Windows/Fonts/UDDigiKyokashoN-B.ttc"
# 12/19 のぼるさん：人物は男性、色も男性っぽく（紺・青・緑、差し色にからし色）
BROWN = (38, 52, 78)      # 文字・線（紺）
PINK = (226, 128, 32)     # 目立たせる色（オレンジ）
LOOK = ("soft hand-drawn illustration, colored pencil and light watercolor, Japanese manga style, "
        "dark navy line art, muted blue and green tones, plain white background, simple, no text, no letters")
WHO = "a friendly Japanese man in his 40s with short black hair, navy knit sweater, upper body, natural skin tone, no blush, no red cheeks"



def F(p, n):
    from PIL import ImageFont
    return ImageFont.truetype(p, n)


def cut(path, size, fade=0, thresh=28):
    """白い背景をすかして、size の箱に収める。"""
    from PIL import Image, ImageDraw, ImageFilter
    im = Image.open(path).convert("RGB")
    im.thumbnail(size)
    w, h = im.size
    big = Image.new("RGB", (w + 2, h + 2), (255, 255, 255))
    big.paste(im, (1, 1))
    ImageDraw.floodfill(big, (0, 0), (255, 0, 255), thresh=thresh)
    m = Image.new("L", big.size, 255)
    px, mp = big.load(), m.load()
    for y in range(big.size[1]):
        for x in range(big.size[0]):
            if px[x, y] == (255, 0, 255):
                mp[x, y] = 0
    m = m.crop((1, 1, w + 1, h + 1)).filter(ImageFilter.GaussianBlur(1.2))
    out = im.convert("RGBA")
    if fade:
        from PIL import ImageChops
        g = Image.new("L", (w, h), 255)
        gd = ImageDraw.Draw(g)
        for y in range(h - fade, h):
            gd.line((0, y, w, y), fill=int(255 * (h - y) / fade))
        m = ImageChops.multiply(m, g)
    out.putalpha(m)
    return out


def wrap(text, fnt, width):
    out = []
    for para in text.split("\n"):
        line = ""
        for ch in para:
            if fnt.getlength(line + ch) > width and line:
                out.append(line)
                line = ch
            else:
                line += ch
        out.append(line)
    return out


def text_block(d, xy, text, fnt, width, fill, gap=1.25, anchor_center=False):
    x, y = xy
    for ln in wrap(text, fnt, width):
        if anchor_center:
            d.text((x + width / 2, y), ln, font=fnt, fill=fill, anchor="ma")
        else:
            d.text((x, y), ln, font=fnt, fill=fill)
        y += int(fnt.size * gap)
    return y


def arts(item, sp, ai):
    folder = OUT / "room_card_work" / item["no"]
    folder.mkdir(parents=True, exist_ok=True)
    seed = zlib.crc32(item["no"].encode()) % 2**32 + sp.get("pick", 0)
    before, after, prod = folder / "m_before.png", folder / "m_after.png", folder / "i_product2.png"
    detail = folder / "m_detail.png"
    ai.start()
    his = lambda t: t.replace(" her", " his").replace("She ", "He ")
    if not before.exists():
        ai.image(f"{WHO}, {his(sp['before_scene'])}, troubled worried face, only the person and small items, no walls, no doors, no furniture, no background objects, {LOOK}", folder / "m_before_raw.png",
                 width=768, height=768, art="anime", seed=seed)
        # 12/19：絵の AI はほっぺの赤みと家具を描きがちなので、もう一度きれいにする（のぼるさん「赤みが気になる」）
        ai.edit(folder / "m_before_raw.png", "Same man, same drawing style, same pose and expression. Remove all blush and red color from his cheeks "
                "(natural skin tone). Remove walls, shelves, furniture and door frames so the background is plain white. "
                "Keep small black mold dots or small items if any. No text.", before, seed=seed)
    if not after.exists():
        ai.edit(before, f"Same man, same style and white background, natural skin tone, no blush. {his(sp['after_scene'])}. He looks relieved with a gentle, natural, "
                        "calm smile, mouth closed or slightly open, relaxed eyebrows, hands down, not exaggerated, no thumbs up, "
                        "only two or three tiny sparkles. No text.", after, seed=seed)
    if not prod.exists():
        ref = folder / "ref.png"
        if not ref.exists():
            M.fetch_image(item["image"]).save(ref)
        ai.edit(ref, f"Redraw only {sp.get('product_hint', 'the main product')} as one soft pastel hand-drawn colored pencil illustration, "
                     "centered, front view, large, vivid saturated colors, crisp clean brown outline, keep its shape, colors and label design, plain pure white background, "
                     "remove all other objects, other variations, people, words and banners.", prod, seed=seed)
    if not detail.exists():
        ai.image(f"{his(sp['detail_scene'])}, {LOOK}", detail, width=768, height=576, art="anime", seed=seed + 7)
    return before, after, prod, detail


def wobbly(d, box, r, outline, width=4, fill=None, seed=0):
    """手描き風の、少しゆれた角丸の四角。"""
    import math
    import random
    rnd = random.Random(seed)
    x0, y0, x1, y1 = box
    pts = []
    corners = [(x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)]
    for cx, cy, a0 in corners:
        for k in range(10):
            a = math.radians(a0 + 9 * k)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    full = []
    for i in range(len(pts)):
        ax, ay = pts[i]
        bx, by = pts[(i + 1) % len(pts)]
        n = max(1, int(math.hypot(bx - ax, by - ay) / 18))
        for j in range(n):
            t = j / n
            full.append((ax + (bx - ax) * t + rnd.uniform(-1.3, 1.3), ay + (by - ay) * t + rnd.uniform(-1.3, 1.3)))
    if fill:
        d.polygon(full, fill=fill)
    d.line(full + [full[0]], fill=outline, width=width, joint="curve")


def rot_text(img, xy, text, fnt, fill, angle=-5, stroke=6):
    from PIL import Image, ImageDraw
    w = int(fnt.getlength(text)) + 40
    h = fnt.size + 40
    t = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(t).text((20, 14), text, font=fnt, fill=fill, stroke_width=stroke, stroke_fill=(255, 255, 255))
    t = t.rotate(-angle * -1, expand=True, resample=Image.BICUBIC)
    img.alpha_composite(t, (int(xy[0]), int(xy[1])))
    return t.size


def make(item, sp, ai=None):
    if ai is None:
        import threads_ai as ai
    from PIL import Image, ImageDraw, ImageFilter
    import random
    before, after, prod, detail = arts(item, sp, ai)
    info = deals.fetch(item["item_url"]) or {}
    now = datetime.now(deals.JST)
    seed = zlib.crc32(item["no"].encode())

    img = Image.new("RGBA", (S, S))
    d = ImageDraw.Draw(img)
    for x in range(S):
        t = x / S
        d.line((x, 0, x, S), fill=(int(222 + 10 * t), int(236 + 4 * t), int(246 - 12 * t)))
    rnd = random.Random(seed)
    spark = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(spark)
    for _ in range(0):
        x, y, r = rnd.randrange(S), rnd.randrange(S), rnd.randrange(60, 160)
        sd.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 60))
    img.alpha_composite(spark.filter(ImageFilter.GaussianBlur(30)))

    # 上：困った顔（左）とうれしい顔（右）
    img.alpha_composite(cut(before, (400, 400), fade=60), (0, 118))
    img.alpha_composite(cut(after, (400, 400), fade=60), (S - 400, 140))
    d = ImageDraw.Draw(img)
    for k, ln in enumerate(sp["worry"].split("\n")):
        rot_text(img, (34 + 26 * k, 14 + 50 * k), ln, F(HAND, 42), BROWN, angle=-3, stroke=5)
    y = 6
    for k, ln in enumerate(sp["catch"].split("\n")[:2]):
        fnt = F(POP, 54 if k == 0 else 74)
        w, h = rot_text(img, (0, -999), ln, fnt, BROWN, angle=-5)  # 大きさだけ測る
        rot_text(img, (S - w - 20 - 30 * (1 - k), y), ln, fnt, BROWN if k == 0 else PINK, angle=-5, stroke=7)
        y += fnt.size + 6

    # 真ん中：商品（白いふちのシール風・大きく）
    p = cut(prod, (440, 500), thresh=10)
    a = p.split()[3]
    ring = a.point(lambda v: 255 if v > 40 else 0).filter(ImageFilter.MaxFilter(15))
    edge = ring.filter(ImageFilter.MaxFilter(5))
    sticker = Image.new("RGBA", p.size, (0, 0, 0, 0))
    sticker.paste((70, 90, 120, 255), (0, 0), edge)
    sticker.paste((255, 255, 255, 255), (0, 0), ring)
    sticker.alpha_composite(p)
    shadow = Image.new("RGBA", p.size, (0, 0, 0, 0))
    shadow.paste((60, 80, 110, 80), (0, 0), edge)
    x0, y0 = S // 2 - p.width // 2, 560 - p.height // 2
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(8)), (x0 + 6, y0 + 10))
    img.alpha_composite(sticker, (x0, y0))
    d = ImageDraw.Draw(img)

    # 左上の下：ふきだし
    bx = (18, 470, 330, 590)
    wobbly(d, bx, 55, BROWN, fill=(255, 255, 255), seed=seed + 1)
    d.polygon([(300, 500), (352, 488), (316, 540)], fill=(255, 255, 255))
    d.line([(298, 500), (352, 488), (318, 542)], fill=BROWN, width=4)
    fb = F(HAND, 32)
    lines = wrap(sp["bubble"], fb, 270)
    yy = (bx[1] + bx[3]) // 2 - len(lines) * 21
    for ln in lines:
        d.text(((bx[0] + bx[2]) // 2, yy), ln, font=fb, fill=BROWN, anchor="ma")
        yy += 42

    # 左下：使う所の小窓
    db = (18, 606, 330, 830)
    wobbly(d, db, 22, BROWN, fill=(240, 246, 250), seed=seed + 2)
    pic = M.fit_cover(Image.open(detail).convert("RGB"), db[2] - db[0] - 16, db[3] - db[1] - 16).convert("RGBA")
    m = Image.new("L", pic.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, pic.width - 1, pic.height - 1), 16, fill=255)
    pic.putalpha(m)
    img.alpha_composite(pic, (db[0] + 8, db[1] + 8))
    d = ImageDraw.Draw(img)
    cap = sp["detail_caption"].split("\n")
    for k, ln in enumerate(cap):
        d.text((db[0] + 22, db[3] - 30 - 40 * (len(cap) - 1 - k)), ln, font=F(HAND, 30), fill=BROWN,
               stroke_width=5, stroke_fill=(255, 255, 255), anchor="ls")

    # 右：チェックの箱
    cb = (S - 336, 530, S - 18, 830)
    wobbly(d, cb, 24, (120, 170, 150), fill=(238, 248, 243), seed=seed + 3)
    fc = F(HAND, 28)
    yy = cb[1] + 24
    for c in sp["checks"][:3]:
        d.rounded_rectangle((cb[0] + 18, yy + 4, cb[0] + 46, yy + 32), 5, outline=(40, 130, 100), width=4)
        d.line([(cb[0] + 23, yy + 17), (cb[0] + 32, yy + 28), (cb[0] + 54, yy - 2)], fill=(40, 130, 100), width=5)
        yy = text_block(d, (cb[0] + 62, yy), c, fc, cb[2] - cb[0] - 76, BROWN, gap=1.2) + 16

    # 下：値段・お得・大きさ
    pb = (18, 848, S - 18, S - 16)
    wobbly(d, pb, 30, (110, 140, 180), width=5, fill=(234, 240, 250), seed=seed + 4)
    d.polygon([(S // 2 - 22, pb[1] + 2), (S // 2, pb[1] - 22), (S // 2 + 22, pb[1] + 2)], fill=(234, 240, 250))
    d.line([(S // 2 - 22, pb[1]), (S // 2, pb[1] - 22), (S // 2 + 22, pb[1])], fill=(110, 140, 180), width=5)
    d.text((52, 868), sp["title"], font=F(HAND, 30), fill=BROWN)
    if info.get("price"):
        fp = F(POP, 88)
        d.text((52, 910), f"{info['price']:,}", font=fp, fill=(220, 40, 60), stroke_width=4, stroke_fill=(255, 255, 255))
        w = fp.getlength(f"{info['price']:,}")
        d.text((64 + w, 960), "円", font=F(POP, 44), fill=(220, 40, 60))
        d.text((54, 1012), f"{now.month}/{now.day} 商品ページの値段（送料などは商品ページで）", font=F(HAND, 22), fill=BROWN)
    deal = deal_text(info, now) or sp.get("band", "")
    rx = 520
    if deal:
        fd = F(POP, 36)
        d.rounded_rectangle((rx, 872, S - 44, 928), 28, fill=(30, 70, 130))
        d.text(((rx + S - 44) // 2, 900), deal, font=fit_font(deal, POP, 36, S - 44 - rx - 30), fill=(255, 255, 255), anchor="mm")
    text_block(d, (rx + 6, 944), sp.get("spec", ""), F(HAND, 28), S - 60 - rx, BROWN, gap=1.25)
    d.text((S - 40, S - 26), "@noborog.life", font=F(HAND, 20), fill=(100, 120, 150), anchor="rs")
    d.rounded_rectangle((S // 2 - 62, 6, S // 2 + 62, 34), 14, fill=(255, 255, 255, 210))
    d.text((S // 2, 20), "AIイラスト", font=F(HAND, 20), fill=(80, 100, 130), anchor="mm")
    out = OUT / f"ROOMカード_{item['no']}.jpg"
    img.convert("RGB").save(out, quality=93)
    return out


def fit_font(text, path, size, width):
    while size > 20 and F(path, size).getlength(text) > width:
        size -= 2
    return F(path, size)


if __name__ == "__main__":
    specs = json.loads((OUT / "room_card_specs.json").read_text(encoding="utf-8"))
    for no in sys.argv[1:]:
        print(make(load(no), specs[no]["info"]))
