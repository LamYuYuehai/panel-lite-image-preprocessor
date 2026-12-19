'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises'),path=require('node:path'),http=require('node:http');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'../..'),out=process.env.FFT_TEST_OUTPUT||path.join(root,'fft-workflow-validation');
const mime={'.html':'text/html','.js':'application/javascript','.py':'text/plain','.css':'text/css','.wasm':'application/wasm','.json':'application/json','.whl':'application/zip','.zip':'application/zip','.png':'image/png'};
let browser,server;
async function main(){
 await fs.mkdir(out,{recursive:true});
 server=http.createServer(async(req,res)=>{
  try{
   let pathname=decodeURIComponent(new URL(req.url,'http://localhost').pathname);
   if(pathname.endsWith('/'))pathname+='index.html';
   const file=path.resolve(root,'.'+pathname);if(!file.startsWith(root+path.sep))throw Error('path');
   const data=await fs.readFile(file);res.writeHead(200,{'Content-Type':mime[path.extname(file)]||'application/octet-stream','Cache-Control':'no-store'});res.end(data);
  }catch{res.writeHead(404);res.end('not found')}
 });
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const base='http://127.0.0.1:'+server.address().port;
 browser=await chromium.launch({channel:process.env.FFT_BROWSER_CHANNEL||'msedge',headless:true});
 const context=await browser.newContext({viewport:{width:1440,height:1050},acceptDownloads:true});
 const page=await context.newPage(),errors=[],network=[];
 page.on('pageerror',e=>errors.push(e.message));
 context.on('request',req=>{if(/^(https?|wss?):/.test(req.url())&&!req.url().startsWith(base))network.push(req.url())});
 await page.goto(base+'/imprint-fft-preview/');await page.screenshot({path:path.join(out,'01-empty.png'),fullPage:true});
 assert.equal(await page.locator('#run').isDisabled(),true);
 const png=Buffer.from(await page.evaluate(()=>{
  const c=document.createElement('canvas');c.width=c.height=512;const g=c.getContext('2d');
  const gr=g.createLinearGradient(0,0,512,512);gr.addColorStop(0,'rgb(38,38,38)');gr.addColorStop(1,'rgb(64,64,64)');g.fillStyle=gr;g.fillRect(0,0,512,512);
  const pitch=23.56,b1=[pitch*Math.sqrt(.75),pitch/2],b2=[pitch*Math.sqrt(.75),-pitch/2];
  const sites=new Map();
  for(let u=-35;u<=35;u++)for(let v=-35;v<=35;v++)for(const s of [-1,1]){
   const x=256+(u+s/3)*b1[0]+(v+s/3)*b2[0],y=256+(u+s/3)*b1[1]+(v+s/3)*b2[1];
   if(x< -10||y< -10||x>522||y>522)continue;sites.set(x.toFixed(3)+','+y.toFixed(3),[x,y]);
  }
  for(const [x,y] of sites.values()){
   if(x>200&&x<220&&y>240&&y<260)continue;
   g.beginPath();g.ellipse(x,y,x>300&&x<330&&y>300&&y<330?7.3:5.65,x>300&&x<330&&y>300&&y<330?4.2:5.65,0,0,Math.PI*2);g.fillStyle='rgb(220,220,220)';g.fill();
  }
  return c.toDataURL('image/png').split(',')[1];
 }),'base64');
 await page.locator('#photo').setInputFiles({name:'Synthetic <panel>.png',mimeType:'image/png',buffer:png});
 await page.waitForFunction(()=>source!==null);
 const points=[[8,8],[503,10],[501,502],[10,501]];
 const camera=await page.evaluate(()=>({...sourceCamera}));
 for(const [x,y] of points)await page.locator('#sourceCanvas').click({position:{x:camera.x+x*camera.s,y:camera.y+y*camera.s}});
 assert.equal(await page.locator('#run').isEnabled(),true);
 const cfg=await page.evaluate(()=>config());
 const actualCorners=await page.evaluate(()=>corners);
 const oldUI=await context.newPage();await oldUI.goto(base+'/imprint-fft-baseline/');
 await oldUI.locator('#photo').setInputFiles({name:'synthetic.png',mimeType:'image/png',buffer:png});await oldUI.waitForFunction(()=>!!src);
 const oldConfig=await oldUI.evaluate(points=>{pts=points;document.getElementById('mode').selectedIndex=1;document.getElementById('pitch').value=23.56;return config()},actualCorners);
 assert.deepEqual(cfg,oldConfig,'Perspective and scale configuration must be unchanged');await oldUI.close();
 await page.screenshot({path:path.join(out,'02-region.png'),fullPage:true});
 console.log(JSON.stringify({stage:'selected',cfg}));
 await page.locator('#run').click();
 await page.waitForFunction(()=>images.wave||(!busy&&document.getElementById('message').textContent),{},{timeout:180000});
 assert.equal(await page.evaluate(()=>!!images.wave),true,'FFT must be emitted');
 const fftArrivedBeforeResult=await page.evaluate(()=>!result);
 await page.waitForFunction(()=>!busy,{},{timeout:180000});
 const status=await page.evaluate(()=>({complete:!!result,message:document.getElementById('message').textContent,records:records.length}));
 console.log(JSON.stringify({stage:'analyzed',...status}));
 assert.equal(status.complete,true,status.message);
 const payload=await page.evaluate(()=>result),stats=await page.evaluate(()=>reportStats());
 assert.ok(stats.n>200);
 await page.screenshot({path:path.join(out,'03-results.png'),fullPage:true});
 console.log('Checking original Worker CSV parity...');
 const baseline=await page.evaluate(async({base,png,cfg})=>{
  const photo=new Blob([Uint8Array.from(atob(png),c=>c.charCodeAt(0))],{type:'image/png'});
  return await new Promise((resolve,reject)=>{
   const w=new Worker(base+'/imprint-fft-baseline/worker.js'),timer=setTimeout(()=>{w.terminate();reject(Error('baseline timeout'))},180000);
   w.onmessage=({data})=>{if(data.error){clearTimeout(timer);w.terminate();reject(Error(data.error))}else if(data.result){clearTimeout(timer);w.terminate();resolve(data.result)}};
   w.onerror=e=>{clearTimeout(timer);w.terminate();reject(Error(e.message))};w.postMessage({photo,cfg});
  });
 },{base,png:png.toString('base64'),cfg});
 for(const name of ['SecondPass','ThirdPass','FourthPass','JetAudit'])assert.equal(payload.tables[name],baseline.tables[name],name+' must remain byte-identical');
 assert.deepEqual(payload.stage,baseline.stage);assert.deepEqual(payload.centers,baseline.centers);assert.deepEqual(payload.edges,baseline.edges);
 async function download(id,name){const event=page.waitForEvent('download');await page.locator('#'+id).click();const d=await event;await d.saveAs(path.join(out,name));return fs.readFile(path.join(out,name))}
 const wave=await download('downloadWave','wave.png');assert.equal(wave.readUInt32BE(16),cfg.out[0]);assert.equal(wave.readUInt32BE(20),cfg.out[1]);
 const map=await download('downloadDefects','defects.png');assert.equal(map.readUInt32BE(16),cfg.out[0]);assert.equal(map.readUInt32BE(20),cfg.out[1]+52);
 const report=String(await download('downloadReport','report.html'));assert.ok(report.includes('2672'));assert.ok(report.includes('Synthetic &lt;panel&gt;.png'));assert.equal((report.match(/data:image\/png;base64,/g)||[]).length,2);assert.ok(!/<script\b/i.test(report));
 const csv=String(await download('downloadCSV','JetAudit.csv'));assert.equal(csv.replace(/^\ufeff/,''),payload.tables.JetAudit.replace(/^\ufeff/,''));
 const saved=JSON.parse(String(await download('saveSession','session.json')));assert.equal(saved.version,'fft-1');assert.deepEqual(saved.cfg,cfg);
 for(const lang of ['en','ja','zh']){await page.locator('#lang').selectOption(lang);assert.equal(await page.evaluate(()=>result.tables.JetAudit),payload.tables.JetAudit)}
 const legacy={...saved};delete legacy.metadata;
 await page.reload();await page.locator('#sessionFile').setInputFiles({name:'legacy-synthetic.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(legacy))});await page.waitForFunction(()=>!!result);
 assert.equal(await page.evaluate(()=>result.tables.JetAudit),payload.tables.JetAudit);
 await page.locator('#filter').selectOption('all');assert.ok(await page.locator('#auditRows tr[data-id]').count()>0);
 await page.locator('#auditRows tr[data-id]').first().click();assert.equal(await page.locator('#zoomDialog').evaluate(d=>d.open),true);await page.locator('#closeZoom').click();
 const bad={...legacy,result:{}};await page.locator('#sessionFile').setInputFiles({name:'invalid.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(bad))});await page.waitForFunction(()=>!document.getElementById('message').hidden);assert.equal(await page.evaluate(()=>result.tables.JetAudit),payload.tables.JetAudit);
 await page.setViewportSize({width:390,height:844});await page.screenshot({path:path.join(out,'04-mobile-results.png'),fullPage:true});
 for(const lang of ['zh','en','ja']){await page.locator('#lang').selectOption(lang);assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'Mobile page must not overflow: '+lang)}await page.locator('#lang').selectOption('zh');
 await page.locator('#editRegion').click();await page.screenshot({path:path.join(out,'05-mobile-selection.png'),fullPage:true});
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'Mobile selection must not overflow');
 await page.setViewportSize({width:1440,height:1050});await page.reload();
 await page.locator('#photo').setInputFiles({name:'synthetic.png',mimeType:'image/png',buffer:png});await page.waitForFunction(()=>!!source);await page.locator('#full').click();await page.locator('#run').click();await page.locator('#cancel').click();assert.equal(await page.evaluate(()=>busy),false);assert.equal(await page.locator('#downloadReport').isDisabled(),true);
 const blank=Buffer.from(await page.evaluate(()=>{const c=document.createElement('canvas');c.width=c.height=512;const g=c.getContext('2d');g.fillStyle='#777';g.fillRect(0,0,512,512);return c.toDataURL().split(',')[1]}),'base64');
 await page.locator('#photo').setInputFiles({name:'blank.png',mimeType:'image/png',buffer:blank});await page.waitForFunction(()=>photoName==='blank.png');await page.locator('#full').click();await page.locator('#run').click();await page.waitForFunction(()=>!busy,{},{timeout:180000});
 assert.equal(await page.evaluate(()=>!!images.wave),true,'FFT survives insufficient grid evidence');assert.equal(await page.evaluate(()=>result),null);assert.equal(await page.locator('#downloadWave').isEnabled(),true);assert.equal(await page.locator('#downloadReport').isDisabled(),true);assert.equal(await page.locator('#results').isVisible(),true);
 await page.screenshot({path:path.join(out,'06-incomplete.png'),fullPage:true});
 assert.deepEqual(network,[],'No external or photo-upload requests');assert.deepEqual(errors,[]);
 const summary={status:'passed',fixture:'generated synthetic honeycomb; no real photos or labels',records:stats.n,counts:stats.counts,qualityGatesPassed:stats.allPassed,fftArrivedBeforeResult,rawAuditParity:['SecondPass','ThirdPass','FourthPass','JetAudit'],marksParity:true,perspectiveConfigParity:true,downloads:['wave PNG','defect PNG','self-contained report HTML','raw CSV','fft-1 session'],legacyRestore:true,languages:['zh','en','ja'],cancel:true,partialFailure:true,mobileWidth:390,externalRequests:network.length,pageErrors:errors};
 await fs.writeFile(path.join(out,'summary.json'),JSON.stringify(summary,null,2));console.log(JSON.stringify(summary,null,2));
}
main().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{await browser?.close();server?.close()});
