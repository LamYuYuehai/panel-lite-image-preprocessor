"""Fresh-original Classic/Hybrid processing with a pinned experimental backend.

No case file, old accepted polygon, photo ID or annotation is an input. Learned
probabilities change Joint image unary only. Current-source and numeric final
authority applies equally to Classic and Hybrid; reviews never acquire labels.
"""
from __future__ import annotations
import argparse,copy,csv,gzip,hashlib,importlib,io,json,os,pickle,threading,time,traceback,zipfile
from dataclasses import asdict
from pathlib import Path
import cv2
import numpy as np
from PIL import Image,ImageOps
from .classic_bridge import (ClassicBackend,ProbabilityMaps,CostWeights,
    _temporary_classic_imports,learned_joint_class,pixel_sha256)

VERSION='imprint-native-process-v1'
DEFAULT_CLASSIC_SOURCE=Path(__file__).resolve().parent/'classic_reference'

def _sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def _serial(value):
 if isinstance(value,np.ndarray):return value.tolist()
 if isinstance(value,np.generic):return value.item()
 raise TypeError(type(value).__name__)
def _write_json(path,value,mandatory=True):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 temporary=path.with_name(path.name+f'.{os.getpid()}.{threading.get_ident()}.part')
 payload=json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False,default=_serial)
 for retry in range(8):
  try:temporary.write_text(payload,encoding='utf-8');temporary.replace(path);return
  except PermissionError:
   if retry==7:
    if mandatory:raise
    return
   time.sleep(.1*(retry+1))
def _gzip_json(path,value):
 with gzip.open(path,'wt',encoding='utf-8',compresslevel=3)as stream:json.dump(value,stream,ensure_ascii=False,separators=(',',':'),allow_nan=False,default=_serial)

def read_original(path):
 """One encoded-byte read binds file SHA, EXIF orientation and decoded RGB."""
 path=Path(path);encoded=path.read_bytes()
 with Image.open(io.BytesIO(encoded))as im:
  orientation=im.getexif().get(274);rgb=np.asarray(ImageOps.exif_transpose(im).convert('RGB')).copy()
 if min(rgb.shape[:2])<16 or rgb.shape[0]*rgb.shape[1]>36_000_000:raise ValueError('Original must be at least 16 pixels per side and at most 36 MP')
 return rgb,dict(path=str(path.resolve()),encodedSHA256=hashlib.sha256(encoded).hexdigest(),
  uprightPixelSHA256=pixel_sha256(rgb),uprightShape=list(rgb.shape),exifOrientation=orientation,
  decoder='Pillow EXIF-upright RGB, one encoded-byte read',pixelsResized=False)

def load_request(value):
 """JSON object: {parameters:{...},roi:[[x,y],...]}, or flat params plus roi."""
 if value is None:return {},None,None
 if isinstance(value,(str,Path)):
  encoded=Path(value).read_bytes();doc=json.loads(encoded);digest=hashlib.sha256(encoded).hexdigest()
 else:doc=copy.deepcopy(value);digest=None
 if not isinstance(doc,dict):raise ValueError('Parameters JSON must be an object')
 roi=doc.get('roi')
 if 'parameters'in doc:
  if set(doc)-{'parameters','roi'}:raise ValueError('Unknown request wrapper fields')
  parameters=doc['parameters']
 else:parameters={k:v for k,v in doc.items()if k!='roi'}
 if not isinstance(parameters,dict):raise ValueError('parameters must be an object')
 return parameters,roi,digest

def load_backend(classic_source=None):
 directory=Path(classic_source or DEFAULT_CLASSIC_SOURCE).resolve();expected=None
 pin=directory/'manifest.json'
 if pin.exists():expected=json.loads(pin.read_text('utf-8'))['sha256']
 elif classic_source is None:raise ValueError('Bundled Classic source SHA manifest is missing')
 return ClassicBackend.load(directory,expected)

def _local_manifest():
 root=Path(__file__).parent
 names=('native_process.py','classic_bridge.py','source_state_adapter.py','contracts/predictions.py','contracts/annotations.py','model.py','inference.py','common.py')
 return {name:_sha(root/name)for name in names if(root/name).is_file()}

