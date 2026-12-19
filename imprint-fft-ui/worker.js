'use strict';
const base=new URL('./runtime/',self.location.href).href;
const steps=['prepare','signal_fft','lattice','review','reverse','jet'];
let py,codes;
async function initialize(){
 importScripts(base+'pyodide.js');
 py=await loadPyodide({indexURL:base});
 await py.loadPackage(['numpy','scipy','pillow']);
 codes=await Promise.all(steps.map(async name=>{const response=await fetch(name+'.py?v=capacity-4');if(!response.ok)throw Error(name);return response.text()}));
 py.runPython('import numpy,scipy,scipy.signal,PIL,gc');
}
const ready=initialize();
ready.then(()=>postMessage({ready:true})).catch(e=>postMessage({error:String(e)}));
const textFile=name=>py.FS.readFile(name,{encoding:'utf8'});
const imageBlob=name=>new Blob([py.FS.readFile(name+'.png')],{type:'image/png'});
async function run(data,diagnosticsOnly=false){
 const fs=py.FS;
 fs.writeFile('photo',new Uint8Array(await data.photo.arrayBuffer()));
 fs.writeFile('config',JSON.stringify(data.cfg));
 for(let i=0;i<(diagnosticsOnly?2:steps.length);i++){
  postMessage(diagnosticsOnly?{diagnosticStep:i}:{step:i});
  if(i===1){
   py.runPython('_fft_signal_scope={}\nexec('+JSON.stringify(codes[i])+',_fft_signal_scope)');
   let meta=null;
   try{
    py.runPython("import numpy as _fft_np,json as _fft_json\n_fft_np.save('_peak_values.npy',_fft_np.asarray(_fft_signal_scope['S'],dtype='float32'))\n_fft_json.dump({'width':int(_fft_signal_scope['S'].shape[1]),'height':int(_fft_signal_scope['S'].shape[0]),'peakMax':float(_fft_np.float32(_fft_signal_scope['S'].max()))},open('_signal_meta.json','w'))");
    meta=JSON.parse(textFile('_signal_meta.json'));
   }catch(e){postMessage({diagnosticError:String(e)})}
   finally{py.runPython("del _fft_signal_scope\ngc.collect()")}
   postMessage({signal:{wave:imageBlob('wave'),peak:imageBlob('peak')},meta,diagnosticOnly:diagnosticsOnly});
  }else{
   py.runPython('exec('+JSON.stringify(codes[i])+',{})\ngc.collect()');
   if(i===0){
    if(data.preview){postMessage({preview:imageBlob('plane')});return}
    if(!diagnosticsOnly)postMessage({rectified:imageBlob('plane')});
   }
  }
 }
 if(diagnosticsOnly)return;
 const tables={};
 for(const name of ['SecondPass','ThirdPass','FourthPass','JetAudit'])tables[name]=textFile(name+'.csv');
 postMessage({result:{...JSON.parse(textFile('marks')),tables},images:['plane','wave','peak'].map(imageBlob)});
}
function sampleSurfaces(points){
 if(!Array.isArray(points)||points.length!==2||points.some(p=>!Array.isArray(p)||p.length!==2||!p.every(Number.isFinite)))throw Error('Invalid sample points');
 py.FS.writeFile('_surface_request.json',JSON.stringify({points}));
 const json=py.runPython([
 'def _fft_surface_read():',
 ' import json,numpy as np',
 " request=json.load(open('_surface_request.json'));meta=json.load(open('_signal_meta.json'))",
 " wave=np.load('wave.npy');peak=np.load('_peak_values.npy');valid=np.load('valid.npy')",
 ' h,w=wave.shape;out=[];scale=meta["peakMax"] or 1.0',
 ' for point in request["points"]:',
 '  x=int(np.clip(round(point[0]),0,w-1));y=int(np.clip(round(point[1]),0,h-1))',
 '  x0,x1=max(0,x-40),min(w,x+41);y0,y1=max(0,y-40),min(h,y+41)',
 '  a=wave[y0:y1,x0:x1];b=peak[y0:y1,x0:x1]/scale',
 '  if not np.isfinite(a).all() or not np.isfinite(b).all():raise ValueError("Nonfinite diagnostic data")',
 '  out.append(dict(x=x,y=y,x0=x0,y0=y0,width=x1-x0,height=y1-y0,wave=a.ravel().tolist(),response=b.ravel().tolist(),validFraction=float(valid[y0:y1,x0:x1].mean())))',
 ' return json.dumps(dict(width=w,height=h,peakScale=meta["peakMax"],normalization="global_max",points=out),allow_nan=False)',
 '_fft_surface_read()'
 ].join('\n'));
 py.runPython('gc.collect()');return JSON.parse(json);
}
onmessage=async({data})=>{
 try{
  await ready;
  if(data.query==='surface'){
   if(data.photo)await run(data,true);
   postMessage({surface:sampleSurfaces(data.points),requestId:data.requestId});
  }else await run(data,!!data.diagnosticsOnly);
 }catch(e){
  try{py.runPython("globals().pop('_fft_signal_scope',None)\ngc.collect()")}catch{}
  postMessage(data.query==='surface'?{surfaceError:String(e),requestId:data.requestId}:{error:String(e)});
 }
};
