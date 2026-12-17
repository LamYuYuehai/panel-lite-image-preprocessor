"""Prepare source RGB patches with independently valid center/FG/boundary heads.

python -m imprint_ml.data.prepare_dataset --manifest data/manifest.json \
    --output runs/dataset --policy pseudo_diagnostic
Never infers labels from a missing algorithm detection or from unlabeled pixels.
"""
from __future__ import annotations
import argparse,copy,hashlib,json,math,time
from pathlib import Path
import numpy as np
from PIL import Image
from imprint_ml.contracts.learning_workspace import (HEADS,HEAD_SEMANTICS,AnnotationError,
 validate_annotation,validate_dataset_manifest,provenance_allowed,VERIFIED_SOURCES,
 manual_geometry_points,outer_geometry,approximate_geometry,is_deleted_instance,deleted_instance_ids)
from imprint_ml.data.image_sources import load_verified_rgb
from imprint_ml.data.validated_annotation import (validated_annotation,_is_validated_annotation,_read_validated_annotation)

TARGET_VERSION='imprint-targets-v1'

def _annotation_document(annotation):
 return _read_validated_annotation(annotation)if _is_validated_annotation(annotation)else annotation

def _annotation_for_render(annotation,photo):
 if _is_validated_annotation(annotation):return _read_validated_annotation(annotation,photo)
 validate_annotation(annotation,photo['photo_id'],photo['source']['pixel_sha256'])
 return annotation

def file_sha256(path):
 h=hashlib.sha256()
 with Path(path).open('rb')as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()

def transform_points(points,matrix):
 a=np.asarray(points,dtype=np.float64).reshape(-1,2);h=np.c_[a,np.ones(len(a))]@np.asarray(matrix,dtype=float).T
 if not np.isfinite(h).all()or np.any(abs(h[:,2])<1e-12):raise AnnotationError('Nonfinite/projective-horizon annotation transform')
 return h[:,:2]/h[:,2,None]

def polygon_mask(points,width,height):
 """Strict polygon interior at integer pixel centers; no convex hull/repair."""
 p=np.asarray(points,float);yy,xx=np.mgrid[:height,:width];inside=np.zeros((height,width),bool);on=np.zeros_like(inside)
 for a,b in zip(p,np.roll(p,-1,axis=0)):
  edge=b-a;cross=(xx-a[0])*edge[1]-(yy-a[1])*edge[0]
  on|=(abs(cross)<1e-8)&(xx>=min(a[0],b[0])-1e-8)&(xx<=max(a[0],b[0])+1e-8)&(yy>=min(a[1],b[1])-1e-8)&(yy<=max(a[1],b[1])+1e-8)
  if abs(edge[1])>1e-14:
   crossing=((a[1]>yy)!=(b[1]>yy))&(xx<(edge[0]*(yy-a[1])/edge[1]+a[0]));inside^=crossing
 return inside&~on

def path_distance(points,width,height,closed=False):
 p=np.asarray(points,float);yy,xx=np.mgrid[:height,:width];best=np.full((height,width),np.inf)
 segments=list(zip(p[:-1],p[1:]))
 if closed:segments.append((p[-1],p[0]))
 for a,b in segments:
  v=b-a;den=float(v@v)
  if den<1e-16:distance=(xx-a[0])**2+(yy-a[1])**2
  else:
   t=np.clip(((xx-a[0])*v[0]+(yy-a[1])*v[1])/den,0.,1.);distance=(xx-a[0]-t*v[0])**2+(yy-a[1]-t*v[1])**2
  np.minimum(best,distance,out=best)
 return np.sqrt(best)

def _head_enabled(instance,head,provenance,policy):
 return bool(instance.get('supervision',{}).get(head,False)and provenance_allowed(provenance,policy))