def _maps_bundle(value):
 if isinstance(value,ProbabilityMaps):
  return {**{name:getattr(value,name)for name in ('prob_center','prob_foreground','prob_boundary')},'model_info':value.model_info}
 return value

def _read_maps(path):
 encoded=Path(path).read_bytes()
 with np.load(io.BytesIO(encoded),allow_pickle=False)as arrays:
  bundle={name:arrays[name].copy()for name in ('prob_center','prob_foreground','prob_boundary')}
  bundle['model_info']=json.loads(str(arrays['model_info_json'].item()))
 return bundle,hashlib.sha256(encoded).hexdigest()

def _checkpoint_maps(path,rgb,source_record,H,inv,*,threads,tile_size,overlap,batch_size,progress):
 # Optional dependency: Classic and map-based Hybrid never import PyTorch.
 import torch
 from .model import load_checkpoint
 from .inference import sliding_predict,model_info,positions
 torch.set_num_threads(threads);model,checkpoint=load_checkpoint(path)
 total=len(positions(rgb.shape[0],tile_size,max(1,round(tile_size*(1-overlap)))))*len(positions(rgb.shape[1],tile_size,max(1,round(tile_size*(1-overlap)))))
 def forward(batch):
  with torch.inference_mode():
   output=model(torch.from_numpy(batch));return [torch.sigmoid(output[h]).cpu().numpy()for h in ('center','foreground','boundary')]
 values,tiling=sliding_predict(rgb,forward,tile_size=tile_size,overlap=overlap,batch_size=batch_size,
  progress=lambda n:progress('model_inference',int(100*n/max(total,1)),n,total))
 info=model_info(path,checkpoint,rgb);info.update(originalSourcePixelSHA256=source_record['uprightPixelSHA256'],
  originalSourceFileSHA256=source_record['encodedSHA256'],sourceToRectifiedHomography=H.tolist(),inverseHomography=inv.tolist(),
  inferenceScope='actual rectified original pixels; no map warp or source resizing')
 return {**{'prob_'+h:values[i]for i,h in enumerate(('center','foreground','boundary'))},'model_info':info},tiling

class _Progress:
 def __init__(self,directory,callback=None):
  self.directory=Path(directory);self.callback=callback;self.started=time.monotonic();self.lock=threading.Lock();self.stop=threading.Event();self.state={};self.thread=None
 def __call__(self,stage,percent,current=0,total=0):
  row=dict(stage=str(stage),percent=int(percent),current=int(current),total=int(total),elapsedSeconds=time.monotonic()-self.started,pid=os.getpid())
  with self.lock:
   changed=self.state.get('stage')!=row['stage'];self.state=row
   emit=changed or stage in ('complete','failed')or int(current)%128==1
   if emit:_write_json(self.directory/'progress.json',row,mandatory=False)
  if emit and self.callback:self.callback(row)
 def __enter__(self):
  def beat():
   while not self.stop.wait(30):
    with self.lock:
     row={**self.state,'heartbeat':True,'elapsedSeconds':time.monotonic()-self.started}
     _write_json(self.directory/'progress.json',row,mandatory=False)
    if self.callback:self.callback(row)
  self.thread=threading.Thread(target=beat,daemon=True);self.thread.start();return self
 def __exit__(self,*args):self.stop.set();self.thread.join(timeout=1)

