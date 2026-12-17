"""Instance metrics with independently eligible human labels and reviewed scope.

No Classic/algorithm/agent polygon is silently promoted to ground truth. The
present three-photo development set therefore returns null formal metrics.
"""
from __future__ import annotations
import argparse,copy,gzip,hashlib,json,math,time
from pathlib import Path
import numpy as np
from .contracts.learning_workspace import validate_annotation,AnnotationError,VERIFIED_SOURCES,_simple_polygon,approximate_geometry,outer_geometry,is_deleted_instance
from .data.prepare_dataset import transform_points,polygon_mask,path_distance

VERSION='imprint-instance-evaluation-v2'
DEFAULT_RULES=dict(max_center_distance_px=12.,minimum_matching_iou=.10,class_aware=True,
 boundary_tolerance_px=2.,boundary_sample_step_px=1.,split_merge_overlap_fraction=.15,
 ignore_truncated=True,review_presence_policy='explicit_only',required_minimum_gap_px=.8)

def _trusted(p):return isinstance(p,dict)and p.get('source')in VERIFIED_SOURCES
def _area(q):
 p=np.asarray(q,float);return abs(float(np.sum(p[:,0]*np.roll(p[:,1],-1)-p[:,1]*np.roll(p[:,0],-1))))*.5
def _centroid(q):
 p=np.asarray(q,float);o=p.mean(0);a=p-o;c=a[:,0]*np.roll(a[:,1],-1)-a[:,1]*np.roll(a[:,0],-1);den=3*c.sum()
 return ((a+np.roll(a,-1,axis=0))*c[:,None]).sum(0)/den+o if abs(den)>1e-12 else o
def _inside(point,q):
 p=np.asarray(q,float)-np.asarray(point,float);return bool(polygon_mask(p,1,1)[0,0])
def _inside_regions(point,regions,head):
 return any(head in r['heads']and _inside(point,r['polygon'])for r in regions)
def _samples(path,step,closed):
 p=np.asarray(path,float);segments=list(zip(p[:-1],p[1:]))+([(p[-1],p[0])]if closed else[]);out=[]
 for a,b in segments:
  n=max(1,int(math.ceil(np.linalg.norm(b-a)/step)));out.extend(a+(b-a)*np.arange(n)[:,None]/n)
 if not closed and len(p):out.append(p[-1])
 return np.asarray(out,float).reshape(-1,2)
def _distance_to_path(points,path,closed=True):
 points=np.asarray(points,float);p=np.asarray(path,float);best=np.full(len(points),np.inf)
 for a,b in list(zip(p[:-1],p[1:]))+([(p[-1],p[0])]if closed else[]):
  v=b-a;den=float(v@v)
  t=np.zeros(len(points))if den<1e-18 else np.clip((points-a)@v/den,0.,1.)
  np.minimum(best,np.linalg.norm(points-a-t[:,None]*v,axis=1),out=best)
 return best
def _summary(values):
 a=np.asarray([v for v in values if v is not None and np.isfinite(v)],float)
 return None if not len(a)else dict(count=len(a),mean=float(a.mean()),median=float(np.median(a)),p95=float(np.percentile(a,95)),maximum=float(a.max()))
def _mask_overlap(a,b):
 a=np.asarray(a,float);b=np.asarray(b,float);lo=np.floor(np.minimum(a.min(0),b.min(0))).astype(int);hi=np.ceil(np.maximum(a.max(0),b.max(0))).astype(int)+1
 width,height=(hi-lo).tolist()
 if width*height>80_000_000:raise AnnotationError('Pair raster domain too large; use a local reviewed region or explicit matching rule')
 inter=na=nb=0
 for y in range(0,height,128):
  rows=min(128,height-y);ma=polygon_mask(a-lo-[0,y],width,rows);mb=polygon_mask(b-lo-[0,y],width,rows)
  inter+=int((ma&mb).sum());na+=int(ma.sum());nb+=int(mb.sum())
 union=na+nb-inter
 return dict(intersection_pixels=inter,truth_pixels=na,prediction_pixels=nb,iou=float(inter/union)if union else None,
             truth_coverage=float(inter/na)if na else None,prediction_coverage=float(inter/nb)if nb else None)
def _hungarian(cost):
 """Exact rectangular minimum-cost assignment, n<=m, no SciPy dependency."""
 cost=np.asarray(cost,float);n,m=cost.shape
 if not n:return []
 if n>m:raise ValueError('Hungarian requires at least as many columns')
 u=np.zeros(n+1);v=np.zeros(m+1);p=np.zeros(m+1,int);way=np.zeros(m+1,int)
 for i in range(1,n+1):
  p[0]=i;j0=0;minimum=np.full(m+1,np.inf);used=np.zeros(m+1,bool)
  while True:
   used[j0]=True;i0=p[j0];delta=np.inf;j1=0
   for j in range(1,m+1):
    if used[j]:continue
    current=cost[i0-1,j-1]-u[i0]-v[j]
    if current<minimum[j]:minimum[j]=current;way[j]=j0
    if minimum[j]<delta:delta=minimum[j];j1=j
   for j in range(m+1):
    if used[j]:u[p[j]]+=delta;v[j]-=delta
    else:minimum[j]-=delta
   j0=j1
   if p[j0]==0:break
  while True:
   j1=way[j0];p[j0]=p[j1];j0=j1
   if j0==0:break
 result=[None]*n
 for j in range(1,m+1):
  if p[j]:result[p[j]-1]=j-1
 return result

