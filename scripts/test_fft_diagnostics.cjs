'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs/promises'),path=require('node:path'),http=require('node:http');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'../..'),out=path.join(root,'fft-diagnostics-validation');
let browser,server;
async function main(){
 await fs.mkdir(out,{recursive:true});
 const fixture=JSON.parse(await fs.readFile(path.join(root,'fft-workflow-validation/session.json'),'utf8'));assert.match(fixture.metadata?.photoName||'',/^Synthetic /);
 const legacy=JSON.parse(JSON.stringify(fixture));delete legacy.metadata.diagnostics;delete legacy.metadata.mapView;
 const mime={'.html':'text/html','.js':'application/javascript','.css':'text/css','.wasm':'application/wasm','.json':'application/json'};
 server=http.createServer(async(req,res)=>{try{let name=decodeURIComponent(new URL(req.url,'http://local').pathname);if(name.endsWith('/'))name+='index.html';const file=path.resolve(root,'.'+name);assert.ok(file.startsWith(root+path.sep));res.setHeader('Content-Type',mime[path.extname(file)]||'application/octet-stream');res.end(await fs.readFile(file))}catch{res.writeHead(404);res.end('not found')}});
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+server.address().port;
 browser=await chromium.launch({channel:'msedge',headless:true});const context=await browser.newContext({viewport:{width:1440,height:1050},acceptDownloads:true}),page=await context.newPage(),errors=[],external=[];
 page.on('pageerror',e=>errors.push(e.message));context.on('request',r=>{if(/^https?:/.test(r.url())&&!r.url().startsWith(base))external.push(r.url())});
 await page.addInitScript(()=>{window.diagnosticTrace=[];const Native=window.Worker;window.Worker=class extends Native{constructor(...args){super(...args);this.addEventListener('message',({data:d})=>{if(d.step!==undefined||d.diagnosticStep!==undefined)window.diagnosticTrace.push({step:d.step,diagnosticStep:d.diagnosticStep})})}}});
 await page.goto(base+'/imprint-fft-preview/');
 let restored=0;const restore=async data=>{const name='Synthetic diagnostic view '+(++restored),copy={...data,metadata:{...(data.metadata||{}),photoName:name}};await page.locator('#sessionFile').setInputFiles({name:'synthetic.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(copy))});await page.waitForFunction(name=>!!result&&photoName===name,name)};
 await restore(legacy);assert.equal(await page.evaluate(()=>surfaceData),null);assert.equal(await page.locator('#pendingTopology').isChecked(),true);
 await page.locator('#refreshSurfaces').click();await page.waitForFunction(()=>surfaceView?.rigs.length===4||surfaceErrorText,{},{timeout:120000});assert.equal(await page.evaluate(()=>surfaceView?.rigs.length),4,await page.locator('#surfaceStatus').textContent());
 assert.deepEqual(await page.evaluate(()=>window.diagnosticTrace.map(x=>x.diagnosticStep)),[0,1]);assert.deepEqual(await page.evaluate(()=>result.tables),legacy.result.tables);
 const proof=await page.evaluate(()=>{
  const p=surfaceData.points[0],index=Math.floor(p.height/2)*p.width+Math.floor(p.width/2),x=p.x0+Math.floor(p.width/2),y=p.y0+Math.floor(p.height/2),c=new OffscreenCanvas(1,1),g=c.getContext('2d');g.drawImage(images.wave,x,y,1,1,0,0,1,1);
  const shown=g.getImageData(0,0,1,1).data[0],expected=Math.floor(Math.max(0,Math.min(255,128+p.wave[index]*500)));
  return {shown,expected,normalization:surfaceData.normalization,nonQuantized:p.wave.some(v=>Math.abs(v*500-Math.round(v*500))>.01),shape:surfaceData.points.map(p=>[p.width,p.height])};
 });assert.ok(Math.abs(proof.shown-proof.expected)<=1);assert.equal(proof.nonQuantized,true);assert.equal(proof.normalization,'global_max');
 for(const [which,point] of [['pickA',[100,120]],['pickB',[110,310]]]){
  await page.locator('#'+which).click();const rect=await page.locator('#responseCanvas').boundingBox(),size=await page.evaluate(()=>[images.peak.width,images.peak.height]);await page.locator('#responseCanvas').click({position:{x:point[0]/size[0]*rect.width,y:point[1]/size[1]*rect.height}});
  const index=which==='pickA'?0:1;await page.waitForFunction(({index,point})=>surfaceErrorText||(surfaceData&&Math.abs(surfaceData.points[index].x-point[0])<=2&&Math.abs(surfaceData.points[index].y-point[1])<=2&&surfaceView?.rigs.length===4&&!surfaceLoading),{index,point},{timeout:30000}).catch(async e=>{console.log(await page.evaluate(()=>({points:samplePoints,data:surfaceData?.points.map(p=>[p.x,p.y]),surfaceLoading,surfaceErrorText})));throw e});assert.equal(await page.evaluate(()=>surfaceErrorText),'');
 }
 assert.deepEqual(await page.evaluate(()=>window.diagnosticTrace.map(x=>x.diagnosticStep)),[0,1],'Existing FFT samples must be reused for new points');
 const before=await page.evaluate(()=>surfaceView.rigs[0].camera.position.toArray()),canvas=page.locator('.surface-viewport canvas').first();await canvas.scrollIntoViewIfNeeded();const bounds=await canvas.boundingBox();await page.mouse.move(bounds.x+bounds.width*.5,bounds.y+bounds.height*.5);await page.mouse.down();await page.mouse.move(bounds.x+bounds.width*.65,bounds.y+bounds.height*.6,{steps:7});await page.mouse.up();
 const cameras=await page.evaluate(()=>surfaceView.rigs.map(r=>r.camera.position.toArray()));assert.notDeepEqual(cameras[0],before);for(const p of cameras)assert.ok(p.every((v,i)=>Math.abs(v-cameras[0][i])<1e-6),'All 3D views must stay linked');
 await page.screenshot({path:path.join(out,'01-numerical-views.png'),fullPage:true});
 const png=Buffer.from(await page.evaluate(()=>surfaceView.exportCanvas().toDataURL().split(',')[1]),'base64');await fs.writeFile(path.join(out,'local-3D.png'),png);assert.equal(png.readUInt32BE(16),2048);
 const saved=await page.evaluate(async()=>({version:'fft-1',cfg:config(),result,metadata:{...JSON.parse('{}'),photoName:'Synthetic diagnostic restore',diagnostics:surfaceData,highResolution:{config:hdConfig,picture:await asDataURL(await bitmapBlob(images.hd))}},pictures:await Promise.all([source,images.plane,images.wave,images.peak].map(async im=>asDataURL(await bitmapBlob(im))))}));
 await page.reload();await restore(saved);await page.waitForFunction(()=>surfaceView?.rigs.length===4,{},{timeout:30000});assert.deepEqual(await page.evaluate(()=>window.diagnosticTrace),[],'Saved local samples should restore without recomputation');
 const hole=JSON.parse(JSON.stringify(legacy));const count=hole.result.centers.reduce((n,p,i)=>{if(p[0]>190&&p[0]<300&&p[1]>180&&p[1]<300){hole.result.stage[i]=0;return n+1}return n},0);assert.ok(count>10);await restore(hole);
 const redCount=()=>page.locator('#pureCanvas').evaluate(c=>{const a=c.getContext('2d').getImageData(180,170,135,140).data;let n=0;for(let i=0;i<a.length;i+=4)if(a[i]>140&&a[i]>a[i+1]*1.4&&a[i]>a[i+2]*1.3)n++;return n});
 const red=await redCount();await page.locator('#pendingTopology').uncheck();const noRed=await redCount();assert.ok(red>noRed+100,'Unconfirmed region must have red dashed predicted edges');await page.locator('#pendingTopology').check();await page.screenshot({path:path.join(out,'02-unconfirmed-region.png'),fullPage:true});
 await fs.writeFile(path.join(out,'unconfirmed-grid.png'),Buffer.from(await page.evaluate(()=>exportMap(true).toDataURL().split(',')[1]),'base64'));
 const blank=Buffer.from(await page.evaluate(()=>{const c=document.createElement('canvas');c.width=c.height=256;const g=c.getContext('2d');g.fillStyle='#777';g.fillRect(0,0,256,256);return c.toDataURL().split(',')[1]}),'base64');await page.locator('#photo').setInputFiles({name:'Synthetic blank.png',mimeType:'image/png',buffer:blank});await page.waitForFunction(()=>photoName==='Synthetic blank.png');await page.locator('#full').click();await page.locator('#run').click();await page.waitForFunction(()=>!busy,{},{timeout:90000});assert.equal(await page.evaluate(()=>result),null);assert.equal(await page.locator('#pureCanvas').isVisible(),false);assert.equal(await page.locator('#downloadPure').isDisabled(),true);assert.match(await page.locator('#pureEmpty').textContent(),/无法建立可靠/);assert.equal(await page.locator('#responseCanvas').isVisible(),true);
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 const summary={status:'passed',fixture:'synthetic images and display-only unconfirmed-region fixture',legacyNumericalRecomputeSteps:[0,1],classificationTablesPreserved:true,samplePointSelection:true,originalFloatPrecision:true,globalPeakNormalization:true,wavePNGConsistency:proof,linked3DCameras:true,restoredSamplesWithoutRecompute:true,unconfirmedCells:count,redPredictionPixels:red,pixelsWithoutPredictions:noRed,globalFailureDoesNotFabricateGrid:true,PNG:{width:2048,height:1440},pageErrors:errors,externalRequests:0};
 await fs.writeFile(path.join(out,'summary.json'),JSON.stringify(summary,null,2));console.log(JSON.stringify(summary,null,2));
}
main().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{await browser?.close();server?.close()});
