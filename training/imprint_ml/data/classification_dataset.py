"""Independent instance-RGB role supervision; unknown is never background.

 Outer geometry is only a crop hint, not class truth. The segmentation contract
 and its three valid masks are not modified by preparing this dataset.
"""
import copy,hashlib,json,math
from pathlib import Path
import numpy as np
from PIL import Image
from .image_sources import load_verified_rgb,_decode
from ..contracts.learning_workspace import (validate_annotation,validate_dataset_manifest,AnnotationError,
 VERIFIED_SOURCES,outer_geometry,is_deleted_instance,approximate_geometry,validate_provenance)

SCHEMA='imprint-prepared-classification-v1'
CLASS_NAMES=('Jet','Drain')
INPUT='RGB float32 CHW uint8/255'

def file_sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save_json(path,obj):Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def _inside(point,poly):
 x,y=point;yes=False
 for a,b in zip(poly,poly[1:]+poly[:1]):
  if(a[1]>y)!=(b[1]>y)and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:yes=not yes
 return yes

def context_box(instance,context_scale=2.5):
 explicit=instance.get('classification_context',instance.get('physical_role_annotation',{}).get('context',{}))
 if explicit.get('coordinate_space','source')!='source':raise AnnotationError('Classifier context must use source pixels')
 if explicit.get('bbox')is not None:
  box=np.asarray(explicit['bbox'],float)
  if box.shape!=(4,)or not np.isfinite(box).all()or box[2]<=box[0]or box[3]<=box[1]:raise AnnotationError('Invalid classifier context bbox')
  return box.tolist()
 points=outer_geometry(instance)or instance.get('inner_body',{}).get('polygon')or instance.get('observed_source_polygon')
 if points is not None:
  q=np.asarray(points,float);lo=q.min(0);hi=q.max(0);center=(lo+hi)/2;side=max(hi-lo)*context_scale
 else:
  center=instance.get('center',{}).get('xy');r=explicit.get('radius')
  if center is None or r is None:return None
  center=np.asarray(center,float);side=float(r)*2*context_scale
 if not np.isfinite(side)or side<=0:raise AnnotationError('Classifier context has no finite extent')
 return [float(center[0]-side/2),float(center[1]-side/2),float(center[0]+side/2),float(center[1]+side/2)]

def crop_context(rgb,box,crop_size=96):
 if not 16<=crop_size<=512:raise AnnotationError('Classifier crop size must be 16..512')
 lo=np.floor(box[:2]).astype(int);hi=np.ceil(box[2:]).astype(int);side=int(max(hi-lo))
 center=(lo+hi)/2;lo=np.floor(center-side/2).astype(int);hi=lo+side
 if side<=0 or side>max(rgb.shape[:2])*8:raise AnnotationError('Classifier crop extent invalid')
 out=np.full((side,side,3),255,np.uint8);x0,y0=np.maximum(lo,0);x1,y1=np.minimum(hi,[rgb.shape[1],rgb.shape[0]])
 if x1<=x0 or y1<=y0:raise AnnotationError('Classifier crop has no source pixels')
 out[y0-lo[1]:y1-lo[1],x0-lo[0]:x1-lo[0]]=rgb[y0:y1,x0:x1]
 resized=np.asarray(Image.fromarray(out).resize((crop_size,crop_size),Image.Resampling.BILINEAR)).copy()
 scale=crop_size/side;H=[[scale,0,scale*(.5-lo[0])-.5],[0,scale,scale*(.5-lo[1])-.5],[0,0,1]]
 return resized,dict(source_bbox=[*lo.tolist(),*hi.tolist()],source_to_crop=H,padding_pixels=int(side*side-max(0,x1-x0)*max(0,y1-y0)),
  crop_size=crop_size,resize='Pillow bilinear; pixel-center affine recorded',input_channels='original upright RGB only')