def _geometry_audit(rows,gap):
 valid=[r for r in rows if r['polygon']is not None];violations=[];checked=[]
 if not valid:return dict(checked_pairs=0,invalid_polygon_ids=[r['instance_id']for r in rows if r.get('invalid_geometry_reason')],violations=[],passed=not any(r.get('invalid_geometry_reason')for r in rows))
 # Spatial cells nominate pairs only; geometry stays the supplied actual path.
 bounds=[np.r_[r['polygon'].min(0),r['polygon'].max(0)]for r in valid];cell=max(8.,float(np.median([max(b[2:]-b[:2])for b in bounds])));grid={};pairs=set()
 for i,b in enumerate(bounds):
  lo=np.floor((b[:2]-gap)/cell).astype(int);hi=np.floor((b[2:]+gap)/cell).astype(int)
  for y in range(lo[1],hi[1]+1):
   for x in range(lo[0],hi[0]+1):
    for j in grid.get((x,y),[]):pairs.add((j,i))
    grid.setdefault((x,y),[]).append(i)
 def cross(a,b,c):
  u,v=b-a,c-a;return float(u[0]*v[1]-u[1]*v[0])
 for i,j in sorted(pairs):
  a,b=valid[i]['polygon'],valid[j]['polygon'];ba,bb=bounds[i],bounds[j]
  delta=np.maximum(0,np.maximum(ba[:2]-bb[2:],bb[:2]-ba[2:]))
  if np.linalg.norm(delta)>gap+1e-8:continue
  contact=False;proper=False
  for p,q in zip(a,np.roll(a,-1,axis=0)):
   for r,s in zip(b,np.roll(b,-1,axis=0)):
    if max(p[0],q[0])<min(r[0],s[0])-1e-8 or max(r[0],s[0])<min(p[0],q[0])-1e-8 or max(p[1],q[1])<min(r[1],s[1])-1e-8 or max(r[1],s[1])<min(p[1],q[1])-1e-8:continue
    x,y,z,w=cross(p,q,r),cross(p,q,s),cross(r,s,p),cross(r,s,q)
    if x*y<=1e-16 and z*w<=1e-16:contact=True;proper|=bool(x*y<-1e-16 and z*w<-1e-16)
  contained=bool(any(_inside(p,b)for p in a)or any(_inside(p,a)for p in b))
  distance=0. if contact or contained else float(min(_distance_to_path(a,b).min(),_distance_to_path(b,a).min()))
  raster_overlap=False
  if contact and not proper and not contained:raster_overlap=bool(_mask_overlap(a,b)['intersection_pixels']>0)
  overlap=proper or contained or raster_overlap;checked.append(distance)
  if overlap or distance<gap-1e-8:violations.append(dict(a=valid[i]['instance_id'],b=valid[j]['instance_id'],positive_overlap_detected=bool(overlap),point_or_line_contact=bool(contact and not overlap),minimum_boundary_distance_px=distance))
 invalid=[r['instance_id']for r in rows if r.get('invalid_geometry_reason')]
 return dict(checked_pairs=len(checked),invalid_polygon_ids=invalid,violations=violations,passed=not invalid and not violations,required_minimum_gap_px=gap,
   minimum_checked_boundary_distance_px=min(checked)if checked else None,unchecked_pairs_have_disjoint_expanded_bboxes=True,constructive_buffer_used=False)