def invoke(backend,rgb,roi,parameters,maps=None,weights=CostWeights(),dest=None,*,progress=None,strict_model=False,audit_sink=None,max_detailed_joint_traces=32):
 """Case-agnostic fresh process_rgb. Returns (model,stages,counters).

 Optional audit_sink(stage,payload) is a trusted read-only Python callback for
 QA output, not a source or client parameter. Its payload references current
 arrays/observations; it must not mutate them or retain large graphs in memory.
 The source ledger is captured from the first actual pre-fit source cohort,
 before Joint or accepted paths exist. Numeric post-graph failures are passed
 into the unchanged retry/rebuild loop. No previous_model is supplied.
 """
 from .source_state_adapter import (CurrentSourceLedger,make_native_presence_policy,
  guard_numeric_fit,finalize_source_authority,VERSION as authority_version)
 if type(max_detailed_joint_traces)is not int or not 0<=max_detailed_joint_traces<=128:raise ValueError('Detailed Joint trace count must be 0..128')
 source_sha=pixel_sha256(rgb);local_hashes=_local_manifest();maps_bundle=_maps_bundle(maps);state={};events=[]
 counters=dict(raw=0,fit=0,joint=0,numericGuardEvents=0,sourceAuthorityVersion=authority_version,
  requestedHybrid=maps is not None,runtimeMode='classic',fallbackReason=None,jointDPCalls=0,sharedGraphs=0,kernelJointCalls=0)
 notify=progress or(lambda *args:None)
 def emit(stage,payload):
  if audit_sink is not None:audit_sink(stage,payload)
 def recorded_fit(tracer,i,original,trace,learned):
  counters['kernelJointCalls']+=1;call=counters['kernelJointCalls'];detailed=audit_sink is not None and call<=max_detailed_joint_traces
  if learned:counters['joint']+=1
  try:answer=original(i,trace=bool(trace or detailed))
  finally:
   if learned:counters['jointDPCalls']+=getattr(tracer,'_bridge_dp_calls',0)
  if detailed:emit('joint_trace',dict(call=call,siteIndex=int(tracer.ids[i]),center=tracer.centers[i],pitch=float(tracer.pitch[i]),sampleScale=tracer.sample_scale,
    sharedGraph=counters['sharedGraphs'],learned=learned,joint=tracer.last_trace,learnedTrace=getattr(tracer,'bridge_trace',[])if learned else[],result=answer))
  return answer
 with _temporary_classic_imports(backend.source_directory):
  pipeline=importlib.import_module('pipeline');flow=importlib.import_module('fitting_flow');base_joint=flow.JointDarkRingTracer
  original_detect=pipeline.detect;original_run=flow.run_fitting;original_once=flow._fit_round_once;original_reconcile=flow.reconcile_outer_visible_graph
  if audit_sink is not None:
   class AuditedClassic(base_joint):
    def fit(self,i,trace=False):return recorded_fit(self,i,super().fit,trace,False)
   flow.JointDarkRingTracer=AuditedClassic
  def reconcile(graph,candidates):
   constructor_pairs=copy.deepcopy(graph.pairs)if audit_sink is not None else None
   planes=original_reconcile(graph,candidates);counters['sharedGraphs']+=1
   if audit_sink is not None:emit('shared_graph',dict(number=counters['sharedGraphs'],centers=graph.centers,pitch=graph.pitch,constructorPairs=constructor_pairs,pairs=graph.pairs,planes=list(planes.values()),
     neighbors=[[dict(peer=int(j),normal=normal,relativeOffset=float(offset))for j,normal,offset in row]for row in graph.neighbors],observations=candidates))
   return planes
  flow.reconcile_outer_visible_graph=reconcile
  def detect(*args,**kwargs):
   state['rectified']=args[2];state['inverse']=args[4];state['parameters']=args[5]
   emit('before_center',dict(foreground=args[0],gray=args[1],rectifiedRGB=args[2],confidence=args[3],inverseHomography=args[4],parameters=args[5],segments=args[7]if len(args)>7 else kwargs.get('segments')))
   if maps_bundle is not None:
    try:
     current=ProbabilityMaps.validated(maps_bundle,args[2]);backend.validate_model_compatibility(current)
    except (ValueError,TypeError,KeyError)as error:
     if strict_model:raise
     counters['fallbackReason']='model_incompatible_classic_fallback: '+str(error)
    else:
     counters.update(runtimeMode='hybrid',fallbackReason=None);state['maps']=current
     Learned=learned_joint_class(base_joint)
     class BoundJoint(Learned):
      def __init__(self,*a,**kw):
       super().__init__(*a,**kw);self.probability_maps=current;self.cost_weights=weights;self.bridge_trace=[]
      def fit(self,i,trace=False):
       answer=recorded_fit(self,i,super().fit,trace,True)
       if weights.neural==0 and weights.classic_image==1:
        for key in ('imageEvidenceMode','checkpointSHA256','neuralScoreIsBoundaryConfirmation'):answer.pop(key,None)
       return answer
     flow.JointDarkRingTracer=BoundJoint
   return original_detect(*args,**kwargs)
  def run_fitting(*args,**kwargs):
   counters['raw']+=1;state['frame_key']=args[5];state['inverse']=kwargs.get('source_inverse',state['inverse'])
   if audit_sink is not None:emit('raw_source',dict(rows=args[0],frameKey=args[5],rectifiedPixelSHA256=pixel_sha256(args[1]),parameters=args[3]))
   return original_run(*args,**kwargs)
  def fit_once(*args,**kwargs):
   counters['fit']+=1
   if 'ledger'not in state:
    state['ledger']=CurrentSourceLedger.capture(args[1],args[0],state['frame_key'])
    state['presence']=make_native_presence_policy(backend,args[1],args[3],state['ledger'])
   emit('prefit',dict(passNumber=counters['fit'],observations=args[0],round=args[5],referenceCount=args[6]if len(args)>6 else kwargs.get('reference_count'),frameKey=state['frame_key']))
   accepted,meta=original_once(*args,**kwargs)
   emit('kernel_result',dict(passNumber=counters['fit'],accepted=accepted,metadata=meta))
   accepted,meta,new_events=guard_numeric_fit(accepted,meta,args[0],args[1],args[3],state['ledger'],backend,
    presence_policy=state['presence'],reference_count=args[6]if len(args)>6 else kwargs.get('reference_count'),source_inverse=state['inverse'])
   events.extend(new_events);counters['numericGuardEvents']+=len(new_events)
   emit('numeric_guard',dict(passNumber=counters['fit'],events=new_events,accepted=accepted,metadata=meta));return accepted,meta
  pipeline.detect=detect;flow.run_fitting=run_fitting;flow._fit_round_once=fit_once
  model,stages=pipeline.process_rgb(rgb,roi,parameters,notify)
 if 'ledger'not in state:
  # Empty source scenes may return without a fitting pass; no old observations
  # or model output is used to invent a source cohort.
  state['ledger']=CurrentSourceLedger.capture(stages['rectified'],[],model['frameKey'])
  state['presence']=make_native_presence_policy(backend,stages['rectified'],model['parameters'],state['ledger'])
 model,stages=finalize_source_authority(model,stages,state['ledger'],backend,presence_policy=state['presence'])
 if pixel_sha256(rgb)!=source_sha:raise RuntimeError('Original source pixels were mutated')
 backend.assert_unchanged()
 if _local_manifest()!=local_hashes:raise RuntimeError('Native/Bridge/authority local source drifted during processing')
 counters.update(currentSourceSites=len(state['ledger'].sites),sourceLedgerSHA256=state['ledger'].signature,
  learnedImageCostActuallyUsed=bool(counters['jointDPCalls']and weights.neural!=0))
 model['nativeExecution']=dict(version=VERSION,**counters,classicCoreVersion=backend.core_version,
  classicSourceManifest=backend.manifest,costWeights=asdict(weights),originalPixelsUnchanged=True,
  previousAcceptedPolygonsUsedAsInputs=False,model_info=state['maps'].model_info if'maps'in state else None,
  localModules=local_hashes,physicalAccuracyEstablished=False,scope='Experimental current-source processing; learned scores do not confirm geometry or physical print identity')
 emit('final_authority',dict(model=model,stages=stages,counters=counters,ledgerSignature=state['ledger'].signature))
 if dest is not None:
  dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
  _write_json(dest/'numeric_guard_events.json',events)
  with gzip.open(dest/'current_source_sites.jsonl.gz','wt',encoding='utf-8',compresslevel=3)as stream:
   for row in state['ledger'].sites:stream.write(json.dumps(row,default=_serial,separators=(',',':'),allow_nan=False)+'\n')
 return model,stages,counters