def _annotation_inputs(doc,base,annotations):
 values=annotations if annotations is not None else doc.get('annotation_files',[])
 if isinstance(values,(dict,str,Path)):values=[values]
 out={}
 for item in values:
  p=None if isinstance(item,dict)else Path(item)
  if p is not None and not p.is_absolute():p=p.resolve()if annotations is not None and p.exists()else base/p
  a=item if p is None else json.loads(p.read_text(encoding='utf-8'));validate_annotation(a)
  if a['photo_id']in out:raise AnnotationError('One selected annotation revision per photo is required')
  out[a['photo_id']]=(a,file_sha(p)if p is not None else hashlib.sha256(json.dumps(a,sort_keys=True).encode()).hexdigest())
 return out

def prepare_classifier(manifest,annotations=None,output_dir=None,crop_size=96,context_scale=2.5,policy='verified_supervision'):
 if policy not in ('verified_supervision','pseudo_diagnostic'):raise AnnotationError('Unknown class training policy')
 if not 1<=context_scale<=8:raise AnnotationError('Classifier context scale must be 1..8')
 path=None if isinstance(manifest,dict)else Path(manifest).resolve();doc=manifest if path is None else json.loads(path.read_text(encoding='utf-8'));validate_dataset_manifest(doc)
 base=path.parent if path else Path.cwd();out=Path(output_dir).resolve();out.mkdir(parents=True,exist_ok=True)
 if(out/'index.json').exists():raise AnnotationError('Use a new classifier dataset directory; prior artifacts are immutable')
 amap=_annotation_inputs(doc,base,annotations);photos={p['photo_id']:p for p in doc['photos']}
 confirmed={}
 for pid,(a,_)in amap.items():
  for c in a.get('instances',[]):
   label=c.get('physical_role_annotation',{})
   if label.get('state')=='confirmed'and label.get('provenance',{}).get('source')in VERIFIED_SOURCES:
    confirmed[pid+'/'+c['instance_id']]=label['label']
 samples=[];pending=[];normal_records=[];decoded={};synthetic=doc.get('training_scope')=='synthetic_contract_only'
 for pid,(a,annotation_sha)in amap.items():
  photo=photos[pid]
  if a['source_pixel_sha256']!=photo['source']['pixel_sha256']:raise AnnotationError('Class annotation source SHA mismatch')
  rgb=None
  for c in a.get('instances',[]):
   if is_deleted_instance(c,a):pending.append(dict(photo_id=pid,instance_id=c['instance_id'],reason='deleted_is_not_background'));continue
   label=c.get('physical_role_annotation',{});role=c.get('physical_role','unknown');source=label.get('provenance',{}).get('source')
   verified=role in CLASS_NAMES and label.get('state')=='confirmed'and source in VERIFIED_SOURCES
   evidence=label.get('identity_evidence',{})
   refs=evidence.get('confirmed_reference_ids',[])
   grounded=bool(refs)and all(confirmed.get(r)==role for r in refs)and evidence.get('kind')=='matched_confirmed_class_references'
   pseudo=role in CLASS_NAMES and label.get('state')=='candidate'and source in ('algorithm_pseudo','agent_reviewed')and grounded
   if not label.get('supervision',False)or not(verified or(policy=='pseudo_diagnostic'and pseudo)):
    pending.append(dict(photo_id=pid,instance_id=c['instance_id'],reason='unknown_or_unconfirmed_class',physical_role=role,source=source));continue
   xy=c.get('center',{}).get('xy')
   roi=a.get('training_roi')
   if roi and(xy is None or not _inside(xy,roi['polygon'])):
    pending.append(dict(photo_id=pid,instance_id=c['instance_id'],reason='outside_class_training_roi_ignore'));continue
   box=context_box(c,context_scale)
   if box is None:pending.append(dict(photo_id=pid,instance_id=c['instance_id'],reason='no_measured_context_extent'));continue
   if rgb is None:
    def resolve(value):
     p=Path(value);return p if p.is_absolute()else(base/p).resolve()
    rgb,decode=load_verified_rgb(photo,resolve)
    if photo['image_space']!='source':
     encoded=photo['source'].get('encoded_path')
     if not encoded:raise AnnotationError('Classifier requires original upright source RGB, not rectified-only pixels')
     rgb,source_decode=_decode(resolve(encoded));decode['classifier_source_decode']=source_decode
    decoded[pid]=decode
   image,crop=crop_context(rgb,box,crop_size)
   meta=dict(schema_version=SCHEMA,policy=policy,photo_id=pid,panel_id=photo['panel_id'],split=photo['split'],instance_id=c['instance_id'],
    label=role,class_index=CLASS_NAMES.index(role),valid_class=True,annotation_revision=a['revision'],annotation_sha256=annotation_sha,
    provenance=copy.deepcopy(label['provenance']),identity_evidence=copy.deepcopy(evidence),source_pixel_sha256=a['source_pixel_sha256'],
    source_encoded_sha256=photo['source'].get('encoded_sha256',photo['image_file_sha256']),input_normalization=INPUT,
    crop=crop,approximate_geometry=approximate_geometry(c),class_does_not_confirm_outer=True,verified_decode=decoded[pid])
   name=f'class-{len(samples):05d}.npz';dest=out/name
   np.savez_compressed(dest,image=image.transpose(2,0,1).astype(np.float32)/255,image_uint8=image,class_target=np.asarray(meta['class_index'],np.int64),valid_class=np.asarray(True,np.bool_),metadata_json=np.asarray(json.dumps(meta,ensure_ascii=False,sort_keys=True)))
   samples.append(dict(npz=name,sha256=file_sha(dest),photo_id=pid,panel_id=photo['panel_id'],split=photo['split'],instance_id=c['instance_id'],label=role,class_index=meta['class_index'],annotation_sha256=annotation_sha))
   ref=label.get('reference_sample',{})
   if verified and ref.get('enabled')and ref.get('normal_status')=='normal'and ref.get('provenance',{}).get('source')in VERIFIED_SOURCES:
    validate_provenance(ref['provenance'])
    g=c.get('manual_geometry',{});q=outer_geometry(c);measurement=None
    if approximate_geometry(c):measurement=dict(kind='manual_approximate',radius=g.get('radius'),radii=g.get('radii'))
    elif c.get('outer',{}).get('state')=='complete'and q:
     q=np.asarray(q,float);area=abs(float(np.sum(q[:,0]*np.roll(q[:,1],-1)-q[:,1]*np.roll(q[:,0],-1))))/2;measurement=dict(kind='confirmed_photo_traced_outer',area_px2=area)
    normal_records.append(dict(photo_id=pid,instance_id=c['instance_id'],label=role,condition=ref.get('condition','unknown'),measurement=measurement,provenance=ref['provenance']))
 counts={name:sum(s['label']==name for s in samples)for name in CLASS_NAMES}
 index=dict(schema_version=SCHEMA,dataset_version=doc.get('dataset_version',SCHEMA),policy=policy,training_policy=policy,
  preparation_policy=policy,class_names=list(CLASS_NAMES),unknown_semantics='ignore_and_abstain_not_background',input_normalization=INPUT,crop_size=crop_size,context_scale=context_scale,
  samples=samples,pending_instances=pending,class_counts=counts,trainable=all(counts.values()),reason=None if all(counts.values())else'Both Jet and Drain need independently evidenced class supervision',
  manifest_sha256=file_sha(path)if path else hashlib.sha256(json.dumps(doc,sort_keys=True).encode()).hexdigest(),
  training_scope='synthetic_contract_only'if synthetic else'development_classification_not_independent_accuracy',formal_metrics=None,
  normal_reference_records=normal_records,normal_statistics_not_inferred_from_class=True,source_code_sha256=file_sha(__file__))
 save_json(out/'index.json',index);return index
