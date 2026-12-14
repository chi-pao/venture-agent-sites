// 投稿のURLを受け取り、表示回数・経過時間・書き出しを出す
const {chromium} = require('playwright');
(async () => {
  const b = await chromium.launch();
  const c = await b.newContext({locale: 'ja-JP'});
  for (const l of process.argv.slice(2)) {
    const q = await c.newPage();
    try {
      await q.goto(l, {timeout: 60000}); await q.waitForTimeout(5000);
      const s = (await q.innerText('body')).split('\n').map(x => x.trim()).filter(Boolean);
      const i = s.findIndex(x => /^表示.*回$/.test(x));
      console.log(`${s[i] || '?'} | ${s[i + 2] || ''} | ${(s[i + 3] || '').slice(0, 50)} | ${l}`);
    } catch (e) { console.log('ERR ' + l); }
    await q.close();
  }
  await b.close();
})();