def _save_results(directory,model,stages,backend,counters,source_record,model_record):
 dest=Path(directory);_gzip_json(dest/'model.json.gz',model)
 for name,array in stages.items():
  a=np.asarray(array)
  if a.dtype==np.uint8:
   image=cv2.cvtColor(a,cv2.COLOR_RGB2BGR)if a.ndim==3 else a
   ok,encoded=cv2.imencode('.png',image)
   if not ok:raise ValueError('Cannot encode stage '+name)
   (dest/(name+'.png')).write_bytes(encoded.tobytes())
  else:np.save(dest/(name+'.npy'),a,allow_pickle=False)
 _write_json(dest/'label_to_instance.json',model['label_to_instance']);_write_json(dest/'parameters.json',dict(requested=model['requestedParameters'],effective=model['parameters'],scalePlan=model['scalePlan'],roi=model['roiCorners']))
 overlay=stages['rectified'].copy()
 for c in model['contours']:
  cv2.polylines(overlay,[np.rint(c['rectifiedPoints']).astype(np.int32)],True,(0,240,190),1,cv2.LINE_AA)
 for c in model.get('outerBoundaryReviews',[]):
  for arc in c.get('partialOuterArcs',[]):cv2.polylines(overlay,[np.rint(arc['points']).astype(np.int32)],False,(255,200,70),1,cv2.LINE_AA)
  cv2.circle(overlay,tuple(np.rint(c['rectifiedReviewCenter']).astype(int)),3,(255,200,70),1)
 for c in model.get('sourcePositionReviews',[]):cv2.drawMarker(overlay,tuple(np.rint([c['rectifiedX'],c['rectifiedY']]).astype(int)),(210,210,210),cv2.MARKER_CROSS,7,1)
 (dest/'overlay.png').write_bytes(cv2.imencode('.png',cv2.cvtColor(overlay,cv2.COLOR_RGB2BGR))[1].tobytes())
 preview=Image.fromarray(overlay);preview.thumbnail((1400,1400));preview.save(dest/'overlay_preview.jpg',quality=93)
 with (dest/'instance_data.csv').open('w',newline='',encoding='utf-8-sig')as stream:
  fields=['instanceId','bucket','sourceX','sourceY','finalArea','observedSourceArea','visualClass','physicalRole','status'];writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
  for bucket,key in [('final','contours'),('outer_review','outerBoundaryReviews'),('position_review','sourcePositionReviews')]:
   for c in model.get(key,[]):
    xy=c.get('sourceFittedCenter',c.get('sourceReviewCenter',[c.get('x'),c.get('y')]))
    writer.writerow(dict(instanceId=c['instanceId'],bucket=bucket,sourceX=xy[0],sourceY=xy[1],finalArea=c.get('area')if bucket=='final'and not c.get('annotationOnly')else None,observedSourceArea=c.get('observedSourceArea'),visualClass=c.get('visualClass'),physicalRole=c.get('physicalRole'),status=c.get('status')))
 final={c['instanceId']for c in model['contours']if not c.get('annotationOnly')};reviews=model.get('outerBoundaryReviews',[])+model.get('sourcePositionReviews',[]);review_ids={c['instanceId']for c in reviews}
 null_reviews=all(c.get(k)is None for c in reviews for k in ('area','finalArea','rasterArea','rasterLabel','finalOuterPolygon'))
 mapping=model['label_to_instance'];raster=model['diagnostics']['rasterAudit'];geometry=model['diagnostics']['geometryAudit']
 if final&review_ids or set(mapping.values())&review_ids or not null_reviews:raise RuntimeError('Canonical review authority is inconsistent')
 if not geometry['passed']or not raster['passed']:raise RuntimeError('Final geometry/raster authority failed')
 summary=dict(ok=True,version=VERSION,runtimeMode=counters['runtimeMode'],requestedEngine='hybrid'if counters['requestedHybrid']else'classic',fallbackReason=counters['fallbackReason'],
  finalInstanceCount=len(final),contourAnnotationCount=len(model['contours'])-len(final),outerBoundaryReviews=len(model.get('outerBoundaryReviews',[])),sourcePositionReviews=len(model.get('sourcePositionReviews',[])),
  geometryPassed=True,rasterPassed=True,reviewsHaveNullFinalAreaAndNoLabels=True,captureCounters=counters,
  sourcePixelSHA256=model['sourcePixelSHA256'],sourceFileSHA256=source_record['encodedSHA256'],sourceEncodedSHA256=source_record['encodedSHA256'],rectifiedPixelSHA256=model['rectifiedPixelSHA256'],
  sourceModules=backend.manifest,classicCoreVersion=backend.core_version,modelEvidence=model_record,elapsedSeconds=model['elapsedSeconds'],
  physicalAccuracyEstablished=False,independentAccuracyMetrics=None,coordinateSystem=model['coordinateSystem'],roiIsPhysicalPlaneCalibration=False)
 summary.update(analysisRasterScale=model['analysisRasterScale'],labelShape=list(stages['instance_labels'].shape),labelDtype=str(stages['instance_labels'].dtype),rectifiedShape=list(stages['rectified'].shape),originalShape=source_record['uprightShape'])
 _write_json(dest/'summary.json',summary)
 files={p.name:dict(sha256=_sha(p),bytes=p.stat().st_size)for p in dest.iterdir()if p.is_file()and p.name not in ('progress.json','artifact_manifest.json')and not p.name.endswith('.part')}
 _write_json(dest/'artifact_manifest.json',dict(version=VERSION,sourcePixelSHA256=model['sourcePixelSHA256'],files=files));return summary