def _normal_predictions(predictions,annotation,photo):
 if not isinstance(predictions,dict):predictions={'instances':predictions}
 if not any(key in predictions for key in ('instances','contours','accepted','outerBoundaryReviews','reviews','position_reviews','sourcePositionReviews')):
  raise AnnotationError('No explicit instance predictions. Probability-map-only output requires a declared minimal postprocess; it is not an empty detector result.')
 if 'accepted'in predictions and 'coordinate_space'not in predictions:
  raise AnnotationError('A fit-stage accepted list requires explicit source/rectified/patch coordinate_space and transform; saved patch paths are not source paths.')
 source_sha=predictions.get('source_pixel_sha256',predictions.get('sourcePixelSHA256'))
 if source_sha is not None and source_sha!=annotation['source_pixel_sha256']:raise AnnotationError('Prediction/annotation original source mismatch')
 space=predictions.get('coordinate_space','source');matrix=None
 if predictions.get('coordinateSystem')in ('source-image-zero-based-pixel-centers','source_pixels')and space!='source':
  raise AnnotationError('Canonical source coordinateSystem conflicts with coordinate_space; use an explicit working-space polygon wrapper')
 if space=='rectified':
  if photo is None:raise AnnotationError('Rectified predictions require source H_inverse manifest')
  matrix=photo['H_inverse']
 elif space=='patch':
  matrix=predictions.get('patch_to_source')
  if matrix is None:raise AnnotationError('Patch predictions require explicit patch_to_source')
 elif space!='source':raise AnnotationError('Display/unknown coordinate space cannot be evaluated')
 def point(x):return transform_points([x],matrix)[0]if matrix is not None else np.asarray(x,float)
 def poly(q):return transform_points(q,matrix)if matrix is not None else np.asarray(q,float)
 rows=[];reviews=[];positions=[];ids=set()
 def convert(c,kind):
  ident=str(c.get('instance_id',c.get('instanceId',c.get('id',''))))
  if not ident or ident in ids:raise AnnotationError('Prediction IDs must be unique across final/review buckets')
  ids.add(ident)
  nonowning=bool(kind!='final'or c.get('annotationOnly')or c.get('filledInstance')is False)
  q=None
  if not nonowning and not('finalOuterPolygon'in c and c['finalOuterPolygon']is None):
   if space=='source':
    raw=c.get('finalOuterPolygon',c.get('polygon',c.get('contourPoints')))
    if raw is not None:q=poly(raw)
    if q is not None:
     for alias in ('finalOuterPolygon','polygon','contourPoints'):
      if c.get(alias)is None:continue
      other=np.asarray(c[alias],float)
      if other.shape!=q.shape or not np.allclose(other,q,rtol=0,atol=1e-8,equal_nan=False):raise AnnotationError('Conflicting source final polygon fields: '+alias)
   else:
    raw=c.get('polygon')
    if raw is None and space=='rectified':raw=c.get('rectifiedPoints')
    if raw is None and any(c.get(name)is not None for name in ('finalOuterPolygon','contourPoints')):
     raise AnnotationError('Source-named final paths cannot be assumed to be '+space+' coordinates; supply explicit polygon or rectifiedPoints')
    if raw is not None:q=poly(raw)
    if q is not None:
     for alias in ('finalOuterPolygon','contourPoints'):
      if c.get(alias)is None:continue
      other=np.asarray(c[alias],float)
      if other.shape!=q.shape or not np.allclose(other,q,rtol=0,atol=1e-8,equal_nan=False):raise AnnotationError('Working polygon/source path projection conflict: '+alias)
  if space=='source':
   center=c.get('center',c.get('sourceFittedCenter',c.get('sourceReviewCenter',c.get('fittedCenter',c.get('rectifiedReviewCenter',c.get('seed'))))))
  else:
   center=c.get('center',c.get('fittedCenter',c.get('rectifiedReviewCenter',c.get('seed'))))
   if center is None and any(c.get(name)is not None for name in ('sourceFittedCenter','sourceReviewCenter')):
    raise AnnotationError('Source-named center cannot be assumed to be working coordinates; supply an explicit working center')
  if center is not None:center=point(center)
  elif q is not None:center=_centroid(q)
  if center is None:raise AnnotationError('Prediction requires a source center or full polygon')
  if not np.isfinite(center).all()or center.shape!=(2,):raise AnnotationError('Nonfinite prediction center')
  if space!='source':
   for alias in ('sourceFittedCenter','sourceReviewCenter'):
    if c.get(alias)is None:continue
    other=np.asarray(c[alias],float)
    if other.shape!=(2,)or not np.allclose(other,center,rtol=0,atol=1e-8,equal_nan=False):raise AnnotationError('Working center/source center projection conflict: '+alias)
  invalid=None
  if q is not None:
   try:
    if len(q)<3 or not np.isfinite(q).all():raise AnnotationError('Nonfinite/insufficient prediction path')
    _simple_polygon(q.tolist(),'prediction '+ident)
   except AnnotationError as error:invalid=str(error);q=None
  claim=(kind=='final')or c.get('presence_claim')is True or c.get('presence_state')=='present'
  partial=[]
  source_arcs=space=='source'and'sourcePartialOuterArcs'in c
  arcs=c['sourcePartialOuterArcs']if source_arcs else c.get('partialOuterArcs',c.get('partial_arcs',[]))
  if not isinstance(arcs,list):raise AnnotationError('Partial predicted arcs must be an explicit list')
  for arc in arcs:
   if isinstance(arc,dict):
    if arc.get('closed'):raise AnnotationError('A partial predicted arc cannot silently be closed')
    raw=arc.get('points')if source_arcs else arc.get('sourcePoints')if space=='source'and arc.get('sourcePoints')is not None else arc.get('points',arc.get('rectifiedPoints'))
   else:raw=arc
   if raw is not None:
    points=poly(raw)
    if points.ndim!=2 or points.shape[1:]!=(2,)or len(points)<2 or not np.isfinite(points).all():raise AnnotationError('Partial predicted arc needs finite open point coordinates')
    partial.append(points)
  row=dict(instance_id=ident,center=center,polygon=q,visual_class=c.get('visual_class',c.get('visualClass','unresolved')),kind=kind,
     owning=not nonowning,presence_claim=claim,outer_complete_claim=bool(q is not None and not nonowning),invalid_geometry_reason=invalid,partial_paths=partial,raw=c)
  return row
 for c in predictions.get('instances',predictions.get('contours',predictions.get('accepted',[]))):rows.append(convert(c,'final'))
 for c in predictions.get('outerBoundaryReviews',predictions.get('reviews',[])):reviews.append(convert(c,'review'))
 for c in predictions.get('position_reviews',predictions.get('sourcePositionReviews',[])):positions.append(convert(c,'position'))
 mapping=predictions.get('label_to_instance',{})
 if isinstance(mapping,dict)and set(mapping.values())&{r['instance_id']for r in reviews+positions}:raise AnnotationError('Nonowning review has an authoritative raster label')
 return rows,reviews,positions