def nominate_supervised_patches(annotations,photos,patch_size,policy,center_sigma=2.,boundary_sigma=1.25):
 """Nominate only explicit, policy-eligible supervision, never unknown sites.

This chooses search windows, not labels. render_targets remains the sole pixel
authority, including ROI, ignore, overlap, truncation and per-head provenance.
Large source paths/regions receive enough windows to cover their full extent.
"""
 patches=[];seen=set();summary=dict(kind='eligible_supervision_only_v1',eligible_instance_count=0,eligible_region_count=0,
  unknown_or_disabled_instance_count=0,skipped_negative_regions=[],unreviewed_pixels_default_ignore=True)
 margin=int(math.ceil(4*max(center_sigma,boundary_sigma)))
 def add(pid,points,M,pad):
  q=transform_points(points,M);lo=q.min(0)-pad;hi=q.max(0)+pad
  starts=[]
  for axis in range(2):
   if hi[axis]-lo[axis]+1<=patch_size:values=[int(round((lo[axis]+hi[axis])/2-patch_size/2))]
   else:
    first=int(math.floor(lo[axis]));last=int(math.ceil(hi[axis]))
    values=list(range(first,last+1,patch_size))
   starts.append(values)
  for y in starts[1]:
   for x in starts[0]:
    key=(pid,x,y,patch_size,patch_size)
    if key in seen:continue
    seen.add(key);patches.append(dict(patch_id=f'{pid}-supervised-{len(patches):05d}',photo_id=pid,x=x,y=y,width=patch_size,height=patch_size))
 for pid,a in annotations.items():
  a=_annotation_document(a)
  photo=photos[pid];M=photo['H']if photo['image_space']=='rectified'else np.eye(3)
  for original in a.get('instances',[]):
   if is_deleted_instance(original,a)or original['presence']['state']!='present':summary['unknown_or_disabled_instance_count']+=1;continue
   outer=original['outer'];center=original.get('center',{});geometry=original.get('manual_geometry',{})
   if geometry.get('center')is not None and center.get('state')!='confirmed':center=dict(xy=geometry['center'],state='candidate',provenance=geometry.get('provenance',outer['provenance']))
   enabled=False;closed=outer['state']in('complete','candidate_complete');approximate=approximate_geometry(original)
   if center.get('xy')is not None and center.get('state')in('candidate','confirmed')and _head_enabled(original,'center',center.get('provenance',{}),policy):
    add(pid,[center['xy']],M,margin);enabled=True
   if closed and _head_enabled(original,'foreground',outer['provenance'],policy):
    add(pid,outer_geometry(original),M,0);enabled=True
   if closed and not approximate:
    paths=[dict(points=outer_geometry(original),provenance=outer['provenance'])]
   else:paths=outer.get('arcs',[])
   for arc in paths:
    if _head_enabled(original,'boundary',arc.get('provenance',outer['provenance']),policy):add(pid,arc['points'],M,margin);enabled=True
   summary['eligible_instance_count'if enabled else'unknown_or_disabled_instance_count']+=1
  for region in a.get('regions',[])+a.get('ignore_regions',[]):
   if region['kind']not in('negative','complete_review')or not region['heads']:continue
   if region['kind']=='complete_review'and region['provenance']['source']not in VERIFIED_SOURCES:
    raise AnnotationError('Nonhuman complete_review cannot establish exhaustive background; use explicit local labels and evidenced blank negative regions')
   if not provenance_allowed(region['provenance'],policy):continue
   if region['kind']=='negative'and region['provenance']['source']not in VERIFIED_SOURCES:
    evidence=region.get('negative_evidence',{})
    if not(evidence.get('kind')=='clearly_blank_source'and evidence.get('reviewed_original_rgb')is True and evidence.get('source_pixel_sha256')==a['source_pixel_sha256']and evidence.get('rationale')):
     summary['skipped_negative_regions'].append(dict(photo_id=pid,region_id=region['region_id'],reason='agent_negative_has_no_explicit_blank_source_evidence'));continue
   add(pid,region['polygon'],M,0);summary['eligible_region_count']+=1
 summary['nominated_patches']=len(patches)
 return patches,summary

