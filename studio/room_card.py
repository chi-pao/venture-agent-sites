"""楽天ROOM の1枚目に置く「ひと目でわかるカード」（2026-12-19 のぼるさん「アニメのような絵に、商品・お得・値段・わかりやすい説明を入れた画像を1枚目に」）。

- 絵は AI で作るアニメ風のイラスト（楽天の商品写真は、形をそろえる参考に AI に見せるだけ。写真そのものは使わない・加工しない）。
- 値段・ポイントは、作った日に商品ページで読んだ事実だけ（deals.fetch）。日付を必ず入れる。「最安」「今だけ」は書かない。
- 「AIイラスト（イメージ）」と必ず入れる。#オリジナル写真 のタグは付けない（本人が撮った写真ではないため）。

py C:/claudecode/venture-agent-sites/studio/room_card.py M81 M33   … 見本を C:/AI事業開発/noborog-room/ROOMカード_番号.jpg に作る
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


def load(no):
    d = json.loads(CANDS.read_text(encoding="utf-8"))
    d = d if isinstance(d, list) else d.get("items", d)
    d = list(d.values()) if isinstance(d, dict) else d
    return next(x for x in d if x.get("no") == no)


def make(item, spec, ai=None):
    """spec: {"title": 短い名前, "points": [3つまで], "scene": 英語の場面, "short": 商品の英語の言い方}"""
    if ai is None:
        import threads_ai as ai
    Image, ImageDraw, _ = M._pil()
    folder = OUT / "room_card_work" / item["no"]
    folder.mkdir(parents=True, exist_ok=True)
    art = folder / "art.png"
    if not art.exists():
        ai.start()
        seed = zlib.crc32(item["no"].encode()) % 2**32
        prompt = f"{spec['scene']}, cozy Japanese home, warm light, cute anime illustration, adult woman in her 40s in casual home clothes"
        if ai.can_edit() and item.get("image"):
            base = folder / "base.png"
            ai.image(prompt, base, width=1024, height=1024, art="anime", seed=seed)
            ref = folder / "ref.png"
            M.fetch_image(item["image"]).save(ref)  # AI に形を見せるだけ（カードには使わない）
            ai.edit(base, f"Put the {spec['short']} from picture 2 naturally into the scene, keep anime style, no text", art,
                    product=ref, seed=seed)
        else:
            ai.image(prompt + f", with a {spec['short']}", art, width=1024, height=1024, art="anime", seed=seed)
    info = deals.fetch(item["item_url"]) or {}
    now = datetime.now(deals.JST)
    img = Image.new("RGB", (S, S), (255, 251, 240))
    pic = M.fit_cover(Image.open(art).convert("RGB"), S, 640)
    img.paste(pic, (0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle((24, 24, 360, 72), 22, fill=(0, 0, 0, 150))
    d.text((44, 30), "AIイラスト（イメージ）", font=M.font(28), fill=(255, 255, 255))
    y = 660
    y = M.draw_block(d, (48, y), spec["title"], M.font(54), S - 96, (30, 30, 36), gap=1.2, max_lines=2) + 10
    if info.get("price"):
        d.text((48, y), f"{info['price']:,}円", font=M.font(64), fill=(30, 30, 36))
        d.text((48 + 64 * (len(f"{info['price']:,}") // 2 + 2) + 40, y + 30), f"（{now:%m/%d} 商品ページ）", font=M.font(26, False),
               fill=(90, 90, 90))
        y += 84
    line = deals.note(info, now) if info else ""
    if line:
        txt = line.split("（")[0]
        d.rounded_rectangle((48, y, S - 48, y + 64), 18, fill=(226, 60, 60))
        d.text((70, y + 12), txt, font=M.font(36), fill=(255, 255, 255))
        y += 80
    for p in spec["points"][:3]:
        d.text((48, y), "✓ " + p, font=M.font(34, False), fill=(40, 40, 46))
        y += 48
    d.text((48, S - 46), "@noborog.life　値段・ポイントはすぐ変わるので、リンク先で確かめてね", font=M.font(22, False),
           fill=(110, 110, 110))
    out = OUT / f"ROOMカード_{item['no']}.jpg"
    img.save(out, quality=92)
    return out


if __name__ == "__main__":
    specs = json.loads((OUT / "room_card_specs.json").read_text(encoding="utf-8"))
    for no in sys.argv[1:]:
        print(make(load(no), specs[no]))