def _model_information(predictions):
 """Only the two declared canonical metadata locations; no client aliases."""
 if not isinstance(predictions,dict):return {},None
 top='model_info'in predictions
 native=predictions.get('nativeExecution',{})
 if not isinstance(native,dict):raise AnnotationError('nativeExecution must be an object')
 nested='model_info'in native
 def canonical(value):
  if value is None:return None
  if not isinstance(value,dict):raise AnnotationError('model_info must be an object or null')
  try:return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)
  except (TypeError,ValueError)as error:raise AnnotationError('model_info must be finite JSON metadata')from error
 a=canonical(predictions['model_info'])if top else None;b=canonical(native['model_info'])if nested else None
 if top and nested and a!=b:raise AnnotationError('Top-level and nativeExecution model_info conflict')
 value=predictions['model_info']if top else native['model_info']if nested else None
 return (value or{}),('model_info+nativeExecution.model_info'if top and nested else'model_info'if top else'nativeExecution.model_info'if nested else None)

def _training_disjointness(predictions,annotation,photo,training_manifest):
 """Bind actual training-index bytes to the loaded model before claiming test.

 This checks declared acquisition identities and exact source reuse; it cannot
 authenticate a falsely renamed physical panel or a fabricated checkpoint.
 Missing evidence withholds formal metrics instead of guessing independence.
 """
 result=dict(passed=False,training_manifest_sha256=None,model_dataset_sha256=None,
  training_panels=[],training_source_pixel_sha256=[],reasons=[],
  scope='Declared panel grouping plus exact encoded/upright-source reuse; not an authentication of acquisition identities')
 info,location=_model_information(predictions);result['model_metadata_location']=location
 if training_manifest is None:result['reasons'].append('training_group_evidence_missing');return result
 path=Path(training_manifest)
 try:
  encoded=path.read_bytes();digest=hashlib.sha256(encoded).hexdigest();manifest=json.loads(encoded)
 except (OSError,ValueError)as error:
  result['reasons'].append('training_manifest_unreadable: '+str(error));return result
 result['training_manifest_sha256']=digest
 source_binding=predictions.get('source_pixel_sha256',predictions.get('sourcePixelSHA256',info.get('original_rgb_sha256')))if isinstance(predictions,dict)else None
 if source_binding!=annotation['source_pixel_sha256']:result['reasons'].append('prediction_original_source_binding_missing_or_mismatch')
 bound=info.get('dataset_sha256',info.get('training_dataset_sha256',info.get('training_manifest_sha256')))
 result['model_dataset_sha256']=bound
 if not isinstance(info.get('checkpoint_sha256'),str)or len(info['checkpoint_sha256'])!=64:result['reasons'].append('prediction_checkpoint_binding_missing')
 if bound!=digest:result['reasons'].append('loaded_model_training_manifest_sha256_missing_or_mismatch')
 records=[]
 try:
  if manifest.get('schema_version')=='imprint-dataset-v1':
   for row in manifest.get('photos',[]):
    if row.get('split')in ('train','development'):
     records.append(dict(panel_id=row.get('panel_id'),source_pixel_sha256=row.get('source',{}).get('pixel_sha256'),source_encoded_sha256=row.get('source',{}).get('encoded_sha256')))
  elif manifest.get('schema_version')=='imprint-prepared-dataset-v1':
   for row in manifest.get('samples',[]):
    if row.get('split')not in ('train','development'):continue
    sample=Path(row['npz']);sample=sample if sample.is_absolute()else path.parent/sample
    actual=hashlib.sha256(sample.read_bytes()).hexdigest()
    if row.get('sha256')!=actual:raise AnnotationError('Training sample SHA256 missing/mismatch')
    with np.load(sample,allow_pickle=False)as arrays:metadata=json.loads(str(arrays['metadata_json']))
    if metadata.get('split')!=row['split']or metadata.get('panel_id')!=row.get('panel_id'):raise AnnotationError('Training sample/group metadata mismatch')
    records.append(metadata)
  else:result['reasons'].append('unsupported_training_group_manifest')
 except (OSError,ValueError,KeyError)as error:result['reasons'].append('training_group_records_invalid: '+str(error))
 if not records:result['reasons'].append('no_bound_training_group_records')
 unknown=lambda value:not isinstance(value,str)or not value.strip()or value.lower().startswith('unknown')
 if any(unknown(r.get('panel_id'))for r in records):result['reasons'].append('training_panel_identity_unknown')
 if any(not isinstance(r.get('source_pixel_sha256'),str)or len(r['source_pixel_sha256'])!=64 for r in records):result['reasons'].append('training_original_source_hash_missing')
 panels=sorted({r['panel_id']for r in records if isinstance(r.get('panel_id'),str)})
 pixels=sorted({r['source_pixel_sha256']for r in records if isinstance(r.get('source_pixel_sha256'),str)})
 result.update(training_panels=panels,training_source_pixel_sha256=pixels,training_record_count=len(records))
 if photo and photo.get('panel_id')in panels:result['reasons'].append('test_panel_was_used_for_training')
 if annotation['source_pixel_sha256']in pixels:result['reasons'].append('test_original_pixels_were_used_for_training_even_if_panel_renamed')
 encoded_test=(photo or{}).get('source',{}).get('encoded_sha256')
 if encoded_test and any(r.get('source_encoded_sha256')==encoded_test for r in records):result['reasons'].append('test_encoded_original_was_used_for_training')
 result['passed']=not result['reasons'];return result