def render_targets(annotation,photo,patch,policy='verified_only',center_sigma=2.,boundary_sigma=1.25,ignore_truncated_centers=True):
 """Return three HW targets/masks. Geometry is source→rectified→patch.

Positive-only local labels are valid only on their positive support. Zeros
become supervised negatives exclusively in explicit negative/complete-review
regions. Unknown, disputed, unobservable and padding override all other masks.
"""
 annotation=_annotation_for_render(annotation,photo)
 if center_sigma<=0 or boundary_sigma<=0:raise AnnotationError('Target sigmas must be positive')
 w,h=int(patch['width']),int(patch['height']);offset=np.array([patch['x'],patch['y']],float)
 matrix=photo['H']if photo['image_space']=='rectified'else np.eye(3)
 def local(points):return transform_points(points,matrix)-offset
 targets={head:np.zeros((h,w),np.float32)for head in HEADS};valid={head:np.zeros((h,w),bool)for head in HEADS}
 negative={head:np.zeros((h,w),bool)for head in HEADS};ignore={head:np.zeros((h,w),bool)for head in HEADS}
 metadata={'target_version':TARGET_VERSION,'policy':'verified_supervision'if policy in ('verified_only','verified_supervision')else policy,'preparation_policy':policy,'instance_ids':[],'truncated_instance_ids':[],'formal_complete_instance_ids':[],
           'provenance_sources':{head:[]for head in HEADS},'unreviewed_pixels_default_ignore':True,'no_implicit_background':True,
           'approximate_geometry_instance_ids':[],'deleted_instances_are_not_background':True,'skipped_negative_regions':[]}
 complete_regions=[]
 for r in annotation.get('regions',[])+annotation.get('ignore_regions',[]):
  mask=polygon_mask(local(r['polygon']),w,h);kind=r['kind']
  if kind=='negative'and r['provenance']['source']not in VERIFIED_SOURCES:
   evidence=r.get('negative_evidence',{})
   if not(evidence.get('kind')=='clearly_blank_source'and evidence.get('reviewed_original_rgb')is True and evidence.get('source_pixel_sha256')==annotation['source_pixel_sha256']and evidence.get('rationale')):
    metadata['skipped_negative_regions'].append(dict(region_id=r['region_id'],reason='agent_negative_has_no_explicit_blank_source_evidence'));continue
  if kind=='complete_review'and r['provenance']['source']not in VERIFIED_SOURCES:
   # An AI's incomplete candidate list is not an exhaustive background survey.
   raise AnnotationError('Nonhuman complete_review cannot establish exhaustive background; use explicit local labels and evidenced blank negative regions')
  for head in r['heads']:
   if kind in ('ignore','unobservable'):ignore[head]|=mask
   elif provenance_allowed(r['provenance'],policy):
    valid[head]|=mask
    if kind=='negative':negative[head]|=mask
    if kind=='complete_review':complete_regions.append((r,head,mask))
    metadata['provenance_sources'][head].append(r['provenance']['source'])
 yy,xx=np.mgrid[:h,:w]
 deleted=[]
 for key in ('deleted_instance_records','rejection_records'):
  deleted.extend(annotation.get(key,[]))
 deleted.extend({'original_instance':i}for i in annotation.get('instances',[])if is_deleted_instance(i))
 for record in deleted:
  prior=record.get('original_instance',{});points=outer_geometry(prior)or prior.get('observed_source_polygon')
  if points:
   q=local(points);lo=q.min(0);hi=q.max(0);mask=(xx>=lo[0])&(xx<=hi[0])&(yy>=lo[1])&(yy<=hi[1])
  else:
   center=record.get('position',prior.get('center',{}).get('xy'))
   if center is None:
    mask=np.ones((h,w),bool);metadata.setdefault('unlocalized_deletion_ignore',True)
   else:
    point=local([center])[0];radius=max(3.,4*center_sigma);mask=(xx-point[0])**2+(yy-point[1])**2<=radius**2
  for head in HEADS:ignore[head]|=mask
 for original in annotation.get('instances',[]):
  if is_deleted_instance(original,annotation):continue
  inst=copy.deepcopy(original)
  geometry=inst.get('manual_geometry',{})
  if geometry.get('center')is not None and inst.get('center',{}).get('state')!='confirmed':
   # A revised manual draw cannot retain a stale algorithm center as its weak
   # target. A separately confirmed center remains independently authoritative.
   inst['center']=dict(state='candidate',xy=geometry['center'],provenance=geometry.get('provenance',inst['outer']['provenance']))
   metadata.setdefault('manual_center_controls_used',[]).append(inst['instance_id'])
  ident=inst['instance_id'];presence=inst['presence'];outer=inst['outer'];center=inst.get('center',{});xy=center.get('xy')
  # A complete-review region may declare negative space only after accounting
  # for this head's known/unknown objects. Disabled or untrusted positive labels
  # cannot silently become all-background targets in that region.
  # Extent is needed only for exhaustive-review conflict checking. Thousands of
  # unreviewed candidate footprints must not be rasterized for every local crop.
  if complete_regions:
   extent_points=outer_geometry(inst)or inst.get('observed_source_polygon')
   extent=polygon_mask(local(extent_points),w,h)if extent_points is not None else np.zeros((h,w),bool)
   point=None if xy is None else local([xy])[0]
   if point is not None:
    ix,iy=np.rint(point).astype(int)
    if 0<=ix<w and 0<=iy<h:extent[iy,ix]=True
  allowed={
   'center':presence['state']=='present'and xy is not None and center.get('state')in ('candidate','confirmed')and _head_enabled(inst,'center',center.get('provenance',{}),policy),
   'foreground':presence['state']=='present'and outer['state']in ('complete','candidate_complete')and _head_enabled(inst,'foreground',outer['provenance'],policy),
   'boundary':presence['state']=='present'and outer['state']in ('complete','candidate_complete')and _head_enabled(inst,'boundary',outer['provenance'],policy),
  }
  for region,head,mask in complete_regions:
   if presence['state']=='absent'and provenance_allowed(presence['provenance'],policy):continue
   if not allowed[head]and np.any(mask&extent&~ignore[head]):
    raise AnnotationError('Unknown/disabled '+head+' supervision inside complete-review region requires explicit ignore: '+ident)
  if presence['state']!='present':continue
  current=None;truncated=bool(inst.get('truncated_by_capture',False))
  if outer['state']in ('complete','candidate_complete'):
   current=local(outer_geometry(inst));truncated|=bool(np.any(current[:,0]<0)or np.any(current[:,1]<0)or np.any(current[:,0]>w-1)or np.any(current[:,1]>h-1))
  approximate=bool(current is not None and approximate_geometry(inst));distance=None;uncertainty=0.
  if approximate:
   metadata['approximate_geometry_instance_ids'].append(ident)
   uncertainty=float(geometry.get('uncertainty_px',max(2.,.08*float(geometry.get('radius',min(geometry.get('radii',[25.,25.])))))))
   distance=path_distance(current,w,h,True)
   # A manually approximated contour is not a photograph-traced boundary.
   # Keep weak interior FG and center supervision independent; never teach an
   # ideal circular edge as exact outer truth or force an external BG collar.
   band=distance<=uncertainty
   ignore['foreground']|=band;ignore['boundary']|=polygon_mask(current,w,h)|band
  if truncated:metadata['truncated_instance_ids'].append(ident)
  metadata['instance_ids'].append(ident)
  if xy is not None:
   point=local([xy])[0]
   # A complete-review claim cannot turn a known unknown exterior into FG/BG.
   if outer['state']not in ('complete','candidate_complete'):
    for region,head,mask in complete_regions:
     ix,iy=np.rint(point).astype(int)
     if head in ('foreground','boundary')and 0<=ix<w and 0<=iy<h and mask[iy,ix]and not ignore[head][iy,ix]:
      raise AnnotationError('Unknown exterior inside complete-review '+head+' region requires explicit ignore: '+ident)
   if _head_enabled(inst,'center',center.get('provenance',{}),policy)and center.get('state')in ('candidate','confirmed')and not(truncated and ignore_truncated_centers):
    heat=np.exp(-((xx-point[0])**2+(yy-point[1])**2)/(2*center_sigma**2)).astype(np.float32);support=heat>=.001
    targets['center']=np.maximum(targets['center'],heat);valid['center']|=support
    metadata['provenance_sources']['center'].append(center['provenance']['source'])
  if current is not None and _head_enabled(inst,'foreground',outer['provenance'],policy):
   mask=polygon_mask(current,w,h);targets['foreground'][mask]=1.;valid['foreground']|=mask
   metadata['provenance_sources']['foreground'].append(outer['provenance']['source'])
  paths=[]
  if current is not None and not approximate:paths.append((current,True,outer['provenance']))
  else:paths.extend((local(a['points']),False,a.get('provenance',outer['provenance']))for a in outer.get('arcs',[]))
  for points,closed,provenance in paths:
   if not _head_enabled(inst,'boundary',provenance,policy):continue
   distance=path_distance(points,w,h,closed);heat=np.exp(-(distance**2)/(2*boundary_sigma**2)).astype(np.float32);support=heat>=.001
   targets['boundary']=np.maximum(targets['boundary'],heat);valid['boundary']|=support;metadata['provenance_sources']['boundary'].append(provenance['source'])
  if outer['state']=='complete'and outer['provenance']['source']in VERIFIED_SOURCES and not truncated and not approximate:metadata['formal_complete_instance_ids'].append(ident)
 roi=annotation.get('training_roi')
 if roi is not None:
  roi_mask=polygon_mask(local(roi['polygon']),w,h)
  for head in HEADS:ignore[head]|=~roi_mask
  metadata['training_roi']=copy.deepcopy(roi);metadata['outside_roi_is_ignore_not_background']=True
 for head in HEADS:
  if np.any(negative[head]&(targets[head]>.05)&~ignore[head]):raise AnnotationError('Explicit negative region conflicts with positive '+head+' annotation')
  valid[head]&=~ignore[head]
  targets[head][~valid[head]]=0.
  metadata['provenance_sources'][head]=sorted(set(metadata['provenance_sources'][head]))
  metadata.setdefault('valid_pixels',{})[head]=int(valid[head].sum())
  metadata.setdefault('positive_pixels',{})[head]=int(np.count_nonzero((targets[head]>.5)&valid[head]))
 return targets,valid,metadata