def process_image(image,out_dir,*,classic_source=None,probabilities=None,checkpoint=None,parameters=None,roi=None,
                  weights=CostWeights(),strict_model=False,engine='auto',threads=4,tile_size=256,overlap=.5,batch_size=4,progress=None):
 """Process any original image; the output directory must not already exist."""
 if probabilities is not None and checkpoint is not None:raise ValueError('Choose probabilities or checkpoint, not both')
 if engine not in ('auto','classic','hybrid'):raise ValueError('engine must be auto/classic/hybrid')
 if engine=='classic'and(probabilities is not None or checkpoint is not None):raise ValueError('Classic engine does not accept learned model inputs')
 if type(threads)is not int or not 1<=threads<=64:raise ValueError('threads must be 1..64')
 if type(batch_size)is not int or not 1<=batch_size<=32:raise ValueError('batch_size must be 1..32')
 if type(tile_size)is not int or not 32<=tile_size<=2048 or tile_size%8 or not 0<overlap<1:raise ValueError('Invalid inference tile size/overlap')
 dest=Path(out_dir);dest.mkdir(parents=True,exist_ok=False);started=time.monotonic();source_record=None
 with _Progress(dest,progress)as notify:
  try:
   notify('decode_original',0);rgb,source_record=read_original(image);source_hash=pixel_sha256(rgb);backend=load_backend(classic_source)
   params=copy.deepcopy(parameters or{})
   if not isinstance(params,dict):raise ValueError('parameters must be an object')
   corners=np.asarray(roi if roi is not None else [[0,0],[rgb.shape[1]-1,0],[rgb.shape[1]-1,rgb.shape[0]-1],[0,rgb.shape[0]-1]],float)
   with _temporary_classic_imports(backend.source_directory):
    pipeline=importlib.import_module('pipeline');unknown=set(params)-set(pipeline.DEFAULTS)
    if unknown:raise ValueError('Unknown processing parameters: '+','.join(sorted(unknown)))
    p=pipeline.parameters(params);rect,H,inv=pipeline.rectification(rgb,corners,p)
   bundle=None;model_record=dict(requested='checkpoint'if checkpoint is not None else'probabilities'if probabilities is not None else'none');fallback=None
   if engine=='hybrid'and checkpoint is None and probabilities is None:
    if strict_model:raise ValueError('Hybrid engine requires a checkpoint or probability artifact in strict mode')
    fallback='model_missing_classic_fallback';model_record['fallbackReason']=fallback
   if checkpoint is not None or probabilities is not None:
    try:
     if checkpoint is not None:
      bundle,tiling=_checkpoint_maps(checkpoint,rect,source_record,H,inv,threads=threads,tile_size=tile_size,overlap=overlap,batch_size=batch_size,progress=notify)
      model_record.update(checkpointSHA256=bundle['model_info']['checkpoint_sha256'],tiling=tiling)
     else:bundle,digest=_read_maps(probabilities);model_record.update(probabilityFileSHA256=digest)
     validated=ProbabilityMaps.validated(bundle,rect);backend.validate_model_compatibility(validated)
    except (OSError,ImportError,ValueError,TypeError,KeyError,EOFError,pickle.UnpicklingError,zipfile.BadZipFile,RuntimeError)as error:
     if strict_model:raise
     bundle=None;fallback='model_unavailable_or_incompatible_classic_fallback: '+str(error);model_record['fallbackReason']=fallback
    else:
     np.savez_compressed(dest/'probabilities.npz',**{k:bundle[k]for k in ('prob_center','prob_foreground','prob_boundary')},model_info_json=json.dumps(bundle['model_info']))
     model_record['model_info']=bundle['model_info']
   _write_json(dest/'run_input.json',dict(version=VERSION,source=source_record,roi=corners,requestedParameterOverrides=params,normalizedRequestedParameters=p,
    precomputedRectifiedPixelSHA256=pixel_sha256(rect),sourceToRectifiedHomography=H,inverseHomography=inv,
    classicSourceDirectory=str(backend.source_directory),classicModules=backend.manifest,costWeights=asdict(weights),model=model_record,requestedEngine=engine,
    previousAcceptedPolygonsUsedAsInputs=False,inputIsOriginalRGB=True,localModules=_local_manifest()))
   model,stages,counters=invoke(backend,rgb,corners,params,bundle,weights,dest,progress=notify,strict_model=strict_model)
   if pixel_sha256(stages['rectified'])!=pixel_sha256(rect):raise RuntimeError('Actual process rectification differs from inference frame')
   if pixel_sha256(rgb)!=source_hash:raise RuntimeError('Original source changed')
   if fallback:counters.update(requestedHybrid=True,fallbackReason=fallback);model['nativeExecution'].update(requestedHybrid=True,fallbackReason=fallback)
   model['sourceFileSHA256']=source_record['encodedSHA256'];model['sourceEncodedSHA256']=source_record['encodedSHA256'];model['elapsedSeconds']=time.monotonic()-started
   summary=_save_results(dest,model,stages,backend,counters,source_record,model_record);notify('complete',100,len(model['contours']),len(model['contours']))
   return dict(model=model,stages=stages,summary=summary,outputDirectory=str(dest.resolve()))
  except Exception:
   _write_json(dest/'failure.json',dict(version=VERSION,traceback=traceback.format_exc(),elapsedSeconds=time.monotonic()-started,source=source_record));notify('failed',0);raise