def evaluate_instances(predictions,annotation,reviewed_regions=None,matching_rules=None,*,photo_manifest=None,evaluation_scope=None,training_manifest=None):
 start=time.perf_counter();validate_annotation(annotation);rules={**DEFAULT_RULES,**(matching_rules or{})}
 _model_information(predictions) # Inconsistent canonical metadata fails before any metric claim.
 if reviewed_regions is not None:validate_annotation({**annotation,'regions':reviewed_regions})
 for key in ('max_center_distance_px','boundary_tolerance_px','boundary_sample_step_px'):
  if not math.isfinite(rules[key])or rules[key]<=0:raise AnnotationError('Positive finite matching rule required: '+key)
 finals,reviews,positions=_normal_predictions(predictions,annotation,photo_manifest)
 raw_regions=reviewed_regions if reviewed_regions is not None else annotation.get('regions',[])
 regions=[r for r in raw_regions if r.get('kind')in ('complete_review','negative')and _trusted(r.get('provenance'))and(r['kind']=='negative'or r.get('all_visible_instances_annotated')is True)]
 ignores=[r for r in annotation.get('ignore_regions',[])+annotation.get('regions',[])if r.get('kind')in ('ignore','unobservable')]
 gt=[];unknown=[];center_labels=[];outer_labels=[];partial_labels=[];truncated_sites=[]
 for c in annotation.get('instances',[]):
  center=c.get('center',{});outer=c['outer'];xy=center.get('xy');confirmed_center=center.get('state')=='confirmed'and _trusted(center.get('provenance'))and xy is not None
  if is_deleted_instance(c,annotation):continue
  complete=outer['state']=='complete'and _trusted(outer.get('provenance'))and not approximate_geometry(c);present=c['presence']['state']=='present'and _trusted(c['presence'].get('provenance'))
  truncated=bool(c.get('truncated_by_capture',False));q=np.asarray(outer_geometry(c),float)if complete else None
  location=np.asarray(xy,float)if xy is not None else(_centroid(q)if q is not None else None)
  item=dict(instance_id=c['instance_id'],center=location,confirmed_center=confirmed_center,polygon=q,complete=complete,present=present,truncated=truncated,visual_class=c.get('visual_class','unresolved'),raw=c)
  if truncated and rules['ignore_truncated']:truncated_sites.append(item)
  if confirmed_center and not(truncated and rules['ignore_truncated'])and not _inside_regions(location,ignores,'center'):center_labels.append(item)
  if complete and not(truncated and rules['ignore_truncated']):outer_labels.append(item)
  if outer.get('arcs'):
   arcs=[a for a in outer['arcs']if _trusted(a.get('provenance',outer['provenance']))]
   if arcs:partial_labels.append(dict(item,arcs=arcs))
  eligible=present and location is not None and not(truncated and rules['ignore_truncated'])and _inside_regions(location,regions,'center')and not _inside_regions(location,ignores,'center')
  if eligible:gt.append(item)
  elif not present or outer['state']in ('unknown','unobservable'):unknown.append(item)
 # Unknown sites must not become false-negative objects or implicit negative
 # holes. If one lies in a supposedly complete detection region without an
 # explicit ignore extent, disable that region and report the contradiction.
 invalid_regions=[]
 for r in regions:
  if r['kind']!='complete_review'or'center'not in r['heads']:continue
  affected=[g['instance_id']for g in unknown if g['center']is not None and not g['present']and _inside(g['center'],r['polygon'])and not _inside_regions(g['center'],ignores,'center')]
  if affected:invalid_regions.append(dict(region_id=r['region_id'],reason='unconfirmed_identity_inside_complete_detection_region',instance_ids=affected))
 invalid_ids={r['region_id']for r in invalid_regions};regions=[r for r in regions if r['region_id']not in invalid_ids]
 gt=[g for g in gt if _inside_regions(g['center'],regions,'center')]
 excluded_predictions=[];presence_preds=[]
 for p in finals+reviews:
  near_truncated=any(g['center']is not None and(np.linalg.norm(g['center']-p['center'])<=rules['max_center_distance_px']or(g['polygon']is not None and _inside(p['center'],g['polygon'])))for g in truncated_sites)
  if near_truncated:excluded_predictions.append(dict(instance_id=p['instance_id'],reason='known_truncated_object_excluded_from_center_counting'));continue
  if p['presence_claim']and _inside_regions(p['center'],regions,'center')and not _inside_regions(p['center'],ignores,'center'):presence_preds.append(p)
 cache={}
 def overlap(a,b):
  key=(a['instance_id'],b['instance_id'])
  if key not in cache:cache[key]=_mask_overlap(a['polygon'],b['polygon'])
  return cache[key]
 def match(labels,candidates):
  if not labels or not candidates:return []
  n,m=len(labels),len(candidates);cost=np.full((n,m+n),float(n+m+1));valid=np.zeros((n,m),bool);cost[:,:m]=1e9
  for i,g in enumerate(labels):
   if g['center']is None:continue
   for j,p in enumerate(candidates):
    if rules['class_aware']and g['visual_class']not in ('unresolved','unknown',None)and p['visual_class']not in (g['visual_class'],'unresolved','unknown',None):continue
    distance=float(np.linalg.norm(g['center']-p['center']));iou=None
    if g['polygon']is not None and p['polygon']is not None:iou=overlap(g,p)['iou']
    if distance>rules['max_center_distance_px']and(iou is None or iou<rules['minimum_matching_iou']):continue
    valid[i,j]=True;cost[i,j]=(1.-iou)if iou is not None else min(distance/rules['max_center_distance_px'],1.)
    cost[i,j]+=.001*min(distance/rules['max_center_distance_px'],1.)
  assignment=_hungarian(cost)
  return [(i,j)for i,j in enumerate(assignment)if j is not None and j<m and valid[i,j]]
 matches=match(gt,presence_preds);matched_g={i for i,j in matches};matched_p={j for i,j in matches}
 scope_evaluable=bool(any('center'in r['heads']for r in regions));detection=None
 if scope_evaluable:
  tp=len(matches);fp=len(presence_preds)-tp;fn=len(gt)-tp
  detection=dict(tp=tp,fp=fp,fn=fn,precision=tp/(tp+fp)if tp+fp else None,recall=tp/(tp+fn)if tp+fn else None,f1=2*tp/(2*tp+fp+fn)if 2*tp+fp+fn else None,
   matched_confirmed_objects_with_final_outer=sum(presence_preds[j]['polygon']is not None for i,j in matches),matched_presence_but_outer_unmeasured=sum(presence_preds[j]['polygon']is None for i,j in matches),
   accepted_outer_coverage=sum(presence_preds[j]['polygon']is not None for i,j in matches)/len(gt)if gt else None)
 per_match=[];geometry_matches=match(outer_labels,finals);center_matches=match(center_labels,finals+reviews)
 for i,j in geometry_matches:
  g,p=outer_labels[i],finals[j]
  if p['polygon']is None:continue
  raster=overlap(g,p);ga,pa=_area(g['polygon']),_area(p['polygon']);a=_samples(g['polygon'],rules['boundary_sample_step_px'],True);b=_samples(p['polygon'],rules['boundary_sample_step_px'],True)
  da=_distance_to_path(a,p['polygon']);db=_distance_to_path(b,g['polygon']);tol=rules['boundary_tolerance_px']
  precision=float(np.mean(db<=tol));recall=float(np.mean(da<=tol));record=dict(truth_id=g['instance_id'],prediction_id=p['instance_id'],visual_class=g['visual_class'],conditions=g['raw'].get('conditions',[]),mask_iou=raster['iou'],
   area_truth_px2=ga,area_prediction_px2=pa,area_relative_error=abs(pa-ga)/ga if ga else None,
   boundary_mean_symmetric_px=float((da.mean()+db.mean())/2),boundary_p95_symmetric_px=float(np.percentile(np.r_[da,db],95)),boundary_max_sampled_px=float(max(da.max(),db.max())),
   boundary_precision_at_tolerance=precision,boundary_recall_at_tolerance=recall,boundary_f1_at_tolerance=2*precision*recall/(precision+recall)if precision+recall else 0.)
  if g['confirmed_center']:record['center_error_px']=float(np.linalg.norm(g['center']-p['center']))
  per_match.append(record)
 center_records=[dict(truth_id=center_labels[i]['instance_id'],prediction_id=(finals+reviews)[j]['instance_id'],visual_class=center_labels[i]['visual_class'],error_px=float(np.linalg.norm(center_labels[i]['center']-(finals+reviews)[j]['center'])))for i,j in center_matches]
 partial=[]
 for g in partial_labels:
  pairs=match([g],finals+reviews)
  if not pairs:partial.append(dict(truth_id=g['instance_id'],matched=False,arc_count=len(g['arcs']),distance_px=None));continue
  p=(finals+reviews)[pairs[0][1]];predpaths=[]
  if p['polygon']is not None:predpaths=[(p['polygon'],True)]
  else:predpaths=[(q,False)for q in p['partial_paths']]
  points=np.concatenate([_samples(a['points'],rules['boundary_sample_step_px'],False)for a in g['arcs']])
  if not predpaths:partial.append(dict(truth_id=g['instance_id'],prediction_id=p['instance_id'],matched=True,arc_count=len(g['arcs']),distance_px=None,reason='matched_position_has_no_predicted_boundary'));continue
  distances=np.min(np.stack([_distance_to_path(points,q,closed)for q,closed in predpaths]),axis=0)
  partial.append(dict(truth_id=g['instance_id'],prediction_id=p['instance_id'],matched=True,arc_count=len(g['arcs']),sample_count=len(points),distance_px=_summary(distances),visible_arc_recall_at_tolerance=float(np.mean(distances<=rules['boundary_tolerance_px'])),full_area_evaluated=False))
 # Split/merge overlap counts use only complete trusted exterior labels.
 gt_to_preds={g['instance_id']:[]for g in outer_labels};pred_to_gt={p['instance_id']:[]for p in finals if p['polygon']is not None}
 for g in outer_labels:
  for p in finals:
   if p['polygon']is None:continue
   if np.linalg.norm(g['center']-p['center'])>rules['max_center_distance_px']+max(np.ptp(g['polygon'],axis=0).max(),np.ptp(p['polygon'],axis=0).max()):continue
   o=overlap(g,p)
   if(o['truth_coverage']or 0)>=rules['split_merge_overlap_fraction']:gt_to_preds[g['instance_id']].append(p['instance_id']);pred_to_gt[p['instance_id']].append(g['instance_id'])
 split={k:v for k,v in gt_to_preds.items()if len(v)>1};merge={k:v for k,v in pred_to_gt.items()if len(v)>1}
 duplicate=max(0,sum(len(v)-1 for v in split.values()))
 per_class={}
 for cls in sorted({g['visual_class']for g in center_labels+outer_labels}):
  cm=[r['error_px']for r in center_records if r['visual_class']==cls];gm=[r for r in per_match if r['visual_class']==cls]
  per_class[cls]=dict(center_error_px=_summary(cm),mask_iou=_summary([r['mask_iou']for r in gm]),area_relative_error=_summary([r['area_relative_error']for r in gm]),boundary_mean_symmetric_px=_summary([r['boundary_mean_symmetric_px']for r in gm]),
   confirmed_presence_count=sum(g['visual_class']==cls for g in gt),matched_presence_count=sum(gt[i]['visual_class']==cls for i,j in matches),false_negative_count=sum(g['visual_class']==cls for i,g in enumerate(gt)if i not in matched_g),
   false_positive_known_class_count=sum(p['visual_class']==cls for j,p in enumerate(presence_preds)if j not in matched_p))
 conditions=sorted({condition for g in gt+outer_labels for condition in g['raw'].get('conditions',[])})
 per_condition={condition:dict(confirmed_presence_count=sum(condition in g['raw'].get('conditions',[])for g in gt),matched_presence_count=sum(condition in gt[i]['raw'].get('conditions',[])for i,j in matches),
   false_negative_count=sum(condition in g['raw'].get('conditions',[])for i,g in enumerate(gt)if i not in matched_g),
   false_positive_count=sum(any(condition in r.get('conditions',[])and _inside(p['center'],r['polygon'])for r in regions)for j,p in enumerate(presence_preds)if j not in matched_p)if any(condition in r.get('conditions',[])for r in regions)else None,
   mask_iou=_summary([r['mask_iou']for r in per_match if condition in r['conditions']]),area_relative_error=_summary([r['area_relative_error']for r in per_match if condition in r['conditions']]))for condition in conditions}
 scoped_metrics=dict(detection=detection,center_error_px=_summary([r['error_px']for r in center_records]),mask_iou=_summary([r['mask_iou']for r in per_match]),area_relative_error=_summary([r['area_relative_error']for r in per_match]),boundary_mean_symmetric_px=_summary([r['boundary_mean_symmetric_px']for r in per_match]),split_ground_truth=split,merged_predictions=merge,duplicate_or_split_excess_predictions=duplicate,per_class=per_class,per_condition=per_condition)if(scope_evaluable or center_labels or outer_labels or partial_labels)else None
 eval_scope=evaluation_scope or{};bound_test=bool(photo_manifest and photo_manifest.get('split')=='test'and photo_manifest.get('panel_id')==eval_scope.get('panel_id')and photo_manifest.get('source',{}).get('pixel_sha256')==annotation['source_pixel_sha256'])
 independence=_training_disjointness(predictions,annotation,photo_manifest,training_manifest)
 independent=bool(bound_test and eval_scope.get('split')=='test'and eval_scope.get('sealed')is True and eval_scope.get('labels_independent_of_predictions')is True and isinstance(eval_scope.get('panel_id'),str)and eval_scope['panel_id'].strip()and not eval_scope['panel_id'].lower().startswith('unknown')and regions and independence['passed'])
 return dict(schema_version=VERSION,formal_metrics=scoped_metrics if independent else None,reviewed_scope_metrics=scoped_metrics,
  independent_evaluation_claimed=independent,evaluation_scope=eval_scope,training_test_independence=independence,matching_rules=rules,
  source_pixel_sha256=annotation['source_pixel_sha256'],annotation_photo_id=annotation['photo_id'],annotation_revision=annotation['revision'],
  eligibility=dict(confirmed_presence_in_reviewed_regions=len(gt),confirmed_centers=len(center_labels),complete_confirmed_outer_labels=len(outer_labels),partial_confirmed_arc_objects=len(partial_labels),reviewed_regions=len(regions)),
  unknown_state_counts=dict(truth_unconfirmed_or_outer_unknown=len(unknown),prediction_source_reviews=len(reviews),prediction_position_only=len(positions),prediction_unmeasured_outer=sum(p['polygon']is None for p in finals+reviews)),
  invalid_complete_regions=invalid_regions,matched_geometry=per_match,matched_centers=center_records,partial_arc_metrics=partial,
  unmatched_confirmed_truth_ids=[g['instance_id']for i,g in enumerate(gt)if i not in matched_g],unmatched_presence_prediction_ids=[p['instance_id']for j,p in enumerate(presence_preds)if j not in matched_p],
  metric_definitions=dict(mask_iou='strict integer source-pixel-center raster IoU; not continuous polygon IoU',area='source pixel² shoelace polygon area; complete confirmed labels only',boundary='point-to-segment distance sampled at recorded boundary_sample_step_px; partial arcs evaluated one-way, never closed',presence='only trustworthy reviewed center regions; unknown identity is not truth FN',review='position-only abstention is not a completed measurement; source review only counts as a positive presence claim when explicitly declared'),
  excluded_predictions=excluded_predictions,geometry=_geometry_audit(finals,float(rules['required_minimum_gap_px'])),
  limitations=['Panel identity is a declared acquisition grouping, not authenticated by the evaluator.']if independent else['No independently sealed, training-disjoint unseen-panel test is established; formal metrics remain null.'],elapsed_seconds=time.perf_counter()-start)

