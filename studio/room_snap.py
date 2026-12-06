"""ノボログの楽天ROOM（公開ページ）の今の様子を、スクリーンショットと数字で残す（2026-12-07 から）。

py C:/claudecode/venture-agent-sites/studio/room_snap.py
→ C:/AI事業開発/noborog-room/ROOMの様子_MMDD.png と、数字（フォロワー・フォロー・商品・コレクション）を表示
   記録は studio/data/room_progress.json に1日1行たまる（前回からの増え方を投稿に書くため）。

ログインしない（だれでも見られる公開ページだけを撮る）。報酬・売上の画面は撮らない。
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "https://room.rakuten.co.jp/room_3a9dcf0b5a/items"
OUT = Path("C:/AI事業開発/noborog-room")
LOG = Path(__file__).resolve().parent / "data" / "room_progress.json"
LABELS = ("フォロー", "フォロワー", "商品", "コレクション")


def numbers(text):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    out = {}
    for i, l in enumerate(lines[:-1]):
        if l in LABELS and l not in out and re.fullmatch(r"[\d,]+", lines[i + 1]):
            out[l] = int(lines[i + 1].replace(",", ""))
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"ROOMの様子_{datetime.now():%m%d}.png"
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 430, "height": 932}, device_scale_factor=2, locale="ja-JP")
        pg.goto(URL, wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_function("document.body.innerText.includes('￥')", timeout=45000)  # 商品が出るまで待つ
        pg.wait_for_timeout(3000)
        nums = numbers(pg.inner_text("body"))
        # 上の広告（楽天モバイルなど）は入れない
        pg.evaluate("""() => document.querySelectorAll('img[alt="Rakuten Mobile"]').forEach(i => {
            let e = i; while (e.parentElement && e.parentElement !== document.body && e.parentElement.offsetHeight < 150) e = e.parentElement;
            e.remove(); })""")
        pg.wait_for_timeout(800)
        pg.screenshot(path=str(path))
        b.close()
    log = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else {}
    today = f"{datetime.now():%Y-%m-%d}"
    older = sorted(d for d in log if d < today)
    prev = log[older[-1]] if older else {}
    log[today] = nums
    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    print(path)
    for k in LABELS:
        if k in nums:
            d = nums[k] - prev[k] if k in prev else None
            print(f"{k} {nums[k]}" + (f"（前回から {d:+d}）" if d is not None else ""))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
