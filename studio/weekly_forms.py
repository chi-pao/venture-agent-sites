# -*- coding: utf-8 -*-
"""毎週月曜の見直し用（2026-12-29 のぼるさん「1週間の反省を生かして、不要な物は消すか変えて、今のリサーチに沿う形に直す。1週間単位でくり返す」）。
py weekly_forms.py [日数=7]：①今週ほかの人の反応が多い形 ②自分の先週の形 ③型ごとの成績 ④予約の長さ、を出す。読むだけで何も変えない。"""
import re
import sys
from datetime import datetime, timedelta
from statistics import median

import threads as T
from threads_learn import OTHERS_FILE, load

LONG = 150  # 2026-12-29 の調べ：150字まで いいね約120、151字以上 1。毎週の①を見て、変わっていたら直す
NEAR = re.compile("ROOM|room|ルーム|便利|暮らし|片づけ|片付|収納")
PEER = re.compile("繋が|つなが|フォロ|仲間|仲良く")
FORMS = [("60字まで", lambda t: len(t) <= 60), ("61〜150字", lambda t: 60 < len(t) <= LONG), ("151字以上", lambda t: len(t) > LONG),
         ("つながり・フォローの言葉あり", lambda t: bool(PEER.search(t))), ("その言葉なし", lambda t: not PEER.search(t)),
         ("売れた・売上の報告", lambda t: bool(re.search("売れ|売上", t))), ("PR・リンクあり", lambda t: bool(re.search(r"PR|a\.r10|http|リンク", t))),
         ("終わりが問いかけ", lambda t: bool(re.search("[?？]", t.strip()[-25:])))]


def body(p):
    """集めた文の頭（名前・日付）と終わり（いいね等の数）を取る。"""
    t = re.sub(r"^\S+\n(?:.*\n)?(?:\d{4}/\d+/\d+|\d+(?:日|時間|分))\n", "", p["text"])
    return re.sub(r"\n[\d.,万]+(?:\n[\d.,万]+)*\s*$", "", t)


def recent_others(store, since):
    """since 以後に「出た」、暮らし・ROOM の投稿だけ（集めた日ではなく投稿日で見る。古い物を混ぜない）。"""
    seen, out = set(), []
    for p in store.values():
        t = body(p)
        if (p.get("time") or "")[:10] < since or t[:50] in seen or not NEAR.search(p.get("source", "") + t):
            continue
        seen.add(t[:50])
        out.append({"text": t, "likes": p["likes"], "replies": p["replies"], "day": p["time"][:10], "link": p["link"]})
    return out


def table(rows):
    out = []
    for name, f in FORMS:
        s = [r for r in rows if f(r["text"])]
        if s:
            out.append((name, len(s), median(r["likes"] for r in s), median(r["replies"] for r in s)))
    return out


def own_posts(items, since, until):
    """出して48時間たった、自分の投稿。"""
    return [{"text": it["parts"][0], "likes": it["metrics"].get("likes") or 0, "replies": it["metrics"].get("replies") or 0,
             "views": it["metrics"].get("views") or 0, "id": it["id"], "day": it["posted_at"][:10]} for it in items
            if it.get("status") == "投稿済み" and since <= (it.get("posted_at") or "")[:10] <= until and (it.get("metrics") or {}).get("views")]


def to_fix(items):
    """予約の「文字だけ」で、長すぎる物・仲間への言葉がない物。7時の◯日目とお得の日の知らせは別に見る。"""
    out = []
    for it in sorted(items, key=lambda x: x.get("time") or ""):
        if it.get("status") != "承認済み" or it.get("kind") != T.TEXT_KIND:
            continue
        t, why = it["parts"][0], []
        if len(t) > LONG:
            why.append(f"長い（{len(t)}字）")
        if not PEER.search(t):
            why.append("仲間への言葉なし")
        if why:
            out.append((it["id"], (it.get("time") or "")[5:16], "・".join(why), t.replace("\n", " ")[:28]))
    return out