def prepare_dataset(manifest,annotations=None,output_dir=None,patch_size=256,policy='verified_only',center_sigma=2.,boundary_sigma=1.25):
 if policy=='verified_supervision':policy='verified_only'
 started=time.perf_counter();manifest_path=Path(manifest).resolve()if not isinstance(manifest,dict)else None
 doc=json.loads(manifest_path.read_text('utf-8'))if manifest_path else manifest;validate_dataset_manifest(doc)
 base=manifest_path.parent if manifest_path else Path.cwd();out=Path(output_dir or'prepared_dataset').resolve();out.mkdir(parents=True,exist_ok=True)
 if(out/'index.json').exists():raise AnnotationError('Use a new prepared dataset directory; historical NPZ/manifest bytes are immutable')
 def resolve(p):
  p=Path(p);return p if p.is_absolute()else(base/p).resolve()
 annotation_inputs=annotations if annotations is not None else doc.get('annotation_files',[])
 if isinstance(annotation_inputs,(str,Path,dict)):annotation_inputs=[annotation_inputs]
 amap={}
 for item in annotation_inputs:
  a=validated_annotation(json.loads(resolve(item).read_text('utf-8'))if not isinstance(item,dict)else item)
  pid=_read_validated_annotation(a)['photo_id']
  if pid in amap:raise AnnotationError('Supply exactly one selected revision per photo')
  amap[pid]=a
 photos={p['photo_id']:p for p in doc['photos']};patches=list(doc.get('patches',[]));nomination=dict(kind='explicit_manifest_patches')
 if not patches:
  for pid,p in photos.items():
   for n,patch in enumerate(p.get('patches',[])):
    if patch.get('photo_id',pid)!=pid:raise AnnotationError('Per-photo patch frame mismatch')
    patches.append(dict(patch,photo_id=pid,patch_id=patch.get('patch_id',f'{pid}-sourcepatch-{n:05d}')))
 if not patches:
  patches,nomination=nominate_supervised_patches(amap,photos,patch_size,policy,center_sigma,boundary_sigma)
 annotation_snapshot=out/'annotations';annotation_snapshot.mkdir(exist_ok=True);annotation_records=[]
 for no,(pid,a)in enumerate(amap.items()):
  a=_read_validated_annotation(a)
  dest=annotation_snapshot/f'annotation-{no:04d}.json';dest.write_text(json.dumps(a,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False),encoding='utf-8')
  annotation_records.append(dict(photo_id=pid,revision=a['revision'],path=str(dest.relative_to(out)),sha256=file_sha256(dest)))
 records=[];skipped=[];image_cache={};decode_records={}
 for patch in patches:
  pid=patch['photo_id'];photo=photos[pid];a=amap.get(pid)
  if a is None:skipped.append(dict(patch_id=patch['patch_id'],reason='no_selected_annotation_revision'));continue
  path=resolve(photo['image_path'])
  if pid not in image_cache:
   image_cache.clear();image_cache[pid],decode_records[pid]=load_verified_rgb(photo,resolve)
  image=image_cache[pid];w,h=int(patch['width']),int(patch['height']);x,y=int(patch['x']),int(patch['y'])
  targets,valid,meta=render_targets(a,photo,patch,policy,center_sigma,boundary_sigma)
  sample=np.full((h,w,3),255,np.uint8);x0,y0=max(0,x),max(0,y);x1,y1=min(image.shape[1],x+w),min(image.shape[0],y+h)
  available=np.zeros((h,w),bool)
  if x1>x0 and y1>y0:sample[y0-y:y1-y,x0-x:x1-x]=image[y0:y1,x0:x1];available[y0-y:y1-y,x0-x:x1-x]=True
  for head in HEADS:valid[head]&=available;targets[head][~valid[head]]=0.;meta['valid_pixels'][head]=int(valid[head].sum())
  for head in HEADS:meta['positive_pixels'][head]=int(np.count_nonzero((targets[head]>.5)&valid[head]))
  if not any(v.any()for v in valid.values()):skipped.append(dict(patch_id=patch['patch_id'],reason='no_valid_supervision_pixels',valid_pixels=meta['valid_pixels']));continue
  meta.update(patch_id=patch['patch_id'],photo_id=pid,panel_id=photo['panel_id'],capture_session_id=photo['capture_session_id'],split=photo['split'],
      source_pixel_sha256=photo['source']['pixel_sha256'],source_encoded_sha256=photo['source'].get('encoded_sha256'),input_file_sha256=photo['image_file_sha256'],
      image_space=photo['image_space'],H=photo['H'],H_inverse=photo['H_inverse'],crop_xy=[x,y],patch_size=[w,h],processing_scale=1.,
      verified_decode=decode_records[pid],
      pixel_center_convention='integer source/rectified pixel centers; patch[x,y]=image[x+crop_x,y+crop_y]',
      image_normalization='uint8 RGB /255 float32; no overlay/mask/label input channels',annotation_revision=_read_validated_annotation(a)['revision'],head_semantics=HEAD_SEMANTICS,
      annotation_sha256=next(r['sha256']for r in annotation_records if r['photo_id']==pid),
      formal_evaluation_eligible=False if policy=='pseudo_diagnostic'else bool(meta['formal_complete_instance_ids']))
  dest=out/(patch['patch_id']+'.npz')
  if dest.parent!=out:raise AnnotationError('patch_id must be a safe flat filename')
  arrays={'image':np.transpose(sample.astype(np.float32)/255.,(2,0,1)),'image_uint8':sample,
          'metadata_json':np.asarray(json.dumps(meta,sort_keys=True,separators=(',',':')))}
  arrays.update({head+'_target':targets[head]for head in HEADS});arrays.update({'valid_'+head:valid[head]for head in HEADS})
  np.savez_compressed(dest,**arrays);records.append(dict(patch_id=patch['patch_id'],photo_id=pid,panel_id=photo['panel_id'],split=photo['split'],file=str(dest),sha256=file_sha256(dest),valid_pixels=meta['valid_pixels']))
 canonical_policy='verified_supervision'if policy=='verified_only'else policy
 index=dict(schema_version='imprint-prepared-dataset-v1',target_version=TARGET_VERSION,training_policy=canonical_policy,preparation_policy=policy,elapsed_seconds=time.perf_counter()-started,patch_nomination=nomination,
    records=records,annotation_snapshots=annotation_records,skipped_patches=skipped,skipped_no_valid_supervision=sum(r['reason']=='no_valid_supervision_pixels'for r in skipped),
    manifest_sha256=file_sha256(manifest_path)if manifest_path else hashlib.sha256(json.dumps(doc,sort_keys=True).encode()).hexdigest(),
    independent_test_available=doc.get('independent_test_available',False),formal_metrics=None,
    source_code_sha256={Path(__file__).name:file_sha256(__file__),'image_sources.py':file_sha256(Path(__file__).with_name('image_sources.py')),'validated_annotation.py':file_sha256(Path(__file__).with_name('validated_annotation.py'))},input_channel_count=3,head_names=list(HEADS),head_semantics=HEAD_SEMANTICS)
 index.update(dataset_version=doc.get('dataset_version',TARGET_VERSION),policy='verified_supervision'if policy=='verified_only'else policy,
    samples=[dict(npz=Path(r['file']).name,split=r['split'],panel_id=r['panel_id'],photo_id=r['photo_id'],patch_id=r['patch_id'],sha256=r['sha256'],valid_pixels=r['valid_pixels'])for r in records],
    input_normalization='RGB float32 CHW uint8/255',formal_evaluation_claimed=False)
 (out/'index.json').write_text(json.dumps(index,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
 return index

def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--manifest',required=True);p.add_argument('--annotations',nargs='*');p.add_argument('--output',required=True);p.add_argument('--patch-size',type=int,default=256);p.add_argument('--policy',choices=('verified_only','verified_supervision','pseudo_diagnostic'),default='verified_only');args=p.parse_args(argv)
 result=prepare_dataset(args.manifest,args.annotations,args.output,args.patch_size,args.policy)
 print(json.dumps({k:result[k]for k in ('training_policy','elapsed_seconds','skipped_no_valid_supervision','formal_metrics')},indent=2));print('prepared',len(result['records']),'patches')
 return 0
if __name__=='__main__':raise SystemExit(main())
