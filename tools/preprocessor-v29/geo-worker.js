importScripts('vendor/pyodide/pyodide.js');
let ready;
async function init(){
 const py=await loadPyodide({indexURL:new URL('vendor/pyodide/',location.href).href});
 await py.loadPackage(['numpy','scipy','opencv-python','pillow']);
 for(const n of ['geometry','classifier_preprocess']){
  const f=await fetch('python/'+n+'.py');if(!f.ok)throw Error(n);
  py.FS.writeFile('/'+n+'.py',await f.text())
 }
 await py.runPythonAsync("import sys;sys.path.insert(0,'/');from geometry import *");
 return py
}
onmessage=async({data:d})=>{
 try{
 const py=await(ready??=init());py.globals.set('pixels',d.pixels);py.globals.set('req',JSON.stringify(d.req));
 let a=JSON.parse(await py.runPythonAsync(`
req=json.loads(req)
im=np.frombuffer(bytes(pixels),np.uint8).reshape(req['h'],req['w'],4)[:,:,:3].copy()
del pixels
result=analyze(im,req['polys'],req['cfg'],req['stage'])
json.dumps(result,default=lambda v:v.item(),allow_nan=False)
`));
 if(d.cnn){
 try{
 importScripts('vendor/onnxruntime/ort.wasm.min.js');
 ort.env.wasm.numThreads=1;ort.env.wasm.wasmPaths=new URL('vendor/onnxruntime/',location.href).href;
 let info=await (await fetch('lab_models/scores.json')).json(),buf=await(await fetch('lab_models/D1.onnx')).arrayBuffer();
 let hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',buf)),v=>v.toString(16).padStart(2,'0')).join('');
 if(hash!==info.D1.sha)throw Error('SHA256');
 let session=await ort.InferenceSession.create(buf,{executionProviders:['wasm']});
 py.runPython("obs=observations(req['polys']);inputs=cnn_inputs(im,obs,req['cfg'].get('radii') or (6,4))");
 let ids=JSON.parse(py.runPython("json.dumps([a['id'] for a in obs])")),pred=new Map();
 for(const id of ids){
  let raw=py.runPython('next(inputs,None)');
  if(!raw)break;
  let v=raw.getBuffer('f32'),x=new Float32Array(v.data);v.release();raw.destroy();
  let y=(await session.run({input:new ort.Tensor('float32',x,[1,5,96,96])})).role.data;
  if(!y.every(Number.isFinite))throw Error('NaN');
  pred.set(id,y[0]>y[1]?'Jet':'Drain')
 }
 for(const s of a.sites)s.cnn=pred.get(s.observation_id)||null;
 a.model_hash=hash;await session.release()
 }catch(e){a.cnn_error=String(e)}
 }
 postMessage({a})
 }catch(e){postMessage({error:String(e)})}
}
