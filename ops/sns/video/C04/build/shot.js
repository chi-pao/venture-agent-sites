const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const tl=JSON.parse(fs.readFileSync(process.argv[2]));const b=await chromium.launch();const p=await b.newPage({viewport:{width:1080,height:1920}});
await p.goto('file://'+process.argv[3]);await p.waitForTimeout(1500);await p.evaluate(x=>window.setTL(x),tl);
const ts=process.argv[4]==='all'?[...Array(Math.ceil(tl.total*24)).keys()].map(i=>i/24):process.argv[4].split(',').map(Number);
fs.mkdirSync(process.argv[5],{recursive:true});
for(let i=0;i<ts.length;i++){await p.evaluate(t=>window.render(t),ts[i]);await p.screenshot({path:process.argv[5]+'/'+String(i).padStart(5,'0')+'.png',omitBackground:true})}
await b.close()})();
