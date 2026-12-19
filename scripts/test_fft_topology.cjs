'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs/promises'),path=require('node:path'),http=require('node:http');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'../..'),out=path.join(root,'fft-topology-validation');
let browser,server;
async function main(){
 await fs.mkdir(out,{recursive:true});
 const saved=JSON.parse(await fs.readFile(path.join(root,'fft-workflow-validation/session.json'),'utf8'));
 assert.match(saved.metadata?.photoName||'',/^Synthetic /,'Use the generated workflow fixture, never a real photo');
 server=http.createServer(async(req,res)=>{try{let name=decodeURIComponent(new URL(req.url,'http://local').pathname);if(name.endsWith('/'))name+='index.html';const file=path.resolve(root,'.'+name);assert.ok(file.startsWith(root+path.sep));res.setHeader('Content-Type',name.endsWith('.html')?'text/html':name.endsWith('.js')?'application/javascript':name.endsWith('.css')?'text/css':'application/octet-stream');res.end(await fs.readFile(file))}catch{res.writeHead(404);res.end('not found')}});
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const base='http://127.0.0.1:'+server.address().port;
 browser=await chromium.launch({channel:'msedge',headless:true});
 const context=await browser.newContext({viewport:{width:1440,height:1050},acceptDownloads:true}),page=await context.newPage(),errors=[],external=[];
 page.on('pageerror',e=>errors.push(e.message));context.on('request',r=>{if(/^https?:/.test(r.url())&&!r.url().startsWith(base))external.push(r.url())});
 await page.goto(base+'/imprint-fft-preview/');
 async function restore(data,name='synthetic-session.json'){await page.locator('#sessionFile').setInputFiles({name,mimeType:'application/json',buffer:Buffer.from(JSON.stringify(data))});await page.waitForFunction(()=>!!result&&!!topologyGraph)}
 await restore(saved);
 assert.equal(await page.locator('#topology').isChecked(),true);assert.equal(await page.locator('#mapBackground').inputValue(),'gray');
 assert.equal(await page.locator('#pendingTopology').isChecked(),true);assert.equal(await page.locator('#pureCanvas').isVisible(),true);assert.equal(await page.locator('#responseCanvas').isVisible(),true);
 const structure=await page.evaluate(()=>{
  const graph=topologyGraph,degree=Array(graph.vertices.length).fill(0),incident=Array.from({length:result.centers.length},()=>[]);
  graph.vertices.forEach((v,i)=>v.parents.forEach(cell=>incident[cell].push(i)));
  for(const edge of graph.edges){
   if(edge.vertices.length!==2||edge.vertices[0]===edge.vertices[1])throw Error('Invalid dual edge');
   for(const vertex of edge.vertices){degree[vertex]++;for(const cell of edge.cells)if(!graph.vertices[vertex].parents.includes(cell))throw Error('Edge not supported by both parent triples')}
  }
  const complete=incident.map((verts,cell)=>verts.length===6?cell:-1).filter(i=>i>=0);
  for(const cell of complete)if(graph.edges.filter(e=>e.cells.includes(cell)).length!==6)throw Error('Interior cell is not a six-edge honeycomb');
  const predictionError=Math.max(...graph.vertices.map((v,i)=>Math.hypot(v.point[0]-Number(records[i].pred_x),v.point[1]-Number(records[i].pred_y))));
  return {vertices:graph.vertices.length,edges:graph.edges.length,cells:result.centers.length,completeHexagons:complete.length,trivalentVertices:degree.filter(n=>n===3).length,boundaryPairs:graph.boundaryPairs,predictionError,supported:result.stage.filter(s=>s>0).length,pendingEdges:graph.edges.filter(e=>e.cells.every(i=>result.stage[i]===0)).length};
 });
 assert.ok(structure.edges>1000);assert.ok(structure.completeHexagons>300);assert.ok(structure.trivalentVertices>structure.vertices*.85);assert.ok(structure.predictionError<.001);
 const image=()=>page.locator('#defectCanvas').evaluate(c=>c.toDataURL());
 const full=await image();await page.screenshot({path:path.join(out,'01-topology-default.png'),fullPage:true});
 await page.locator('#topology').uncheck();const flagsOnly=await image();assert.notEqual(flagsOnly,full);
 await page.locator('#showFlags').uncheck();
 const grayscaleError=await page.locator('#defectCanvas').evaluate(c=>{const a=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let diff=0;for(let i=0;i<a.length;i+=4)diff=Math.max(diff,Math.abs(a[i]-a[i+1]),Math.abs(a[i+1]-a[i+2]));return diff});assert.ok(grayscaleError<=1,'No colored overlays may remain when topology and defects are hidden');
 await page.locator('#topology').check();await page.locator('#showFlags').check();
 await page.locator('#pendingTopology').uncheck();await page.locator('#topologyPass').selectOption('1');assert.equal(await page.locator('#legend .topology-stage').count(),1);const firstPass=await image();assert.notEqual(firstPass,full);
 await page.locator('#pendingTopology').check();assert.notEqual(await image(),firstPass);
 await page.locator('#pendingTopology').check();await page.locator('#topologyPass').selectOption('4');
 const centersOn=await image();await page.locator('#cellCenters').uncheck();assert.notEqual(await image(),centersOn);await page.locator('#cellCenters').check();
 const originalTables=await page.evaluate(()=>result.tables);assert.deepEqual(originalTables,saved.result.tables,'Presentation controls must not modify algorithm outputs');
 const backgroundProof=await page.evaluate(async()=>{
  const original=images.hd,c=new OffscreenCanvas(original.width,original.height),g=c.getContext('2d');g.fillStyle='rgb(220,60,20)';g.fillRect(0,0,c.width,c.height);
  const dummy=await createImageBitmap(c);images.hd=dummy;
  const get=mode=>{document.getElementById('mapBackground').value=mode;const p=new OffscreenCanvas(1,1),ctx=p.getContext('2d');ctx.scale(1/dummy.width,1/dummy.height);drawMapBackground(ctx,dummy);return [...ctx.getImageData(0,0,1,1).data].slice(0,3)};
  const gray=get('gray'),color=get('color');images.hd=original;dummy.close();document.getElementById('mapBackground').value='gray';renderOutputs();return {gray,color};
 });assert.ok(Math.max(...backgroundProof.gray)-Math.min(...backgroundProof.gray)<=1);assert.ok(backgroundProof.color[0]>backgroundProof.color[1]+100);
 async function download(id,name){const ready=page.waitForEvent('download');await page.locator('#'+id).click();const d=await ready;await d.saveAs(path.join(out,name));return {data:await fs.readFile(path.join(out,name)),name:d.suggestedFilename()}}
 const map=await download('downloadDefects','topology-defects.png'),size=await page.evaluate(()=>[defectImage().width,defectImage().height]);
 assert.equal(map.name,'FFT-topology-defects-private.png');assert.equal(map.data.readUInt32BE(16),size[0]);assert.equal(map.data.readUInt32BE(20),size[1]+2*Math.max(52,Math.ceil(size[0]*.035)));
 const report=String((await download('downloadReport','topology-report.html')).data);assert.ok(report.includes('蜂窝拓扑'));assert.ok((report.match(/data:image\/png;base64,/g)||[]).length>=4);
 await page.locator('#defectZoom').click();assert.equal(await page.locator('#zoomDialog').evaluate(d=>d.open),true);const scale=await page.evaluate(()=>zoomCamera.s);await page.locator('#zoomCanvas').hover();await page.mouse.wheel(0,-200);assert.ok(await page.evaluate(()=>zoomCamera.s)>scale);await page.locator('#closeZoom').click();
 await page.locator('#topologyPass').selectOption('2');await page.locator('#pendingTopology').check();await page.locator('#mapBackground').selectOption('color');
 const session=JSON.parse(String((await download('saveSession','topology-session.json')).data));assert.deepEqual(session.metadata.mapView,{topology:true,centers:true,flags:true,pending:true,outlines:false,pass:2,background:'color'});
 await page.reload();await restore(session);assert.equal(await page.locator('#topologyPass').inputValue(),'2');assert.equal(await page.locator('#pendingTopology').isChecked(),true);assert.equal(await page.locator('#mapBackground').inputValue(),'color');
 const legacy={...session};delete legacy.metadata;await page.reload();await restore(legacy);assert.equal(await page.locator('#topologyPass').inputValue(),'4');assert.equal(await page.locator('#mapBackground').inputValue(),'gray');
 const bad=JSON.parse(JSON.stringify(saved));const lines=bad.result.tables.JetAudit.replace(/^\ufeff/,'').split(/\r?\n/),header=lines[0].split(','),values=lines[1].split(',');values[header.indexOf('parents')]='999999/1/2';lines[1]=values.join(',');bad.result.tables.JetAudit=lines.join('\r\n');
 await page.locator('#sessionFile').setInputFiles({name:'bad-parent.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(bad))});await page.waitForFunction(()=>!document.getElementById('message').hidden);assert.deepEqual(await page.evaluate(()=>result.tables),saved.result.tables,'Invalid graph import must preserve the previous session');
 await page.setViewportSize({width:390,height:844});for(const lang of ['zh','en','ja']){await page.locator('#lang').selectOption(lang);assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'Mobile topology overflow: '+lang)}await page.locator('#lang').selectOption('zh');await page.screenshot({path:path.join(out,'02-topology-mobile.png'),fullPage:true});
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 const summary={status:'passed',fixture:'generated synthetic workflow session only',structure,stageFiltering:true,unresolvedToggle:true,centersToggle:true,defectToggle:true,grayscaleAndColor:true,rawTablesUnchanged:true,viewSettingsRestore:true,legacyRestore:true,invalidParentsRejected:true,PNG:{width:size[0],height:size[1]+2*Math.max(52,Math.ceil(size[0]*.035))},reportEmbedding:true,mobileLanguages:['zh','en','ja'],pageErrors:errors,externalRequests:external.length};
 await fs.writeFile(path.join(out,'summary.json'),JSON.stringify(summary,null,2));console.log(JSON.stringify(summary,null,2));
}
main().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{await browser?.close();server?.close()});
