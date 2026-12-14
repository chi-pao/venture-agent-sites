const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();const ctx=await b.newContext({locale:'ja-JP',viewport:{width:480,height:2400}});
for(const q of process.argv.slice(2)){const p=await ctx.newPage();
try{await p.goto('https://www.threads.com/search?q='+encodeURIComponent(q)+'&serp_type=default',{waitUntil:'domcontentloaded',timeout:60000});await p.waitForTimeout(7000);
for(let i=0;i<4;i++){await p.mouse.wheel(0,2400);await p.waitForTimeout(1500);}
const t=await p.evaluate(()=>document.body.innerText);console.log('=== '+q+'\n'+t.slice(0,6000));}catch(e){console.log('ERR',q,String(e).slice(0,100))}await p.close();}
await b.close();})();
