# -*- coding: utf-8 -*-
"""ノボログ：投稿の成績を集めて、ほかの人と比べ、次の投稿づくりに活かす。

毎日やること（py threads_learn.py all）
1. 自分の投稿の成績（Threads API）：表示・いいね・返信・再投稿・引用・シェア、リンクのクリック数。
2. 楽天アフィリエイトの成績（専用ブラウザ）：日ごとのクリック・売上・成果報酬、ショップ別、注文。
3. ほかのアフィリエイターの投稿（専用ブラウザ）：決めた言葉で Threads を検索し、
   見張るアカウントの最近の投稿も見て、いいね・返信・再投稿の数と文の型を集める。
4. 分析（Claude Code）：自分とほかを比べて「効いたこと・効かなかったこと・取り入れる型・次にやること」
   を data/threads_learnings.md に書く。threads_plan.py はこれを読んで次の候補を作る。

専用ブラウザは C:/AI/noborog-browser に置く、ノボログ専用の Chrome の入れ物。
最初に一度だけ `py threads_learn.py login` で開き、Threads と楽天アフィリエイトに
本人がログインしておく（パスワードはこちらでは扱わない）。ログインが切れたら、その部分だけ飛ばして記録する。
ほかの人の文は「型」を学ぶためだけに使い、文そのものは写さない。
"""
import argparse
import json
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import threads as T

HERE = Path(__file__).resolve().parent
PROFILE = Path("C:/AI/noborog-browser")
OWN_FILE = "threads_metrics.json"
RAKUTEN_FILE = "rakuten_report.json"
SNAP_FILE = "click_snapshots.json"  # 取り込むたびに足していく（上書きしない）。置き場所では noborog/ の下
OTHERS_FILE = "threads_others.json"
GO_FILE = "room_entries.json"
# 入口ごとのリンク（tools/noborog-go）。押されたらどこから来たかを数えて、楽天ROOMへ飛ばす
GO_URL = "https://noborog-go.noborog-go.workers.dev"
LEARN_MD = "threads_learnings.md"
LEARN_JSON = "threads_learnings.json"
POST_METRICS = "views,likes,replies,reposts,quotes,shares"
# Threads はログインなしだと、空白を含む検索は結果が出ないので、1語で書く
DEFAULT_QUERIES = ["楽天ROOM", "楽天おすすめ", "楽天購入品", "買ってよかった", "ブラックフライデー", "便利グッズ",
                   "楽天ランキング", "楽天アフィリエイト"]
SHORT_RE = re.compile(r"https://a\.r10\.to/\w+")


def _p(name):
    return T.DATA / name


def load(name, default):
    p = _p(name)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            pass
    return default


