// ノボログ：入口ごとのリンク。押されたら「どこから来たか」を日ごとに数えて、楽天ROOMへ飛ばす。
//   /r/threads  → スレッズのプロフィール
//   /r/youtube  → YouTube の説明欄
//   /r/checker  → お買い得物件チェッカー
//   /r/note     → note
//   /r/other    → そのほか
//   /stats      → 数（JSON）。人の情報は記録しない（入口と日付と回数だけ）。
const ROOM = "https://room.rakuten.co.jp/room_3a9dcf0b5a/items";
export const SOURCES = ["threads", "youtube", "checker", "note", "other"];
// リンクの下見（プレビュー）を作るロボットは数えない
const BOT = /bot|crawl|spider|preview|facebookexternalhit|meta-external|slurp|embed|curl|python|wget|headless/i;

export function jstDate(now = new Date()) {
  return new Date(now.getTime() + 9 * 3600 * 1000).toISOString().slice(0, 10);
}

export function isBot(ua) {
  return !ua || BOT.test(ua);
}

async function bump(kv, key) {
  const n = Number((await kv.get(key)) || 0);
  await kv.put(key, String(n + 1));
}

async function stats(kv) {
  const out = {};
  let cursor;
  do {
    const page = await kv.list({ prefix: "c:", cursor });
    for (const k of page.keys) {
      const [, day, src] = k.name.split(":");
      (out[day] ||= {})[src] = Number((await kv.get(k.name)) || 0);
    }
    cursor = page.list_complete ? null : page.cursor;
  } while (cursor);
  return out;
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.pathname === "/stats") {
      return new Response(JSON.stringify(await stats(env.COUNTS)), {
        headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
      });
    }
    const m = url.pathname.match(/^\/r\/([a-z]+)\/?$/);
    if (!m) return Response.redirect(ROOM, 302);
    const src = SOURCES.includes(m[1]) ? m[1] : "other";
    if (request.method === "GET" && !isBot(request.headers.get("User-Agent"))) {
      ctx.waitUntil(bump(env.COUNTS, `c:${jstDate()}:${src}`));
    }
    return new Response(null, { status: 302, headers: { Location: ROOM, "Cache-Control": "no-store" } });
  },
};
