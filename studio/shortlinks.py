"""楽天の長いリンク（hb.afl…）を、短いリンク（a.r10.to）に替える。

2026-12-12 の見直し：Threads のリンクが長い形になった週は、楽天のクリックが1日15→5に下がった。
短いリンクは、楽天アフィリエイトの「商品リンクを作成」画面で「短縮URL」を押すと出る。
ログインは threads_learn.py login で済ませた専用ブラウザ（C:/AI/noborog-browser）を使う。

  py shortlinks.py          … 予約（承認済み・候補・失敗）の長いリンクを短くして、クラウドへ送る
  py shortlinks.py --dry    … 替える物を数えるだけ
作れなかったリンクは長いまま残す（投稿は止めない）。
"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote, unquote

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import threads as T  # noqa: E402

LONG_RE = re.compile(r"https://hb\.afl\.rakuten\.co\.jp/\S+")
CACHE = T.DATA / "shortlinks.json"
OPEN = ("承認済み", "候補", "失敗")


def item_url(long_url):
    m = re.search(r"pc=([^&\s]+)", long_url)
    return unquote(m.group(1)) if m else None


def make_short(page, item):
    page.goto("https://affiliate.rakuten.co.jp/freelink?u=" + quote(item, safe=""), wait_until="domcontentloaded")
    page.wait_for_selector("#view_type_short", state="attached", timeout=20000)
    page.evaluate("document.getElementById('view_type_short').click()")  # 見えない丸ボタンなので JS で押す
    for _ in range(30):
        page.wait_for_timeout(500)
        v = page.evaluate("""() => [...document.querySelectorAll('textarea,input[type=text]')]
            .map(e => e.value).find(x => /https:\\/\\/a\\.r10\\.to\\/\\w+/.test(x)) || ''""")
        m = re.search(r"https://a\.r10\.to/\w+", v or "")
        if m:
            return m.group(0)
    return None


def shorten(items_url):
    """商品ページURLの集まり → {商品ページURL: 短いリンク}。前に作った物は覚えておいて使い回す。"""
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    need = [u for u in items_url if u not in cache]
    if need:
        from playwright.sync_api import sync_playwright
        import threads_learn as L
        with sync_playwright() as pw:
            ctx = L.open_browser(pw, headless=True)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            for u in need:
                try:
                    s = make_short(page, u)
                except Exception as e:
                    T.log(f"短いリンクを作れませんでした（{u}）: {str(e)[:120]}")
                    s = None
                if s:
                    cache[u] = s
            ctx.close()
        CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return {u: cache[u] for u in items_url if u in cache}


def fix_items(items, table):
    """parts と product.url の長いリンクを短いリンクに替える。替えた件数を返す。"""
    n = 0
    for it in items:
        if it.get("status") not in OPEN:  # 出した投稿はさわらない
            continue
        changed = False
        parts = it.get("parts") or []
        for i, p in enumerate(parts):
            def rep(m):
                u = item_url(m.group(0))
                return table.get(u, m.group(0))
            q = LONG_RE.sub(rep, p)
            if q != p:
                parts[i] = q
                changed = True
        prod = it.get("product")
        if isinstance(prod, dict) and LONG_RE.match(prod.get("url") or ""):
            u = item_url(prod["url"])
            if u in table:
                prod["url"] = table[u]
                changed = True
        if changed:
            T.touch(it)
            n += 1
    return n


def targets(items):
    out = set()
    for it in items:
        if it.get("status") not in OPEN:
            continue
        for p in it.get("parts") or []:
            for m in LONG_RE.finditer(p):
                u = item_url(m.group(0))
                if u:
                    out.add(u)
    return out


def main(argv=None):
    dry = "--dry" in (argv or sys.argv[1:])
    import threads_cloud as C
    try:
        C.pull()
    except Exception as e:
        T.log(f"短いリンク：クラウドから読めませんでした: {e}")
    items = T.load_queue()
    urls = targets(items)
    if not urls:
        print("長いリンクの予約はありません")
        return 0
    if dry:
        print(f"長いリンクの商品 {len(urls)} 個")
        return 0
    table = shorten(urls)
    items = T.load_queue()
    n = fix_items(items, table)
    T.save_queue(items)
    T.log(f"短いリンク：{len(table)}/{len(urls)} 個の商品で作り、予約 {n} 本を直しました")
    if n:
        C.sync()
    return 0


if __name__ == "__main__":
    sys.exit(main())