def main(argv=None):
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--image',required=True);parser.add_argument('--out-dir',required=True);parser.add_argument('--classic-source');parser.add_argument('--parameters-json')
 models=parser.add_mutually_exclusive_group();models.add_argument('--probabilities');models.add_argument('--checkpoint')
 parser.add_argument('--strict-model',action='store_true');parser.add_argument('--engine',choices=('auto','classic','hybrid'),default='auto');parser.add_argument('--threads',type=int,default=4);parser.add_argument('--tile-size',type=int,default=256);parser.add_argument('--overlap',type=float,default=.5);parser.add_argument('--batch-size',type=int,default=4)
 parser.add_argument('--neural-weight',type=float,default=1.);parser.add_argument('--classic-image-weight',type=float,default=1.);args=parser.parse_args(argv)
 params,roi,request_sha=load_request(args.parameters_json)
 answer=process_image(args.image,args.out_dir,classic_source=args.classic_source,probabilities=args.probabilities,checkpoint=args.checkpoint,parameters=params,roi=roi,
  weights=CostWeights(classic_image=args.classic_image_weight,neural=args.neural_weight),strict_model=args.strict_model,engine=args.engine,threads=args.threads,tile_size=args.tile_size,overlap=args.overlap,batch_size=args.batch_size,
  progress=lambda row:print(json.dumps(row,ensure_ascii=False),flush=True))
 print(json.dumps(dict(completed=True,outputDirectory=answer['outputDirectory'],summary=answer['summary'],parametersFileSHA256=request_sha),ensure_ascii=False),flush=True);return 0
if __name__=='__main__':raise SystemExit(main())
