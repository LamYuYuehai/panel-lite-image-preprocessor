'use strict';
importScripts('./segmentation-core.js');
const C=ImprintSegmentationCore;
let session=null,manifest=null,last=null,loadedHash=null;
async function digest(bytes){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('')}
function reply(id,type,extra={}){self.postMessage({id,type,...extra})}
function tensor(out,name,shape){const a=out[name];if(!a||JSON.stringify(a.dims)!==JSON.stringify(shape)||a.type!=='float32')throw Error('Unexpected segmentation tensor '+name);return a.data}
function serialCandidates(c){return {...c,labels:new Uint32Array(c.labels)}}
self.onmessage=async({data})=>{
 const {id,type}=data;
 try{
  if(type==='load'){
   C.validateManifest(data.manifest);const bytes=new Uint8Array(data.bytes);
   if(bytes.length!==data.manifest.onnx_bytes||await digest(bytes)!==data.manifest.onnx_sha256)throw Error('Segmentation ONNX byte count/SHA-256 mismatch');
   if(!self.ort)importScripts('./vendor/onnxruntime/ort.wasm.min.js');
   ort.env.wasm.wasmPaths=new URL('./vendor/onnxruntime/',self.location.href).href;ort.env.wasm.numThreads=1;ort.env.wasm.proxy=false;
   if(session)await session.release();session=null;last=null;manifest=null;
   const candidate=await ort.InferenceSession.create(bytes,{executionProviders:['wasm'],graphOptimizationLevel:'all'});
   if(candidate.inputNames.length!==1||candidate.inputNames[0]!=='rgb'||!C.HEADS.every(h=>candidate.outputNames.includes(data.manifest.outputs[h]))){await candidate.release();throw Error('ONNX graph input/output names mismatch')}
   session=candidate;manifest=data.manifest;loadedHash=manifest.onnx_sha256;reply(id,'loaded',{model_id:manifest.model_id,weights_sha256:loadedHash,runtime:ort.env.versions?.web});return;
  }
  if(type==='run'){
   if(!session||!manifest)throw Error('Import a trained segmentation model first');
   const {width,height,options}=data,rgb=new Uint8Array(data.rgb),n=width*height,t=manifest.tile_size;
   if(!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1||n>C.MAX_PIXELS||rgb.length!==n*3)throw Error('Invalid native-resolution RGB input');
   const xs=C.starts(width,t,manifest.overlap),ys=C.starts(height,t,manifest.overlap),weights=C.blendWeights(t),sums=C.HEADS.map(()=>new Float32Array(n)),weightSum=new Float32Array(n);
   const started=performance.now();let done=0;
   for(const y of ys)for(const x of xs){
    const input=new ort.Tensor('float32',C.tileRGB(rgb,width,height,x,y,t),manifest.input_shape);let out;
    try{out=await session.run({rgb:input});C.accumulate(sums,weightSum,C.HEADS.map(h=>tensor(out,manifest.outputs[h],[1,1,t,t])),width,height,x,y,t,weights)}finally{input.dispose?.();if(out)for(const a of Object.values(out))a.dispose?.()}
    done++;reply(id,'progress',{done,total:xs.length*ys.length});
   }
   const maps=C.finish(sums,weightSum),result=C.candidates(maps,width,height,options);
   last={width,height,maps,result,weights_sha256:loadedHash,tile_count:done,inference_ms:performance.now()-started};
   const transferred=maps.map(a=>new Float32Array(a));const labels=new Uint32Array(result.labels);
   self.postMessage({id,type:'result',width,height,maps:transferred,result:{...result,labels},weights_sha256:loadedHash,tile_count:done,inference_ms:last.inference_ms},[...transferred.map(a=>a.buffer),labels.buffer]);return;
  }
  if(type==='rebuild'){
   if(!last)throw Error('Run segmentation first');
   last.result=C.candidates(last.maps,last.width,last.height,data.options);reply(id,'rebuilt',{result:serialCandidates(last.result),weights_sha256:last.weights_sha256});return;
  }
  if(type==='release'){if(session)await session.release();session=null;manifest=null;last=null;reply(id,'released');return}
  throw Error('Unknown segmentation operation');
 }catch(error){reply(id,'error',{message:String(error?.message||error)})}
};
