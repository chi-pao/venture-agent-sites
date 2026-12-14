// 公開プロフィールの最近の投稿3つの「表示回数・時間・書き出し」を見る
const {chromium} = require('playwright');
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({locale: 'ja-JP', viewport: {width: 480, height: 2400}});
  for (const u of process.argv.slice(2)) {
    const p = await ctx.newPage();
    try {
      await p.goto('https://www.threads.com/@' + u, {waitUntil: 'domcontentloaded', timeout: 60000});
      await p.waitForTimeout(6000);
      for (let i = 0; i < 2; i++) { await p.mouse.wheel(0, 2500); await p.waitForTimeout(1200); }
      const t = await p.evaluate(() => document.body.innerText);
      const f = (t.match(/フォロワー[\d.,]+万?人/) || [''])[0];
      const links = await p.evaluate(() => [...new Set([...document.querySelectorAll('a[href*="/post/"]')].map(a => a.href.split('/media')[0]))]);
      console.log(`=== ${u} ${f}`);
      for (const l of links.slice(0, 4)) {
        const q = await ctx.newPage();
        await q.goto(l, {waitUntil: 'domcontentloaded', timeout: 60000}); await q.waitForTimeout(6500);
        const s = (await q.evaluate(() => document.body.innerText)).split('\n').filter(x => x.trim());
        const i = s.findIndex(x => /^表示[\d.,万]+回/.test(x));
        console.log(`${s[i] || '?'} | ${s[i + 2] || ''} | ${(s[i + 3] || '').slice(0, 60)} | ${l}`);
        await q.close();
      }
    } catch (e) { console.log('ERR ' + u); }
    await p.close();
  }
  await b.close();
})();
