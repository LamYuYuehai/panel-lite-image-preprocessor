'use strict';
// Optional role suggestions only. No object, boundary, area or label authority.
(function(root){
  const MODEL_SHA='08e9e1ac25db1ffea3c82f63fa00ef33a500a90f3999b5423726aa4e9e82c8a7';
  const CHECKPOINT_SHA='9ec409c2397c5f8697833442018c080dfe4a7c4781fac3b86753c5a043f6e958';
  const CATALOG=Object.freeze({'jet-drain-res9-transfer':{"sha":"cb06557a5c18879e68301a56d3c2d0806c3cf1bcb56829bdfb13402be4d834f6","checkpoint":"20a98a3d438bba13c88e63659b9f09c726a6bcf9f18bb4e9318d7479e0cdbb08"},'jet-drain-manual2000':{sha:'50922774c0e862f58a95e73099cfb7cceb81b4df65755bdf1a6502fa0f48975e',checkpoint:'02b0fc5d880bf9b8d3d564bb408df9c73077181cfad837ae29aac16309dbe5f4'},'jet-drain-v3':{sha:MODEL_SHA,checkpoint:CHECKPOINT_SHA},'jet-drain-trained64':{sha:'ddcc82407813ed8816857088bc19948fa3d00162ffce403119afed0475a6fcb6',checkpoint:'278e577c522708115eb6f1323c8b74e129a9b7ae91546e78dcb1272829648736'}});
  async function digest(bytes){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('')}
  function validateManifest(m){
    const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
    if(m.schema_version!=='imprint-jet-drain-public-model-v1'||!CATALOG[m.model_id]||m.onnx_sha256!==CATALOG[m.model_id].sha||m.checkpoint_sha256!==CATALOG[m.model_id].checkpoint||
       m.weights!=='weights.onnx'||m.input_name!=='rgb'||!same(m.input_shape,[1,3,96,96])||m.input_dtype!=='float32'||m.input_layout!=='NCHW'||
       m.output_name!=='role_logits'||!same(m.output_shape,[1,2])||!same(m.class_names,['Jet','Drain'])||m.crop_size!==96||m.context_scale!==2.5||
       m.thresholds?.confidence!==.8||m.thresholds?.margin!==.2||m.probabilities_calibrated!==false||m.no_existence_or_geometry_authority!==true||m.independent_accuracy!==null)
      throw Error('Incompatible Jet/Drain classifier manifest');
    return m;
  }
  function prediction(logits,manifest){
    if(logits.length!==2||!Array.from(logits).every(Number.isFinite))throw Error('Non-finite or incompatible classifier output');
    const high=Math.max(...logits),ex=Array.from(logits,v=>Math.exp(v-high)),sum=ex[0]+ex[1],p=ex.map(v=>v/sum),index=p[1]>p[0]?1:0;
    const accepted=p[index]>=manifest.thresholds.confidence&&Math.abs(p[0]-p[1])>=manifest.thresholds.margin;
    return {physical_role:accepted?manifest.class_names[index]:'unknown',class_scores:{Jet:p[0],Drain:p[1]},confidence:p[index],
      confidence_role:'uncalibrated_classifier_score_not_existence',changes_geometry:false,reason:accepted?'uncalibrated_prediction':'abstained'};
  }
  async function create(options={}){
    const base=options.baseURL||new URL('./',root.location.href).href,fetcher=options.fetchImpl||fetch,modelId=options.modelId||'jet-drain-v3';if(!CATALOG[modelId])throw Error('Unknown classifier');
    const manifestResponse=await fetcher(new URL('models/'+modelId+'/manifest.json',base),{cache:'no-store'});
    if(!manifestResponse.ok)throw Error('Jet/Drain classifier manifest could not be loaded');
    const manifestBytes=new Uint8Array(await manifestResponse.arrayBuffer()),manifest=validateManifest(JSON.parse(new TextDecoder().decode(manifestBytes)));
    const response=await fetcher(new URL('models/'+modelId+'/'+manifest.weights,base),{cache:'no-store'});
    if(!response.ok)throw Error('Jet/Drain classifier weights could not be loaded');
    const bytes=new Uint8Array(await response.arrayBuffer());
    if(bytes.byteLength!==manifest.onnx_bytes||await digest(bytes)!==manifest.onnx_sha256)throw Error('Jet/Drain classifier weights SHA mismatch');
    let runtime;
    if(options.loadRuntime)runtime=await options.loadRuntime();
    else{if(!root.ort)root.importScripts(new URL('vendor/onnxruntime/ort.wasm.min.js',base).href);runtime=root.ort}
    runtime.env.wasm.wasmPaths=new URL('vendor/onnxruntime/',base).href;
    runtime.env.wasm.numThreads=1;runtime.env.wasm.proxy=false;
    if(runtime.env.versions?.web!==manifest.runtime.browser_runtime_version)throw Error('Classifier ONNX Runtime Web version mismatch');
    const session=await runtime.InferenceSession.create(bytes,{executionProviders:['wasm'],graphOptimizationLevel:'all'});
    if(!session.inputNames.includes(manifest.input_name)||!session.outputNames.includes(manifest.output_name))throw Error('Classifier ONNX input/output names mismatch');
    return {manifest,manifest_sha256:await digest(manifestBytes),runtime:{name:'onnxruntime-web',version:runtime.env.versions.web,execution_provider:'wasm',num_threads:1},async run(input){
      if(!(input instanceof Float32Array)||input.length!==3*96*96||!input.every(x=>Number.isFinite(x)&&x>=0&&x<=1))throw Error('Classifier input must be original RGB float32 NCHW /255');
      const result=await session.run({[manifest.input_name]:new runtime.Tensor('float32',input,manifest.input_shape)}),out=result[manifest.output_name];
      if(!out||JSON.stringify(out.dims)!==JSON.stringify(manifest.output_shape))throw Error('Classifier ONNX output shape mismatch');
      try{const answer=prediction(out.data,manifest);answer.logits=Array.from(out.data);return answer;}finally{for(const value of Object.values(result))value.dispose?.()}
    },async release(){await session.release()}};
  }
  const api=Object.freeze({create,validateManifest,prediction,MODEL_SHA,CHECKPOINT_SHA,CATALOG});
  root.ImprintRoleClassifier=api;if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(globalThis);
