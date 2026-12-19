'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs/promises'),path=require('node:path'),http=require('node:http');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'../..'),out=path.join(root,'fft-capacity-validation');
let browser,server;
async function main(){
 await fs.mkdir(out,{recursive:true});
 const probe="const benchPost=self.postMessage.bind(self);self.postMessage=(d,...rest)=>{const heap=typeof py==='undefined'?0:(py?._module?.HEAP8?.byteLength||0);if(d.step!==undefined||d.diagnosticStep!==undefined||d.signal||d.surface||d.error||d.result)benchPost({metric:{step:d.step??d.diagnosticStep,error:d.error,heapBytes:heap,time:Date.now()}});if(d.result){benchPost({done:{sites:d.result.tables.JetAudit.trim().split(/\\r?\\n/).length-1,cells:d.result.stage.length,heapBytes:heap,tableBytes:Object.fromEntries(Object.entries(d.result.tables).map(([k,v])=>[k,v.length]))}})}else benchPost(d,...rest)};importScripts('worker.js?v=diagnostics-6');";
 server=http.createServer(async(req,res)=>{
  try{
   const p=decodeURIComponent(new URL(req.url,'http://local').pathname);
   if(p==='/capacity.html'){res.setHeader('Content-Type','text/html');res.end('<!doctype html><meta charset="utf-8"><title>Capacity validation</title>');return}
   if(p==='/imprint-fft-preview/probe-worker.js'){res.setHeader('Content-Type','application/javascript');res.end(probe);return}
   const file=path.resolve(root,'.'+p);assert.ok(file.startsWith(root+path.sep));
   res.setHeader('Content-Type',p.endsWith('.js')?'application/javascript':p.endsWith('.wasm')?'application/wasm':'application/octet-stream');res.setHeader('Cache-Control','no-store');res.end(await fs.readFile(file));
  }catch(e){res.writeHead(404);res.end(String(e))}
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const base='http://127.0.0.1:'+server.address().port;
 browser=await chromium.launch({channel:'msedge',headless:true});
 const context=await browser.newContext({viewport:{width:1280,height:900}}),page=await context.newPage();
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.exposeFunction('benchLog',data=>console.log(JSON.stringify(data)));
 await page.goto(base+'/capacity.html');
 const cases=[
  {name:'fft-32MP',source:[4284,5712],out:[8000,4000],full:false},
  {name:'full-17.89MP',source:[4270,4190],out:[4270,4190],full:true}
 ];
 const results=[];
 for(const test of cases.filter(c=>!process.env.FFT_CAPACITY_FFT_ONLY||!c.full)){
  console.log(JSON.stringify({stage:'starting',...test}));
  const result=await page.evaluate(async({base,test})=>{
   const c=document.createElement('canvas');[c.width,c.height]=test.source;const g=c.getContext('2d');g.fillStyle='#282828';g.fillRect(0,0,c.width,c.height);
   const p=23.56,bx=21,by=12,lim=Math.ceil((c.width+c.height)/p),cx=c.width/2,cy=c.height/2;
   g.fillStyle='#dcdcdc';
   for(let u=-lim;u<=lim;u++)for(let v=-lim;v<=lim;v++)for(const s of [-1,1]){
    const x=cx+(u+v+2*s/3)*bx,y=cy+(u-v)*by;
    if(x< -8||y< -8||x>c.width+8||y>c.height+8)continue;
    g.beginPath();g.arc(x,y,5.65,0,2*Math.PI);g.fill();
   }
   const photo=await new Promise(r=>c.toBlob(r,'image/png'));
   const cfg={version:1,size:test.source,out:test.out,matrix:[[(c.width-1)/(test.out[0]-1),0,0],[0,(c.height-1)/(test.out[1]-1),0],[0,0,1]]};
   return await new Promise((resolve,reject)=>{
    const w=new Worker(base+'/imprint-fft-preview/probe-worker.js'),started=Date.now(),metrics=[];
    const timeout=setTimeout(()=>{w.terminate();reject(Error('Capacity test timed out: '+test.name))},900000);
    const finish=value=>{clearTimeout(timeout);w.terminate();resolve({...value,name:test.name,source:test.source,out:test.out,elapsedSeconds:(Date.now()-started)/1000,metrics})};
    w.onerror=e=>{clearTimeout(timeout);w.terminate();reject(Error(e.message))};
    w.onmessage=({data:d})=>{
     if(d.metric){metrics.push(d.metric);window.benchLog({case:test.name,...d.metric})}
     if(d.error){clearTimeout(timeout);w.terminate();reject(Error(d.error))}
     if(d.signal&&!test.full)w.postMessage({query:'surface',requestId:1,points:[[test.out[0]/2,test.out[1]/2],[test.out[0]/2,test.out[1]*.7]]});
     if(d.surface&&!test.full){if(d.surface.points.length!==2||d.surface.points.some(p=>p.wave.length!==p.width*p.height||!p.wave.every(Number.isFinite)))reject(Error('Invalid numeric samples'));else finish({status:'passed',completed:['prepare','signal_fft','surface_samples'],observedHeapBytes:Math.max(...metrics.map(m=>m.heapBytes)),samplePoints:d.surface.points.length})}
     if(d.surfaceError){clearTimeout(timeout);w.terminate();reject(Error(d.surfaceError))}
     if(d.done)finish({status:'passed',completed:['prepare','signal_fft','lattice','review','reverse','jet'],...d.done});
    };
    w.postMessage({photo,cfg,diagnosticsOnly:!test.full});
   });
  },{base,test});
  if(test.full)assert.ok(result.sites>50000);
  results.push(result);await fs.writeFile(path.join(out,'capacity-summary.json'),JSON.stringify({status:'in_progress',cases:results},null,2));
  console.log(JSON.stringify({stage:'case_complete',...result}));
 }
 assert.deepEqual(errors,[]);
 await fs.writeFile(path.join(out,'capacity-summary.json'),JSON.stringify({status:'passed',fixture:'generated dense synthetic lattice; no real photos or annotations',limits:{maxSide:8192,maxPixels:32000000},cases:results,pageErrors:errors},null,2));
 console.log('Capacity validation passed');
}
main().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{await browser?.close();server?.close()});
