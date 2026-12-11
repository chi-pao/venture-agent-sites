"""ノボログの楽天ROOM と Threads の公開ページを、そのままスクリーンショットに撮る（経過報告の投稿用。2026-12-07 から）。

py C:/claudecode/venture-agent-sites/studio/room_snap.py
→ C:/AI事業開発/noborog-room/ROOMの様子_MMDD.png   （ROOM：上の部分。フォロワーの数に赤い丸）
  C:/AI事業開発/noborog-room/Threadsの様子_MMDD.png（Threads：プロフィール。フォロワーの数に赤い丸）
  と、数字（前回からの増え方つき）を表示。記録は studio/data/room_progress.json に1日1行たまる。

のぼるさんの決まり：「変に弄ってないのが現実味がある」。加工は、数字を囲む赤い丸と切り取りだけ。
数字を書きかえない。ROOM は店の商品写真が入らない所まで切る（店の写真は加工しない決まり）。
ログインしない（だれでも見られる公開ページだけ）。報酬・売上の画面はここでは撮らない。
"""
import io
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOM_URL = "https://room.rakuten.co.jp/room_3a9dcf0b5a/items"
THREADS_URL = "https://www.threads.com/@noborog.life"
OUT = Path("C:/AI事業開発/noborog-room")
LOG = Path(__file__).resolve().parent / "data" / "room_progress.json"
LABELS = ("フォロー", "フォロワー", "商品", "コレクション")
SCALE = 2


def numbers(text):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    out = {}
    for i, l in enumerate(lines[:-1]):
        if l in LABELS and l not in out and re.fullmatch(r"[\d,]+", lines[i + 1]):
            out[l] = int(lines[i + 1].replace(",", ""))
    return out


def circle(png, box, bottom):
    """box（CSS の座標）を赤い丸で囲み、bottom（CSS）より下を切る。"""
    im = Image.open(io.BytesIO(png)).convert("RGB")
    if box:
        d = ImageDraw.Draw(im)
        x, y, w, h = (v * SCALE for v in (box["x"], box["y"], box["width"], box["height"]))
        pad = 14 * SCALE
        d.ellipse((x - pad, y - pad, x + w + pad, y + h + pad), outline="#e0242c", width=4 * SCALE)
    return im.crop((0, 0, im.width, min(im.height, int(bottom * SCALE))))


def page(p, url):
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 430, "height": 932}, device_scale_factor=SCALE, locale="ja-JP")
    pg.goto(url, wait_until="domcontentloaded", timeout=60000)
    return b, pg


def room(p, path):
    b, pg = page(p, ROOM_URL)
    pg.wait_for_function("document.body.innerText.includes('フォロワー')", timeout=45000)
    pg.wait_for_timeout(4000)
    nums = numbers(pg.inner_text("body"))
    # 上の広告（楽天モバイルなど）は入れない
    pg.evaluate("""() => document.querySelectorAll('img[alt="Rakuten Mobile"]').forEach(i => {
        let e = i; while (e.parentElement && e.parentElement !== document.body && e.parentElement.offsetHeight < 150) e = e.parentElement;
        e.remove(); })""")
    pg.wait_for_timeout(800)
    # フォロワーの文字と数字をまとめて囲む
    box = pg.evaluate("""() => {
        const el = [...document.querySelectorAll('*')].find(e => e.children.length <= 3 && /^フォロワー\\s*[\\d,]+$/.test(e.innerText.trim()));
        if (!el) return null; const r = el.getBoundingClientRect(); return {x: r.x, y: r.y, width: r.width, height: r.height}; }""")
    tabs = pg.evaluate("""() => { const el = [...document.querySelectorAll('*')].find(e => e.innerText && e.innerText.trim().startsWith('#オリジナル写真'));
        return el ? el.getBoundingClientRect().y : 560; }""")
    circle(pg.screenshot(), box, tabs - 10).save(path)
    b.close()
    return nums


def threads(p, path):
    b, pg = page(p, THREADS_URL)
    pg.wait_for_function("/フォロワー[\\d,]+人/.test(document.body.innerText)", timeout=45000)
    pg.wait_for_timeout(3000)
    m = re.search(r"フォロワー([\d,]+)人", pg.inner_text("body"))
    el = pg.get_by_text(re.compile(r"^フォロワー[\d,]+人$")).first
    box = el.bounding_box()
    bottom = pg.get_by_text("メンション").first.bounding_box()
    circle(pg.screenshot(), box, (bottom["y"] + bottom["height"] + 24) if bottom else 460).save(path)
    b.close()
    return int(m[1].replace(",", "")) if m else None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    day = f"{datetime.now():%m%d}"
    with sync_playwright() as p:
        nums = room(p, OUT / f"ROOMの様子_{day}.png")
        try:
            th = threads(p, OUT / f"Threadsの様子_{day}.png")
        except Exception as e:
            print(f"Threads は撮れませんでした: {str(e)[:120]}")
            th = None
    if th is not None:
        nums["Threadsフォロワー"] = th
    log = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else {}
    today = f"{datetime.now():%Y-%m-%d}"
    older = sorted(d for d in log if d < today)
    prev = log[older[-1]] if older else {}
    log[today] = nums
    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    print(OUT / f"ROOMの様子_{day}.png")
    if th is not None:
        print(OUT / f"Threadsの様子_{day}.png")
    for k, v in nums.items():
        print(f"{k} {v}" + (f"（前回 {older[-1][5:]} から {v - prev[k]:+d}）" if k in prev else ""))
    # 2026-12-07 のぼるさん「頻繁に出すんじゃなく、あと数人の所で出そう」：節目の近くだけ知らせる
    for k, step, near in (("Threadsフォロワー", 50, 5), ("フォロワー", 100, 10)):
        if k in nums:
            goal = (nums[k] // step + 1) * step
            if goal - nums[k] <= near:
                print(f"節目が近い：{'Threads' if k.startswith('Threads') else 'ROOM'} は あと{goal - nums[k]}人で{goal}人")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
