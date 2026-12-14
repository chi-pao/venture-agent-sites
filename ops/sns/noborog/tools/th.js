const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();const p=await b.newPage({locale:'ja-JP'});
await p.goto('https://www.threads.com/@noborog.life',{waitUntil:'domcontentloaded',timeout:60000});
await p.waitForTimeout(8000);
const t=await p.evaluate(()=>document.body.innerText);console.log(t.slice(0,2500));await b.close();})();
