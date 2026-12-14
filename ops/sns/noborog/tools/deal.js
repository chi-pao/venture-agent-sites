// 商品ページから、ポイント倍率・クーポン・期間の文字を拾う
const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const U=Object.keys(JSON.parse(fs.readFileSync('urls.json')));const b=await chromium.launch();
const ctx=await b.newContext({locale:'ja-JP',userAgent:'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'});
await ctx.route('**/*',r=>['image','font','media'].includes(r.request().resourceType())?r.abort():r.continue());
const out={};let i=0;const N=4;
async function work(){while(i<U.length){const u=U[i++];const p=await ctx.newPage();
try{await p.goto(u,{waitUntil:'domcontentloaded',timeout:40000});await p.waitForTimeout(2500);
const t=await p.evaluate(()=>document.body.innerText);const title=await p.title();
const pts=[...new Set((t.match(/[^\n]{0,30}ポイント\s*[0-9０-９]+\s*倍[^\n]{0,40}/g)||[]).map(s=>s.trim()))].slice(0,5);
const cp=[...new Set((t.match(/[^\n]{0,25}(?:[0-9,]+円OFF|[0-9]+%OFF|[0-9]+％OFF)[^\n]{0,40}/g)||[]).map(s=>s.trim()))].slice(0,5);
const sold=/売り切れ|在庫なし|SOLD OUT/.test(t.slice(0,6000));
const rv=(t.match(/([0-9.]+)\s*\(([0-9,]+)件\)/)||[]);
out[u]={title:title.slice(0,90),pts,cp,sold,st:rv[1]||'',rv:rv[2]||''};}catch(e){out[u]={err:String(e).slice(0,80)}}
await p.close();}}
await Promise.all(Array.from({length:N},work));fs.writeFileSync('deals.json',JSON.stringify(out,null,1));console.log('done',Object.keys(out).length);await b.close();})();
