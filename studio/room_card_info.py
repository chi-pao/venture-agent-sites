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
BROWN = (110, 70, 55)
PINK = (232, 90, 120)
LOOK = ("soft pastel hand-drawn illustration, colored pencil and light watercolor, cute Japanese manga style, "
        "warm brown line art, plain white background, simple, no text, no letters")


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
    before, after, prod = folder / "i_before.png", folder / "i_after.png", folder / "i_product.png"
    ai.start()
    who = "a cute Japanese woman in her 40s with brown hair in a messy bun, cream sweater, upper body"
    if not before.exists():
        ai.image(f"{who}, {sp['before_scene']}, troubled worried face, {LOOK}", before, width=768, height=768,
                 art="anime", seed=seed)
    if not after.exists():
        ai.edit(before, f"Same woman, same style and white background. {sp['after_scene']}. She smiles happily with eyes closed, "
                        "hands on her cheeks, small pink hearts and yellow sparkles around her. No text.", after, seed=seed)
    if not prod.exists():
        ref = folder / "ref.png"
        if not ref.exists():
            M.fetch_image(item["image"]).save(ref)
        ai.edit(ref, f"Redraw only {sp.get('product_hint', 'the main product')} as one soft pastel hand-drawn colored pencil illustration, "
                     "centered, front view, keep its shape and colors, plain pure white background, "
                     "remove all other objects, other variations, people, words and banners.", prod, seed=seed)
    return before, after, prod


def make(item, sp, ai=None):
    if ai is None:
        import threads_ai as ai
    from PIL import Image, ImageDraw
    before, after, prod = arts(item, sp, ai)
    info = deals.fetch(item["item_url"]) or {}
    now = datetime.now(deals.JST)

    img = Image.new("RGBA", (S, S))
    d = ImageDraw.Draw(img)
    for x in range(S):
        t = x / S
        d.line((x, 0, x, S), fill=(int(234 + 19 * t), int(232 - 2 * t), int(248 - 10 * t)))
    # 上：困った顔（左）とうれしい顔（右）
    img.alpha_composite(cut(before, (420, 420), fade=70), (10, 120))
    img.alpha_composite(cut(after, (420, 420), fade=70), (S - 430, 150))
    d = ImageDraw.Draw(img)
    text_block(d, (30, 28), sp["worry"], F(HAND, 44), 420, BROWN)
    y = 24
    for k, ln in enumerate(sp["catch"].split("\n")[:2]):
        fnt = F(POP, 56 if k == 0 else 70)
        d.text((S - 40, y), ln, font=fnt, fill=BROWN if k == 0 else PINK, anchor="ra",
               stroke_width=5, stroke_fill=(255, 255, 255))
        y += fnt.size + 12
    # 真ん中：商品
    d = ImageDraw.Draw(img)
    from PIL import ImageFilter
    p = cut(prod, (430, 470), thresh=10)
    a = p.split()[3]
    ring = a.point(lambda v: 255 if v > 40 else 0).filter(ImageFilter.MaxFilter(15))
    sticker = Image.new("RGBA", p.size, (0, 0, 0, 0))
    edge = ring.filter(ImageFilter.MaxFilter(5))
    sticker.paste((150, 110, 95, 255), (0, 0), edge)       # 茶色のふち
    sticker.paste((255, 255, 255, 255), (0, 0), ring)      # 白いふち（シール風）
    sticker.alpha_composite(p)
    shadow = Image.new("RGBA", p.size, (0, 0, 0, 0))
    shadow.paste((120, 90, 120, 90), (0, 0), edge)
    x0, y0 = S // 2 - p.width // 2, 470 - p.height // 2
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(8)), (x0 + 6, y0 + 10))
    img.alpha_composite(sticker, (x0, y0))
    d = ImageDraw.Draw(img)
    # 左：ふきだし
    bx = (24, 560, 370, 720)
    d.rounded_rectangle(bx, 60, fill=(255, 255, 255), outline=BROWN, width=4)
    d.polygon([(330, 600), (395, 585), (345, 640)], fill=(255, 255, 255))
    d.line([(330, 600), (395, 585), (348, 642)], fill=BROWN, width=4)
    fb = F(HAND, 34)
    lines = wrap(sp["bubble"], fb, 320)
    yy = (bx[1] + bx[3]) // 2 - len(lines) * 24
    for ln in lines:
        d.text(((bx[0] + bx[2]) // 2, yy), ln, font=fb, fill=BROWN, anchor="ma")
        yy += 48
    # 右：チェックの箱
    cb = (S - 390, 548, S - 24, 794)
    d.rounded_rectangle(cb, 24, fill=(255, 245, 248), outline=(240, 180, 195), width=4)
    fc = F(HAND, 28)
    yy = cb[1] + 22
    for c in sp["checks"][:3]:
        d.rounded_rectangle((cb[0] + 20, yy + 4, cb[0] + 50, yy + 34), 5, outline=PINK, width=4)
        d.line([(cb[0] + 25, yy + 18), (cb[0] + 34, yy + 29), (cb[0] + 56, yy - 2)], fill=PINK, width=5)
        yy = text_block(d, (cb[0] + 66, yy), c, fc, cb[2] - cb[0] - 86, BROWN, gap=1.2) + 10
    # お得の帯（真ん中の下・横いっぱい）
    deal = deal_text(info, now) or sp.get("band", "")
    if deal:
        fd = F(POP, 44)
        tw = fd.getlength(deal)
        d.rounded_rectangle(((S - tw) // 2 - 40, 804, (S + tw) // 2 + 40, 864), 30, fill=PINK)
        d.text((S // 2, 834), deal, font=fd, fill=(255, 255, 255), anchor="mm")
    # 下：商品名と値段
    pb = (24, 878, S - 24, S - 24)
    d.rounded_rectangle(pb, 30, fill=(255, 255, 255), outline=(190, 180, 230), width=5)
    d.text((60, 896), sp["title"], font=F(HAND, 34), fill=BROWN)
    if info.get("price"):
        fp = F(POP, 92)
        d.text((60, 942), f"{info['price']:,}", font=fp, fill=(220, 40, 60))
        w = fp.getlength(f"{info['price']:,}")
        d.text((76 + w, 990), "円", font=F(POP, 44), fill=(220, 40, 60))
        d.text((140 + w, 968), f"（{now.month}/{now.day}時点\n送料などは商品ページで）", font=F(HAND, 24), fill=BROWN)
    d.text((S - 44, S - 34), "@noborog.life", font=F(HAND, 22), fill=(150, 130, 160), anchor="rs")
    d.rounded_rectangle((S // 2 - 70, 8, S // 2 + 70, 40), 16, fill=(255, 255, 255, 200))
    d.text((S // 2, 24), "AIイラスト", font=F(HAND, 22), fill=(120, 100, 130), anchor="mm")
    out = OUT / f"ROOMカード_{item['no']}.jpg"
    img.convert("RGB").save(out, quality=93)
    return out


if __name__ == "__main__":
    specs = json.loads((OUT / "room_card_specs.json").read_text(encoding="utf-8"))
    for no in sys.argv[1:]:
        print(make(load(no), specs[no]["info"]))
