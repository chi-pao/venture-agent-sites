"""「今買うとお得」の事実（ポイント◯倍・いつまで）を、楽天の商品ページから読む（2026-12-13 から）。

のぼるさん「今買うとお得とか…そんな情報があると買いやすいんじゃないか」「やれる事はやってみて1週間後の変化を比べて」。
- 書くのは、商品ページに出ている事実だけ（ポイントの倍率と期限）。「最安」「今だけ」などの言い方はしない。
- 値段・ポイントはすぐ変わるので、出す直前（ROOM は next の時、Threads は出す日の朝）に読み直す。

py C:/claudecode/venture-agent-sites/studio/deals.py URL …       その商品の今のお得（確かめ用）
py C:/claudecode/venture-agent-sites/studio/deals.py threads     ①お得のある紹介を前へ入れ替え ②36時間以内に出る紹介に、期限つきのポイントアップを1行足す（クラウドへ送る）
py C:/claudecode/venture-agent-sites/studio/deals.py room        ROOM の「選んだ」物のお得を読み、data/deals_room.json に（next がお得な物を先に出す）

2026-12-13 のぼるさん「そういうお得な物があった時は0や5の日などはそちらを優先して予定を変更して上げて欲しい」：
期限つきのポイントアップがある紹介は、期限の中で一番早い紹介の枠（5と0のつく日があればその日）と入れ替える。
入れ替えで後ろへ回る投稿が、大掃除・クリスマス・お正月の物なら、その時期を過ぎる入れ替えはしない。
"""
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = HERE / "data" / "deals_log.json"  # 1週間後に比べるための記録（どの投稿にお得を足したか）
JST = timezone(timedelta(hours=9))
MARK = "ポイント"  # Threads の文に足した印（2回足さない）