def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--predictions',required=True);p.add_argument('--annotation',required=True);p.add_argument('--manifest');p.add_argument('--training-manifest');p.add_argument('--matching-rules');p.add_argument('--output',required=True);a=p.parse_args(argv)
 def read(path):
  path=Path(path)
  if path.suffix=='.gz':
   with gzip.open(path,'rt',encoding='utf-8')as f:return json.load(f)
  return json.loads(path.read_text('utf-8'))
 predictions=read(a.predictions);annotation=read(a.annotation);photo=None;scope={}
 if a.manifest:
  manifest=json.loads(Path(a.manifest).read_text('utf-8'));photo=next(x for x in manifest['photos']if x['photo_id']==annotation['photo_id']);scope={**manifest.get('evaluation',{}),**{k:photo[k]for k in ('split','panel_id')}}
 rules=json.loads(Path(a.matching_rules).read_text('utf-8'))if a.matching_rules else None
 result=evaluate_instances(predictions,annotation,matching_rules=rules,photo_manifest=photo,evaluation_scope=scope,training_manifest=a.training_manifest)
 result['input_file_sha256']={k:hashlib.sha256(Path(v).read_bytes()).hexdigest()for k,v in [('predictions',a.predictions),('annotation',a.annotation)]}
 out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8');print(json.dumps({'formal_metrics_available':result['formal_metrics']is not None,'eligibility':result['eligibility'],'output':str(out)},indent=2));return 0
if __name__=='__main__':raise SystemExit(main())
