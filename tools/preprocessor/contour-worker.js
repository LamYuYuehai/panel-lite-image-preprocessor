'use strict';
// Scientific computation and authoritative geometry remain in Python/WASM.
let py,ready,current,currentMissing,actualVersions,originalEncoded,classifierReady;
let resultRevision=0;
const SPATIAL_PINS={"spatial_review.py": "4c4474692d629adbd2f4e851819fb01ad5afe105b4f684e316d425ca6584b9ff", "browser_review_bridge.py": "477a4de917e0608c437d047a411f703871f7d12b7b7e978cb2b0cca5d56afa88"};
const CORE_VERSION='v2-python-1.4.5',moduleHashes={};
const EXPECTED_MODULE_VERSIONS=Object.freeze({pipeline:'image-preprocessor-v2-python-1.4.5',joint_dark_ring:'joint-dark-ring-production-1.0.0',photo_body_candidates:'native-photo-bodies-1.4.3'});
function progress(stage,percent,current=0,total=0){self.postMessage({type:'progress',stage,percent,current,total})}
async function sha256(bytes){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('')}
function jpegExifOrientation(bytes){
  // Metadata only. The pinned JPEG decoder performs the pixel orientation.
  try{
    if(bytes[0]!==255||bytes[1]!==216)return null;
    const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);let offset=2;
    while(offset+4<=bytes.length){
      if(bytes[offset]!==255)break;while(bytes[offset]===255)offset++;
      const marker=bytes[offset++];if(marker===217||marker===218)break;if(marker===1||(marker>=208&&marker<=215))continue;
      const length=view.getUint16(offset,false),end=offset+length,start=offset+2;if(length<2||end>bytes.length)break;
      if(marker===225&&length>=16&&[69,120,105,102,0,0].every((v,i)=>bytes[start+i]===v)){
        const tiff=start+6,order=view.getUint16(tiff,false),little=order===0x4949;
        if((little||order===0x4d4d)&&view.getUint16(tiff+2,little)===42){
          const table=tiff+view.getUint32(tiff+4,little);if(table+2>end)break;const count=view.getUint16(table,little);
          for(let i=0;i<count;i++){const entry=table+2+i*12;if(entry+12>end)break;if(view.getUint16(entry,little)===274&&view.getUint16(entry+2,little)===3&&view.getUint32(entry+4,little)===1){const value=view.getUint16(entry+8,little);return value>=1&&value<=8?value:null}}
        }
      }
      offset=end;
    }
  }catch(_){/* Incomplete/unsupported metadata stays unknown. */}
  return null;
}
async function initialize(){
  if(ready)return ready;
  ready=(async()=>{
    progress('runtime',0);
    const base=new URL('./vendor/pyodide/',self.location.href).href;
    importScripts(base+'pyodide.js');
    py=await loadPyodide({indexURL:base,stdout:()=>{},stderr:message=>self.postMessage({type:'diagnostic',message})});
    progress('packages',2);await py.loadPackage(['numpy','scipy','opencv-python','shapely']);
    const modules=['adaptive_outer_trace.py','dark_ring_trace.py','joint_dark_ring.py','ownership.py','geometry_authority.py','instance_identity.py','photo_body_candidates.py','center_candidates.py','boundary_evidence.py','fitting_flow.py','quality_tools.py','pipeline.py'];
    for(const file of modules){
      const response=await fetch(new URL('./python/'+file+'?v='+CORE_VERSION,self.location.href),{cache:'no-store'});
      if(!response.ok)throw Error('Python module could not be loaded: '+file);
      const bytes=new Uint8Array(await response.arrayBuffer());moduleHashes[file]=await sha256(bytes);py.FS.writeFile('/'+file,bytes);
    }
    actualVersions=JSON.parse(await py.runPythonAsync(`
import sys,json
sys.path.insert(0,'/')
import pipeline as _runtime_core,joint_dark_ring as _runtime_joint,photo_body_candidates as _runtime_body
json.dumps({'pipeline':getattr(_runtime_core,'VERSION',None),'joint_dark_ring':getattr(_runtime_joint,'VERSION',None),'photo_body_candidates':getattr(_runtime_body,'VERSION',None)})
`));
    for(const [name,expected] of Object.entries(EXPECTED_MODULE_VERSIONS)){
      if(actualVersions[name]!==expected){const error=Error(`Mixed scientific-module deployment: ${name} expected ${expected}, loaded ${actualVersions[name]}. Reload the complete updated application; processing was not started.`);error.errorKind='module-version-mismatch';throw error}
    }
    py.globals.set('actual_versions_json',JSON.stringify(actualVersions));
    py.globals.set('notify_js',progress);py.globals.set('module_hashes_json',JSON.stringify(moduleHashes));
    await py.runPythonAsync(`
import sys,json,copy,hashlib,io,numpy as np,cv2,scipy,shapely
sys.path.insert(0,'/')
from pipeline import process_bytes,process_rgb,encode_png,recover_visible_candidates
from quality_tools import find_missing
def notify(stage,percent,current=0,total=0):
    notify_js(stage,percent,current,total)
def json_value(value):
    if isinstance(value,np.ndarray):return value.tolist()
    if isinstance(value,np.generic):return value.item()
    raise TypeError('Unsupported metadata type: '+type(value).__name__)
def json_text(value):return json.dumps(value,allow_nan=False,default=json_value,separators=(',',':'))
def runtime_info():return {'python':sys.version.split()[0],'numpy':np.__version__,'scipy':scipy.__version__,'opencv':cv2.__version__,'shapely':shapely.__version__,'pyodide':'0.29.1','moduleVersions':json.loads(actual_versions_json)}
def pack_result(authoritative):
    # Pack copies only. Recovery and identity matching retain complete final
    # polygons in Python, never a popped/packed model.
    global source_vertices,rectified_vertices
    out={**authoritative,'contours':[]};source=[];rectified=[];offset=0
    for c in authoritative['contours']:
        a=np.asarray(c['contourPoints'],np.float64);b=np.asarray(c['rectifiedPoints'],np.float64)
        if a.shape!=b.shape or a.ndim!=2 or a.shape[1]!=2:raise ValueError('Mismatched authoritative polygon coordinate buffers')
        source.append(a);rectified.append(b)
        packed={k:v for k,v in c.items() if k not in ('contourPoints','rectifiedPoints')}
        packed['vertexOffset']=offset;packed['vertexCount']=len(a);offset+=len(a);out['contours'].append(packed)
    source_vertices=np.concatenate(source,axis=0) if source else np.empty((0,2),np.float64)
    rectified_vertices=np.concatenate(rectified,axis=0) if rectified else np.empty((0,2),np.float64)
    out['runtime']=runtime_info()
    return json_text(out)
def debug_files():
    manifest={'schema':'image-preprocessor-debug-1.2','version':result['version'],'coordinateSystem':result['coordinateSystem'],
        'sourceWidth':result['sourceWidth'],'sourceHeight':result['sourceHeight'],'width':result['width'],'height':result['height'],
        'sourceFileSHA256':result.get('sourceFileSHA256'),'sourcePixelSHA256':result['sourcePixelSHA256'],
        'sourceOrientation':result.get('sourceOrientation'),
        'rectifiedPixelSHA256':result['rectifiedPixelSHA256'],'roiCorners':result['roiCorners'],
        'homography':result['homography'],'inverseHomography':result['inverseHomography'],'parameters':result['parameters'],
        'moduleHashes':result['moduleHashes'],'actualModuleVersions':result['actualModuleVersions'],'runtime':runtime_info(),
        'label_to_instance':result.get('label_to_instance',{}),
        'analysisRasterScale':result.get('analysisRasterScale',result.get('parameters',{}).get('analysisRasterScale')),
        'rasterAudit':result.get('diagnostics',{}).get('rasterAudit'),
        'analysisPixelCenterMapping':'rectified q=(analysis_index+0.5)/analysisRasterScale-0.5; then inverseHomography for source coordinates',
        'stages':{}}
    files=[]
    for name,array in stages.items():
        if not isinstance(array,np.ndarray):continue
        if not name.replace('_','').isalnum():raise ValueError('Invalid diagnostic stage name')
        if array.dtype==np.uint8 and array.ndim in (2,3):filename='stages/'+name+'.png';encoded=encode_png(array)
        else:
            # uint32 instance IDs and float stages must never pass through PNG.
            filename='stages/'+name+'.npy';stream=io.BytesIO();np.save(stream,array,allow_pickle=False);encoded=stream.getvalue()
        manifest['stages'][name]={'file':filename,'dtype':array.dtype.str,'shape':list(array.shape)}
        files.append({'name':filename,'data':encoded})
    files.append({'name':'geometry.json','data':json_text(result).encode('utf-8')})
    files.append({'name':'manifest.json','data':json_text(manifest).encode('utf-8')})
    return files
`);
  })().catch(error=>{ready=null;throw error});return ready;
}
function copyPythonBytes(name){const proxy=py.globals.get(name);try{return new Uint8Array(proxy.toJs()).slice()}finally{proxy.destroy?.()}}
async function publish(id){
  const text=await py.runPythonAsync(`
result['moduleHashes']=json.loads(module_hashes_json)
result['actualModuleVersions']=json.loads(actual_versions_json)
result['sourceFileSHA256']=globals().get('source_file_hash',result.get('sourceFileSHA256'))
result.setdefault('sourceOrientation',json.loads(source_orientation_json))
result['rectifiedPixelSHA256']=hashlib.sha256(np.asarray(stages['rectified'],np.uint8).tobytes()).hexdigest()
packed=pack_result(result)
encoded_gray=encode_png(stages['grayscale'])
encoded_binary=encode_png(stages['candidate_binary'] if 'candidate_binary' in stages else stages['binary'])
packed
`);
  resultRevision++;
  const model=JSON.parse(text),a=py.globals.get('source_vertices'),b=py.globals.get('rectified_vertices');let sourcePoints,rectifiedPoints;
  try{const av=a.getBuffer('f64'),bv=b.getBuffer('f64');try{sourcePoints=av.data.slice();rectifiedPoints=bv.data.slice()}finally{av.release();bv.release()}}finally{a.destroy();b.destroy()}
  const gray=copyPythonBytes('encoded_gray'),binary=copyPythonBytes('encoded_binary');current=model;currentMissing=null;
  self.postMessage({id,ok:true,result:model,resultRevision,sourcePoints:sourcePoints.buffer,rectifiedPoints:rectifiedPoints.buffer,grayscale:gray.buffer,binary:binary.buffer},[sourcePoints.buffer,rectifiedPoints.buffer,gray.buffer,binary.buffer]);
  await py.runPythonAsync('del packed,encoded_gray,encoded_binary');
}
const AUTO_ANALYSIS_SHA='9c10b49ec94593a44b74463b553414ee282b124019f3fa595face32919f7ffd8';
let autoHelper=null,cropHelper=null;
const explanationCrops=new Map();
async function autoInitialize(){
 if(!autoHelper)autoHelper=(async()=>{
  const response=await fetch(new URL('./python/auto_analysis.py',self.location.href),{cache:'no-store'});
  if(!response.ok)throw Error('Automatic preset module unavailable');
  const bytes=new Uint8Array(await response.arrayBuffer());if(await sha256(bytes)!==AUTO_ANALYSIS_SHA)throw Error('Automatic preset module SHA mismatch');
  py.FS.writeFile('/auto_analysis.py',bytes);await py.runPythonAsync('import auto_analysis as _automatic_analysis');
 })().catch(e=>{autoHelper=null;throw e});await autoHelper;
}
async function cropInitialize(){
 if(!cropHelper)cropHelper=(async()=>{
  if(classifierReady){const c=await classifierReady;return c.helperSHA}
  await py.loadPackage('pillow');
  const response=await fetch(new URL('./python/classifier_preprocess.py?v='+CORE_VERSION,self.location.href),{cache:'no-store'});
  if(!response.ok)throw Error('Original crop helper unavailable');
  const bytes=new Uint8Array(await response.arrayBuffer());if(await sha256(bytes)!=='51ef9a4d99fb864401e0cef173f0966a68c30f58b582ae2062bf1a2273bc2428')throw Error('Original crop helper SHA mismatch');
  py.FS.writeFile('/classifier_preprocess.py',bytes);await py.runPythonAsync('import classifier_preprocess as _class_crops');return await sha256(bytes);
 })().catch(e=>{cropHelper=null;throw e});await cropHelper;
}
async function explainCrop(data){
 if(!current||!originalEncoded||data.sourcePixelSHA256!==current.sourcePixelSHA256||data.resultRevision!==resultRevision||typeof data.instanceId!=='string')throw Error('CNN crop belongs to another source/result');
 if(!self.ImprintRoleClassifier)importScripts('./neural-class.js?release=v26-neural-candidates-20261217');
 const modelPin=ImprintRoleClassifier.CATALOG[data.modelId];if(!modelPin)throw Error('Unknown CNN model');
 const cropKey=resultRevision+':'+data.instanceId;let item=explanationCrops.get(cropKey),cacheHit=!!item;
 if(!item){
  await cropInitialize();if(await sha256(originalEncoded)!==current.sourceFileSHA256)throw Error('CNN encoded-source SHA mismatch');
  const raw=originalEncoded,jpeg=raw[0]===255&&raw[1]===216;
  if(jpeg){const {decodeJpeg}=await import('./jpeg-source.js?v='+CORE_VERSION);const q=await decodeJpeg(raw.buffer);py.globals.set('explain_rgb_bytes',q.rgb);py.globals.set('explain_w',q.width);py.globals.set('explain_h',q.height)}else py.globals.set('explain_encoded',raw);
  py.globals.set('explain_jpeg',jpeg);py.globals.set('explain_id',data.instanceId);
  try{
   const crop=JSON.parse(await py.runPythonAsync(`
if explain_jpeg:
    _explain_rgb=np.frombuffer(bytes(explain_rgb_bytes),np.uint8).reshape((explain_h,explain_w,3))
else:
    _explain_decoded=cv2.imdecode(np.frombuffer(bytes(explain_encoded),np.uint8),cv2.IMREAD_COLOR)
    if _explain_decoded is None:raise ValueError('Original RGB decoding failed')
    _explain_rgb=cv2.cvtColor(_explain_decoded,cv2.COLOR_BGR2RGB)
_class_crops.verify_source(_explain_rgb,result)
_explain_job=_class_crops.classifier_jobs(result,[explain_id],2.5)[0]
if not _explain_job['box']:raise ValueError('No valid original crop for this contour')
_explain_input,_explain_meta=_class_crops.classifier_tensor(_explain_rgb,_explain_job['box'],96)
_explain_preview=np.rint(_explain_input[0].transpose(1,2,0)*255).astype(np.uint8).tobytes()
json_text(_explain_meta)
`));
   const proxy=py.globals.get('_explain_input');let input;try{const v=proxy.getBuffer('f32');try{input=v.data.slice()}finally{v.release()}}finally{proxy.destroy()}
   item={input,rgb:copyPythonBytes('_explain_preview'),crop};explanationCrops.set(cropKey,item);while(explanationCrops.size>4)explanationCrops.delete(explanationCrops.keys().next().value);
  }finally{await py.runPythonAsync("for _k in ('explain_rgb_bytes','explain_encoded','_explain_rgb','_explain_decoded','_explain_job','_explain_input','_explain_meta','_explain_preview'):globals().pop(_k,None)")}
 }
 const input=item.input.slice(),rgb=item.rgb.slice();
 self.postMessage({id:data.id,ok:true,instanceId:data.instanceId,modelId:data.modelId,modelSHA256:modelPin.sha,resultRevision,sourcePixelSHA256:current.sourcePixelSHA256,crop:item.crop,cropCacheHit:cacheHit,input:input.buffer,rgb:rgb.buffer},[input.buffer,rgb.buffer]);
}
let classifierModelId=null;
async function initializeClassifier(modelId='jet-drain-v3'){
  if(classifierReady&&classifierModelId===modelId)return classifierReady;
  if(classifierReady){const previous=await classifierReady;await previous.release();classifierReady=null;}
  classifierModelId=modelId;
  classifierReady=(async()=>{
    progress('classifier_runtime',0);await py.loadPackage('pillow');
    const response=await fetch(new URL('./python/classifier_preprocess.py?v='+CORE_VERSION,self.location.href),{cache:'no-store'});
    if(!response.ok)throw Error('Classifier source-crop helper could not be loaded');
    const bytes=new Uint8Array(await response.arrayBuffer()),helperSHA=await sha256(bytes);
    if(helperSHA!=='51ef9a4d99fb864401e0cef173f0966a68c30f58b582ae2062bf1a2273bc2428')throw Error('Classifier crop-helper SHA mismatch');
    py.FS.writeFile('/classifier_preprocess.py',bytes);
    await py.runPythonAsync('import classifier_preprocess as _class_crops');
    importScripts(new URL('./neural-class.js?release=v26-neural-candidates-20261217',self.location.href).href);
    const runtime=await ImprintRoleClassifier.create({modelId});runtime.helperSHA=helperSHA;return runtime;
  })().catch(error=>{classifierReady=null;throw error});return classifierReady;
}
async function classify(data){
  if(!current||!originalEncoded)throw Error('Process an original image before classifying');
  if(data.sourcePixelSHA256!==current.sourcePixelSHA256)throw Error('Classifier request source RGB SHA mismatch');
  if(data.resultRevision!=null&&data.resultRevision!==resultRevision)throw Error('Classifier request belongs to an older geometry result');
  if(data.instanceIds!=null&&(!Array.isArray(data.instanceIds)||!data.instanceIds.every(x=>typeof x==='string')))throw Error('Classifier instanceIds must be stable ID strings');
  const runtime=await initializeClassifier(data.modelId||'jet-drain-v3'),manifest=runtime.manifest,raw=originalEncoded;
  if(await sha256(raw)!==current.sourceFileSHA256)throw Error('Classifier original encoded-source SHA mismatch');
  const jpeg=raw[0]===255&&raw[1]===216;
  if(jpeg){const {decodeJpeg}=await import('./jpeg-source.js?v='+CORE_VERSION);const decoded=await decodeJpeg(raw.buffer);py.globals.set('class_source_bytes',decoded.rgb);py.globals.set('class_source_width',decoded.width);py.globals.set('class_source_height',decoded.height)}
  else py.globals.set('class_encoded_bytes',raw);
  py.globals.set('class_source_jpeg',jpeg);py.globals.set('class_ids_json',JSON.stringify(data.instanceIds??null));
  let jobs;
  try{
    jobs=JSON.parse(await py.runPythonAsync(`
if class_source_jpeg:
    _class_rgb=np.frombuffer(bytes(class_source_bytes),np.uint8).reshape((class_source_height,class_source_width,3))
    del class_source_bytes
else:
    _class_decoded=cv2.imdecode(np.frombuffer(bytes(class_encoded_bytes),np.uint8),cv2.IMREAD_COLOR)
    if _class_decoded is None:raise ValueError('Classifier original image decoding failed')
    _class_rgb=cv2.cvtColor(_class_decoded,cv2.COLOR_BGR2RGB)
    del class_encoded_bytes,_class_decoded
_class_crops.verify_source(_class_rgb,result)
json_text(_class_crops.classifier_jobs(result,json.loads(class_ids_json),2.5))
`));
    const predictions=[];
    for(let i=0;i<jobs.length;i++){
      const job=jobs[i];let pred={instance_id:job.instance_id,physical_role:'unknown',class_scores:null,confidence:null,confidence_role:'uncalibrated_classifier_score_not_existence',changes_geometry:false,reason:job.reason};
      if(job.box){
        py.globals.set('class_box_json',JSON.stringify(job.box));
        const crop=JSON.parse(await py.runPythonAsync('_class_input,_class_crop=_class_crops.classifier_tensor(_class_rgb,json.loads(class_box_json),96)\njson_text(_class_crop)'));
        const proxy=py.globals.get('_class_input');let input;
        try{const view=proxy.getBuffer('f32');try{input=view.data.slice()}finally{view.release()}}finally{proxy.destroy()}
        pred={instance_id:job.instance_id,...await runtime.run(input),crop};
      }
      predictions.push(pred);if(i%8===0||i+1===jobs.length)progress('classifier',100*(i+1)/Math.max(1,jobs.length),i+1,jobs.length);
    }
    const report={schema_version:'imprint-physical-role-predictions-v1',model_id:manifest.model_id,
      source_pixel_sha256:current.sourcePixelSHA256,source_encoded_sha256:current.sourceFileSHA256,
      result_revision:resultRevision,onnx_sha256:manifest.onnx_sha256,checkpoint_sha256:manifest.checkpoint_sha256,
      model_manifest_sha256:runtime.manifest_sha256,preprocess_sha256:runtime.helperSHA,runtime:runtime.runtime,
      class_names:['unknown',...manifest.class_names],training_policy:manifest.training_policy,training_scope:manifest.training_scope,
      probabilities_calibrated:false,predictions,independent_metrics:null,classification_never_confirms_presence_or_outer:true};
    py.globals.set('classification_json',JSON.stringify(report));
    await py.runPythonAsync('_class_crops.attach_predictions(result,json.loads(classification_json))');
    current.classification=report;self.postMessage({id:data.id,ok:true,classification:report,resultRevision});
  }finally{
    await py.runPythonAsync("for _class_key in ('_class_rgb','_class_input','_class_crop','class_source_bytes','class_encoded_bytes','classification_json'):\n    globals().pop(_class_key,None)");
  }
}
let spatialReady=null;
async function spatialReview(data){
 if(!current||!originalEncoded||data.resultRevision!==resultRevision||data.binding?.source_pixel_sha256!==current.sourcePixelSHA256)throw Error('Spatial review belongs to another result');
 if(!spatialReady)spatialReady=(async()=>{for(const [name,pin] of Object.entries(SPATIAL_PINS)){const r=await fetch(new URL('./python/'+name,self.location.href),{cache:'no-store'});if(!r.ok)throw Error('Spatial module not found');const b=new Uint8Array(await r.arrayBuffer());if(await sha256(b)!==pin)throw Error('Spatial module SHA mismatch');py.FS.writeFile('/'+name,b)}await py.runPythonAsync('import browser_review_bridge as _browser_review')})().catch(e=>{spatialReady=null;throw e});
 await spatialReady;
 if(await sha256(originalEncoded)!==current.sourceFileSHA256)throw Error('Original encoded SHA changed');
 const raw=originalEncoded,jpeg=raw[0]===255&&raw[1]===216;
 if(jpeg){const {decodeJpeg}=await import('./jpeg-source.js?v='+CORE_VERSION);const q=await decodeJpeg(raw.buffer);py.globals.set('review_source_bytes',q.rgb);py.globals.set('review_source_w',q.width);py.globals.set('review_source_h',q.height)}else py.globals.set('review_encoded',raw);
 py.globals.set('review_jpeg',jpeg);py.globals.set('review_request',JSON.stringify(data));
 try{const text=await py.runPythonAsync(`
if review_jpeg:
    _review_rgb=np.frombuffer(bytes(review_source_bytes),np.uint8).reshape((review_source_h,review_source_w,3))
else:
    _review_decoded=cv2.imdecode(np.frombuffer(bytes(review_encoded),np.uint8),cv2.IMREAD_COLOR)
    if _review_decoded is None:raise ValueError('Original decoding failed')
    _review_rgb=cv2.cvtColor(_review_decoded,cv2.COLOR_BGR2RGB)
json_text(_browser_review.calculate(result,json.loads(review_request),_review_rgb))
`);self.postMessage({id:data.id,ok:true,resultRevision,spatial:JSON.parse(text)})}
 finally{await py.runPythonAsync("for _k in ('review_source_bytes','review_encoded','review_request','_review_rgb','_review_decoded'):globals().pop(_k,None)")}
}
async function clearClassification(){
  await py.runPythonAsync("result.pop('classification',None)\nfor _bucket in ('contours','outerBoundaryReviews','sourcePositionReviews'):\n    for _row in result.get(_bucket,[]):_row.pop('physical_role_prediction',None)");
}
async function handleMessage(data){
  const id=data.id;
  try{
    await initialize();
    if(data.type==='init'){self.postMessage({id,ok:true,moduleHashes,actualVersions});return}
    if(data.type==='classify'){await classify(data);return}
    if(data.type==='explainCrop'){await explainCrop(data);return}
    if(data.type==='spatialReview'){await spatialReview(data);return}
    if(data.type==='missing'){
      if(!current)throw Error('No current result');
      currentMissing=JSON.parse(await py.runPythonAsync('json_text(find_missing(result,stages,progress=notify))'));
      self.postMessage({id,ok:true,missing:currentMissing});return;
    }
    if(data.type==='recoverVisible'){
      if(!current||!currentMissing)throw Error('Run Locate Missing Points before photo-supported recovery');
      const ids=data.candidateIds==null?null:new Set(data.candidateIds);
      const candidates=currentMissing.candidates.filter(c=>c.kind==='visible_untraced'&&(!ids||ids.has(c.id)));
      if(!candidates.length)throw Error('No eligible visible/untraced candidates selected; unconfirmed gaps cannot be recovered');
      py.globals.set('recovery_candidates_json',JSON.stringify(candidates));
      await py.runPythonAsync('result,stages=recover_visible_candidates(copy.deepcopy(result),stages,json.loads(recovery_candidates_json),notify)');
      await clearClassification();
      await publish(id);return;
    }
    if(data.type==='stage'){
      if(!current)throw Error('No current result');
      if(!['rectified','grayscale','binary','candidate_binary','background','detail','confidence','accepted_contour_mask','instance_labels'].includes(data.name))throw Error('Invalid stage');
      py.globals.set('stage_name',data.name);py.globals.set('stage_format',data.format||'png');
      const meta=JSON.parse(await py.runPythonAsync(`
array=stages[stage_name]
if stage_format=='npy':
    stream=io.BytesIO();np.save(stream,array,allow_pickle=False);encoded_stage=stream.getvalue()
elif stage_format=='png' and array.dtype==np.uint8:encoded_stage=encode_png(array)
else:raise ValueError('Use NPY for uint32 labels or floating-point stages')
json_text({'dtype':array.dtype.str,'shape':list(array.shape)})
`));
      const bytes=copyPythonBytes('encoded_stage');self.postMessage({id,ok:true,bytes:bytes.buffer,...meta},[bytes.buffer]);return;
    }
    if(data.type==='debug'){
      if(!current)throw Error('No current result');
      const proxy=await py.runPythonAsync('debug_files()');let files;
      try{files=proxy.toJs({dict_converter:Object.fromEntries}).map(f=>({name:f.name,data:new Uint8Array(f.data).slice()}))}finally{proxy.destroy?.()}
      const transfers=files.map(f=>f.data.buffer);self.postMessage({id,ok:true,files},transfers);return;
    }
    if(data.type!=='process')throw Error('Unsupported operation');
    current=null;currentMissing=null;originalEncoded=null;explanationCrops.clear();const raw=new Uint8Array(data.bytes),jpeg=raw[0]===255&&raw[1]===216;
    const fileHash=await sha256(raw);
    py.globals.set('source_orientation_json',JSON.stringify({format:jpeg?'JPEG':'other',encodedExifOrientation:jpeg?jpegExifOrientation(raw):null,decoder:jpeg?'pinned MozJPEG WASM with preserveOrientation=true':'OpenCV image decoder',coordinateBasis:'decoded original-image pixel centers used by the ROI and homography'}));
    if(jpeg){const {decodeJpeg}=await import('./jpeg-source.js?v='+CORE_VERSION);const decoded=await decodeJpeg(data.bytes);py.globals.set('source_rgb',decoded.rgb);py.globals.set('source_width',decoded.width);py.globals.set('source_height',decoded.height)}
    else py.globals.set('input_bytes',raw);
    py.globals.set('is_jpeg',jpeg);py.globals.set('roi_json',JSON.stringify(data.roiCorners));py.globals.set('params_json',JSON.stringify(data.params));py.globals.set('source_file_hash',fileHash);
    if(data.autoPreset===true)await autoInitialize();py.globals.set('automatic_requested',data.autoPreset===true);
    await py.runPythonAsync(`
previous=copy.deepcopy(globals().get('result'))
if automatic_requested:
    if is_jpeg:
        pixels=np.frombuffer(bytes(source_rgb),np.uint8).reshape((source_height,source_width,3))
        del source_rgb
    else:
        _auto_decoded=cv2.imdecode(np.frombuffer(bytes(input_bytes),np.uint8),cv2.IMREAD_COLOR)
        if _auto_decoded is None:raise ValueError('Original image decoding failed')
        pixels=cv2.cvtColor(_auto_decoded,cv2.COLOR_BGR2RGB)
        del _auto_decoded,input_bytes
    _auto_parameters,_auto_report=_automatic_analysis.choose(pixels,json.loads(roi_json),json.loads(params_json))
    result,stages=process_rgb(pixels,json.loads(roi_json),_auto_parameters,notify,previous_model=previous)
    result['autoAnalysis']={**_auto_report,'source_pixel_sha256':result['sourcePixelSHA256'],'analysis_dimensions':[result['width'],result['height']]}
    del pixels,_auto_parameters,_auto_report
elif is_jpeg:
    pixels=np.frombuffer(bytes(source_rgb),np.uint8).reshape((source_height,source_width,3))
    result,stages=process_rgb(pixels,json.loads(roi_json),json.loads(params_json),notify,previous_model=previous)
    del source_rgb,pixels
else:
    result,stages=process_bytes(bytes(input_bytes),json.loads(roi_json),json.loads(params_json),notify,previous_model=previous)
    del input_bytes
result['sourceFileSHA256']=source_file_hash
del previous
`);
    originalEncoded=raw.slice();await clearClassification();
    await publish(id);
  }catch(error){const detail=String(error.message||error),validation=detail.match(/(?:ValueError|TypeError): ([^\n]+)/);console.debug(detail);self.postMessage({id,ok:false,error:validation?validation[1]:detail,errorKind:error.errorKind||(validation?'validation':'runtime'),actualVersions,expectedVersions:EXPECTED_MODULE_VERSIONS})}
}
// Serialize Python operations: a later request cannot change the frame while a
// classifier is awaiting WASM inference. The UI may terminate this Worker to cancel.
let operationQueue=Promise.resolve();
self.onmessage=({data})=>{operationQueue=operationQueue.then(()=>handleMessage(data)).catch(error=>console.error(error))};