def fetch(url, timeout=15):
    """商品ページから {price, point_rate, point_end(JST datetime か None＝ずっと)} を読む。読めなければ None。"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        raw = urllib.request.urlopen(req, timeout=timeout).read()
    except Exception:
        return None
    cs = re.search(rb'charset=["\']?([A-Za-z0-9_-]+)', raw[:3000])
    try:
        html = raw.decode(cs[1].decode() if cs else "utf-8", "replace")
    except LookupError:
        html = raw.decode("utf-8", "replace")
    price = re.search(r'itemprop="price" content="(\d+)"', html)
    title = re.search(r'<meta property="og:title" content="([^"]+)"', html)
    out = {"price": int(price[1]) if price else None, "point_rate": None, "point_end": None, "point_start": None,
           "name": title[1] if title else ""}
    m = re.search(r'"pointCampaign":\{"applicablePeriod":\{"start":"([^"]+)","end":"([^"]+)"\},"benefits":\{"pointRate":(\d+)', html)
    if m:
        start, end = (datetime.fromisoformat(x.replace("Z", "+00:00")).astimezone(JST) for x in (m[1], m[2]))
        out.update(point_rate=int(m[3]), point_start=start, point_end=None if end.year > 3000 else end)
    return out


EARLY = timedelta(days=1)  # 2026-12-13 のぼるさん「情報が前日に出るなら前日から変更」：始まる前の日から出してよい


def limited(info, at, early=EARLY):
    """at の時に、期限のあるポイントアップが効いているか、あと1日以内に始まるか。"""
    return bool(info and info["point_rate"] and info["point_rate"] > 1 and info["point_end"]
                and info["point_start"] - early <= at < info["point_end"])


def note(info, now=None):
    """文に足す1行。期限つきのポイントアップの時だけ。調べた日を必ず付ける。"""
    now = now or datetime.now(JST)
    if not limited(info, now):
        return ""
    start, end = info["point_start"], info["point_end"]
    when = f"{end:%m/%d %H:%M} まで" if start <= now else f"{start:%m/%d %H:%M}〜{end:%m/%d %H:%M}"
    return f"ポイント{info['point_rate']}倍は {when}（{now:%m/%d} に商品ページで確認）"


MODEL_RE = re.compile(r"\b([A-Z]{1,6}-?[A-Z0-9]{2,}(?:-[A-Z0-9]+)?)\b")


def yahoo_price(name, ref_price=None, timeout=15):
    """Yahoo!ショッピングで、型番が同じ商品のいちばん安い値段（送料は含まない）。型番が無い・見つからない時は None。
    2026-12-18 のぼるさん「セール中の商品は、楽天以外（Yahoo!ショッピング・Amazon）と比べていくら安いかを足して。AI 調べと注意書きを入れて」。
    Amazon は自動で読むと止められるので使わない（止める仕組みはよけない）。"""
    models = [m for m in MODEL_RE.findall(name or "") if any(c.isdigit() for c in m)]
    if not models:
        return None
    model = max(models, key=len)
    url = "https://shopping.yahoo.co.jp/search?p=" + urllib.parse.quote(model)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "replace")
    except Exception:
        return None
    prices = [int(m[2]) for m in re.finditer(r'"name":"([^"]{5,200})"[^{}]{0,400}?"price":(\d+)', html)
              if re.search(r"(?<![A-Z0-9-])" + re.escape(model) + r"(?![A-Z0-9])", m[1])
              and not re.search(r"セット|本組|個組|替え|交換用|カバーのみ|部品|中古", m[1])]
    if ref_price:  # 別の物（部品・まとめ売り）をつかまないよう、楽天の値段の半分〜2倍の物だけ
        prices = [x for x in prices if ref_price * 0.5 <= x <= ref_price * 2]
    return {"model": model, "price": min(prices)} if prices else None


def compare_line(info, now=None):
    """セールの日に足す、値段の比べの1行。楽天の方が安い時だけ。必ず「AI 調べ」と注意書きを付ける。"""
    now = now or datetime.now(JST)
    if not (info and info.get("price")):
        return ""
    y = yahoo_price(info.get("name", ""), info["price"])
    if not y or y["price"] <= info["price"]:
        return ""
    diff = y["price"] - info["price"]
    return (f"楽天 {info['price']:,}円／Yahoo!ショッピング {y['price']:,}円〜で、約{diff:,}円の差"
            f"（{now:%m/%d %H時}ごろ AI 調べ。送料・ポイントは別。値段はすぐ変わり、まちがっていることもあるので、リンク先で確かめてね）")


def for_room(item):
    """ROOM の紹介文に足す1行（無ければ空）。ROOM の next から呼ぶ。失敗しても空。"""
    try:
        return note(fetch(item.get("item_url", "")))
    except Exception:
        return ""


def add_line(parts, line):
    """リンクの前に1行足す。すでに足してあれば何もしない。"""
    last = parts[-1]
    if not line or ("倍は" in last and MARK in last):
        return parts, False
    key = "\n\n▽"
    new = last.replace(key, f"\n{line}{key}", 1) if key in last else f"{last}\n{line}"
    if len(new) > 480:  # Threads は500字まで
        return parts, False
    return parts[:-1] + [new], True


def log(entry):
    data = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else []
    data.append(entry)
    LOG.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


ROOM_DEALS = HERE / "data" / "deals_room.json"
SEASON = [("クリスマス", 12, 25), ("大掃除", 12, 31), ("年末", 12, 31), ("お正月", 1, 3), ("正月", 1, 3), ("しめ縄", 1, 3)]


def season_ok(item, new_time):
    """後ろへ回る投稿が、時期の物（クリスマス・大掃除・お正月）なら、その日を過ぎないか。"""
    text = (item.get("title") or "") + " ".join(item.get("parts") or [])[:200]
    for word, m, d in SEASON:
        if word in text:
            year = new_time.year if not (m == 1 and new_time.month == 12) else new_time.year + 1
            if new_time.date() > datetime(year, m, d).date():
                return False
    return True


def move(it, when):
    it["time"] = when.isoformat()
    it["for_date"] = f"{when:%Y-%m-%d}"
    it["slot"] = f"{when:%H:%M}"


def swap(items, now, days=14, read=None):
    """お得のある紹介を、期限の中の一番早い紹介の枠へ（5と0のつく日を優先）。入れ替えた数を返す。"""
    read = read or fetch
    posts = sorted([i for i in items if i.get("status") == "承認済み" and (i.get("product") or {}).get("item_url")
                    and i.get("time") and now <= datetime.fromisoformat(i["time"]) <= now + timedelta(days=days)],
                   key=lambda i: i["time"])
    info = {i["id"]: read(i["product"]["item_url"]) for i in posts}
    done = 0
    for p in list(posts):
        d, at = info[p["id"]], datetime.fromisoformat(p["time"])
        if not (d and d["point_rate"] and d["point_rate"] > 1 and d["point_end"]):
            continue
        slots = [q for q in posts if q is not p and now <= datetime.fromisoformat(q["time"]) < at
                 and limited(d, datetime.fromisoformat(q["time"])) and not limited(info[q["id"]], datetime.fromisoformat(q["time"]))
                 and season_ok(q, at)]
        if recent:
            slots = [q for q in slots if sale_day(datetime.fromisoformat(q["time"]))]
        if not slots:
            continue
        five = [q for q in slots if datetime.fromisoformat(q["time"]).day % 5 == 0]
        q = (five or slots)[0]
        qt = datetime.fromisoformat(q["time"])
        move(q, at)
        move(p, qt)
        info[q["id"]], info[p["id"]] = info[q["id"]], d
        for x in (p, q):
            x["touched_by_deal"] = f"{now:%m/%d}"
        try:
            import threads as T
            T.touch(p), T.touch(q)
        except Exception:
            pass
        log({"date": f"{now:%Y-%m-%d}", "where": "threads-swap", "id": p["id"], "to": p["time"], "other": q["id"], "other_to": q["time"]})
        print(f"入れ替え：{p['id']}（お得あり）を {qt:%m/%d %H:%M} へ、{q['id']} を {at:%m/%d %H:%M} へ")
        done += 1
        posts.sort(key=lambda i: i["time"])
    return done


SKIP_DAYS = 14  # 同じ商品は2週間に1回（2026-12-08 の決まり）


def sale_day(dt):
    """セールの日：5と0のつく日と、config.json の rakuten_sales（[{"start": "YYYY-MM-DD", "end": "YYYY-MM-DD", "name": …}]）の期間。
    2026-12-18 のぼるさん「セールや5と0のつく日の商品の投稿は対象の物を選ぶ。当たらなければ別の物に。一度 Threads に出した物・ROOM にある物でも問題ない」。"""
    if dt.day % 5 == 0:
        return True
    try:
        cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    except Exception:
        return False
    d = f"{dt:%Y-%m-%d}"
    return any(x.get("start", "") <= d <= x.get("end", "") for x in cfg.get("rakuten_sales", []))


def reuse(items, now, days=14, read=None):
    """2026-12-13 のぼるさん「一度投稿したものを使い回しても良い」：
    前に出した紹介（2週間より前。セールの日の枠なら2週間以内でもよい）の商品に、期限つきのポイントアップがあれば、その文を写して、期限の中の紹介の枠へ入れる。
    枠にあった投稿は「候補」に戻す（時期の物・お得のある物は動かさない）。足した数を返す。"""
    import threads as T
    read = read or fetch
    end = now + timedelta(days=days)
    sched = [i for i in items if i.get("status") == "承認済み" and i.get("time")
             and now <= datetime.fromisoformat(i["time"]) <= end]
    soon = {(i.get("product") or {}).get("item_url") for i in items if i.get("status") == "承認済み"}
    last = {}
    for i in items:
        u = (i.get("product") or {}).get("item_url")
        if u and i.get("status") == "投稿済み" and i.get("parts"):
            t = i.get("posted_at") or i.get("time") or ""
            if t >= last.get(u, ({}, ""))[1]:
                last[u] = (i, t)
    added = 0
    for u, (old, t) in last.items():
        if u in soon or not t:
            continue
        recent = datetime.fromisoformat(t) > now - timedelta(days=SKIP_DAYS)  # 2週間以内に出した物は、セールの日の枠だけに使う
        d = read(u)
        if not (d and d["point_rate"] and d["point_rate"] > 1 and d["point_end"]):
            continue
        slots = sorted([q for q in sched if q.get("product") and limited(d, datetime.fromisoformat(q["time"]))
                        and season_ok(q, end + timedelta(days=60)) and not q.get("deal") and not q.get("reused_from")],
                       key=lambda q: q["time"])
        if not slots:
            continue
        five = [q for q in slots if datetime.fromisoformat(q["time"]).day % 5 == 0]
        q = (five or slots)[0]
        when = datetime.fromisoformat(q["time"])
        new = json.loads(json.dumps(old, ensure_ascii=False))
        for k in ("posted_at", "post_id", "permalink", "metrics", "tries", "error", "deal"):
            new.pop(k, None)
        new.update(id=f"{old['id']}-R{now:%m%d}", status="承認済み", reused_from=old["id"],
                   why=f"{old.get('why', '')}／ {now:%m/%d} お得（ポイント{d['point_rate']}倍）があるので使い回し")
        if d["price"]:
            new["parts"] = [re.sub(r"※\d+月\d+日時点[^\n]*", f"※{now.month}月{now.day}日時点 {d['price']:,}円〜", x) for x in new["parts"]]
        move(new, when)
        T.touch(new)
        items.append(new)
        q["status"] = "候補"
        q.pop("time", None)
        q["why"] = q.get("why", "") + f"／ {now:%m/%d} お得のある {old['id']} の使い回しに枠をゆずって候補に戻した"
        T.touch(q)
        sched.remove(q)
        soon.add(u)
        log({"date": f"{now:%Y-%m-%d}", "where": "threads-reuse", "id": new["id"], "time": new["time"], "other": q["id"]})
        print(f"使い回し：{old['id']} を {when:%m/%d %H:%M} に（{q['id']} は候補に戻した）")
        added += 1
    return added


def room():
    import room_post as R
    items = json.loads((R.SYNC / R.NAME).read_text(encoding="utf-8"))
    out, now = {}, datetime.now(JST)
    for it in items:
        if it["status"] in ("選んだ", "掲載済み"):
            d = fetch(it.get("item_url", ""))
            if d and d["point_rate"] and d["point_end"]:
                if it["status"] == "選んだ" or limited(d, now):
                    out[it["no"]] = {"rate": d["point_rate"], "start": d["point_start"].isoformat(), "end": d["point_end"].isoformat(),
                                     "posted": it["status"] == "掲載済み", "name": it["name"][:30], "itemcode": it.get("itemcode", "")}
    ROOM_DEALS.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"お得のある物：{len(out)}個", " ".join(f"{k}{'(掲載済み)' if v['posted'] else ''}(ポイント{v['rate']}倍 {v['start'][5:16]}〜{v['end'][5:16]})" for k, v in out.items()))


def room_deal_now(no, now=None):
    """deals_room.json で、いまポイントアップ中か（終わりの時刻を返す。無ければ None）。"""
    try:
        d = json.loads(ROOM_DEALS.read_text(encoding="utf-8")).get(no)
    except Exception:
        return None
    now = now or datetime.now(JST)
    if d and datetime.fromisoformat(d["start"]) - EARLY <= now < datetime.fromisoformat(d["end"]):
        return d["end"]
    return None


def threads(hours=36):
    import threads as T
    import threads_cloud as C
    try:
        C.pull()
    except Exception:
        pass
    items, now = T.load_queue(), datetime.now(JST)
    changed = swap(items, now) + reuse(items, now)
    for it in items:
        p, t = it.get("product") or {}, it.get("time")
        if it.get("status") != "承認済み" or not p.get("item_url") or not t or not it.get("parts"):
            continue
        at = datetime.fromisoformat(t)
        if not (now <= at <= now + timedelta(hours=hours)):
            continue
        info = fetch(p["item_url"])
        if not limited(info, at):
            continue
        line = note(info, now)
        if sale_day(at):
            cmp_ = compare_line(info, now)
            if cmp_:
                line = f"{line}\n{cmp_}"
        parts, ok = add_line(it["parts"], line)
        if ok:
            it["parts"] = parts
            it["deal"] = line
            T.touch(it)
            changed += 1
            log({"date": f"{now:%Y-%m-%d}", "where": "threads", "id": it["id"], "time": t, "note": line})
            print(f"{it['id']} {t[5:16]} に足した：{line}")
    if changed:
        T.save_queue(items)
        C.sync()
    print(f"お得の1行を足したのは {changed} 本")


def main(args):
    if args and args[0] == "room":
        return room()
    if args and args[0] == "threads":
        return threads(int(args[1]) if len(args) > 1 else 36)
    for url in args:
        info = fetch(url)
        print(url, info and {k: (str(v) if v else v) for k, v in info.items()}, note(info) or "（期限つきのポイントアップなし）")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(HERE))
    main(sys.argv[1:])
