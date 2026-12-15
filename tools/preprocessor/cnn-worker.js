'use strict';
// Dedicated, disposable Worker. Never runs on pan/zoom and never edits Classic.
importScripts('./neural-class.js?release=v25-manual-model-20261216-1','./explain-model-pins.js?release=v25-manual-model-20261216-1','./cnn-kernel.js?release=v25-manual-model-20261216-1');
let loaded=null,modelId=null,queue=Promise.resolve();
async function handle(data){
 try{
  if(!ImprintExplainPins[data.modelId])throw Error('Choose a published classifier');
  if(loaded&&modelId!==data.modelId){await loaded.release();loaded=null}
  if(!loaded){if(!self.ort)importScripts('./vendor/onnxruntime/ort.wasm.min.js');loaded=await ImprintCNNKernel.create({modelId:data.modelId,baseURL:new URL('./',self.location.href).href,pins:ImprintExplainPins,loadRuntime:async()=>self.ort});modelId=data.modelId}
  const result=await loaded.explain(new Float32Array(data.input));
  self.postMessage({id:data.id,ok:true,key:data.key,result},result.layers.flatMap(v=>[v.conv.buffer,v.activation.buffer]));
 }catch(e){self.postMessage({id:data.id,ok:false,key:data.key,error:String(e.message||e)})}
}
self.onmessage=({data})=>{queue=queue.then(()=>handle(data)).catch(e=>console.error(e))};