ENOUGH = 5  # この本数がそろうまで、型の良し悪しを決めない


def patterns(items, until, since="2026-12-15"):
    """型（pattern）ごとの今までの成績。良い順に (型, 本数, 表示, いいね＋返信, 短い文の表示, 長い文の表示, 予約の数)。祭りの投稿は入れない。"""
    out = []
    for k in sorted({it["pattern"] for it in items if it.get("pattern")}):
        mine = [it for it in items if it.get("pattern") == k]
        s = [it for it in mine if it.get("status") == "投稿済み" and since <= (it.get("posted_at") or "")[:10] <= until
             and (it.get("metrics") or {}).get("views") and "インサイト祭り" not in it["parts"][0] and (it.get("posted_at") or "")[:10] not in FEST]
        v = lambda x: median(it["metrics"]["views"] for it in x) if x else None
        re_ = median((it["metrics"].get("likes") or 0) + (it["metrics"].get("replies") or 0) for it in s) if s else None
        out.append((k, len(s), v(s), re_, v([it for it in s if len(it["parts"][0]) <= LONG]), v([it for it in s if len(it["parts"][0]) > LONG]),
                    sum(it.get("status") == "承認済み" for it in mine)))
    return sorted(out, key=lambda r: (-(r[3] or 0), -(r[2] or 0)))


FEST = ("2026-12-19", "2026-12-25")  # 祭りの日。ほかの投稿まで見られるので、型の比べに入れない


def main(days=7):
    now = T.now()
    since = (now - timedelta(days=days)).strftime("%Y-%m-%d")
    store, items = load(OTHERS_FILE, {}), T.load_queue()
    last = max((p.get("seen_at", "") for p in store.values()), default="")
    others = recent_others(store, since)
    print(f"① ほかの人（{since} 以後に出た {len(others)}本。最後に集めた時刻 {last[:16]}）")
    if not last or datetime.fromisoformat(last) < now - timedelta(days=2):
        print("⚠ 2日より古いです。先に py threads_learn.py browser で集め直す")
    for n, c, l, r in table(others):
        print(f"  {n}：{c}本　いいね{l:g}　返信{r:g}")
    print("  反応が多い順（形だけ見る。文は写さない）")
    for r in sorted(others, key=lambda r: -(r["likes"] + r["replies"]))[:15]:
        print(f"  いいね{r['likes']} 返信{r['replies']} {r['day']} {len(r['text'])}字 {r['text'][:45]!r} {r['link']}")
    mine = own_posts(items, since, (now - timedelta(days=2)).strftime("%Y-%m-%d"))
    print(f"② 自分（48時間たった {len(mine)}本）")
    for n, c, l, r in table(mine):
        print(f"  {n}：{c}本　いいね{l:g}　返信{r:g}　表示{median(x['views'] for x in mine if dict(FORMS)[n](x['text'])):g}" + ("　（3本より少ないので決めない）" if c < 3 else ""))
    print("③ 型ごとの成績（良い型は残す。悪い型だけ、1週間に2つまで新しい型に入れかえる）")
    g = lambda x: "-" if x is None else f"{x:g}"
    for k, n, v, r, short, long_, left in patterns(items, (now - timedelta(days=2)).strftime("%Y-%m-%d")):
        print(f"  {k}：{n}本　いいね＋返信{g(r)}　表示{g(v)}（短い{g(short)}・長い{g(long_)}）　予約{left}本" + ("" if n >= ENOUGH else f"　※{ENOUGH}本まで決めない"))
    none = [it["id"] for it in items if it.get("status") == "承認済み" and it.get("kind") == T.TEXT_KIND and not it.get("pattern")]
    if none:
        print("  ⚠ 型の印（pattern）がない予約：" + " ".join(none))
    fix = to_fix(items)
    print(f"④ 参考：予約の文字だけで、長い物・仲間への言葉がない物 {len(fix)}本（全部を直す意味ではない）")
    for f in fix:
        print("  " + "｜".join(f))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 7)
