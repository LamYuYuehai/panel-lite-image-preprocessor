'use strict';
// Only actual ONNX intermediate tensors are accepted. Display arithmetic is separate.
(function(root){
 const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 const math=root.ImprintExplanationMath||(typeof require==='function'?require('./explanation-math.js'):null);
 async function digest(bytes){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('')}
 function validate(m,pin){
  if(!math)throw Error('Explanation arithmetic is unavailable');
  if(!pin||m.schema_version!=='imprint-cnn-explanation-model-v1'||m.base_model_sha256!==pin.baseSHA||m.onnx_sha256!==pin.modelSHA||m.weights!=='explain.onnx'||!same(m.input_shape,[1,3,96,96])||m.input_name!=='rgb'||m.output_name!=='role_logits'||!same(m.class_names,['Jet','Drain'])||m.runtime_version!=='1.31.1'||m.probabilities_calibrated!==false||m.independent_accuracy!==null||m.explanation_only!==true||m.graph_operators_and_initializers_unchanged!==true||m.thresholds?.confidence!==.8||m.thresholds?.margin!==.2)throw Error('Explanation model contract mismatch');
  if(!Array.isArray(m.layers)||!m.layers.length||m.layers.length>32)throw Error('Explanation layer count is invalid');
  for(const layer of m.layers){math.shapeOf(layer.shape);if(typeof layer.convolution!=='string'||!layer.convolution||typeof layer.activation!=='string'||!layer.activation)throw Error('Explanation tensor names are missing')}
  const spatialShape=m.feature_tensor_shape||m.layers.at(-1).shape;
  const {channels,height,width}=math.shapeOf(spatialShape);
  if(![m.context_output,m.center_output,m.feature_output,m.feature_tensor_output||m.layers.at(-1).activation].every(v=>typeof v==='string'&&v)||!Array.isArray(m.center_slice)||m.center_slice.length!==4||!m.center_slice.every(Number.isInteger)||m.center_slice[0]<0||m.center_slice[2]<0||m.center_slice[1]>height||m.center_slice[3]>width||m.center_slice[1]<=m.center_slice[0]||m.center_slice[3]<=m.center_slice[2]||m.linear_weights?.length!==2||!m.linear_weights.every(w=>w.length===channels*2&&w.every(Number.isFinite))||m.linear_bias?.length!==2||!m.linear_bias.every(Number.isFinite))throw Error('Explanation head dimensions mismatch');
  return m;
 }
 function tensor(result,name,shape){const v=result[name];if(!v||!same(v.dims,shape)||!v.data.every(Number.isFinite))throw Error('Invalid explanation tensor '+name);return v.data}
 async function create(options){
  const {modelId,baseURL,pins}=options,pin=pins[modelId],get=options.fetchImpl||fetch;
  if(!pin)throw Error('Choose a published J/D model first');
  const read=async(name,expected)=>{const r=await get(new URL('models/'+modelId+'/'+name,baseURL),{cache:'no-store'});if(!r.ok)throw Error('Explanation resource unavailable');const b=new Uint8Array(await r.arrayBuffer());if(await digest(b)!==expected)throw Error('Explanation resource SHA mismatch');return b};
  const metadata=await read('explain-manifest.json',pin.manifestSHA),m=validate(JSON.parse(new TextDecoder().decode(metadata)),pin);
  const weights=await read(m.weights,pin.modelSHA);if(weights.byteLength!==m.onnx_bytes)throw Error('Explanation model length mismatch');
  const ort=await options.loadRuntime();ort.env.wasm.wasmPaths=new URL('vendor/onnxruntime/',baseURL).href;ort.env.wasm.numThreads=1;ort.env.wasm.proxy=false;
  if(ort.env.versions?.web!==m.runtime_version)throw Error('Explanation runtime version mismatch');
  const session=await ort.InferenceSession.create(weights,{executionProviders:['wasm'],graphOptimizationLevel:'all'});
  return {manifest:m,async explain(input){
   if(!(input instanceof Float32Array)||input.length!==27648||!input.every(v=>Number.isFinite(v)&&v>=0&&v<=1))throw Error('Explanation input must be source RGB NCHW /255');
   const started=performance.now(),out=await session.run({rgb:new ort.Tensor('float32',input,m.input_shape)});
   try{
    const layers=m.layers.map(v=>({layer:v.layer,shape:v.shape.slice(),kernel:v.kernel,stride:v.stride,padding:v.padding,activation_semantics:v.activation_semantics||'relu_after_convolution',learning_state:v.learning_state||null,residual_branch:v.residual_branch===true,label:v.label||null,conv:new Float32Array(tensor(out,v.convolution,v.shape)),activation:new Float32Array(tensor(out,v.activation,v.shape))}));
    const spatialShape=m.feature_tensor_shape||m.layers.at(-1).shape,channels=spatialShape[1];
    const logits=Array.from(tensor(out,m.output_name,[1,2])),context=Array.from(tensor(out,m.context_output,[1,channels,1,1])),center=Array.from(tensor(out,m.center_output,[1,channels,1,1])),features=Array.from(tensor(out,m.feature_output,[1,channels*2]));
    if(!same(features,context.concat(center)))throw Error('Explanation pooling order mismatch');
    const contributions=m.linear_weights.map(w=>w.map((v,j)=>v*features[j])),parts=contributions.map((v,i)=>({context:v.slice(0,channels).reduce((a,b)=>a+b,0),center:v.slice(channels).reduce((a,b)=>a+b,0),bias:m.linear_bias[i]}));
    const reconstructed=parts.map(p=>p.context+p.center+p.bias);
    if(reconstructed.some((v,i)=>Math.abs(v-logits[i])>1e-4*Math.max(1,Math.abs(logits[i]))))throw Error('Explanation head does not reconstruct actual logits');
    const spatial=math.spatialContributions(tensor(out,m.feature_tensor_output||m.layers.at(-1).activation,spatialShape),spatialShape,m.center_slice,m.linear_weights,m.linear_bias,logits);
    const prediction=root.ImprintRoleClassifier.prediction(logits,m);
    return {schema_version:'imprint-cnn-explanation-v1',model_id:modelId,base_model_sha256:pin.baseSHA,explain_model_sha256:pin.modelSHA,architecture:m.architecture,model_status:m.model_status||m.training_state||m.training_status||null,layers,context,center,contributions,parts,logits,reconstructed_logits:reconstructed,spatial_contributions:spatial,feature_tensor_shape:spatialShape.slice(),center_slice:m.center_slice.slice(),input_shape:m.input_shape.slice(),...prediction,thresholds:m.thresholds,margin:Math.abs(prediction.class_scores.Jet-prediction.class_scores.Drain),probabilities_calibrated:false,explanation_only:true,inference_ms:performance.now()-started};
   }finally{for(const v of Object.values(out))v.dispose?.()}
  },async release(){await session.release()}};
 }
 const api=Object.freeze({create,validate});root.ImprintCNNKernel=api;if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(globalThis);