def save(name, data):
    _p(name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- 0. 楽天ROOMへの入口ごとの数 ----------
def collect_go(cfg, fetch=None):
    """入口ごとのリンクが押された数（日ごと・入口ごと）を取って保存する。"""
    base = (cfg or {}).get("noborog_go_url") or GO_URL
    if fetch is None:
        import urllib.request

        def fetch(url):
            req = urllib.request.Request(url, headers={"User-Agent": "noborog-learn"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode("utf-8"))
    data = fetch(base.rstrip("/") + "/stats")
    save(GO_FILE, {"fetched_at": T.now().isoformat(), "days": data})
    return data


def go_summary(data, days=30, today=None):
    """入口ごとの合計と割合（直近 days 日）。"""
    today = today or T.now().date()
    cut = (today - timedelta(days=days - 1)).isoformat()
    total = {}
    for day, row in (data or {}).items():
        if day >= cut:
            for src, n in row.items():
                total[src] = total.get(src, 0) + n
    all_ = sum(total.values())
    return {src: {"回数": n, "割合": f"{n * 100 // all_}%" if all_ else "0%"}
            for src, n in sorted(total.items(), key=lambda x: -x[1])}


# ---------- 1. 自分の投稿の成績 ----------
def _values(res):
    out = {}
    for m in res.get("data", []):
        vals = m.get("values") or []
        if vals:
            out[m["name"]] = sum(v.get("value", 0) for v in vals)
        elif m.get("total_value"):
            out[m["name"]] = m["total_value"].get("value", 0)
    return out


def link_clicks(client, days=30):
    """リンクごとのクリック数（直近 days 日の合計）。"""
    until = int(time.time())
    res = client.call("GET", f"{client.uid}/threads_insights",
                      {"metric": "clicks", "since": until - days * 86400, "until": until}, client.token)
    clicks = {}
    for m in res.get("data", []):
        for v in m.get("link_total_values") or []:
            clicks[v["link_url"]] = clicks.get(v["link_url"], 0) + int(v.get("value", 0))
    return clicks


def collect_own(client, items):
    """投稿済みの1本ずつに成績を付け、アカウント全体の数字も残す。"""
    try:
        clicks = link_clicks(client)
    except T.ThreadsError as e:
        T.log(f"成績：クリック数を取れませんでした: {e}")
        clicks = {}
    n = 0
    me = None
    for it in items:
        if it.get("status") != "投稿済み" or not it.get("posted_ids"):
            continue
        parts = []
        for pid in it["posted_ids"]:
            try:
                parts.append(_values(client.call("GET", f"{pid}/insights", {"metric": POST_METRICS}, client.token)))
            except T.ThreadsError as e:
                parts.append({"error": str(e)[:100]})
        links = sorted({u for p in it["parts"] for u in SHORT_RE.findall(p)})
        m = {k: sum(p.get(k, 0) for p in parts) for k in POST_METRICS.split(",")}
        m["views"] = parts[0].get("views", 0) if parts else 0  # 表示は1本目で見る
        # API のいいねは0で返ることがある（2026-12-29）。公開ページで読んだ数を消さない
        m["likes"] = max(m["likes"], (it.get("metrics") or {}).get("likes") or 0)
        # Threads の「返信」には、自分で続けた2本目（PR とリンク）も入る。ほかの人からの返信だけを数え直す
        try:
            if me is None:
                me = client.me().get("username", "")
            res = client.call("GET", f"{it['posted_ids'][0]}/replies", {"fields": "username"}, client.token)
            m["replies"] = sum(1 for r in res.get("data", []) if r.get("username") != me)
        except T.ThreadsError:
            m["replies"] = max(0, m["replies"] - (len(it["posted_ids"]) - 1))
        m["clicks"] = sum(clicks.get(u, 0) for u in links)
        m["parts"] = parts
        m["checked_at"] = T.now().isoformat()
        it["metrics"] = m
        n += 1
    acct = load(OWN_FILE, {"days": {}, "followers": {}, "links": {}})
    try:
        until = int(time.time())
        res = client.call("GET", f"{client.uid}/threads_insights",
                          {"metric": "views", "since": until - 30 * 86400, "until": until}, client.token)
        for m in res.get("data", []):
            for v in m.get("values") or []:
                acct["days"][v["end_time"][:10]] = {"views": v.get("value", 0)}
        res = client.call("GET", f"{client.uid}/threads_insights", {"metric": "followers_count"}, client.token)
        acct["followers"][T.now().strftime("%Y-%m-%d")] = _values(res).get("followers_count", 0)
    except T.ThreadsError as e:
        T.log(f"成績：アカウントの数字を取れませんでした: {e}")
    acct["links"] = clicks
    save(OWN_FILE, acct)
    T.log(f"成績：投稿{n}件の数字を更新しました（クリックのあったリンク{sum(1 for v in clicks.values() if v)}本）")
    return n


# ---------- 2・3. 専用ブラウザで集める ----------
EXTRACT_JS = r"""() => [...document.querySelectorAll('div[data-pressable-container="true"]')].map(el => {
  const link = [...el.querySelectorAll('a[href*="/post/"]')].map(a => a.getAttribute('href'))[0] || '';
  const count = name => { for (const s of el.querySelectorAll('svg')) {
      const t = s.querySelector('title'); if (t && t.textContent.includes(name)) {
        for (const b of [s.parentElement && s.parentElement.parentElement, s.closest('[role="button"]')]) {
          const v = b && b.innerText.trim(); if (v && /^[\d.,]+\s*(万|千|K|M)?$/.test(v)) return v; }
        return ''; } } return ''; };
  const body = [...el.querySelectorAll('span[dir="auto"]')].map(s => s.innerText).join('\n');
  return {link, user: (link.match(/@([^/]+)/) || [])[1] || '', time: el.querySelector('time')?.getAttribute('datetime') || '',
          likes: count('いいね'), replies: count('コメント') || count('返信'), reposts: count('再投稿'), shares: count('シェア'),
          media: el.querySelectorAll('img[alt]:not([alt*="プロフィール"]), video').length,
          text: (body || el.innerText).slice(0, 600)};
})"""


def num(s):
    """「1.2万」「3,456」「12」を数にする。"""
    s = str(s or "0").replace(",", "").strip()
    m = re.match(r"([\d.]+)\s*(万|千|K|M)?", s)
    if not m:
        return 0
    v = float(m.group(1))
    return int(v * {"万": 10000, "千": 1000, "K": 1000, "M": 1000000}.get(m.group(2), 1))


def clean_post(p, source):
    return {"link": p["link"], "user": p["user"], "time": p["time"], "likes": num(p["likes"]),
            "replies": num(p["replies"]), "reposts": num(p["reposts"]), "shares": num(p["shares"]),
            "media": p.get("media", 0), "text": p["text"], "source": source}


def merge_others(store, posts, keep_days=30):
    now = T.now()
    for p in posts:
        if not p["link"] or p["user"] == "noborog.life":
            continue
        old = store.get(p["link"], {})
        p["first_seen"] = old.get("first_seen", now.isoformat())
        p["seen_at"] = now.isoformat()
        store[p["link"]] = p
    cut = (now - timedelta(days=keep_days)).isoformat()
    return {k: v for k, v in store.items() if v.get("seen_at", "") >= cut}


def open_browser(pw, headless=True):
    PROFILE.mkdir(parents=True, exist_ok=True)
    return pw.chromium.launch_persistent_context(str(PROFILE), channel="chrome", headless=headless,
                                                 locale="ja-JP", viewport={"width": 1280, "height": 1600})


def shop_clicks(page, month):
    """その月の、お店ごとのクリック（1日からの合計）。全部のお店がそろうまでページをめくる。"""
    rows, total = {}, None
    for n in range(1, 11):
        res = page.evaluate("""async ([m, n]) => { const r = await fetch('/api/report/shop?date=' + m + '&limit=100&page=' + n);
          const t = await r.text(); try { return JSON.parse(t); } catch (e) { return null; } }""", [month, n])
        if not res or "rows" not in res:
            break
        total = (res.get("totals") or {}).get("clicks")
        before = len(rows)
        for r in res["rows"]:
            rows[str(r["me_id"])] = {"shop": r["shop_name"], "clicks": r.get("clicks") or 0}
        if len(rows) == before or len(rows) >= (res.get("total") or 0):
            break
    if total is None:
        return None
    got = sum(r["clicks"] for r in rows.values())
    out = {"month": month, "total_clicks": total,
           "shops": sorted(rows.values(), key=lambda r: (-r["clicks"], r["shop"]))}
    if got != total:
        out["missing_clicks"] = total - got  # お店が分からなかった分。0 のふりをしない
    return out


def make_snapshot(at, summary, shops):
    """1回分の記録。日ごとは、動きのあった日と直近7日（楽天の数は後から増えるので、前の日も毎回残す）。"""
    rows = ((summary or {}).get("rows") or {}).get("data") or []
    first = (at - timedelta(days=6)).strftime("%Y-%m-%d")
    days = {r["date"]: r.get("clicks") or 0 for r in rows if r.get("clicks") or r["date"] >= first}
    return {"fetched_at": at.isoformat(timespec="seconds"), "clicks_by_day": days, "clicks_by_shop": shops}


def merge_snapshots(*lists):
    """手元と置き場所の記録を、取り込んだ時刻で合わせる。前の記録は消さない・書きかえない。"""
    out = {}
    for items in lists:
        for it in items:
            out.setdefault(it["fetched_at"], it)
    return [out[k] for k in sorted(out)]


def save_snapshot(snap):
    import threads_cloud
    p = _p(SNAP_FILE)
    # 読めない時に空から書き直すと前の記録が消えるので、load() は使わず、そのまま止まる
    local = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    save(SNAP_FILE, merge_snapshots(local, [snap]))
    # 置き場所に送れなかった分は手元に残り、次の回でいっしょに送られる
    n = threads_cloud.push_snapshots(p, SNAP_FILE, merge_snapshots)
    T.log(f"クリックの記録を足しました（全部で{n}回分）")


def take_shots(page):
    try:  # 毎朝の「◯日目」用：クリック数のグラフだけを撮る（金額・名前は入れない）
        page.goto("https://affiliate.rakuten.co.jp/report/", wait_until="domcontentloaded")
        page.wait_for_timeout(4000)
        box = page.evaluate("""() => { const h = [...document.querySelectorAll('*')].find(e => e.children.length === 0 && e.textContent.trim() === 'クリック数と売上件数');
          if (!h) return null; let e = h; while (e && !(e.getBoundingClientRect().width > 450 && e.getBoundingClientRect().height > 350)) e = e.parentElement;
          if (!e) return null; const r = e.getBoundingClientRect(); return {x: r.x + scrollX, y: r.y + scrollY, width: r.width, height: r.height}; }""")
        if box and box["width"] < 800:
            shot = Path("C:/AI事業開発/noborog-room") / f"クリックの様子_{T.now():%m%d}.png"
            page.screenshot(path=str(shot), clip=box, full_page=True)
            T.log(f"クリックのグラフを撮りました: {shot}")
        # 上の5つの数字の札（売上金額・成果報酬・クリック数・売上件数・CVR）だけ。名前の出る上の部分は入れない（12/18 のぼるさん OK）
        tiles = page.evaluate("""() => { const rs = [...document.querySelectorAll('li')].map(li => [li, li.getBoundingClientRect()])
            .filter(([li, r]) => /^(売上金額|成果報酬|クリック数|売上件数|CVR)/.test(li.textContent.trim()) && r.width > 300 && r.height > 90 && r.height < 220).map(([li, r]) => r);
          if (rs.length < 5) return null;
          const x = Math.min(...rs.map(r => r.left)), y = Math.min(...rs.map(r => r.top)), r = Math.max(...rs.map(r => r.right)), b = Math.max(...rs.map(r => r.bottom));
          return {x: x + scrollX - 8, y: y + scrollY - 8, width: r - x + 16, height: b - y + 16}; }""")
        if tiles and tiles["height"] < 500:
            shot2 = Path("C:/AI事業開発/noborog-room") / f"成績の数字_{T.now():%m%d}.png"
            page.screenshot(path=str(shot2), clip=tiles, full_page=True)
            T.log(f"成績の数字を撮りました: {shot2}")
    except Exception as e:
        T.log(f"クリックのグラフを撮れませんでした: {str(e)[:150]}")


def collect_rakuten(page, shots=True):
    page.goto("https://affiliate.rakuten.co.jp/report/", wait_until="domcontentloaded")
    page.wait_for_timeout(2500)
    data = page.evaluate("""async () => { const o = {};
      for (const k of ['summary', 'shop', 'order']) {
        const r = await fetch('/api/report/' + k + '?duration=90');
        const t = await r.text(); try { o[k] = JSON.parse(t); } catch (e) { o[k] = null; } }
      const d = new Date(); d.setDate(0);  // 先月の最後の日
      const m = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0');
      try { o.shop_prev = await (await fetch('/api/report/shop?date=' + m + '&limit=100')).json(); } catch (e) { o.shop_prev = null; }
      return o; }""")
    if not data.get("summary"):
        raise RuntimeError("楽天アフィリエイトにログインしていないようです（py threads_learn.py login）")
    at = T.now()
    months = [at.strftime("%Y-%m")]
    if at.day <= 3:  # 月が変わってすぐは、先月の終わりの分も後から増える
        months.append((at.replace(day=1) - timedelta(days=1)).strftime("%Y-%m"))
    try:
        snap = make_snapshot(at, data["summary"], [x for x in (shop_clicks(page, m) for m in months) if x])
        save_snapshot(snap)
    except Exception as e:
        T.log(f"クリックの記録を足せませんでした: {str(e)[:200]}")
    if shots:
        take_shots(page)
        try:  # 撮ったその場で公開場所に置く（次の朝7時の「◯日目」に必ず付けるため。2026-12-27）
            import threads_media
            T.log(f"成績のスクショを公開しました: {threads_media.publish_shot()}")
        except Exception as e:
            T.log(f"⚠ 成績のスクショを公開できませんでした: {str(e)[:200]}")
    data["fetched_at"] = at.isoformat()
    save(RAKUTEN_FILE, data)
    try:  # 朝7時の同期で古く戻らないよう、取れたその場でクラウドの置き場所にも入れる
        import threads_cloud
        threads_cloud.push_file(_p(RAKUTEN_FILE), RAKUTEN_FILE)
    except Exception as e:
        T.log(f"楽天の数字をクラウドに送れませんでした: {str(e)[:150]}")
    rows = data["summary"].get("rows", {}).get("data", [])
    T.log(f"楽天：90日でクリック{sum(r['clicks'] for r in rows)}・売上{sum(r['sales'] for r in rows)}件"
          f"・成果報酬{sum(r['rewards'] for r in rows)}円")
    return data


def collect_others(page, cfg):
    from urllib.parse import quote
    store = load(OTHERS_FILE, {})
    got = []
    targets = [(f"https://www.threads.com/search?q={quote(q)}&serp_type=default", f"検索:{q}")
               for q in cfg.get("threads_watch_queries") or DEFAULT_QUERIES]
    targets += [(f"https://www.threads.com/@{u}", f"見張り:@{u}") for u in cfg.get("threads_watch_accounts") or []]
    for url, source in targets:
        try:
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(3500)
            for _ in range(3):
                page.mouse.wheel(0, 2500)
                page.wait_for_timeout(1200)
            posts = [clean_post(p, source) for p in page.evaluate(EXTRACT_JS)]
            got += posts
        except Exception as e:  # 1つ失敗しても残りは集める
            T.log(f"ほかの人：{source} を読めませんでした: {str(e)[:120]}")
    if not got:
        raise RuntimeError("Threads の投稿を1件も読めませんでした（ログインが切れているかもしれません）")
    save(OTHERS_FILE, merge_others(store, got))
    T.log(f"ほかの人：{len(got)}件の投稿を集めました")
    return got


def collect_browser(cfg, headless=True):
    from playwright.sync_api import sync_playwright
    errors = []
    with sync_playwright() as pw:
        ctx = open_browser(pw, headless)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        for name, fn in (("楽天", lambda: collect_rakuten(page)), ("ほかの人", lambda: collect_others(page, cfg))):
            try:
                fn()
            except Exception as e:
                errors.append(f"{name}: {str(e)[:200]}")
                T.log(f"{name}の数字を集められませんでした: {str(e)[:200]}")
        ctx.close()
    return errors


def collect_clicks(headless=True):
    """楽天のクリックだけを取り込む（1日5回の NoborogClicks。18:30 は all の中で取り込む）。"""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        ctx = open_browser(pw, headless)
        try:
            collect_rakuten(ctx.pages[0] if ctx.pages else ctx.new_page(), shots=False)
        finally:
            ctx.close()


def place_shot(src, tries=4, wait=10):
    """今朝撮った札の画像を、置き場所の noborog/shots/MMDD-D01.png に置いて送る（12/28 のぼるさん。毎朝6:30）。"""
    import threads_cloud
    name = f"{threads_cloud.SUB}/shots/{T.now():%m%d}-D01.png"
    for i in range(tries):
        try:
            threads_cloud.push_file(src, name)
            T.log(f"今朝の成績の画像を置き場所に置きました: {name}")
            return name
        except Exception as e:  # 5分ごとの見張りと同じ時に動いた時など
            err = str(e)[:150]
            if i < tries - 1:
                time.sleep(wait)
    T.log(f"⚠ 今朝の成績の画像を置き場所に置けませんでした: {err}")
    return None


def morning_shot(headless=True):
    """毎朝の「◯日目」用。当日の朝に楽天の数字とスクショを一緒に取り、公開して、開けることまで確かめる。
    2026-12-27 のぼるさん：前の日の夕方ではなく、出す日の朝に撮る（夕方の後のクリックが入らないため）。
    撮れない時は、前に撮った一番新しい物を公開して ⚠ を出す。(今朝の物か, card) を返す。"""
    import threads_media as M
    from playwright.sync_api import sync_playwright
    start, why = time.time(), ""
    for i in range(3):  # 専用ブラウザをほかの係が使っている時は、少し待ってもう一度
        try:
            with sync_playwright() as pw:
                ctx = open_browser(pw, headless)
                try:
                    collect_rakuten(ctx.pages[0] if ctx.pages else ctx.new_page())
                finally:
                    ctx.close()
            break
        except Exception as e:
            why = str(e)[:200]
            if i < 2:
                time.sleep(30)
    shots = M.shot_files(1)
    fresh = bool(shots) and shots[0][0].stat().st_mtime >= start
    if fresh:  # 前の日の物は、今日の名前では置かない
        place_shot(shots[0][0])
    note = _p("seiseki_shot.json")
    if not (fresh and note.exists() and note.stat().st_mtime >= start):
        M.publish_shot()  # 撮れたのに公開だけ失敗した時や、前の日の物を使う時
    if not fresh:
        T.log(f"⚠ 今朝のスクショを撮れなかったので、前の物を使います（{shots[0][1] if shots else 'なし'}）{why}")
    return fresh, json.loads(note.read_text(encoding="utf-8"))["card"]


DAY1 = "2026-11-27"  # 楽天ROOM の1日目
DAY_GREETING = {"01-01": "あけましておめでとうございます🎍\n今年もよろしくお願いします🙏",
                "2027-01-11": "成人の日ですね🎉\n新成人のみなさん、おめでとうございます"}
# 締めは日がわり。その日の数字にかかわらず本当の事だけ（気持ちや体験は作らない）
DAY_CLOSING = ["同じ頃に始めた方、\n今日もひとつずつ積み重ねましょう🤝",
               "お仕事の方も、お休みの方も\n今日もひとつずつ、いきましょう🤝",
               "同じ頃に始めた方は、\nどんな様子ですか☺️",
               "見に来てくださった方、\nありがとうございます🙏"]


def _signed(n):
    return f"+{n}" if n > 0 else ("±0" if n == 0 else str(n))


def day_text(today, rows, followers, prev_followers, room=None, prev_room=None):
    """7時の「◯日目」の文。クリックは「きのう◯回（前の日より±◯）」だけ（12/28 のぼるさん）。人数が取れない時はその行を書かない。"""
    n = (today - date.fromisoformat(DAY1)).days + 1
    by = {r["date"]: r for r in rows}
    y, b = today - timedelta(days=1), today - timedelta(days=2)
    if y.isoformat() not in by or b.isoformat() not in by:
        raise RuntimeError("きのうのクリック数がまだ取れていません")
    cy, cb = by[y.isoformat()]["clicks"], by[b.isoformat()]["clicks"]
    sold = sum(r["sales"] for d, r in by.items() if d[:7] == y.isoformat()[:7] and d <= y.isoformat())
    hello = DAY_GREETING.get(today.isoformat()) or DAY_GREETING.get(today.isoformat()[5:])
    lines = [f"・クリック　きのう{cy}回（前の日より{_signed(cy - cb)}）🖱️",
             f"・売れた件数　{sold}件（{y.month}月" + ("）" if sold else "はまだ）")]
    if followers:
        diff = f"（きのうの朝より{_signed(followers - prev_followers)}）" if prev_followers else ""
        lines.append(f"・Threads　{followers}人{diff}🙌")
    if room:  # 2027-01-01 のぼるさん「明日から7時の投稿にROOMのフォロワーの数も入れて」
        diff = f"（きのうの朝より{_signed(room - prev_room)}）" if prev_room else ""
        lines.append(f"・楽天ROOM　{room}人{diff}📦")
    return "\n\n".join(([hello] if hello else []) + [
        f"楽天ROOMを始めて{n}日目🔰\nきのうの様子を、そのまま残します📝", "\n".join(lines),
        DAY_CLOSING[n % len(DAY_CLOSING)]])


def day_posts(items, day):
    return [it for it in items if (it.get("time") or it.get("for_date") or "")[:10] == day
            and re.search(r"始めて\d+日目", (it.get("parts") or [""])[0])]


def put_day_post(items, card, rows, followers, at, prev=None, room=None, prev_room=None):
    """今日の「◯日目」を承認済みで入れる（7時の分は OK を待たない。12/26 のぼるさん）。足した物を返す。
    もう出した・本人が取り消した日は作らない。"""
    day = at.strftime("%Y-%m-%d")
    mine = day_posts(items, day)
    live = [it for it in mine if it["status"] in ("承認済み", "投稿済み", "失敗")]
    if live:
        for it in live:
            if it["status"] == "承認済み" and not it.get("card"):  # スクショなしでは出さない
                it["card"] = dict(card)
                T.touch(it)
        return live[0]
    if any(it["status"] in ("取り消し", "見送り") for it in mine) or at.hour >= 12:
        return None
    for it in day_posts(items, (at - timedelta(days=1)).strftime("%Y-%m-%d")) if prev is None else []:
        m = re.search(r"・Threads　(\d+)人", it["parts"][0])
        if m and it["status"] == "投稿済み":
            prev = int(m.group(1))
    text = day_text(at.date(), rows, followers, prev, room, prev_room)
    bad = T.check_rules([text])
    if bad:
        raise RuntimeError("決まりに合いません: " + " / ".join(bad))
    n = re.search(r"始めて(\d+)日目", text).group(1)
    ids, new_id, k = {it["id"] for it in items}, f"{at:%m%d}-D01", 1
    while new_id in ids:
        k += 1
        new_id = f"{at:%m%d}-D{k:02d}"
    seven = at.replace(hour=7, minute=0, second=0, microsecond=0)
    it = {"id": new_id, "for_date": day, "slot": "07:00", "kind": T.TEXT_KIND, "status": "承認済み",
          "made_at": at.isoformat(), "topic": "楽天ROOM", "title": f"文字だけ：毎朝の◯日目（{n}日目）",
          "style": "文字だけ（毎朝の◯日目）", "parts": [text], "product": None, "problems": [], "link_needed": False,
          "why": "7時の◯日目は確認なしで出す（12/26 のぼるさん確定）。数字とスクショはパソコンが今朝取った物",
          "checked_on": day, "card": dict(card), "tries": 0, "time": max(at, seven).isoformat()}
    T.touch(it)
    items.append(it)
    return it


PAGE_URL = "https://www.threads.com/@noborog.life"
PAGE_FILE = "threads_page_followers.json"  # 公開ページで読んだ人数（日ごと。朝の数）


def read_page(scrolls=0):
    """自分の公開ページ（ログインなし）を開き、本人が見ているのと同じ数字を読む。{"followers": 人数, "posts": [...]} を返す。
    2026-12-29：Threads の API は人数が2人少なく、いいねは全部0で返ってきたので、こちらを正とする。"""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome", headless=True)
        try:
            page = b.new_page(locale="ja-JP", viewport={"width": 1100, "height": 1600})
            page.goto(PAGE_URL, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_function("/フォロワー\\s*[\\d,]+\\s*人/.test(document.body.innerText)", timeout=30000)
            m = re.search(r"フォロワー\s*([\d,]+)\s*人", page.inner_text("body"))
            posts = {}
            for i in range(scrolls + 1):
                for x in page.evaluate(EXTRACT_JS):
                    if x["link"] and x["user"] == "noborog.life":
                        posts[x["link"]] = clean_post(x, "自分のページ")
                if i < scrolls:
                    page.mouse.wheel(0, 3000)
                    page.wait_for_timeout(1500)
            return {"followers": int(m.group(1).replace(",", "")), "posts": list(posts.values())}
        finally:
            b.close()


def threads_followers(tries=3):
    """今の Threads のフォロワー数（公開ページの数）。取れなければ None（その行を書かずに出す）。"""
    for i in range(tries):
        try:
            n = read_page()["followers"]
            log = load(PAGE_FILE, {})
            log.setdefault(T.now().strftime("%Y-%m-%d"), n)
            save(PAGE_FILE, log)
            return n
        except Exception as e:
            err = str(e)[:100]
            time.sleep(5)
    T.log(f"⚠ フォロワー数を公開ページから取れませんでした: {err}")
    return None


ROOM_FILE = "room_page_followers.json"  # ROOM の公開ページで読んだ人数（日ごと。朝の数）


def room_followers(tries=3):
    """今の楽天ROOM のフォロワー数。取れなければ None（その行を書かずに出す）。"""
    import milestone
    err = "ページに人数がありません"
    for i in range(tries):
        try:
            n = milestone.room_followers()
            if n:
                log = load(ROOM_FILE, {})
                log.setdefault(T.now().strftime("%Y-%m-%d"), n)
                save(ROOM_FILE, log)
                return n
        except Exception as e:
            err = str(e)[:100]
        if i < tries - 1:
            time.sleep(5)
    T.log(f"⚠ ROOM のフォロワー数を取れませんでした: {err}")
    return None


def apply_page_likes(items, posts):
    """公開ページのいいねを、出した時刻が同じ（2分以内）投稿の成績に入れる。入れた数を返す。"""
    mine = [(datetime.fromisoformat(it["posted_at"]).timestamp(), it) for it in items
            if it.get("status") == "投稿済み" and it.get("posted_at")]
    n = 0
    for p in posts:
        if not p["time"]:
            continue
        at = datetime.fromisoformat(p["time"].replace("Z", "+00:00")).timestamp()
        near = sorted((abs(t - at), k) for k, (t, _) in enumerate(mine) if abs(t - at) <= 120)
        head = re.sub(r"\s", "", p["text"])
        for _, k in near:
            it = mine[k][1]
            if re.sub(r"\s", "", it["parts"][0])[:12] in head:  # 続きの2本目（商品のリンク）は数えない
                m = it.setdefault("metrics", {})
                m["likes"] = max(m.get("likes") or 0, p["likes"])
                n += 1
                break
    return n


def morning(headless=True, tries=4, wait=10):
    """毎朝6:30（だめなら6:45・7:20にもう一度）：スクショを撮り、それを付けた「◯日目」を7時の予約に入れる。
    投稿の合図は NoborogThreadsKick が送る。2026-12-28、クラウドを止めるのでパソコンが受け持つ。"""
    import threads_cloud
    day = T.now().strftime("%Y-%m-%d")
    items = threads_cloud.pull()
    if any(it["status"] == "投稿済み" or (it["status"] == "承認済み" and it.get("card")) for it in day_posts(items, day)):
        return 0
    fresh, card = morning_shot(headless)
    if not fresh:
        T.log("⚠ 今朝のスクショが無いので、◯日目は予約に入れていません（文だけでは出さない）")
        return 1
    rows = json.loads(_p("rakuten_report.json").read_text(encoding="utf-8"))["summary"]["rows"]["data"]
    followers = threads_followers()
    room = room_followers()
    yday = (T.now() - timedelta(days=1)).strftime("%Y-%m-%d")  # 同じ公開ページの、きのうの朝の数
    prev, prev_room = load(PAGE_FILE, {}).get(yday), load(ROOM_FILE, {}).get(yday)
    for i in range(tries):  # 5分ごとの見張りと同じ時に動いて、ぶつかった時のため
        try:
            items = threads_cloud.pull()
            it = put_day_post(items, card, rows, followers, T.now(), prev, room, prev_room)
            if not it:
                T.log("今日の◯日目は、取り消してあるか昼を過ぎたので作りません")
                return 0
            T.save_queue(items)
            threads_cloud.sync()
            T.log(f"{it['id']}（◯日目・スクショつき）を予約に入れました: {it['time'][5:16]}")
            return 0
        except Exception as e:
            err = str(e)[:200]
            if i < tries - 1:
                time.sleep(wait)
    T.log(f"⚠ 今日の◯日目を予約に入れられませんでした: {err}")
    return 1


def login():
    """専用ブラウザを開く。本人が Threads と楽天アフィリエイトにログインして、閉じる。"""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        ctx = open_browser(pw, headless=False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.threads.com/login")
        ctx.new_page().goto("https://affiliate.rakuten.co.jp/report/")
        print("開いたブラウザで、Threads と楽天アフィリエイトにログインしてください。終わったらブラウザを閉じてください。")
        try:
            while ctx.pages:
                time.sleep(1)
        except Exception:
            pass


# ---------- 4. 比べて、策を練る ----------
def own_rows(items, days=30):
    cut = (T.now() - timedelta(days=days)).isoformat()
    rows = []
    for it in items:
        if it.get("status") != "投稿済み" or it.get("posted_at", "") < cut:
            continue
        m = it.get("metrics") or {}
        media = "動画" if it.get("video") else ("カード" if it.get("card") else ("写真" if it.get("images") else "文だけ"))
        rows.append({"id": it["id"], "posted_at": it["posted_at"][:16], "slot": it.get("slot"), "kind": it.get("kind"),
                     "title": it.get("title"), "media": media, "parts": len(it["parts"]), "topic": it.get("topic"),
                     "first_part": it["parts"][0][:160], "shop": (it.get("product") or {}).get("name", "")[-30:],
                     "genre": (it.get("product") or {}).get("genre"),
                     **{k: m.get(k) for k in ("views", "likes", "replies", "reposts", "quotes", "shares", "clicks")}})
    return rows


def top_others(store, n=25, days=14):
    cut = (T.now() - timedelta(days=days)).isoformat()
    posts = [p for p in store.values() if (p.get("time") or "") >= cut[:10]]
    posts.sort(key=lambda p: p["likes"] + 3 * p["replies"] + 2 * p["reposts"], reverse=True)
    return posts[:n]


def rakuten_brief(data):
    if not data:
        return "（まだ取れていない）"
    rows = (data.get("summary") or {}).get("rows", {}).get("data", [])
    recent = [r for r in rows if r["clicks"] or r["sales"]]
    shops = (data.get("shop") or {}).get("rows", [])
    prev = (data.get("shop_prev") or {}).get("rows", [])
    orders = (data.get("order") or {}).get("rows", [])
    return json.dumps({"取得": data.get("fetched_at", "")[:16], "日ごと（動きのあった日）": recent[-30:],
                       "ショップ別": [{k: s.get(k) for k in ("shop_name", "clicks", "sales", "rewards")} for s in shops[:20]],
                       "ショップ別の注意": "「ショップ別」は今月の分だけ。先月の分は「先月のショップ別」。リンクを作ったときの確かめのクリックも混ざる",
                       "先月のショップ別": [{k: s.get(k) for k in ("shop_name", "clicks", "sales")}
                                    for s in sorted(prev, key=lambda s: -(s.get("clicks") or 0))[:20]],
                       "注文": orders[:20]}, ensure_ascii=False)


ANALYZE_PROMPT = """あなたは Threads アカウント「ノボログ」（@noborog.life、楽天アフィリエイト）の分析担当です。
下の数字を比べて、次の投稿づくりで何を変えるかを決めてください。

## 自分の投稿（直近30日。views=表示, clicks=楽天リンクのクリック）
{own}

## アカウント全体（日ごとの表示・フォロワー）
{acct}

## 楽天アフィリエイトの成績（直近90日）
{rakuten}

## 楽天ROOMへの入口ごとの数（直近30日。threads=スレッズのプロフィール, youtube, checker=物件チェッカー, note）
{entries}

## ほかの楽天アフィリエイターで反応の多い投稿（直近14日、上位）
{others}

## 前回の分析
{prev}

## 考え方
- 数が少ないうちは言い切らない。「まだ{n}本なので傾向の段階」のように、確かさも書く。
- 自分の数字と、ほかの人の伸びている投稿の「型」（1行目のつかみ、文の長さ、質問、一覧、写真の枚数、
  リンクを何本目に置くか、投稿の時間、話題）を比べる。
- ほかの人の文は写さない。型だけを取り出して、ノボログ（48歳・子育てを終えたシングルファザー、出しすぎない）に合う形にする。
- 使った体験の作り話、最安・No.1・絶対、ほかの人の名前を出す案は入れない。
- 「次にやること」は、次の候補づくりでそのまま使える具体的な指示にする（例：12:00 は質問型を1案入れる）。
- 一番の目的は「見られる → リンクが押される → 売れる」。表示が多い型と、クリック・売上（楽天のショップ別・注文）に
  つながった型を分けて考え、売上につながる方を優先する。
- 売れ筋の商品は、新しい商品でなくても何度出してよい。反応があった商品は、次にどの切り口（別の困りごと・別の場面・
  保存用の一覧の中で・質問の答えとして など）で出し直すとよいかを next_rules か try_next に書く。
- リンクは2本目（自分の返信）に置く形を基本にする（ほかの人のデータで、1本目にリンクがある投稿は反応がほぼ0）。
- 1投稿に1つトピックタグを付ける。どのタグの投稿が見られたかも見る。

## 答え方
JSON だけで答える。
{{"summary": "今の状況を2〜3文",
  "numbers": "大事な数字をひとことで（例：7日で表示120・クリック3・売上0）",
  "what_works": ["効いていること"], "what_doesnt": ["効いていないこと"],
  "steal": [{{"from": "どんな投稿から（アカウント名は書かない）", "pattern": "取り入れる型", "how": "ノボログでの使い方"}}],
  "next_rules": ["次の候補づくりで守る具体的な指示（5つまで）"],
  "try_next": ["試してみる新しいこと（2つまで）"],
  "confidence": "低|中|高"}}
"""


def analyze(cfg, items, ask=None):
    import threads_plan as P
    ask = ask or P.ask_claude
    own = own_rows(items)
    acct = load(OWN_FILE, {})
    prev = load(LEARN_JSON, {})
    others = [{k: p[k] for k in ("time", "likes", "replies", "reposts", "media", "source")} | {"text": p["text"][:300]}
              for p in top_others(load(OTHERS_FILE, {}))]
    prompt = ANALYZE_PROMPT.format(
        own=json.dumps(own, ensure_ascii=False), n=len(own),
        acct=json.dumps({"days": dict(sorted(acct.get("days", {}).items())[-14:]),
                         "followers": acct.get("followers", {})}, ensure_ascii=False),
        rakuten=rakuten_brief(load(RAKUTEN_FILE, None)),
        entries=json.dumps(go_summary(load(GO_FILE, {}).get("days")), ensure_ascii=False)
        if load(GO_FILE, {}).get("days") else "（まだない）",
        others=json.dumps(others, ensure_ascii=False),
        prev=json.dumps({k: prev.get(k) for k in ("summary", "next_rules", "try_next")}, ensure_ascii=False) if prev else "（はじめて）")
    res = ask(prompt, cfg)
    res["made_at"] = T.now().isoformat()
    res["own_posts"] = len(own)
    save(LEARN_JSON, res)
    _p(LEARN_MD).write_text(learn_md(res, own), encoding="utf-8")
    T.log(f"分析：{res.get('numbers', '')}")
    return res


def learn_md(res, own):
    L = [f"# 成績と次の手（{res['made_at'][:16].replace('T', ' ')}）", "",
         f"**今の状況**：{res.get('summary', '')}", "", f"**数字**：{res.get('numbers', '')}（確かさ：{res.get('confidence', '')}）", ""]
    for title, key in (("効いていること", "what_works"), ("効いていないこと", "what_doesnt"),
                       ("次の候補づくりで守ること", "next_rules"), ("試すこと", "try_next")):
        L += [f"## {title}"] + [f"- {x}" for x in res.get(key) or []] + [""]
    L += ["## ほかの人から取り入れる型"]
    L += [f"- {s.get('pattern')}（{s.get('from')}）→ {s.get('how')}" for s in res.get("steal") or []]
    L += ["", "## 投稿ごとの数字", "", "| 投稿 | 時間 | 形 | 表示 | いいね | 返信 | クリック |", "|---|---|---|---|---|---|---|"]
    for r in own:
        L.append(f"| {r['id']} {r['title']} | {r['posted_at'][5:]} | {r['media']} | {r['views'] or 0} | "
                 f"{r['likes'] or 0} | {r['replies'] or 0} | {r['clicks'] or 0} |")
    return "\n".join(L) + "\n"


def plan_section():
    """threads_plan のお願い文に入れる『前回までの成績から決めたこと』。"""
    res = load(LEARN_JSON, None)
    if not res:
        return ""
    lines = ["## これまでの成績から決めたこと（必ず反映する。数が少ないうちは参考程度）",
             f"状況：{res.get('summary', '')}"]
    lines += [f"- {x}" for x in res.get("next_rules") or []]
    lines += [f"- 試す：{x}" for x in res.get("try_next") or []]
    lines += [f"- 取り入れる型：{s.get('pattern')} → {s.get('how')}" for s in res.get("steal") or []]
    return "\n".join(lines)


# ---------- コマンド ----------
def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if sys.stdout is None or sys.stderr is None:
        # 予約（pyw）で動くときは画面の出口がない。ブラウザ部品が困らないよう、捨て場所を渡す
        import os
        sink = open(os.devnull, "w", encoding="utf-8")
        sys.stdout = sys.stdout or sink
        sys.stderr = sys.stderr or sink
    ap = argparse.ArgumentParser(description="ノボログの成績集めと分析")
    ap.add_argument("cmd", choices=["login", "own", "browser", "analyze", "all", "go", "clicks", "shot", "morning"])
    ap.add_argument("--show", action="store_true", help="専用ブラウザを画面に出して動かす")
    args = ap.parse_args(argv)
    if args.cmd == "login":
        return login()
    if args.cmd == "clicks":
        try:
            collect_clicks(headless=not args.show)
        except Exception as e:
            T.log(f"楽天の数字を集められませんでした: {str(e)[:200]}")
            return 1
        return 0
    if args.cmd == "morning":
        try:
            return morning(headless=not args.show)
        except Exception as e:
            T.log(f"⚠ 今日の◯日目を用意できませんでした: {str(e)[:200]}")
            return 1
    if args.cmd == "shot":
        try:
            fresh, card = morning_shot(headless=not args.show)
        except Exception as e:
            T.log(f"⚠ スクショを用意できませんでした: {str(e)[:200]}")
            return 1
        print("今朝の画像：" + ("はい" if fresh else "いいえ（前の物）"))
        print("card: " + json.dumps(card, ensure_ascii=False))
        return 0
    import threads_plan as P
    cfg = P.load_full_cfg()
    if cfg.get("threads_cloud") and args.cmd in ("own", "analyze", "all"):
        try:  # 投稿はクラウドが出すので、先に結果を取り込まないと、出した投稿を見落とす
            import threads_cloud
            threads_cloud.pull()
        except Exception as e:
            T.log(f"成績：クラウドの投稿結果を取り込めませんでした: {str(e)[:200]}")
    if args.cmd in ("go", "own", "all"):
        try:
            data = collect_go(cfg)
            if args.cmd == "go":
                print(json.dumps(go_summary(data), ensure_ascii=False, indent=1))
                return
        except Exception as e:
            T.log(f"成績：ROOMへの入口の数を取れませんでした: {str(e)[:200]}")
    if args.cmd in ("own", "all"):
        items = T.load_queue()
        try:
            collect_own(T.Client(T.read_token()), items)
            try:  # 人数といいねは、公開ページの数を正とする（2026-12-29）
                seen = read_page(scrolls=12)
                acct = load(OWN_FILE, {})
                acct.setdefault("followers", {})[T.now().strftime("%Y-%m-%d")] = seen["followers"]
                save(OWN_FILE, acct)
                T.log(f"成績：公開ページから、フォロワー{seen['followers']}人と、いいね{apply_page_likes(items, seen['posts'])}件分を読みました")
            except Exception as e:
                T.log(f"⚠ 成績：公開ページの数字を読めませんでした: {str(e)[:150]}")
            got = {it["id"]: it["metrics"] for it in items if it.get("metrics")}
            fresh = T.load_queue()  # 集めている間に自動投稿が書いた分を消さないよう、読み直して数字だけ足す
            for it in fresh:
                if it["id"] in got:
                    it["metrics"] = got[it["id"]]
            T.save_queue(fresh)
        except T.ThreadsError as e:
            T.log(f"成績：Threads の数字を取れませんでした: {e}")
    if args.cmd in ("browser", "all"):
        try:
            collect_browser(cfg, headless=not args.show)
        except Exception as e:  # ブラウザが動かなくても、分析は続ける
            T.log(f"専用ブラウザが動きませんでした: {str(e)[:200]}")
    if args.cmd in ("analyze", "all"):
        try:
            analyze(cfg, T.load_queue())
        except Exception as e:
            T.log(f"分析に失敗しました: {str(e)[:200]}")
            raise
        print(_p(LEARN_MD).read_text(encoding="utf-8"))


if __name__ == "__main__":
    sys.exit(main())
