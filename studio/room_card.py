"""楽天ROOM の1枚目に置く「ひと目でわかるカード」（2026-12-19 のぼるさん「アニメのような絵に、商品・お得・値段・わかりやすい説明を入れた画像を1枚目に」）。
参考：のぼるさんが 11/29 に送った ROOM の画像（全面の絵・太い見出し・赤い帯・金のメダル）。12/19「レベルが低すぎる」で作り直し。

- 絵は AI で作るアニメ風のイラスト（楽天の商品写真は、形をそろえる参考に AI に見せるだけ。写真そのものは使わない・加工しない）。
- 値段・ポイントは、作った日に商品ページで読んだ事実だけ（deals.fetch）。日付を必ず入れる。「最安」「今だけ」は書かない。
- 「AIイラスト」と必ず入れる。#オリジナル写真 のタグは付けない（本人が撮った写真ではないため）。

py C:/claudecode/venture-agent-sites/studio/room_card.py M81 M33   … C:/AI事業開発/noborog-room/ROOMカード_番号.jpg を作る
説明は C:/AI事業開発/noborog-room/room_card_specs.json（catch：見出し2行、scene：英語の場面、short：商品の英語の言い方、title・tag：商品名と小さな説明）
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

OUT = Path("C:/AI事業開発/noborog-room")
CANDS = HERE / "data" / "cloud-sync" / "room_candidates.json"
S = 1080
HEAVY = "C:/Windows/Fonts/HGRSGU.TTC"  # 創英角ゴシックUB（チラシのような太い字）
ROUND = "C:/Windows/Fonts/YuGothB.ttc"
WEEK = "月火水木金土日"
STYLE = ("masterpiece, best quality, highly detailed Japanese anime key visual, vibrant saturated colors, "
         "cinematic soft lighting, sparkles, clean line art, expressive face")


def load(no):
    d = json.loads(CANDS.read_text(encoding="utf-8"))
    d = d if isinstance(d, list) else d.get("items", d)
    d = list(d.values()) if isinstance(d, dict) else d
    return next(x for x in d if x.get("no") == no)


def f(path, size):
    from PIL import ImageFont
    return ImageFont.truetype(path, size)


def outlined(img, xy, text, fnt, fill, inner=(25, 35, 80), outer=(255, 214, 0), w1=7, w2=15, anchor="la"):
    """チラシ風の二重のふち取り＋影の文字。"""
    from PIL import Image, ImageDraw, ImageFilter
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((xy[0] + 6, xy[1] + 8), text, font=fnt, fill=(0, 0, 0, 170), stroke_width=w2,
                            stroke_fill=(0, 0, 0, 170), anchor=anchor)
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
    d = ImageDraw.Draw(img)
    d.text(xy, text, font=fnt, fill=outer, stroke_width=w2, stroke_fill=outer, anchor=anchor)
    d.text(xy, text, font=fnt, fill=fill, stroke_width=w1, stroke_fill=inner, anchor=anchor)


def fit(text, path, size, width):
    while size > 24 and f(path, size).getlength(text) > width:
        size -= 2
    return f(path, size)


def art_for(item, spec, ai):
    folder = OUT / "room_card_work" / item["no"]
    folder.mkdir(parents=True, exist_ok=True)
    k = spec.get("pick", 0)
    art = folder / f"art3_{k}.png"
    if art.exists():
        return art
    ai.start()
    seed = (zlib.crc32(item["no"].encode()) + 1000 * k) % 2**32
    prompt = f"{spec['scene']}, {STYLE}"
    if ai.can_edit() and item.get("image"):
        base = folder / f"base3_{k}.png"
        ai.image(prompt, base, width=1216, height=880, art="anime", seed=seed)
        ref = folder / "ref.png"
        M.fetch_image(item["image"]).save(ref)  # AI に形を見せるだけ（カードには使わない）
        ai.edit(base, f"Make the {spec['short']} in the scene look exactly like the product in picture 2 (shape and color), "
                      f"keep the anime style, keep the person and room, no text", art, product=ref, seed=seed)
    else:
        ai.image(prompt, art, width=1216, height=880, art="anime", seed=seed)
    return art


def deal_text(info, now):
    if not (info.get("point_rate") and deals.limited(info, now)):
        return ""
    end = info["point_end"]
    return f"ポイント{info['point_rate']}倍　{end.month}/{end.day}（{WEEK[end.weekday()]}）{end.hour}:{end:%M}まで"


def make(item, spec, ai=None):
    if ai is None:
        import threads_ai as ai
    from PIL import Image, ImageDraw
    art = art_for(item, spec, ai)
    info = deals.fetch(item["item_url"]) or {}
    now = datetime.now(deals.JST)
    TOP = 300  # 上は見出しの場所。絵はその下に置く（顔が文字で隠れないように）
    img = Image.new("RGBA", (S, S), (0, 0, 0, 255))
    pic = M.fit_cover(Image.open(art).convert("RGB"), S, S - TOP + 40).convert("RGBA")
    img.alpha_composite(pic, (0, TOP - 40))
    # 見出しの場所：紺から少し明るく（キラキラの点）
    top = Image.new("RGBA", (S, TOP), (0, 0, 0, 0))
    td = ImageDraw.Draw(top)
    for y in range(TOP):
        t = y / TOP
        td.line((0, y, S, y), fill=(int(20 + 30 * t), int(30 + 40 * t), int(90 + 50 * t), 255))
    import random
    rnd = random.Random(item["no"])
    for _ in range(70):
        x, y, r = rnd.randrange(S), rnd.randrange(TOP), rnd.choice([1, 1, 2, 3])
        td.ellipse((x - r, y - r, x + r, y + r), fill=(255, 230, 150, rnd.randrange(90, 230)))
    img.alpha_composite(top)
    d0 = ImageDraw.Draw(img)
    d0.line((0, TOP, S, TOP), fill=(255, 205, 60), width=6)
    shade = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for y in range(S - 330, S):
        sd.line((0, y, S, y), fill=(10, 10, 30, int(190 * (y - (S - 330)) / 330)))
    img.alpha_composite(shade)

    # 見出し（2行まで。2行目を大きく黄色に）
    y = 34
    for k, ln in enumerate(spec["catch"].split("\n")[:2]):
        fnt = fit(ln, HEAVY, 84 if k == 0 else 104, S - 100)
        outlined(img, (S // 2, y), ln, fnt, fill=(255, 255, 255) if k == 0 else (255, 236, 120), anchor="ma")
        y += fnt.size + 28

    band_top = S - 150
    d = ImageDraw.Draw(img)
    # AI の札（右・小さく）
    tag = "AIイラスト"
    tf = f(ROUND, 24)
    tw = tf.getlength(tag)
    d.rounded_rectangle((S - tw - 52, TOP + 16, S - 20, TOP + 58), 20, fill=(0, 0, 0, 140))
    d.text((S - tw - 36, TOP + 22), tag, font=tf, fill=(255, 255, 255))

    # 下の赤い帯（お得）
    band_text = deal_text(info, now) or spec.get("band", "")
    if band_text:
        d.polygon([(0, band_top + 14), (S, band_top - 6), (S, band_top + 96), (0, band_top + 112)], fill=(205, 22, 40))
        d.line([(0, band_top + 14), (S, band_top - 6)], fill=(255, 205, 60), width=6)
        d.line([(0, band_top + 112), (S, band_top + 96)], fill=(255, 205, 60), width=6)
        bf = fit(band_text, HEAVY, 58, S - 330)
        outlined(img, (40, band_top + 54), band_text, bf, fill=(255, 255, 255), inner=(120, 0, 10),
                 outer=(120, 0, 10), w1=3, w2=5, anchor="lm")

    # 金のメダル（値段）
    if info.get("price"):
        cx, cy, r = S - 150, band_top - 30, 130
        d = ImageDraw.Draw(img)
        d.ellipse((cx - r - 8, cy - r - 8, cx + r + 8, cy + r + 8), fill=(120, 70, 0))
        for i in range(r, 0, -2):
            t = i / r
            d.ellipse((cx - i, cy - i, cx + i, cy + i), fill=(int(255 - 30 * t), int(232 - 70 * t), int(140 - 110 * t)))
        d.ellipse((cx - r + 12, cy - r + 12, cx + r - 12, cy + r - 12), outline=(255, 245, 200), width=3)
        price = f"{info['price']:,}"
        pf = fit(price, HEAVY, 80, 2 * r - 44)
        outlined(img, (cx, cy - 14), price, pf, fill=(200, 10, 30), inner=(255, 255, 255),
                 outer=(110, 50, 0), w1=4, w2=8, anchor="mm")
        d = ImageDraw.Draw(img)
        d.text((cx, cy + 50), f"円（{now.month}/{now.day}時点）", font=f(ROUND, 26), fill=(90, 40, 0), anchor="mm")

    # 商品名と小さな説明（左下）
    d = ImageDraw.Draw(img)
    nf = fit(spec["title"], ROUND, 42, S - 360)
    d.text((40, band_top - 104), spec["title"], font=nf, fill=(255, 255, 255), stroke_width=5, stroke_fill=(20, 20, 50))
    if spec.get("tag"):
        d.text((40, band_top - 50), spec["tag"], font=fit(spec["tag"], ROUND, 30, S - 360), fill=(255, 240, 150),
               stroke_width=4, stroke_fill=(20, 20, 50))

    # いちばん下の注意書き
    d.text((S // 2, S - 14), "値段・ポイントは変わることがあります。リンク先で確かめてね　@noborog.life",
           font=f(ROUND, 20), fill=(255, 255, 255), anchor="md")
    out = OUT / f"ROOMカード_{item['no']}.jpg"
    img.convert("RGB").save(out, quality=93)
    return out


if __name__ == "__main__":
    specs = json.loads((OUT / "room_card_specs.json").read_text(encoding="utf-8"))
    for no in sys.argv[1:]:
        print(make(load(no), specs[no]))
