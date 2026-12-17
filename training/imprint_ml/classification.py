"""Small independent RGB context classifier; never an existence/outer detector.

 Known logits are Jet/Drain. `unknown` is abstention, not a learned background
 class. Segmentation checkpoints and their three heads remain byte compatible.
"""
import argparse,copy,hashlib,io,json,os,random,time,uuid
from pathlib import Path
import numpy as np
from .data.classification_dataset import (SCHEMA,CLASS_NAMES,INPUT,prepare_classifier,crop_context,context_box,file_sha)
from .contracts.learning_workspace import validate_class_provenance,VERIFIED_SOURCES

ARCH_GLOBAL='imprint-instance-rgb-cnn-16-32-64-v1'
ARCH_CENTER='imprint-instance-rgb-cnn-16-32-64-center-context-v2'
ARCH_RESIDUAL='imprint-instance-rgb-res9-16-32-64-center-context-v1'
ARCHITECTURE=ARCH_CENTER
CONTRACT='imprint-physical-role-v1'

def _write(path,value):
 from .common import write_json
 write_json(path,value)

def make_model(architecture=ARCHITECTURE):
 import torch
 from torch import nn
 if architecture==ARCH_RESIDUAL:
  from .residual_classifier import ResidualRoleClassifier
  return ResidualRoleClassifier()
 class RoleClassifier(nn.Module):
  def __init__(self):
   super().__init__();self.architecture=architecture
   if architecture not in (ARCH_GLOBAL,ARCH_CENTER):raise ValueError('Unknown classifier architecture')
   self.features=nn.Sequential(nn.Conv2d(3,16,5,stride=2,padding=2),nn.ReLU(),nn.Conv2d(16,32,3,stride=2,padding=1),nn.ReLU(),nn.Conv2d(32,64,3,stride=2,padding=1),nn.ReLU());self.pool=nn.AdaptiveAvgPool2d(1);self.output=nn.Linear(64 if architecture==ARCH_GLOBAL else 128,2)
  def forward(self,x):
   z=self.features(x);context=self.pool(z).flatten(1)
   if self.architecture==ARCH_GLOBAL:return self.output(context)
   h,w=z.shape[-2:];center=self.pool(z[:,:,h//4:3*h//4,w//4:3*w//4]).flatten(1)
   return self.output(torch.cat([context,center],dim=1))
 return RoleClassifier()

def initialize_classifier(model,source_model):
 """Reuse real global weights; zero new center weights preserve old outputs."""
 state=source_model.state_dict()
 if model.architecture==source_model.architecture:model.load_state_dict(state);return dict(kind='exact_same_architecture_weights')
 if model.architecture==ARCH_RESIDUAL and source_model.architecture==ARCH_CENTER:
  for target,index in zip(model.stems,(0,2,4)):target.load_state_dict(source_model.features[index].state_dict())
  model.output.load_state_dict(source_model.output.state_dict())
  for residual in model.residuals:
   import torch
   torch.nn.init.zeros_(residual.conv2.weight);torch.nn.init.zeros_(residual.conv2.bias)
  return dict(kind='function_preserving_residual_expansion',source_architecture=ARCH_CENTER,new_architecture=ARCH_RESIDUAL,new_residual_last_convolutions='zeros',new_optimizer_updates=0)
 if source_model.architecture!=ARCH_GLOBAL or model.architecture!=ARCH_CENTER:raise ValueError('Unsupported classifier architecture transfer')
 import torch
 state={k:v.clone()for k,v in state.items()};state['output.weight']=torch.cat([state['output.weight'],torch.zeros_like(state['output.weight'])],1);model.load_state_dict(state)
 return dict(kind='same_global_weights_zero_initialized_center_branch',source_architecture=ARCH_GLOBAL,new_architecture=ARCH_CENTER,initial_prediction_equivalence='same global weights; new center contribution zero; floating parity independently measured')

def _save_checkpoint(path,state):
 import torch
 p=Path(path);temp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp');torch.save(state,temp);os.replace(temp,p)

def load_classifier(path,allow_synthetic=False):
 import torch
 blob=Path(path).read_bytes();s=torch.load(io.BytesIO(blob),map_location='cpu',weights_only=True)
 if s.get('architecture')not in (ARCH_GLOBAL,ARCH_CENTER,ARCH_RESIDUAL)or s.get('label_contract')!=CONTRACT or s.get('class_names')!=list(CLASS_NAMES)or s.get('input_normalization')!=INPUT:raise ValueError('Incompatible independent role classifier')
 if s.get('architecture')==ARCH_RESIDUAL:
  if s.get('crop_size')!=96 or s.get('context_scale')!=2.5:raise ValueError('Residual classifier requires a 96 pixel crop and context_scale 2.5')
  updates=s.get('optimizer_updates_this_architecture')
  if type(updates)is not int or updates<0 or s.get('trainedSteps')!=updates:raise ValueError('Residual cumulative training counters disagree')
  if s.get('training_state')not in ('weight_transfer_only','supervised_finetuned','pseudo_finetuned'):raise ValueError('Residual classifier needs an explicit training state')
 transferred=(s.get('architecture')==ARCH_RESIDUAL and s.get('training_state')=='weight_transfer_only' and s.get('optimizer_updates_this_architecture')==0 and s.get('trainedSteps')==0 and type(s.get('source_training_steps'))is int and s['source_training_steps']>0 and isinstance(s.get('source_checkpoint_sha256'),str) and len(s['source_checkpoint_sha256'])==64)
 if (type(s.get('trainedSteps'))is not int or s['trainedSteps']<1)and not transferred or not s.get('dataset_sha256'):raise ValueError('Trained weights or a documented function-preserving transfer are required')
 if transferred:
  for key,value in s['model'].items():
   if key.startswith('residuals.')and'.conv2.'in key and bool(torch.count_nonzero(value)):raise ValueError('Untrained transfer residual path is not zero')
 if s.get('training_policy')not in ('verified_supervision','pseudo_diagnostic'):raise ValueError('Unknown classifier training policy')
 if s.get('training_scope')=='synthetic_contract_only'and not allow_synthetic:raise ValueError('Synthetic contract weights cannot be selected for real-photo use')
 if not all(s.get('class_counts',{}).get(c,0)>0 for c in CLASS_NAMES):raise ValueError('Classifier training did not include both evidenced roles')
 m=make_model(s['architecture']);m.load_state_dict(s['model']);m.eval();s['_loaded_checkpoint_sha256']=hashlib.sha256(blob).hexdigest();return m,s

def load_class_sample(root,record,policy):
 p=Path(root)/record['npz']
 if file_sha(p)!=record['sha256']:raise ValueError('Classifier NPZ SHA mismatch')
 with np.load(p,allow_pickle=False)as z:
  m=json.loads(str(z['metadata_json']));raw=np.asarray(z['image_uint8']);image=np.asarray(z['image']);target=int(z['class_target']);valid=z['valid_class']
  if image.dtype!=np.float32 or raw.dtype!=np.uint8 or not np.array_equal(image,raw.transpose(2,0,1).astype(np.float32)/255):raise ValueError('Classifier input must be raw RGB/255 only')
  if valid.dtype!=np.bool_ or valid.shape!=()or not bool(valid):raise ValueError('Class supervision must be explicit scalar valid_class')
  for key in ('photo_id','panel_id','split','instance_id','label','class_index','annotation_sha256'):
   if m.get(key)!=record.get(key):raise ValueError('Classifier sample '+key+' binding mismatch')
  if m.get('schema_version')!=SCHEMA or m.get('policy')!=policy or m.get('input_normalization')!=INPUT:raise ValueError('Cannot relabel classifier metadata policy/schema')
  if target not in (0,1)or m['label']!=CLASS_NAMES[target]or m['class_index']!=target:raise ValueError('Unknown is not a class training target')
  prov=m['provenance'];validate_class_provenance(prov)
  if policy=='verified_supervision'and prov['source']not in VERIFIED_SOURCES:raise ValueError('Pseudo class cannot be relabelled verified')
  if prov['source']not in VERIFIED_SOURCES:
   e=m.get('identity_evidence',{})
   if e.get('kind')!='matched_confirmed_class_references'or not e.get('confirmed_reference_ids'):raise ValueError('Pseudo class has no explicit reference identity basis')
 if image.shape[0]!=3 or image.ndim!=3 or not np.isfinite(image).all()or image.min()<0 or image.max()>1:raise ValueError('Invalid classifier tensor')
 return image.copy(),target,m

def read_class_dataset(path):
 path=Path(path).resolve();d=json.loads(path.read_text(encoding='utf-8'))
 if d.get('schema_version')!=SCHEMA or d.get('class_names')!=list(CLASS_NAMES)or d.get('input_normalization')!=INPUT:raise ValueError('Classifier dataset contract mismatch')
 if d.get('policy')not in ('verified_supervision','pseudo_diagnostic')or d.get('training_policy')!=d['policy']:raise ValueError('Classifier policy mismatch')
 groups={}
 for r in d.get('samples',[]):groups.setdefault(r['panel_id'],set()).add(r['split'])
 if any(len(x)>1 for x in groups.values()):raise ValueError('Classifier same-panel split leakage')
 rows=[r for r in d.get('samples',[])if r['split']in ('development','train')]
 if not all(any(r['label']==c for r in rows)for c in CLASS_NAMES):raise ValueError('Cannot train: Jet and Drain both need confirmed/reference-grounded labels; unknown is ignore')
 samples=[load_class_sample(path.parent,r,d['policy'])for r in rows]
 if any(s[0].shape!=(3,d['crop_size'],d['crop_size'])for s in samples):raise ValueError('Classifier crop-size mismatch')
 return path,d,rows,samples

def train_classifier(args):
 import torch
 if getattr(args,'resume',None)and getattr(args,'init_checkpoint',None):raise ValueError('Choose resume OR init-checkpoint')
 if not 1<=args.steps<=1000000 or not 1<=args.batch_size<=64 or not 1<=args.threads<=32:raise ValueError('Invalid training bounds')
 torch.set_num_threads(args.threads);torch.manual_seed(args.seed);rng=np.random.default_rng(args.seed)
 path,d,rows,samples=read_class_dataset(args.dataset);out=Path(args.run_dir).resolve();out.mkdir(parents=True,exist_ok=True)
 if(out/'last.pt').exists():raise ValueError('Classifier run directory already has checkpoints; use a new directory')
 lock=out/'.training.lock'
 try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
 except FileExistsError:raise ValueError('Classifier training directory is locked')
 os.write(fd,str(os.getpid()).encode());os.close(fd)
 try:
  source=getattr(args,'resume',None)or getattr(args,'init_checkpoint',None)
  loaded,state=load_classifier(source,allow_synthetic=d.get('training_scope')=='synthetic_contract_only')if source else(None,None)
  architecture=getattr(args,'architecture',None)or(state['architecture']if source else ARCHITECTURE)
  if architecture==ARCH_RESIDUAL and(d.get('crop_size')!=96 or d.get('context_scale')!=2.5):raise ValueError('Residual training requires a 96 pixel crop and context_scale 2.5')
  model=make_model(architecture);opt=torch.optim.AdamW(model.parameters(),lr=args.learning_rate,weight_decay=1e-4);offset=0;lineage=None
  if source:
   if args.resume and architecture!=state['architecture']:raise ValueError('Classifier resume architecture changed; use init-checkpoint with fresh optimizer')
   transfer=initialize_classifier(model,loaded)
   lineage=dict(checkpoint_sha256=state['_loaded_checkpoint_sha256'],source_path=str(Path(source).resolve()),source_trained_steps=state['trainedSteps'],optimizer_restored=bool(args.resume),weight_transfer=transfer)
   if architecture==ARCH_RESIDUAL and state['architecture']==ARCH_RESIDUAL:offset=state['optimizer_updates_this_architecture']
   if args.resume:
    if'optimizer'not in state:raise ValueError('Resume requires full classifier optimizer; use init-checkpoint for weights')
    if state.get('dataset_sha256')!=file_sha(path):raise ValueError('Classifier resume dataset differs; use init-checkpoint for a new dataset')
    opt.load_state_dict(state['optimizer']);offset=state['trainedSteps']
    if state.get('augmentation_rng'):rng.bit_generator.state=state['augmentation_rng']
    if state.get('rng_state')is not None:torch.set_rng_state(state['rng_state'])
  if architecture==ARCH_RESIDUAL and state:
   from .residual_classifier import assert_holdout_disjoint
   assert_holdout_disjoint(state,{r['panel_id']:('train' if r['split']=='development' else r['split']) for r in d['samples']})
  for g in opt.param_groups:g['lr']=args.learning_rate
  def weights_sha():
   h=hashlib.sha256()
   for k,v in model.state_dict().items():h.update(k.encode());h.update(v.detach().numpy().tobytes())
   return h.hexdigest()
  def development_objective():
   model.eval();losses=[];matrix=np.zeros((2,2),int);abstentions=0
   with torch.inference_mode():
    for image,target,_ in samples:
     logits=model(torch.from_numpy(image[None]));truth=torch.tensor([target]);losses.append(float(torch.nn.functional.cross_entropy(logits,truth)))
     prob=torch.softmax(logits,1).numpy()[0];matrix[target,int(np.argmax(prob))]+=1
     if float(prob.max())<.8 or abs(float(prob[0]-prob[1]))<.2:abstentions+=1
   model.train();return dict(mean_cross_entropy=float(np.mean(losses)),confusion_known_argmax=matrix.tolist(),label_agreement=float(np.trace(matrix)/matrix.sum()),abstentions_at_default_threshold=abstentions,
    scope='same train/development RGB contexts, resubstitution diagnostic; not independent accuracy')
  initial=weights_sha();initial_objective=development_objective();counts={c:sum(s[1]==i for s in samples)for i,c in enumerate(CLASS_NAMES)};config=vars(args).copy();config.pop('operation',None)
  audit=dict(config=config,architecture=architecture,dataset_sha256=file_sha(path),training_policy=d['policy'],training_scope=d['training_scope'],
   class_counts=counts,panel_splits={r['panel_id']:r['split']for r in rows},initialization=lineage,source_code_sha256=file_sha(__file__),
   independent_metrics=None,scope='Known-role supervised RGB contexts; no existence, segmentation, or independent accuracy claim')
  _write(out/'config.json',audit);snap=out/'source_snapshot';snap.mkdir();(snap/'classification.py').write_bytes(Path(__file__).read_bytes());(snap/'classification_dataset.py').write_bytes(Path(__file__).with_name('data').joinpath('classification_dataset.py').read_bytes())
  log=[];start=time.perf_counter();model.train();coverage=np.zeros(len(samples),int)
  balanced=None
  if architecture==ARCH_RESIDUAL:
   if args.batch_size<2 or args.batch_size%2:raise ValueError('Residual training uses an even Jet/Drain-balanced batch size')
   from .residual_classifier import BalancedSampler,augmented
   balanced=BalancedSampler(samples,rng)
  with(out/'train.jsonl').open('w',encoding='utf-8')as f:
   for step in range(1,args.steps+1):
    indices=balanced.batch(args.batch_size)if balanced else rng.integers(len(samples),size=args.batch_size);np.add.at(coverage,indices,1)
    x=torch.from_numpy(np.stack([augmented(samples[i][0],rng)if balanced else samples[i][0]for i in indices]));y=torch.tensor([samples[i][1]for i in indices],dtype=torch.long)
    opt.zero_grad(set_to_none=True);logits=model(x);loss=torch.nn.functional.cross_entropy(logits,y)
    if not torch.isfinite(loss):raise ValueError('Classifier nonfinite loss')
    loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5);opt.step()
    row=dict(step=offset+step,loss=float(loss.detach()),sample_npz_sha256=[rows[i]['sha256']for i in indices]);f.write(json.dumps(row)+'\n');f.flush();log.append(row)
    if step==1 or step%10==0:print(json.dumps(row),flush=True)
  source_state=state
  state=dict(architecture=architecture,label_contract=CONTRACT,class_names=list(CLASS_NAMES),input_normalization=INPUT,
   model=model.state_dict(),optimizer=opt.state_dict(),trainedSteps=offset+args.steps,training_policy=d['policy'],training_scope=d['training_scope'],
   dataset_sha256=file_sha(path),class_counts=counts,crop_size=d['crop_size'],context_scale=d['context_scale'],panel_splits=audit['panel_splits'],
   unknown_semantics='abstain_not_background',initialization=lineage,config=config,rng_state=torch.get_rng_state(),augmentation_rng=rng.bit_generator.state)
  if architecture==ARCH_RESIDUAL:
   prior=(source_state or{});same=prior.get('architecture')==ARCH_RESIDUAL
   state.update(training_state='pseudo_finetuned' if d['policy']=='pseudo_diagnostic' else 'supervised_finetuned',optimizer_updates_this_architecture=offset+args.steps,optimizer_updates_this_run=args.steps,source_training_steps=prior.get('source_training_steps',0)if same else prior.get('trainedSteps',0),source_checkpoint_sha256=prior.get('source_checkpoint_sha256')if same else prior.get('_loaded_checkpoint_sha256'),source_architecture=ARCH_CENTER,source_training_panel_ids=sorted(set(prior.get('source_training_panel_ids',[]))|{k for k,v in prior.get('panel_splits',{}).items()if v in ('development','train')}|set(audit['panel_splits'])),validation_selection_panel_ids=list(prior.get('validation_selection_panel_ids',[])))
  _save_checkpoint(out/'last.pt',state)
  inference={k:v for k,v in state.items()if k not in ('optimizer','rng_state','augmentation_rng')};_save_checkpoint(out/'inference.pt',inference)
  final_objective=development_objective()
  report=dict(**audit,trainedSteps=offset+args.steps,optimizer_updates_this_run=args.steps,unique_gradient_samples=int((coverage>0).sum()),training_samples=len(samples),minimum_exposures=int(coverage.min()),sampler='balanced_shuffled_class_queues'if balanced else'uniform_random',first_loss=log[0]['loss'],last_loss=log[-1]['loss'],initial_development_objective=initial_objective,final_development_objective=final_objective,parameters_changed=initial!=weights_sha(),
   initial_weights_sha256=initial,final_weights_sha256=weights_sha(),checkpoint_sha256=file_sha(out/'last.pt'),inference_sha256=file_sha(out/'inference.pt'),elapsed_seconds=time.perf_counter()-start)
  _write(out/'training_report.json',report);return report
 finally:lock.unlink(missing_ok=True)

def predict_classifier(checkpoint,image,instances,output=None,threads=4,confidence=.8,margin=.2,allow_synthetic=False):
 import gzip
 from PIL import Image,ImageOps
 if not 0<=confidence<=1 or not 0<=margin<=1:raise ValueError('Invalid abstention thresholds')
 blob=Path(image).read_bytes()
 with Image.open(io.BytesIO(blob))as im:rgb=np.asarray(ImageOps.exif_transpose(im).convert('RGB')).copy()
 if isinstance(instances,(str,Path)):
  p=Path(instances);data=json.loads(gzip.decompress(p.read_bytes()).decode('utf-8')if p.suffix=='.gz'else p.read_text(encoding='utf-8'))
 else:data=instances
 digest=hashlib.sha256(rgb.tobytes()).hexdigest();claim=data.get('source_pixel_sha256',data.get('sourcePixelSHA256'))
 if claim!=digest:raise ValueError('Classifier instance/source RGB SHA mismatch')
 rows=data.get('instances')
 if rows is None:
  rows=[];seen=set()
  for bucket in ('contours','outerBoundaryReviews','sourcePositionReviews'):
   for c in data.get(bucket,[]):
    ident=c.get('instanceId')
    if ident in seen:continue
    if not ident:raise ValueError('Native classifier row needs stable instanceId')
    seen.add(ident);rows.append(c)
 model=None;state=None
 if checkpoint:
  import torch
  torch.set_num_threads(threads);model,state=load_classifier(checkpoint,allow_synthetic)
 result=[]
 for c in rows:
  ident=c.get('instance_id',c.get('instanceId'));canonical=c
  if'outer'not in c:
   # Native source-coordinate fields only; never guess rectified geometry.
   source_center=c.get('sourceFittedCenter',c.get('sourceReviewCenter'))
   source_polygon=c.get('contourPoints')or c.get('sourceReviewPoints')
   canonical=dict(center=dict(xy=source_center),observed_source_polygon=source_polygon,classification_context=c.get('classification_context',{}))
   if not canonical['classification_context']and c.get('sourceRadius')is not None:canonical['classification_context']=dict(coordinate_space='source',radius=c['sourceRadius'])
  box=context_box(canonical,state['context_scale']if state else 2.5);pred=dict(instance_id=ident,physical_role='unknown',class_scores=None,confidence=None,
   confidence_role='uncalibrated_classifier_score_not_existence',changes_geometry=False,reason='classifier_not_available'if model is None else'no_source_context')
  if model is not None and box is not None:
   import torch
   sample,crop=crop_context(rgb,box,state['crop_size'])
   with torch.inference_mode():prob=torch.softmax(model(torch.from_numpy(sample.transpose(2,0,1).astype(np.float32)[None]/255)),1).numpy()[0]
   i=int(np.argmax(prob));score=float(prob[i]);difference=abs(float(prob[0]-prob[1]));accepted=score>=confidence and difference>=margin
   pred.update(physical_role=CLASS_NAMES[i]if accepted else'unknown',class_scores={k:float(v)for k,v in zip(CLASS_NAMES,prob)},confidence=score,reason='uncalibrated_prediction'if accepted else'abstained',crop=crop)
  result.append(pred)
 out=dict(schema_version='imprint-physical-role-predictions-v1',source_pixel_sha256=digest,source_encoded_sha256=hashlib.sha256(blob).hexdigest(),
  checkpoint_sha256=state['_loaded_checkpoint_sha256']if state else None,training_policy=state['training_policy']if state else None,class_names=['unknown',*CLASS_NAMES],
  predictions=result,independent_metrics=None,classification_never_confirms_presence_or_outer=True)
 if output:_write(output,out)
 return out

def export_classifier(args):
 import torch,onnxruntime as ort
 torch.set_num_threads(args.threads);path,d,rows,samples=read_class_dataset(args.dataset)
 model,state=load_classifier(args.checkpoint,allow_synthetic=d.get('training_scope')=='synthetic_contract_only')
 if state['dataset_sha256']!=file_sha(path):raise ValueError('Export parity input must bind the training dataset')
 out=Path(args.out_dir);out.mkdir(parents=True,exist_ok=True)
 if(out/'classifier.onnx').exists():raise ValueError('Use a new classifier export directory')
 x=torch.from_numpy(np.stack([samples[0][0]]));dest=out/'classifier.onnx'
 torch.onnx.export(model,x,dest,input_names=['rgb'],output_names=['role_logits'],opset_version=18,dynamo=True,verbose=False,external_data=False)
 options=ort.SessionOptions();options.intra_op_num_threads=args.threads;options.inter_op_num_threads=1;session=ort.InferenceSession(str(dest),sess_options=options,providers=['CPUExecutionProvider'])
 checks=[]
 for image,_,meta in samples[:min(8,len(samples))]:
  tensor=image[None]
  with torch.inference_mode():a=model(torch.from_numpy(tensor)).numpy()
  b=session.run(None,{'rgb':tensor})[0];maximum=float(np.max(abs(a-b)));checks.append(dict(instance_id=meta['instance_id'],max_abs=maximum,passed=maximum<=1e-5))
 if not all(c['passed']for c in checks):raise ValueError('Classifier ONNX parity failed')
 report=dict(checkpoint_sha256=state['_loaded_checkpoint_sha256'],onnx_sha256=file_sha(dest),dataset_sha256=file_sha(path),architecture=state['architecture'],
  class_names=list(CLASS_NAMES),unknown_semantics='client abstention; not background logit',checks=checks,tolerance=1e-5,independent_accuracy=None,
  input_normalization=INPUT,crop_size=state['crop_size'],training_scope=state['training_scope'])
 _write(out/'export_report.json',report);return report

def select_classifier(registry,checkpoint=None,disable=False,rollback=False,allow_synthetic=False):
 from .registry import registry_lock
 path=Path(registry)
 with registry_lock(path):
  old=json.loads(path.read_text(encoding='utf-8'))if path.exists()else dict(default='classic',selected=None,history=[])
  previous=old.get('classifier',dict(selected=None,history=[]));history=previous.get('history',[])
  if rollback:
   if not history:raise ValueError('No previous classifier selection')
   selected=history[-1]['selected'];history=history[:-1]
   if selected:
    _,s=load_classifier(selected['checkpoint'],allow_synthetic)
    if s['_loaded_checkpoint_sha256']!=selected['sha256']:raise ValueError('Previous classifier bytes changed')
  else:
   selected=None
   if not disable:
    source=Path(checkpoint).resolve();blob=source.read_bytes();digest=hashlib.sha256(blob).hexdigest();folder=path.resolve().parent/'classifiers';folder.mkdir(exist_ok=True)
    cache=folder/(digest+'.pt')
    if cache.exists()and file_sha(cache)!=digest:raise ValueError('Immutable classifier cache changed')
    if not cache.exists():
     temporary=folder/(digest+'.'+uuid.uuid4().hex+'.tmp');temporary.write_bytes(blob)
     try:load_classifier(temporary,allow_synthetic);os.replace(temporary,cache)
     finally:temporary.unlink(missing_ok=True)
    _,s=load_classifier(cache,allow_synthetic);selected=dict(checkpoint=str(cache),source_checkpoint_path=str(source),sha256=s['_loaded_checkpoint_sha256'],trainedSteps=s['trainedSteps'],policy=s['training_policy'],role='uncalibrated_diagnostic_class_candidate')
   history=history+[dict(timestamp=time.time(),selected=previous.get('selected'))]
  value={**old,'classifier':dict(selected=selected,history=history,segmentation_selection_unchanged=True)};_write(path,value);return value

def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='operation',required=True)
 q=sub.add_parser('prepare_classifier');q.add_argument('--manifest',required=True);q.add_argument('--annotations',nargs='*');q.add_argument('--output',required=True);q.add_argument('--crop-size',type=int,default=96);q.add_argument('--context-scale',type=float,default=2.5);q.add_argument('--policy',choices=['verified_supervision','pseudo_diagnostic'],default='verified_supervision')
 q=sub.add_parser('train_classifier');q.add_argument('--dataset',required=True);q.add_argument('--run-dir',required=True);q.add_argument('--steps',type=int,default=100);q.add_argument('--batch-size',type=int,default=8);q.add_argument('--threads',type=int,default=4);q.add_argument('--seed',type=int,default=20261212);q.add_argument('--learning-rate',type=float,default=.001);q.add_argument('--architecture',choices=[ARCH_GLOBAL,ARCH_CENTER,ARCH_RESIDUAL]);g=q.add_mutually_exclusive_group();g.add_argument('--init-checkpoint');g.add_argument('--resume')
 q=sub.add_parser('predict_classifier');q.add_argument('--checkpoint');q.add_argument('--image',required=True);q.add_argument('--instances',required=True);q.add_argument('--output',required=True);q.add_argument('--threads',type=int,default=4);q.add_argument('--confidence',type=float,default=.8);q.add_argument('--margin',type=float,default=.2)
 q=sub.add_parser('export_classifier');q.add_argument('--checkpoint',required=True);q.add_argument('--dataset',required=True);q.add_argument('--out-dir',required=True);q.add_argument('--threads',type=int,default=4)
 q=sub.add_parser('classifier_select');q.add_argument('--registry',required=True);g=q.add_mutually_exclusive_group(required=True);g.add_argument('--checkpoint');g.add_argument('--disable',action='store_true');g.add_argument('--rollback',action='store_true')
 a=p.parse_args(argv)
 if a.operation=='prepare_classifier':r=prepare_classifier(a.manifest,a.annotations,a.output,a.crop_size,a.context_scale,a.policy)
 elif a.operation=='train_classifier':r=train_classifier(a)
 elif a.operation=='predict_classifier':r=predict_classifier(a.checkpoint,a.image,a.instances,a.output,a.threads,a.confidence,a.margin)
 elif a.operation=='export_classifier':r=export_classifier(a)
 else:r=select_classifier(a.registry,a.checkpoint,a.disable,a.rollback)
 print(json.dumps(r,ensure_ascii=False,allow_nan=False));return r

if __name__=='__main__':main()
