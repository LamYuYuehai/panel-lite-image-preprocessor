"""Persistent local learning workflows; no cloud or implicit human truth.

The existing Store remains the authority for originals, canonical annotation
revisions, owned subprocesses and the model registry. Editing drafts may be
invalid, but cannot silently become confirmed geometry or training labels.
"""
from __future__ import annotations
import copy,gzip,hashlib,json,math,threading,time,uuid
from pathlib import Path
from .contracts.annotations import VERIFIED_SOURCES
from .contracts.learning_workspace import validate_annotation
from .readonly_source_cache import stable_source_read

HEADS=('center','foreground','boundary')
def digest(value):return hashlib.sha256(value).hexdigest()
def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def read(path):
 from .workspace_io import read_json
 return read_json(path)
def file_digest(path):
 value=hashlib.sha256()
 with Path(path).open('rb')as source:
  for block in iter(lambda:source.read(1024*1024),b''):value.update(block)
 return value.hexdigest()
def uid(prefix):return prefix+'-'+uuid.uuid4().hex

class WorkspaceError(ValueError):
 def __init__(self,code,message,status=400,details=None):super().__init__(message);self.code=code;self.status=status;self.details=details

class Workspace:
 def __init__(self,store):
  self.store=store
  for name in ('drafts','snapshots','workspace_requests','thumbnails'):(store.root/name).mkdir(exist_ok=True)
  store.workspace_reservation=None
  # Never infer another service's task failure from missing local Popen handles.
  # Persistent running records remain unchanged; detail exposes missing ownership.
  self.owned_workflows=set()
 def validate_document(self,doc,photo):
  from .batch_review import reject_practice
  reject_practice(doc)
  from .contracts.learning_workspace import outer_geometry
  validate_annotation(doc,photo['photo_id'],photo['source_pixel_sha256']);self.store._bounds(doc,photo)
  for item in doc['instances']:
   if item.get('manual_geometry')is not None and item['outer'].get('polygon')is not None:
    actual=item['outer']['polygon'];resolved=outer_geometry(item)
    if len(actual)!=len(resolved)or any(abs(a-b)>1e-6 for p,q in zip(actual,resolved)for a,b in zip(p,q)):raise WorkspaceError('manual_geometry_mismatch','Manual controls and canonical source outline disagree; retain this as an editing draft')

 def _path(self,ident):
  from .server import safe_id
  return self.store.root/'jobs'/safe_id(ident)/'job.json'
 def _request(self,payload,scope):
  from .batch_review import reject_practice
  reject_practice(payload)
  value=payload.get('request_id')
  if not isinstance(value,str)or not value or len(value)>100 or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-'for c in value):raise WorkspaceError('request_id_required','A stable request_id is required for this action')
  return self.store.root/'workspace_requests'/(value+'.json'),digest(canonical(dict(scope=scope,payload={k:v for k,v in payload.items()if k!='request_id'})).encode())
 def _cached(self,payload,scope):
  path,signature=self._request(payload,scope)
  if path.exists():
   saved=read(path)
   if saved['request_sha256']!=signature:raise WorkspaceError('idempotency_conflict','This request_id already describes a different action',409)
   return saved
  return None
 def _remember(self,payload,result,scope):
  path,signature=self._request(payload,scope);self.store.write(path,dict(request_sha256=signature,**result))

 def thumbnail(self,ident):
  from PIL import Image,ImageOps
  photo=self.store.photo(ident);original=self.store.image_path(photo)
  if digest(original.read_bytes())!=photo['image_file_sha256']:raise WorkspaceError('source_changed','Original encoded image changed')
  target=self.store.root/'thumbnails'/(photo['image_file_sha256']+'.jpg')
  if not target.exists():
   with Image.open(original)as image:
    image=ImageOps.exif_transpose(image).convert('RGB');image.thumbnail((320,240));temporary=target.with_name(target.name+'.'+uuid.uuid4().hex+'.tmp');image.save(temporary,format='JPEG',quality=86);temporary.replace(target)
  return target

 def summary(self):
  photos=[];groups={};counts=dict(photos=0,panels=0,instances=0,confirmed_instances=0,confirmed_outer=0,center_only=0,confirmed_background_regions=0,review_required=0)
  heads={h:dict(verified=0,agent_reviewed=0,algorithm_pseudo=0,unresolved=0)for h in HEADS};classes={c:dict(confirmed=0,candidate=0,confirmed_boundary=0,normal_references=0)for c in('Jet','Drain','unknown')};sources={}
  for p in self.store.photos():
   item=copy.deepcopy(p);item['thumbnail_url']=f"/api/photos/{p['photo_id']}/thumbnail";item['image_url']=f"/api/photos/{p['photo_id']}/image";item['annotation_counts']=dict(instances=0,confirmed=0,review=0)
   if p.get('source_pixel_sha256'):
    doc=self.store.annotation(p['photo_id']);item['annotation_revision']=doc['revision'];item['draft_available']=(self.store.root/'drafts'/p['photo_id']/'current.json').exists()
    for a in doc['instances']:
     counts['instances']+=1;item['annotation_counts']['instances']+=1
     present=a.get('presence',{}).get('state')=='present';verified=present and a.get('presence',{}).get('provenance',{}).get('source')in VERIFIED_SOURCES
     full=a['outer']['state']=='complete'and a['outer']['provenance'].get('source')in VERIFIED_SOURCES
     if verified:counts['confirmed_instances']+=1;item['annotation_counts']['confirmed']+=1
     if full:counts['confirmed_outer']+=1
     if a.get('center',{}).get('state')=='confirmed'and not full:counts['center_only']+=1
     if not verified or not full:counts['review_required']+=1;item['annotation_counts']['review']+=1
     for h,block in(('center',a['center']),('foreground',a['outer']),('boundary',a['outer'])):
      if a.get('supervision',{}).get(h):
       source=block.get('provenance',{}).get('source','unresolved');key='verified'if source in VERIFIED_SOURCES else source if source in heads[h]else'unresolved';heads[h][key]+=1
     role=a.get('physical_role','unknown');role=role if role in classes else'unknown';label=a.get('physical_role_annotation',{});confirmed=label.get('state')=='confirmed'and label.get('provenance',{}).get('source')in VERIFIED_SOURCES
     classes[role]['confirmed'if confirmed else'candidate']+=1
     if confirmed and full:classes[role]['confirmed_boundary']+=1
     reference=label.get('reference_sample',{})
     if confirmed and reference.get('enabled')and reference.get('normal_status')=='normal'and reference.get('provenance',{}).get('source')in VERIFIED_SOURCES:classes[role]['normal_references']+=1
     source=a['outer'].get('provenance',{}).get('source','unresolved');sources[source]=sources.get(source,0)+1
    counts['confirmed_background_regions']+=sum(r.get('kind')=='negative'and r['provenance'].get('source')in VERIFIED_SOURCES for r in doc.get('regions',[]))
    item['reviewed_roi_by_head']={h:sum(r['kind']=='complete_review'and h in r['heads']and r['provenance']['source']in VERIFIED_SOURCES for r in doc.get('regions',[]))for h in HEADS}
    item['unreviewed_fraction']=None;item['unreviewed_fraction_reason']='Pixel-level valid masks are measured during frozen dataset preparation; object confirmation never implies whole-image review.'
   photos.append(item);groups.setdefault(p['panel_id'],dict(panel_id=p['panel_id'],split=p['split'],photo_ids=[]))['photo_ids'].append(p['photo_id'])
  counts.update(photos=len(photos),panels=len(groups));latest=self.store.root/'snapshots/latest.json'
  return dict(schema='imprint-workspace-summary-v1',photos=photos,groups=list(groups.values()),counts=counts,supervision=heads,classes=classes,sources=sources,batches=self.store.batch_review.registry_summary(),
   splits={s:[g for g in groups.values()if g['split']==s]for s in('development','train','validation','test')},current_snapshot=read(latest)if latest.exists()else None,
   models=self.store.models(),jobs=self.store.jobs(),review_mode=self.store.review_mode,independent_validation_established=False,
   group_policy='Same physical Panel stays in one split; unassigned remains one conservative group',no_predictions_are_human_truth=True)

 def geometry(self,photo,doc):
  errors=[];overlaps=[];polygons=[]
  try:self.validate_document(doc,photo)
  except (ValueError,KeyError,TypeError)as e:errors.append(dict(code='invalid_annotation_geometry_or_state',message=str(e)))
  try:
   from shapely.geometry import Polygon,Point
   from shapely.strtree import STRtree
   for a in doc.get('instances',[]):
    q=a.get('outer',{}).get('polygon')
    if q is None:continue
    try:
     shape=Polygon(q)
     if not shape.is_valid or shape.area<=1e-8:continue
     polygons.append((a['instance_id'],shape))
     xy=a.get('center',{}).get('xy')
     if xy is not None and not shape.contains(Point(xy)):errors.append(dict(instance_id=a['instance_id'],code='center_not_inside_complete_polygon',message='Complete outline must strictly own its recorded center'))
    except (ValueError,TypeError):continue
   tree=STRtree([r[1]for r in polygons])
   for i,(ident,shape)in enumerate(polygons):
    for rawj in tree.query(shape):
     j=int(rawj)
     if j<=i:continue
     other,peer=polygons[j]
     if shape.intersects(peer):overlaps.append(dict(instance_ids=[ident,other],code='outlines_overlap_or_touch',intersection_area=float(shape.intersection(peer).area),neighbors_modified=False))
  except ImportError:
   # Structural geometry validation remains available without scientific deps.
   # Do not pretend that overlap checking ran in that environment.
   return dict(valid=not errors,errors=errors,overlaps=[],overlap_check_available=False,eligible_for_confirmation=False)
  return dict(valid=not errors,errors=errors,overlaps=overlaps,overlap_check_available=True,eligible_for_confirmation=not errors and not overlaps)

 def get_draft(self,ident):
  self.store.photo(ident);path=self.store.root/'drafts'/ident/'current.json';return dict(draft=read(path)if path.exists()else None)
 def save_draft(self,ident,payload):
  from .server import utc
  with self.store.lock:
   cached=self._cached(payload,'draft:'+ident)
   if cached:return dict(draft=read(cached['draft_path']),idempotent_replay=True)
   photo=self.store.photo(ident);canonical_doc=self.store.annotation(ident);folder=self.store.root/'drafts'/ident;path=folder/'current.json';previous=read(path)if path.exists()else None
   if payload.get('base_revision')!=canonical_doc['revision']:raise WorkspaceError('revision_conflict','Canonical annotation changed; reload before saving the editing draft',409)
   if payload.get('base_draft_version',0)!=(previous['draft_version']if previous else 0):raise WorkspaceError('draft_version_conflict','A newer editing draft exists',409)
   if payload['annotation'].get('editing_scope',{}).get('partial_document'):raise WorkspaceError('partial_document_requires_record_api','Use draft-items for a partial review document; whole-document replacement is forbidden')
   document=self.store.sanitize(copy.deepcopy(payload['annotation']),canonical_doc)
   if document.get('photo_id')!=ident or document.get('source_pixel_sha256')!=photo['source_pixel_sha256']:raise WorkspaceError('source_mismatch','Draft belongs to another original photo')
   if len(canonical(document).encode('utf8'))>192*1024*1024:raise WorkspaceError('draft_too_large','Editing draft exceeds the bounded 192MiB source document limit; use record-level editing')
   status=self.geometry(photo,document);version=(previous['draft_version']if previous else 0)+1
   value=dict(annotation=document,base_revision=canonical_doc['revision'],draft_version=version,editor_state=copy.deepcopy(payload.get('editor_state',{})),geometry=status,saved_at=utc(),
    status='editing_draft_not_confirmed',eligible_for_confirmation=status['eligible_for_confirmation'])
   history=folder/f'draft_{version:06d}.json';self.store.write(history,value);self.store.write(path,value);self._remember(payload,dict(draft_path=str(history)),'draft:'+ident)
   return dict(draft=value,idempotent_replay=False)

 def _record_subset(self,document,ids):
  header={k:copy.deepcopy(document[k])for k in('schema_version','photo_id','source_pixel_sha256','coordinate_space','revision','annotation_status','provenance')if k in document}
  header.update(instances=[copy.deepcopy(a)for a in document['instances']if a['instance_id']in ids],regions=copy.deepcopy(document.get('regions',[])),ignore_regions=copy.deepcopy(document.get('ignore_regions',[])))
  header['editing_scope']=dict(partial_document=True,loaded_instance_ids=sorted(ids),unseen_records_must_be_preserved=True)
  if'training_roi'in document:header['training_roi']=copy.deepcopy(document['training_roi'])
  return header
 @stable_source_read
 def review_record(self,ident,instance_id=None,region_id=None,bucket=None,ignore_region_ids=None):
  photo=self.store.photo(ident);cache=self.store.readonly_sources;canonical_path=self.store.root/'annotations'/ident/'current.json';canonical_token=cache.snapshot(canonical_path);doc=cache._borrow(canonical_token);path=self.store.root/'drafts'/ident/'current.json';draft_token=cache.snapshot(path)if path.exists()else None;draft=cache._borrow(draft_token)if draft_token else None;stale=bool(draft and draft['base_revision']!=doc['revision'])
  active=draft['annotation']if draft and not stale else doc;ids=set(instance_id.split(','))if instance_id else set();subset=self._record_subset(active,ids);canonical_subset=self._record_subset(doc,ids)
  available={a['instance_id']for a in subset['instances']}|({a['instance_id']for a in draft['annotation']['instances']}if stale else set())
  if ids and not ids<=available:raise WorkspaceError('queue_item_stale','A selected instance is no longer in the current document',409)
  regions=set(region_id.split(','))if region_id else set();ignores=set(ignore_region_ids.split(','))if ignore_region_ids else set()
  if bucket=='ignore_regions':ignores|=regions;regions=set()
  for part in(subset,canonical_subset):
   part['regions']=[r for r in part['regions']if r['region_id']in regions];part['ignore_regions']=[r for r in part['ignore_regions']if r['region_id']in ignores]
  neighbors=[]
  if subset['instances']:
   center=subset['instances'][0].get('center',{}).get('xy')
   if center is not None:
    for a in active['instances']:
     xy=a.get('center',{}).get('xy')
     if a['instance_id']not in ids and xy is not None and math.dist(center,xy)<=512:neighbors.append(a)
    neighbors=sorted(neighbors,key=lambda a:(math.dist(center,a['center']['xy']),a['instance_id']))[:64]
  result=dict(annotation=subset,canonical_annotation=canonical_subset,stale_draft_annotation=self._record_subset(draft['annotation'],ids)if stale else None,partial_document=True,total_instances=len(active['instances']),base_revision=doc['revision'],draft_base_revision=(draft or{}).get('base_revision'),draft_version=(draft or{}).get('draft_version',0),editor_state=copy.deepcopy((draft or{}).get('editor_state',{})),draft_stale=stale,readonly_context_instances=copy.deepcopy(neighbors),context_is_not_edit_selection=True,photo=photo)
  cache.assert_current(canonical_path,canonical_token.version)
  if draft_token:cache.assert_current(path,draft_token.version)
  elif path.exists():raise WorkspaceError('draft_version_conflict','Editing draft changed while reading; reload',409)
  return result
 def _review_source_snapshot(self,payload,verify_pixels=False):
  """Read an exact persisted source version; never accept browser row geometry.

  Saved drafts may intentionally contain invalid editing geometry. They are
  diagnostic inputs, not newly admitted annotations or training supervision.
  """
  from .batch_review import reject_practice
  reject_practice(payload)
  ident=payload.get('photo_id');source=payload.get('source','canonical')
  if source not in('canonical','saved_draft'):raise WorkspaceError('review_source_invalid','Choose canonical or saved_draft source')
  if type(payload.get('base_revision'))is not int or type(payload.get('draft_version'))is not int or payload['draft_version']<0:raise WorkspaceError('review_version_required','Provide the current annotation revision and saved draft version')
  with self.store.lock:
   photo=self.store.photo(ident);cache=self.store.readonly_sources;annotation_path=self.store.root/'annotations'/ident/'current.json';token=cache.snapshot(annotation_path);annotation_sha=token.sha256;doc=cache._borrow(token)
   cache.assert_current(annotation_path,token.version)
   if doc['revision']!=payload['base_revision']:raise WorkspaceError('revision_conflict','Reload the current annotation before computing review suggestions',409)
   draft_path=self.store.root/'drafts'/ident/'current.json';draft_token=cache.snapshot(draft_path)if draft_path.exists()else None;draft_sha=draft_token.sha256 if draft_token else None;draft=cache._borrow(draft_token)if draft_token else None
   if draft_token:cache.assert_current(draft_path,draft_token.version)
   elif draft_path.exists():raise WorkspaceError('draft_version_conflict','Editing draft changed while reading; reload',409)
   version=draft['draft_version']if draft else 0
   if payload['draft_version']!=version:raise WorkspaceError('draft_version_conflict','Reload the current saved editing draft before computing review suggestions',409)
   if source=='saved_draft':
    if not draft:raise WorkspaceError('saved_draft_required','Save the editing draft before using its corrections',409)
    if draft['base_revision']!=doc['revision']:raise WorkspaceError('draft_stale','Resolve the older editing draft before using it for review computation',409)
    active=draft['annotation']
   else:active=doc
   if active.get('schema_version')!='imprint-annotation-v1'or active.get('photo_id')!=ident or active.get('coordinate_space')!='source'or active.get('source_pixel_sha256')!=photo.get('source_pixel_sha256')or active.get('revision')!=doc['revision']or not isinstance(active.get('instances'),list):raise WorkspaceError('review_frame_mismatch','Persisted review data does not match this original source frame')
   if not photo.get('source_pixel_sha256'):raise WorkspaceError('pixels_not_bound','Bind the original upright source RGB before review computation')
   image=self.store.image_path(photo);encoded_sha=cache.sha256(image)
   if encoded_sha!=photo['image_file_sha256']:raise WorkspaceError('source_changed','The immutable original photo bytes changed')
   if verify_pixels:
    try:cache.verify_rgb(image,photo['source_pixel_sha256'],(photo['width'],photo['height']))
    except ValueError as error:raise WorkspaceError('review_frame_mismatch',str(error))from error
   bindings=dict(photo_id=ident,source=source,coordinate_space='source',source_pixel_sha256=photo['source_pixel_sha256'],source_encoded_sha256=encoded_sha,source_dimensions=[photo['width'],photo['height']],base_revision=doc['revision'],draft_version=version,draft_base_revision=draft['base_revision']if draft else None,canonical_annotation_sha256=annotation_sha,saved_draft_sha256=draft_sha,annotation_sha256=draft_sha if source=='saved_draft'else annotation_sha,upright_pixels_independently_verified=verify_pixels,draft_geometry_valid=(draft or{}).get('geometry',{}).get('valid')if source=='saved_draft'else None)
   return active,photo,bindings,(annotation_path,draft_path,image)
 def _review_source_still_current(self,bindings,paths):
  annotation_path,draft_path,image=paths
  with self.store.lock:
   cache=self.store.readonly_sources
   if cache.sha256(annotation_path)!=bindings['canonical_annotation_sha256']:raise WorkspaceError('revision_conflict','Annotation changed during computation; reload before using the result',409)
   if(cache.sha256(draft_path)if draft_path.exists()else None)!=bindings['saved_draft_sha256']:raise WorkspaceError('draft_version_conflict','Editing draft changed during computation; reload before using the result',409)
   photo=self.store.photo(bindings['photo_id'])
   if photo.get('source_pixel_sha256')!=bindings['source_pixel_sha256']or photo.get('image_file_sha256')!=bindings['source_encoded_sha256']or[photo['width'],photo['height']]!=bindings['source_dimensions']or cache.sha256(image)!=bindings['source_encoded_sha256']:raise WorkspaceError('review_frame_mismatch','Original source binding changed during computation')
 @stable_source_read
 def spatial_review(self,payload):
  """Read-only spatial suggestions; no annotation, ROI, model or job mutation."""
  allowed={'photo_id','kind','base_revision','draft_version','source','request_id'}
  if set(payload)-allowed:raise WorkspaceError('spatial_review_parameter_invalid','Only source identity, versions and review kind may be supplied; browser geometry is not accepted')
  if payload.get('kind')not in('missing','anomaly'):raise WorkspaceError('spatial_review_kind_invalid','Choose missing or anomaly review')
  _,request_sha=self._request(payload,'spatial-review')
  active,photo,bindings,paths=self._review_source_snapshot(payload,verify_pixels=True)
  from .spatial_review import analyze_spatial_review
  result=analyze_spatial_review(active,kind=payload['kind'],source_dimensions=(photo['width'],photo['height']),source_pixel_sha256=photo['source_pixel_sha256'])
  self._review_source_still_current(bindings,paths)
  return {**result,'photo_id':photo['photo_id'],'source_pixel_sha256':photo['source_pixel_sha256'],'source_encoded_sha256':photo['image_file_sha256'],'base_revision':bindings['base_revision'],'draft_version':bindings['draft_version'],'source':bindings['source'],'bindings':bindings,'source_binding':bindings,'original_rgb_independently_verified':True,'pixel_verification_source':'server_original_exif_upright_rgb','spatial_algorithm_received_rgb':False,'request_id':payload['request_id'],'request_sha256':request_sha,'calculation_only':True,'annotation_unchanged':True,'supervision_unchanged':True,'registry_unchanged':True,'requires_explicit_review':True}
 @stable_source_read
 def select_review_region(self,ident,payload):
  """Return bounded real editable IDs, never substitute readonly preview rows."""
  allowed={'base_revision','draft_version','source','polygon','max_items'}
  if set(payload)-allowed:raise WorkspaceError('selection_parameter_invalid','Provide a source rectangle and exact persisted versions')
  points=payload.get('polygon');maximum=payload.get('max_items',100)
  if type(maximum)is not int or not 1<=maximum<=100:raise WorkspaceError('selection_limit_invalid','Select at most 100 editable records per request')
  if not isinstance(points,list)or len(points)!=4 or any(not isinstance(p,list)or len(p)!=2 or any(isinstance(v,bool)or not isinstance(v,(int,float))or not math.isfinite(v)for v in p)for p in points):raise WorkspaceError('selection_rectangle_invalid','Provide four finite source-pixel rectangle corners')
  xs,ys=zip(*points);left,right=min(xs),max(xs);top,bottom=min(ys),max(ys)
  if left==right or top==bottom or set(map(tuple,points))!={(left,top),(right,top),(right,bottom),(left,bottom)}or any(a[0]!=b[0]and a[1]!=b[1]for a,b in zip(points,points[1:]+points[:1])):raise WorkspaceError('selection_rectangle_invalid','Selection must be a noncrossing axis-aligned source rectangle')
  active,photo,bindings,paths=self._review_source_snapshot({**payload,'photo_id':ident})
  if not(0<=left<right<=photo['width']-1 and 0<=top<bottom<=photo['height']-1):raise WorkspaceError('selection_rectangle_invalid','Selection rectangle must lie inside the upright original frame')
  from .contracts.learning_workspace import is_deleted_instance,deleted_instance_ids
  retired=deleted_instance_ids(active)
  def point(value):return isinstance(value,(list,tuple))and len(value)==2 and all(isinstance(v,(int,float))and not isinstance(v,bool)and math.isfinite(v)for v in value)
  def anchor(row):
   center=row.get('center',{}).get('xy')
   if point(center):return center
   polygon=row.get('outer',{}).get('polygon')or row.get('observed_source_polygon')
   if not isinstance(polygon,list)or len(polygon)<3 or not all(point(p)for p in polygon):return None
   cross=[a[0]*b[1]-b[0]*a[1]for a,b in zip(polygon,polygon[1:]+polygon[:1])];area2=sum(cross)
   if abs(area2)<=1e-9:return None
   return[sum((a[k]+b[k])*c for a,b,c in zip(polygon,polygon[1:]+polygon[:1],cross))/(3*area2)for k in(0,1)]
  selected=[];seen=set();total=0
  for row in active['instances']:
   if row.get('presence',{}).get('state')=='absent'or is_deleted_instance(row)or row.get('instance_id')in retired:continue
   center=anchor(row);identity=row.get('instance_id')
   if center is not None and left<=center[0]<=right and top<=center[1]<=bottom and isinstance(identity,str)and identity not in seen:
    seen.add(identity);total+=1
    if len(selected)<maximum:selected.append(identity)
  self._review_source_still_current(bindings,paths)
  return dict(schema_version='imprint-review-region-selection-v1',instance_ids=selected,total_matches=total,truncated=total>maximum,max_items=maximum,base_revision=bindings['base_revision'],draft_version=bindings['draft_version'],source_pixel_sha256=photo['source_pixel_sha256'],photo_id=ident,source=bindings['source'],bindings=bindings,source_binding=bindings,selection_anchor='recorded_source_center_else_polygon_area_centroid',annotation_unchanged=True,context_is_not_edit_selection=True)
 def _merge_record_edits(self,document,payload):
  # Only explicitly edited records are replaced. Unseen source rows are shared
  # read-only here, avoiding a second whole-plate geometry copy.
  result={**document,**{k:list(document.get(k,[]))for k in('instances','regions','ignore_regions','deleted_instance_records','rejection_records')}}
  for bucket,key in(('instances','upsert_instances'),('regions','upsert_regions'),('ignore_regions','upsert_ignore_regions')):
   values=payload.get(key,[]);identity='instance_id'if bucket=='instances'else'region_id'
   if not isinstance(values,list)or len(values)>100 or any(not isinstance(a,dict)or not isinstance(a.get(identity),str)for a in values)or len({a[identity]for a in values})!=len(values):raise WorkspaceError('record_patch_invalid','Provide at most 100 distinct explicit source records per editing request')
   positions={a[identity]:i for i,a in enumerate(result.get(bucket,[]))}
   for a in values:
    if a[identity]in positions:result[bucket][positions[a[identity]]]=copy.deepcopy(a)
    else:result.setdefault(bucket,[]).append(copy.deepcopy(a))
  removed=payload.get('delete_instance_ids',[])
  if not isinstance(removed,list)or any(not isinstance(x,str)for x in removed):raise WorkspaceError('record_patch_invalid','Deleted IDs must be explicit source instance IDs')
  for a in result['instances']:
   if a['instance_id']in removed:result.setdefault('deleted_instance_records',[]).append(dict(instance_id=a['instance_id'],original_instance=copy.deepcopy(a),reason=str(payload.get('deletion_reason','Explicit editor deletion; not a background label')),source='agent_reviewed'if self.store.review_mode=='agent_diagnostic'else'unresolved'))
  result['instances']=[a for a in result['instances']if a['instance_id']not in removed]
  for bucket,key in(('regions','delete_region_ids'),('ignore_regions','delete_ignore_region_ids')):
   removed=payload.get(key,[])
   if not isinstance(removed,list)or any(not isinstance(x,str)for x in removed):raise WorkspaceError('record_patch_invalid','Deleted region IDs must be explicit source region IDs')
   result[bucket]=[r for r in result[bucket]if r['region_id']not in removed]
  if'training_roi'in payload:result['training_roi']=copy.deepcopy(payload['training_roi'])
  return result
 def _advance_record_draft(self,ident,previous,old,current):
  if not previous or previous['base_revision']!=old['revision']:return(previous or{}).get('draft_version',0)
  def advance(base,draft,now):
   if now==base:return copy.deepcopy(draft)
   if isinstance(base,dict)and isinstance(draft,dict)and isinstance(now,dict):
    result={**draft}
    for key in set(base)|set(now):
     if key not in now:result.pop(key,None)
     elif key in base and key in draft:result[key]=advance(base[key],draft[key],now[key])
     else:result[key]=copy.deepcopy(now[key])
    return result
   return copy.deepcopy(now)
  merged={**previous['annotation']}
  for bucket,key in(('instances','instance_id'),('regions','region_id'),('ignore_regions','region_id')):
   before={a[key]:a for a in old.get(bucket,[])};after={a[key]:a for a in current.get(bucket,[])};draft={a[key]:a for a in previous['annotation'].get(bucket,[])};rows=[]
   for identity,a in draft.items():
    if identity in before and identity not in after:continue
    if identity in before and identity in after:
     value=advance(before[identity],a,after[identity]);value=self.store.sanitize(value,after[identity])
    else:value=a
    rows.append(value)
   for identity,a in after.items():
    if identity not in draft and identity not in before:rows.append(a)
   merged[bucket]=rows
  merged['revision']=current['revision'];version=previous['draft_version']+1;value={**previous,'annotation':merged,'base_revision':current['revision'],'draft_version':version,'status':'editing_draft_not_confirmed'}
  if old.get('training_roi')!=current.get('training_roi'):merged['training_roi']=copy.deepcopy(current.get('training_roi'))
  value['geometry']={**previous.get('geometry',{}),'partial_document_check':True,'eligible_for_confirmation':False,'remaining_peers_checked_at_publish':True};value['eligible_for_confirmation']=False
  path=self.store.root/'drafts'/ident/'current.json';self.store.write(path.parent/f'draft_{version:06d}.json',value,compact=True);self.store.write(path,value,compact=True);return version
 def _resolve_record_draft(self,ident,previous,current,choice):
  if choice=='current':return current
  base=self.store.annotation(ident,previous['base_revision']);draft=previous['annotation'];merged={**current}
  from .contracts.learning_workspace import deleted_instance_ids
  tombstones=deleted_instance_ids(current)
  def human(value):
   if isinstance(value,list):return any(human(x)for x in value)
   return isinstance(value,dict)and(value.get('provenance',{}).get('source')in VERIFIED_SOURCES or any(human(x)for x in value.values()))
  for bucket,key in(('instances','instance_id'),('regions','region_id'),('ignore_regions','region_id')):
   before={a[key]:a for a in base.get(bucket,[])};edits={a[key]:a for a in draft.get(bucket,[])};now={a[key]:a for a in current.get(bucket,[])}
   for identity,a in edits.items():
    old=before.get(identity)
    if a==old:continue
    if bucket=='instances'and identity in tombstones:raise WorkspaceError('draft_merge_conflict','The old draft conflicts with a current deletion/rejection; use explicit history review',409)
    if old is None:
     if identity in now and now[identity]!=a:raise WorkspaceError('draft_merge_conflict','A new draft ID now names a different canonical record',409)
     now[identity]=a;continue
    value={**now.get(identity,old)}
    for field in set(a)|set(old):
     if a.get(field)==old.get(field):continue
     if value.get(field)!=old.get(field)and value.get(field)!=a.get(field)and human(value.get(field)):raise WorkspaceError('draft_merge_conflict','A new human-confirmed field conflicts with the old draft; review it explicitly',409)
     if field in a:value[field]=copy.deepcopy(a[field])
     else:value.pop(field,None)
    now[identity]=self.store.sanitize(value,now.get(identity))
   for identity in set(before)-set(edits):
    if identity in now and now[identity]!=before[identity]and human(now[identity]):raise WorkspaceError('draft_merge_conflict','A draft deletion conflicts with a newer human record',409)
    now.pop(identity,None)
   merged[bucket]=list(now.values())
  for key in('deleted_instance_records','rejection_records'):
   merged[key]=list(current.get(key,[]))+[r for r in draft.get(key,[])if r not in base.get(key,[])and r not in current.get(key,[])]
  if draft.get('training_roi')!=base.get('training_roi'):
   if current.get('training_roi')not in(base.get('training_roi'),draft.get('training_roi')):raise WorkspaceError('draft_merge_conflict','Both sources changed the training ROI; review it explicitly',409)
   merged['training_roi']=copy.deepcopy(draft.get('training_roi'))
  return merged
 def save_record_items(self,ident,payload,publish=False):
  from .server import utc
  allowed={'request_id','base_revision','base_draft_version','upsert_instances','upsert_regions','upsert_ignore_regions','delete_instance_ids','delete_region_ids','delete_ignore_region_ids','deletion_reason','editor_state','training_roi','resolve_draft_choice','expected_old_base','return_instance_ids'}
  if set(payload)-allowed:raise WorkspaceError('record_patch_invalid','Unknown record editing option')
  scope=('publish-items:'if publish else'draft-items:')+ident
  with self.store.lock:
   cached=self._cached(payload,scope);photo=self.store.photo(ident);doc=self.store.annotation(ident);path=self.store.root/'drafts'/ident/'current.json';previous=read(path)if path.exists()else None
   ids={a['instance_id']for a in payload.get('upsert_instances',[])}|set(payload.get('return_instance_ids',[]))
   if cached:
    saved=self.store.annotation(ident,cached['revision'])if publish else read(cached['draft_path'])
    return dict(annotation=self._record_subset(saved,ids),partial_document=True,total_instances=len(saved['instances']),idempotent_replay=True)if publish else dict(draft={**saved,'annotation':self._record_subset(saved['annotation'],ids)},partial_document=True,total_instances=len(saved['annotation']['instances']),idempotent_replay=True)
   if payload.get('base_revision')!=doc['revision']:raise WorkspaceError('revision_conflict','Reload before applying a record edit',409)
   if not publish and payload.get('base_draft_version',0)!=(previous['draft_version']if previous else 0):raise WorkspaceError('draft_version_conflict','Reload the current editing draft',409)
   resolution=payload.get('resolve_draft_choice');source=doc if publish else previous['annotation']if previous else doc
   if resolution is not None:
    if publish or resolution not in('old','current')or not previous or payload.get('expected_old_base')!=previous['base_revision']:raise WorkspaceError('draft_resolution_invalid','Resolve an actual archived draft with its exact base/version')
    if any(payload.get(k)for k in('upsert_instances','upsert_regions','upsert_ignore_regions','delete_instance_ids','delete_region_ids','delete_ignore_region_ids')):raise WorkspaceError('draft_resolution_invalid','Resolve the draft first, then apply new editing changes')
    source=self._resolve_record_draft(ident,previous,doc,resolution)
   elif not publish and previous and previous['base_revision']!=doc['revision']:raise WorkspaceError('draft_version_conflict','A prior draft uses a different canonical revision; resolve it explicitly before merging',409)
   merged=self._merge_record_edits(source,payload)
   if publish:
    saved=self.store.save_annotation(ident,merged,doc['revision']);draft_version=self._advance_record_draft(ident,previous,doc,saved);self._remember(payload,dict(revision=saved['revision']),scope)
    return dict(annotation=self._record_subset(saved,ids),partial_document=True,total_instances=len(saved['instances']),base_revision=saved['revision'],draft_version=draft_version,idempotent_replay=False)
   old_by_id={a['instance_id']:a for a in doc['instances']}
   for i,a in enumerate(merged['instances']):
    if a['instance_id']in ids:merged['instances'][i]=self.store.sanitize(a,old_by_id.get(a['instance_id']))
   for bucket,key in(('regions','upsert_regions'),('ignore_regions','upsert_ignore_regions')):
    changed={r['region_id']for r in payload.get(key,[])};old_regions={r['region_id']:r for r in doc.get(bucket,[])}
    for i,r in enumerate(merged[bucket]):
     if r['region_id']in changed:merged[bucket][i]=self.store.sanitize(r,old_regions.get(r['region_id']))
   if len(canonical(merged).encode('utf8'))>192*1024*1024:raise WorkspaceError('draft_too_large','Editing document exceeds the bounded 192MiB limit')
   probe=self._record_subset(merged,ids);geometry=self.geometry(photo,probe)
   geometry.update(partial_document_check=True,eligible_for_confirmation=False,remaining_peers_checked_at_publish=True)
   version=(previous['draft_version']if previous else 0)+1
   value=dict(annotation=merged,base_revision=doc['revision'],draft_version=version,editor_state=copy.deepcopy(payload.get('editor_state',{})),geometry=geometry,saved_at=utc(),status='editing_draft_not_confirmed',eligible_for_confirmation=False)
   if resolution:value['resolved_from']=dict(choice=resolution,old_base_revision=previous['base_revision'],old_draft_version=previous['draft_version'],old_history_path=str(path.parent/f"draft_{previous['draft_version']:06d}.json"),old_annotation_sha256=digest(canonical(previous['annotation']).encode()))
   history=path.parent/f'draft_{version:06d}.json';self.store.write(history,value,compact=True);self.store.write(path,value,compact=True);self._remember(payload,dict(draft_path=str(history)),scope)
   return dict(draft={**value,'annotation':self._record_subset(merged,ids)},partial_document=True,total_instances=len(merged['instances']),idempotent_replay=False)

 def confirm_record_items(self,ident,payload):
  ids=set.union(set(),*(set(payload.get(k,[]))for k in('instance_ids','presence_instance_ids','center_instance_ids','foreground_instance_ids','boundary_instance_ids','inner_body_instance_ids','class_instance_ids','reference_instance_ids')))
  with self.store.lock:
   old=self.store.annotation(ident);path=self.store.root/'drafts'/ident/'current.json';previous=read(path)if path.exists()else None
   saved=self.store.confirm(ident,payload);draft_version=self._advance_record_draft(ident,previous,old,saved)
  subset=self._record_subset(saved,ids)
  subset['regions']=[r for r in subset['regions']if r['region_id']in payload.get('region_ids',[])];subset['ignore_regions']=[r for r in subset['ignore_regions']if r['region_id']in payload.get('ignore_region_ids',[])]
  return dict(annotation=subset,partial_document=True,total_instances=len(saved['instances']),base_revision=saved['revision'],draft_version=draft_version,actual_confirmation_audit_saved=True)

 def edit(self,ident,payload):
  from .server import draft,utc
  with self.store.lock:
   cached=self._cached(payload,'edit:'+ident)
   if cached:
    if 'draft_path'in cached:return dict(draft=read(cached['draft_path']),idempotent_replay=True)
    return dict(annotation=self.store.annotation(ident,cached['revision']),idempotent_replay=True,geometry=cached['geometry'])
   doc=self.store.annotation(ident);photo=self.store.photo(ident)
   if payload.get('base_revision')!=doc['revision']:raise WorkspaceError('revision_conflict','Reload the latest annotation before applying this edit',409)
   op=payload.get('operation');selected=set(payload.get('instance_ids',[]));old={a['instance_id']:a for a in doc['instances']};action=uid('edit');actor_source='agent_reviewed'if self.store.review_mode=='agent_diagnostic'else'unresolved'
   if op in('reject','delete','split','merge')and(not selected or not selected<=set(old)):raise WorkspaceError('unknown_instance','Select existing instances')
   lineage=dict(action_id=action,kind=op,source=actor_source,created_at=utc(),parents=sorted(selected),note=str(payload.get('note','')))
   if op in('reject','delete','split','merge'):
    bucket='rejection_records'if op=='reject'else'deleted_instance_records'
    for identity in sorted(selected):doc.setdefault(bucket,[]).append(dict(instance_id=identity,original_instance=copy.deepcopy(old[identity]),position=old[identity].get('center',{}).get('xy'),reason='false_positive_rejected'if op=='reject'else'local_edit',action=copy.deepcopy(lineage),automatically_negative_background=False))
    doc['instances']=[a for a in doc['instances']if a['instance_id']not in selected]
   if op in('manual_circle','upsert','merge','split'):
    values=payload.get('children')if op=='split'else[payload.get('instance')]
    if not isinstance(values,list)or not values or(op=='split'and len(values)<2)or any(not isinstance(a,dict)for a in values):raise WorkspaceError('geometry_required','Provide the actual source-coordinate outline draft')
    for item in copy.deepcopy(values):
     item.setdefault('instance_id',uid('manual'));existing=next((i for i,a in enumerate(doc['instances'])if a['instance_id']==item['instance_id']),None)
     item['annotation_action']=copy.deepcopy(lineage)
     if op=='manual_circle':
      item['annotation_method']='manual_circle'
      # Frontend may supply a true source-space circle/ellipse. A projectively
      # transformed drawing remains its measured source polygon, never a new
      # same-radius source circle inferred by the backend.
      item.setdefault('manual_geometry',dict(type='polygon',points=copy.deepcopy(item.get('outer',{}).get('polygon')),coordinate_space='source',approximate=payload.get('approximate',True)))
     if existing is None:doc['instances'].append(item)
     elif op=='upsert':doc['instances'][existing]=item
     else:raise WorkspaceError('duplicate_instance','New edit output repeats another canonical instance ID')
   elif op not in('reject','delete'):raise WorkspaceError('unknown_edit','Unsupported editing operation')
   doc.setdefault('edit_history',[]).append(lineage);doc=self.store.sanitize(doc,self.store.annotation(ident));geometry=self.geometry(photo,doc)
   if geometry['valid']:
    saved=self.store.save_annotation(ident,doc,payload['base_revision']);self._remember(payload,dict(revision=saved['revision'],geometry=geometry),'edit:'+ident);return dict(annotation=saved,geometry=geometry,idempotent_replay=False)
   # Invalid drafts are durable and editable, never placed into canonical data.
   draft_payload=dict(payload,annotation=doc,request_id='edit-draft-'+digest(canonical(payload).encode()),base_draft_version=(self.get_draft(ident)['draft']or{}).get('draft_version',0))
   response=self.save_draft(ident,draft_payload);version=response['draft']['draft_version'];self._remember(payload,dict(draft_path=str(self.store.root/'drafts'/ident/f'draft_{version:06d}.json')),'edit:'+ident);return response

 def export_annotation(self,ident,payload):
  from .annotation_exports import export_annotations
  with self.store.lock:
   cached=self._cached(payload,'annotation_export:'+ident)
   if cached:return {**cached['result'],'idempotent_replay':True}
   photo=self.store.photo(ident);document=self.store.annotation(ident)
   if payload.get('base_revision')!=document['revision']:raise WorkspaceError('revision_conflict','Reload before exporting another annotation version',409)
   draft=(self.get_draft(ident)['draft']);policy=payload.get('policy','confirmed_only')
   if payload.get('base_draft_version',0):
    if draft is None or draft['draft_version']!=payload['base_draft_version']:raise WorkspaceError('draft_version_conflict','Reload the latest editing draft before export',409)
    if policy=='draft_diagnostic':document=draft['annotation']
   status=self.geometry(photo,document)
   if not status['valid']:raise WorkspaceError('invalid_export_geometry','Invalid editing geometry cannot be exported as filled labels',details=status)
   directory=self.store.root/'jobs'/uid('annotation-export')/'artifacts';result=export_annotations(document,photo,directory,policy,payload.get('analysis_scale',1))
   self._remember(payload,dict(result=result),'annotation_export:'+ident);return result

 def freeze(self,payload):
  from .server import utc
  ids=payload.get('photo_ids')or[p['photo_id']for p in self.store.photos()]
  if not isinstance(ids,list)or not ids or len(set(ids))!=len(ids):raise WorkspaceError('photos_required','Choose distinct original photos for this snapshot')
  manifest=self.store.dataset();rows={p['photo_id']:p for p in manifest['photos']}
  if not set(ids)<=set(rows):raise WorkspaceError('pixels_not_bound','All selected originals need their verified pixel binding')
  ident=uid('snapshot');folder=self.store.root/'snapshots'/ident;folder.mkdir();entries=[];bindings=[];frozen_photos=[]
  for photo_id in ids:
   row=copy.deepcopy(rows[photo_id]);source=self.store.image_path(self.store.photo(photo_id))
   if digest(source.read_bytes())!=row['image_file_sha256']:raise WorkspaceError('source_changed','A stored original changed; snapshot refused')
   doc=self.store.annotation(photo_id);annotation=folder/'annotations'/(photo_id+'.json');self.store.write(annotation,doc)
   from collections import Counter
   requested={h:dict(Counter(a.get('center'if h=='center'else'outer',{}).get('provenance',{}).get('source','unresolved')for a in doc['instances']if a.get('supervision',{}).get(h)))for h in HEADS}
   class_sources={role:dict(Counter(a.get('physical_role_annotation',{}).get('provenance',{}).get('source','unresolved')for a in doc['instances']if a.get('physical_role')==role and a.get('physical_role_annotation',{}).get('supervision')))for role in('Jet','Drain','unknown')}
   frozen_photos.append(dict(photo_id=photo_id,annotation_revision=doc['revision'],instances=len(doc['instances']),presence_states=dict(Counter(a['presence']['state']for a in doc['instances'])),outer_states=dict(Counter(a['outer']['state']for a in doc['instances'])),requested_head_sources=requested,class_annotation_sources=class_sources,region_kinds=dict(Counter(a['kind']for a in doc.get('regions',[])+doc.get('ignore_regions',[])))))
   row['annotation_path']=str(annotation);entries.append(row);bindings.append(dict(photo_id=photo_id,annotation_revision=doc['revision'],annotation_path=str(annotation),annotation_sha256=digest(annotation.read_bytes()),image_path=str(source),image_file_sha256=row['image_file_sha256'],source_pixel_sha256=row['source_pixel_sha256'],panel_id=row['panel_id'],split=row['split']))
  dataset={**manifest,'photos':entries,'annotation_files':[r['annotation_path']for r in entries],'dataset_version':ident,'snapshot_id':ident}
  self.store.write(folder/'manifest.json',dataset)
  checkpoint=payload.get('base_checkpoint');base=None
  if checkpoint:
   path=self.store.artifact_path(checkpoint);blob=path.read_bytes();base=dict(source_path=str(path),sha256=digest(blob),snapshot_path=str(folder/'base_checkpoint.pt'));(folder/'base_checkpoint.pt').write_bytes(blob)
  class_checkpoint=payload.get('class_base_checkpoint');class_base=None
  if class_checkpoint:
   path=self.store.artifact_path(class_checkpoint);blob=path.read_bytes();class_base=dict(source_path=str(path),sha256=digest(blob),snapshot_path=str(folder/'class_base_checkpoint.pt'));(folder/'class_base_checkpoint.pt').write_bytes(blob)
  result=dict(snapshot_id=ident,created_at=utc(),manifest=str(folder/'manifest.json'),manifest_sha256=digest((folder/'manifest.json').read_bytes()),bindings=bindings,parameters=copy.deepcopy(payload),base_model=base,class_base_model=class_base,annotations_frozen=True,images_are_immutable_original_references=True,
   frozen_summary=dict(by_photo=frozen_photos,instances=sum(p['instances']for p in frozen_photos),requested_head_sources={h:dict(sum((Counter(p['requested_head_sources'][h])for p in frozen_photos),Counter()))for h in HEADS},class_annotation_sources={r:dict(sum((Counter(p['class_annotation_sources'][r])for p in frozen_photos),Counter()))for r in('Jet','Drain','unknown')},effective_pixel_counts_available=False,scope='Frozen requested label records by provenance. Presence, geometry, ROI, ignore and policy may remove supervision during actual preparation; these are not valid-pixel or accuracy counts.'),backend_fingerprint=self.store.backend_fingerprint)
  self.store.write(folder/'snapshot.json',result);self.store.write(self.store.root/'snapshots/latest.json',result);return result

 def _teacher_draft_context(self,photo,canonical_doc):
  """Draft exclusion protects editing work, never grants annotation truth."""
  from .batch_review import _box
  from .contracts.learning_workspace import deleted_instance_ids,manual_geometry_points
  path=self.store.root/'drafts'/photo['photo_id']/'current.json'
  if not path.exists():return dict(edited_ids=set(),bounds=[],region_ids=set(),unlocalized=False,evidence=None)
  saved=read(path);draft=saved['annotation']
  if saved.get('base_revision')!=canonical_doc['revision']:raise WorkspaceError('teacher_draft_stale','Resolve the saved editing draft against the current annotation before importing AI suggestions. A stale draft is not confirmation or background.',409,{'photo_id':photo['photo_id'],'draft_base_revision':saved.get('base_revision'),'annotation_revision':canonical_doc['revision']})
  if draft.get('photo_id')!=photo['photo_id']or draft.get('source_pixel_sha256')!=photo['source_pixel_sha256']:raise WorkspaceError('teacher_draft_source_mismatch','The saved editing draft belongs to a different original source frame',409)
  before={r['instance_id']:r for r in canonical_doc['instances']};after={r['instance_id']:r for r in draft['instances']}
  edited={identity for identity in set(before)|set(after)if before.get(identity)!=after.get(identity)}|deleted_instance_ids(draft)
  bounds=[];unlocalized=False
  def protect(row):
   nonlocal unlocalized
   points=row.get('outer',{}).get('polygon')or row.get('observed_source_polygon');center=row.get('center',{}).get('xy')
   if row.get('manual_geometry'):
    try:points=manual_geometry_points(row)or points
    except (ValueError,TypeError,KeyError):pass
    center=row['manual_geometry'].get('center',center)
   row_bounds=[];box=_box(points,center)
   if box is not None:row_bounds.append(box)
   # Open paths remain open: each actual arc contributes exclusion bounds,
   # never a filled polygon, training label or human confirmation.
   body=row.get('inner_body')or{};trace=row.get('observed_source_trace')or{}
   paths=[a.get('points')for a in row.get('outer',{}).get('arcs',[])if isinstance(a,dict)]
   paths += [body.get('polygon'),trace.get('points')]
   paths += [a.get('points')for a in body.get('arcs',[])if isinstance(a,dict)]
   for path in paths:
    if not path:continue
    cue=_box(path)
    if cue is None:unlocalized=True
    else:row_bounds.append(cue)
   if not row_bounds:unlocalized=True
   bounds.extend(row_bounds)
  for identity,row in after.items():
   if identity in edited or row.get('manual_geometry')or str(row.get('annotation_method','')).startswith('manual_'):protect(row)
  for identity in edited-set(after):
   if identity in before:protect(before[identity])
  for record in draft.get('deleted_instance_records',[])+draft.get('rejection_records',[]):
   row=record.get('original_instance')
   if isinstance(row,dict):protect(row)
   elif record.get('position')is not None:
    box=_box(None,record['position'])
    if box is not None:bounds.append(box)
    else:unlocalized=True
  region_ids=set()
  for bucket in('regions','ignore_regions'):
   old_regions={r['region_id']:r for r in canonical_doc.get(bucket,[])};draft_regions={r['region_id']:r for r in draft.get(bucket,[])}
   for identity in set(old_regions)|set(draft_regions):
    row=draft_regions.get(identity,old_regions.get(identity));region_ids.add(identity);box=_box(row.get('polygon'))
    if box is None:unlocalized=True
    else:bounds.append(box)
  return dict(edited_ids=edited,bounds=bounds,region_ids=region_ids,unlocalized=unlocalized,evidence=dict(base_revision=saved['base_revision'],draft_version=saved['draft_version'],draft_sha256=digest(path.read_bytes()),edited_ids=sorted(edited),protected_bounds_count=len(bounds),unlocalized_local_edit=unlocalized,scope='Provisional exclusion only; draft is not human confirmation or background.'))

 def import_teacher(self,payload):
  """Import an explicitly nonhuman, source-bound suggestion package.

  Untouched algorithm proposals can receive a teacher revision with their old
  bytes retained. Human/local edits and tombstones are kept; competing teacher
  suggestions remain pending rather than silently replacing them.
  """
  from .server import utc
  with self.store.lock:
   cached=self._cached(payload,'teacher_import')
   if cached:return {**cached['result'],'idempotent_replay':True}
   package=payload.get('package',payload.get('teacher_package'))
   if not isinstance(package,dict)or package.get('format')!='imprint-teacher-review-package-v1':raise WorkspaceError('teacher_package_invalid','Unsupported teacher review package')
   teacher=package.get('teacher',{})
   if teacher.get('human_confirmed')is not False or teacher.get('kind')!='vision_language_assistant':raise WorkspaceError('teacher_not_human','Teacher packages must explicitly declare nonhuman origin')
   run_id=package.get('teacher_run_id');photos=package.get('photos')
   if not isinstance(run_id,str)or not run_id or not isinstance(photos,list)or not photos:raise WorkspaceError('teacher_package_invalid','Teacher run and source photos are required')
   package_sha=digest(canonical(package).encode());authorization=payload.get('legacy_ai_refresh');authorized={};authorization_sha=None
   if authorization is not None:
    if not isinstance(authorization,dict)or authorization.get('schema')!='source-bound-legacy-ai-refresh-v1'or not isinstance(authorization.get('photos'),list)or not authorization['photos']:raise WorkspaceError('legacy_refresh_authorization_invalid','Legacy AI refresh needs an explicit versioned photo/row authorization')
    def is_sha(value):return isinstance(value,str)and len(value)==64 and all(c in'0123456789abcdef'for c in value)
    for record in authorization['photos']:
     if not isinstance(record,dict)or not isinstance(record.get('photo_id'),str)or record['photo_id']in authorized or type(record.get('base_revision'))is not int or not all(is_sha(record.get(k))for k in ('annotation_sha256','source_pixel_sha256','source_file_sha256'))or not isinstance(record.get('rows'),list)or not record['rows']:raise WorkspaceError('legacy_refresh_authorization_invalid','Legacy authorization requires distinct photos, a revision and exact annotation/source SHA values')
     rows={}
     for row in record['rows']:
      if not isinstance(row,dict)or not isinstance(row.get('instance_id'),str)or row['instance_id']in rows or not is_sha(row.get('canonical_sha256')):raise WorkspaceError('legacy_refresh_authorization_invalid','Legacy authorization needs distinct stable IDs and canonical row SHA values')
      rows[row['instance_id']]=row['canonical_sha256']
     authorized[record['photo_id']]=dict(record,rows_by_id=rows)
    if set(authorized)-{p['photo_id']for p in photos}:raise WorkspaceError('legacy_refresh_authorization_invalid','Legacy authorization names a photo outside this teacher package')
    authorization_sha=digest(canonical(authorization).encode())
   # A later explicit opt-in must not silently replay an older pending-only
   # receipt for the same teacher package. Both historical imports stay intact.
   folder=self.store.root/'exports'/('teacher-'+package_sha[:24]+('-legacy-'+authorization_sha[:12]if authorization_sha else''));receipt=folder/'import_receipt.json'
   if receipt.exists():
    result=read(receipt);self._remember(payload,dict(result=result),'teacher_import');return {**result,'idempotent_replay':True}
   staged=[];photo_ids=set()
   for entry in photos:
    if entry['photo_id']in photo_ids:raise WorkspaceError('teacher_duplicate_photo','Each original photo may occur only once in a teacher package')
    photo_ids.add(entry['photo_id'])
    photo=self.store.photo(entry['photo_id']);doc=self.store.annotation(photo['photo_id']);incoming=copy.deepcopy(entry['annotation'])
    if entry.get('source_pixel_sha256')!=photo['source_pixel_sha256']or entry.get('source_file_sha256')!=photo['image_file_sha256']or(entry.get('width'),entry.get('height'))!=(photo['width'],photo['height']):raise WorkspaceError('teacher_source_mismatch','Teacher photo bytes, upright pixels or dimensions differ')
    auth=authorized.get(photo['photo_id'])
    if auth:
     actual=(self.store.root/'annotations'/photo['photo_id']/'current.json').read_bytes()
     if auth['base_revision']!=doc['revision']or auth['annotation_sha256']!=digest(actual)or json.loads(actual)!=doc:raise WorkspaceError('legacy_refresh_revision_conflict','Legacy refresh annotation bytes/revision changed; inspect the current source again',409)
     if auth['source_pixel_sha256']!=photo['source_pixel_sha256']or auth['source_file_sha256']!=photo['image_file_sha256']:raise WorkspaceError('legacy_refresh_source_mismatch','Legacy refresh source frame differs')
     if digest(self.store.image_path(photo).read_bytes())!=auth['source_file_sha256']:raise WorkspaceError('legacy_refresh_source_mismatch','The actual stored original file changed after teacher inspection')
     old_rows={a['instance_id']:a for a in doc['instances']};incoming_ids={a['instance_id']for a in incoming['instances']}
     for ident,pinned_sha in auth['rows_by_id'].items():
      if ident not in old_rows or ident not in incoming_ids:raise WorkspaceError('legacy_refresh_authorization_invalid','Legacy refresh stable ID is not in both the current and teacher source records')
      if digest(canonical(old_rows[ident]).encode())!=pinned_sha:raise WorkspaceError('legacy_refresh_row_changed','Legacy source row changed after inspection',409)
    # An imported claim never grants human status, even when its JSON says so.
    incoming=self.store.sanitize(incoming,None)
    def sources(value):
     if isinstance(value,dict):
      if 'provenance'in value:
       p=value['provenance'];p.update(source='agent_reviewed',actor=str(teacher.get('actor','AI teacher')),version='teacher-package-v1',teacher_run_id=run_id,human_confirmed=False)
       p.pop('reviewer',None);p.pop('confirmed_at',None);p.pop('confirmation',None)
       if value.get('state')=='complete':value['state']='candidate_complete'
       if value.get('state')=='confirmed':value['state']='candidate'
      for key,child in value.items():
       if key not in('provenance','candidate_reference','imported_provenance_claim'):sources(child)
     elif isinstance(value,list):
      for child in value:sources(child)
    sources(incoming);validate_annotation(incoming,photo['photo_id'],photo['source_pixel_sha256']);self.store._bounds(incoming,photo)
    draft_context=self._teacher_draft_context(photo,doc)
    staged.append((photo,doc,incoming,entry.get('suggestions',[]),draft_context))
   folder.mkdir(exist_ok=True);self.store.write(folder/'package.json',package);results=[]
   for photo,doc,incoming,suggestions,draft_context in staged:
    from .contracts.learning_workspace import deleted_instance_ids
    from .batch_review import _box
    current={a['instance_id']:i for i,a in enumerate(doc['instances'])};tombstones=deleted_instance_ids(doc);imported=0;refreshed=0;legacy_refreshed=0;pending=0;region_imported=0;region_pending=0
    protected=[]
    for old in doc['instances']:
     outer=old.get('outer',{});center=old.get('center',{})
     if outer.get('provenance',{}).get('source')in VERIFIED_SOURCES and outer.get('polygon'):protected.append(_box(outer['polygon']))
     elif center.get('provenance',{}).get('source')in VERIFIED_SOURCES and center.get('state')=='confirmed':protected.append(_box(None,center.get('xy')))
    for bucket in('regions','ignore_regions'):
     for old in doc.get(bucket,[]):
      if old.get('provenance',{}).get('source')!='algorithm_pseudo':protected.append(_box(old.get('polygon')))
    def touches_protected(points,xy=None):
     box=_box(points,xy)
     if box is None:return False
     return any(q is not None and not(box[0]+box[2]<q[0]or q[0]+q[2]<box[0]or box[1]+box[3]<q[1]or q[1]+q[3]<box[1])for q in protected)
    def touches_draft(points,xy=None):
     if draft_context['unlocalized']:return True
     box=_box(points,xy)
     return box is not None and any(not(box[0]+box[2]<q[0]or q[0]+q[2]<box[0]or box[1]+box[3]<q[1]or q[1]+q[3]<box[1])for q in draft_context['bounds'])
    for item in incoming['instances']:
     identity=item['instance_id'];item['teacher_reference']=dict(teacher_run_id=run_id,teacher=copy.deepcopy(teacher),source_pixel_sha256=photo['source_pixel_sha256'],package_sha256=digest(canonical(package).encode()))
     if identity in draft_context['edited_ids']or touches_draft(item.get('outer',{}).get('polygon')or item.get('observed_source_polygon'),item.get('center',{}).get('xy')):
      doc.setdefault('teacher_pending_proposals',[]).append(dict(instance_id=identity,teacher_run_id=run_id,candidate=item,reason='Saved editing draft, rejection, manual source or ROI bounds retained; AI proposal stays pending',draft_protection=copy.deepcopy(draft_context['evidence'])));pending+=1
     elif identity in tombstones:
      doc.setdefault('teacher_pending_proposals',[]).append(dict(instance_id=identity,teacher_run_id=run_id,candidate=item,reason='Local deletion/rejection retained'));pending+=1
     elif identity in current:
      old=doc['instances'][current[identity]];allowed,reason=self.store.candidate_refresh_allowed(old)
      legacy=False;auth=authorized.get(photo['photo_id'])
      if not allowed and auth and identity in auth['rows_by_id']:
       allowed,reason=self.store.legacy_teacher_refresh_allowed(old,photo);legacy=allowed
      if allowed:
       item['teacher_previous_proposal']=copy.deepcopy(old)
       if legacy:
        item['teacher_legacy_refresh_evidence']=dict(schema='source-bound-legacy-ai-refresh-v1',authorization_sha256=authorization_sha,
          base_revision=auth['base_revision'],annotation_sha256=auth['annotation_sha256'],previous_row_canonical_sha256=auth['rows_by_id'][identity],
          source_pixel_sha256=photo['source_pixel_sha256'],source_file_sha256=photo['image_file_sha256'],previous_proposal_retained=True,human_authority=False)
        legacy_refreshed+=1
       else:refreshed+=1
       doc['instances'][current[identity]]=item
      else:doc.setdefault('teacher_pending_proposals',[]).append(dict(instance_id=identity,teacher_run_id=run_id,candidate=item,reason=reason));pending+=1
     elif touches_protected(item.get('outer',{}).get('polygon')or item.get('observed_source_polygon'),item.get('center',{}).get('xy')):
      doc.setdefault('teacher_pending_proposals',[]).append(dict(instance_id=identity,teacher_run_id=run_id,candidate=item,reason='New AI site intersects a protected human/source/ROI bounds; retain for explicit review, not automatic training'));pending+=1
     else:doc['instances'].append(item);imported+=1
    for bucket in('regions','ignore_regions'):
     existing={r['region_id']:r for r in doc.get(bucket,[])}
     for region in incoming.get(bucket,[]):
      if region['region_id']in draft_context['region_ids']or touches_draft(region.get('polygon')):
       doc.setdefault('teacher_pending_regions',[]).append(dict(region_id=region['region_id'],bucket=bucket,teacher_run_id=run_id,candidate=copy.deepcopy(region),reason='Saved editing ROI/source bounds retained; AI region stays pending',draft_protection=copy.deepcopy(draft_context['evidence'])));region_pending+=1
      elif region['region_id']in existing or touches_protected(region.get('polygon')):
       if existing.get(region['region_id'])!=region:doc.setdefault('teacher_pending_regions',[]).append(dict(region_id=region['region_id'],bucket=bucket,teacher_run_id=run_id,candidate=copy.deepcopy(region),reason='Existing local ROI or protected source bounds retained; AI region cannot erase prior supervision'));region_pending+=1
      else:doc.setdefault(bucket,[]).append(copy.deepcopy(region));existing[region['region_id']]=region;region_imported+=1
    doc.setdefault('teacher_imports',[]).append(dict(teacher_run_id=run_id,created_at=utc(),package_path=str(folder/'package.json'),suggestions=copy.deepcopy(suggestions),human_truth=False,training_policy_required='pseudo_diagnostic'))
    # This dedicated, frame-bound import explicitly admits AI supervision ONLY
    # under diagnostic policy. It cannot create human provenance, and must not
    # run through the ordinary client-head-promotion guard which resets a new
    # user's unchecked supervision to unresolved.
    prior=doc['revision'];doc.update(revision=prior+1,parent_revision=prior,annotation_status='agent_teacher_draft',provenance={'source':'agent_reviewed','actor':str(teacher.get('actor','AI teacher')),'version':'teacher-package-v1','teacher_run_id':run_id,'human_confirmed':False})
    saved=self.store._commit(photo,doc,'source_bound_agent_teacher_import');results.append(dict(photo_id=photo['photo_id'],revision=saved['revision'],imported=imported,refreshed_untouched=refreshed,refreshed_legacy_ai=legacy_refreshed,pending_preserved_local=pending,imported_regions=region_imported,pending_regions_preserved_local=region_pending,draft_protection=draft_context['evidence']))
   if authorization is not None:self.store.write(folder/'legacy_refresh_authorization.json',authorization)
   result=dict(teacher_run_id=run_id,photos=results,source='agent_reviewed',human_confirmed=False,package_path=str(folder/'package.json'),package_sha256=digest(canonical(package).encode()),legacy_refresh_authorization_sha256=authorization_sha,idempotent_replay=False)
   self.store.write(folder/'import_receipt.json',result);self._remember(payload,dict(result=result),'teacher_import');return result

 def import_class_references(self,payload):
  """Register real user-supplied class marks, never a synthetic click audit."""
  from .contracts.class_references import apply_user_class_references
  from .server import utc
  with self.store.lock:
   cached=self._cached(payload,'user_class_references')
   if cached:return {**cached['result'],'idempotent_replay':True}
   path=self.store.artifact_path(payload['registration_package_path']);blob=path.read_bytes();package_sha=digest(blob)
   if package_sha!=payload.get('registration_package_sha256'):raise WorkspaceError('reference_package_changed','Registration package SHA256 differs')
   package=json.loads(blob)
   if package.get('format')!='imprint-user-class-reference-package-v1':raise WorkspaceError('reference_package_invalid','Unsupported class reference package')
   registered=package.get('registered_attachments');references=package.get('references')
   if not isinstance(registered,dict)or not registered or not isinstance(references,list)or not references:raise WorkspaceError('reference_package_invalid','Registered original attachment bytes and explicit mark bindings are required')
   archive=self.store.root/'reference_registrations'/package_sha;archive.mkdir(parents=True,exist_ok=True);attachments={}
   for key,value in registered.items():
    record=copy.deepcopy(value)
    if record.get('attachment_sha256')!=key:raise WorkspaceError('reference_attachment_mismatch','Attachment registry key differs from its SHA')
    original=Path(record['attachment_path']);original=original if original.is_absolute()else path.parent/original;original=self.store.artifact_path(original)
    raw=original.read_bytes()
    if digest(raw)!=key:raise WorkspaceError('reference_attachment_mismatch','Actual marked attachment bytes differ from the registered hash')
    target=archive/(key+original.suffix.lower())
    if target.exists()and target.read_bytes()!=raw:raise WorkspaceError('reference_cache_changed','Cached reference attachment changed')
    if not target.exists():target.write_bytes(raw)
    record.update(attachment_path=str(target),original_attachment_path=str(original),attachment_is_classifier_input=False);attachments[key]=record
   # Stage/validate all requested changes before committing any canonical photo.
   documents={};originals={};photo_metadata={};dataset={p['photo_id']:p for p in self.store.dataset()['photos']};class_assignments={};by_photo={}
   for reference in references:
    identity=reference['photo_id']
    assignment=(identity,reference['instance_id'])
    if assignment in class_assignments and class_assignments[assignment]!=reference['label']:raise WorkspaceError('ambiguous_class_reference','Conflicting user marks refer to the same source instance; review the registration')
    class_assignments[assignment]=reference['label']
    if identity not in documents:
     photo_metadata[identity]=self.store.photo(identity);documents[identity]=self.store.annotation(identity);originals[identity]=copy.deepcopy(documents[identity])
     if payload.get('base_revisions',{}).get(identity,documents[identity]['revision'])!=documents[identity]['revision']:raise WorkspaceError('revision_conflict','Class references target an outdated annotation revision',409)
    by_photo.setdefault(identity,[]).append(reference)
   for identity,items in by_photo.items():documents[identity]=apply_user_class_references(items,documents[identity],dataset[identity],attachments)
   self.store.write(archive/'registration_package.json',package);self.store.write(archive/'registered_attachments.json',attachments);results=[]
   for identity,document in documents.items():
    before=originals[identity];probes=copy.deepcopy(document)
    for a,old in zip(probes['instances'],before['instances']):
     for key in('physical_role','physical_role_annotation','physical_role_history'):
      if key in old:a[key]=copy.deepcopy(old[key])
      else:a.pop(key,None)
    if probes!=before:raise WorkspaceError('reference_geometry_changed','Reference registration attempted to modify non-class annotation content')
    prior=document['revision'];document.update(revision=prior+1,parent_revision=prior,annotation_status='class_references_registered')
    saved=self.store._commit(photo_metadata[identity],document,'user_supplied_class_reference_registration');results.append(dict(photo_id=identity,revision=saved['revision']))
   result=dict(source='user_accepted',confirmation_kind='user_supplied_reference_annotation',synthetic_click_audit=False,classes_only=True,presence_geometry_heads_unchanged=True,normality_not_confirmed=True,
    photos=results,registration_package_sha256=package_sha,registration_archive=str(archive),registered_at=utc(),idempotent_replay=False)
   self.store.write(archive/'import_receipt.json',result);self._remember(payload,dict(result=result),'user_class_references');return result

 def _start(self,payload,kind,build):
  from .server import utc
  with self.store.lock:
   cached=self._cached(payload,kind)
   if cached:return dict(job=read(self._path(cached['job_id'])),idempotent_replay=True)
   if self.store.ml_python is None or not self.store.ml_python.is_file():raise WorkspaceError('ml_unavailable','The isolated ML environment is not configured')
   if self.store.workspace_reservation or any(p.poll()is None for p in self.store.running.values()):raise WorkspaceError('local_job_busy','Another local ML task is running',409)
   ident=uid('workspace');folder=self.store.root/'jobs'/ident;folder.mkdir();context,steps=build(folder)
   record=dict(job_id=ident,operation=kind,is_workspace_workflow=True,created_at=utc(),status='starting',stage='preparing',steps=steps,context=context,current_child_job_id=None,child_job_ids=[],completed_stages=[],cancel_requested=False)
   self.store.write(folder/'job.json',record);self._remember(payload,dict(job_id=ident),kind);self.store.workspace_reservation=ident;self.owned_workflows.add(ident)
   def run():
    try:
     for step in steps:
      with self.store.lock:
       record.update(read(folder/'job.json'))
       if record['cancel_requested']:record.update(status='cancelled',stage='cancelled');break
       record.update(status='running',stage=step['stage']);self.store.write(folder/'job.json',record)
       child=self.store.job(step['operation'],step['args'],dict(workflow_id=ident,**context),owner_run_id=ident)
       record['current_child_job_id']=child['job_id'];record['child_job_ids'].append(child['job_id']);self.store.write(folder/'job.json',record)
      while True:
       state=read(self._path(child['job_id']))
       if state['status']not in('starting','running','cancelling'):break
       time.sleep(.15)
      if state['status']!='completed':raise RuntimeError('Actual '+step['stage']+' task '+state['status'])
      with self.store.lock:
       record.update(read(folder/'job.json'))
       if record['cancel_requested']:record.update(status='cancelled',stage='cancelled');break
       record['completed_stages'].append(step['stage']);record['current_child_job_id']=None;self.store.write(folder/'job.json',record)
      if kind=='workspace_training'and step['operation']=='prepare_dataset':
       prepared=read(folder/'prepared/index.json')
       if not prepared.get('records'):raise WorkspaceError('no_valid_supervision_pixels','Frozen annotations produced no valid training pixels after presence, source, ROI and ignore checks. No optimizer task was started.',details={'skipped_patches':prepared.get('skipped_patches',[])})
     else:
      if kind=='workspace_comparison':
       reports={arm:read(folder/arm/'summary.json')for arm in('classic','candidate')}
       if any(reports['classic'][key]!=reports['candidate'][key]for key in('sourcePixelSHA256','rectifiedPixelSHA256')):raise ValueError('Actual comparison source or rectified frame differs')
       info=reports['candidate'].get('modelEvidence',{}).get('model_info',{})
       if info.get('checkpoint_sha256')!=context['checkpoint_sha256']:raise ValueError('Actual comparison checkpoint differs from the pinned request')
      if kind=='workspace_class_prediction':
       prediction=read(folder/'class_predictions.json')
       if prediction['source_pixel_sha256']!=context['source_pixel_sha256']or prediction['source_encoded_sha256']!=context['source_file_sha256']or prediction['checkpoint_sha256']!=context['checkpoint_sha256']:raise ValueError('Actual classifier output source/model binding differs')
      if kind=='workspace_source_search':
       from .server import HERE
       if digest((HERE/'source_proposals.py').read_bytes())!=context['detector_sha256']:raise ValueError('Source-search detector changed during its actual task')
       path=folder/'source_search.json';result=read(path);self._check_source_search(result,self.store.photo(context['photo_id']),context)
       record['source_search_result_sha256']=digest(path.read_bytes())
      record.update(status='completed',stage='completed')
    except Exception as error:
     requested=read(folder/'job.json').get('cancel_requested',False);record.update(cancel_requested=requested,status='cancelled'if requested else'failed',stage='cancelled'if requested else'failed',error=str(error))
     if hasattr(error,'code'):record['error_code']=error.code;record['error_details']=error.details
    finally:
     with self.store.lock:
      record['finished_at']=utc();self.store.write(folder/'job.json',record)
      if self.store.workspace_reservation==ident:self.store.workspace_reservation=None
   response=copy.deepcopy(record);threading.Thread(target=run,daemon=True).start();return dict(job=response,idempotent_replay=False)

 def train(self,payload):
  from .contracts.learning_workspace import approximate_geometry,is_deleted_instance
  allowed={'policy','photo_ids','base_checkpoint','class_base_checkpoint','class_learning_rate','class_architecture','steps','batch_size','patch_size','threads','learning_rate','loss_style','device','request_id','class_training','export_onnx'}
  if set(payload)-allowed:raise WorkspaceError('unknown_training_option','Unsupported training options: '+','.join(sorted(set(payload)-allowed)))
  policy=payload.get('policy','verified_only')
  if policy not in('verified_only','pseudo_diagnostic'):raise WorkspaceError('training_policy_invalid','Choose verified_only or explicitly diagnostic pseudo_diagnostic')
  values={k:payload.get(k,d)for k,d in dict(steps=100,batch_size=2,patch_size=256,threads=4,learning_rate=.001,loss_style='valid_image_mean_v2',device='cpu').items()}
  for k,lo,hi in(('steps',1,1000000),('batch_size',1,64),('patch_size',32,1024),('threads',1,32)):
   if type(values[k])is not int or not lo<=values[k]<=hi:raise WorkspaceError('training_parameter_invalid',k+' is outside its supported range')
  if values['patch_size']%8 or values['device']not in('cpu','cuda')or values['loss_style']not in('pixel_mean_v1','valid_image_mean_v2')or not isinstance(values['learning_rate'],(int,float))or isinstance(values['learning_rate'],bool)or not math.isfinite(values['learning_rate'])or not 0<values['learning_rate']<=1:raise WorkspaceError('training_parameter_invalid','Invalid training parameters')
  class_architecture=payload.get('class_architecture') or None
  if class_architecture not in (None,'imprint-instance-rgb-cnn-16-32-64-center-context-v2','imprint-instance-rgb-res9-16-32-64-center-context-v1'):raise WorkspaceError('training_parameter_invalid','Unsupported classifier architecture')
  class_learning_rate=payload.get('class_learning_rate',.001)
  if not isinstance(class_learning_rate,(int,float))or isinstance(class_learning_rate,bool)or not math.isfinite(class_learning_rate)or not 0<class_learning_rate<=1:raise WorkspaceError('training_parameter_invalid','class_learning_rate must be finite and greater than zero, at most one')
  if payload.get('class_base_checkpoint')and not payload.get('class_training'):raise WorkspaceError('class_training_required','class_base_checkpoint requires class_training; segmentation and classifier weights are independent')
  ids=payload.get('photo_ids')or[p['photo_id']for p in self.store.photos()];seg_count=0;class_count=0;class_records=[];class_confirmed={};class_excluded={};untrusted_complete=[];disabled_presence=[];allowed_sources=VERIFIED_SOURCES if policy=='verified_only'else VERIFIED_SOURCES|{'agent_reviewed','algorithm_pseudo'}
  if payload.get('class_training'):
   from .data.classification_dataset import context_box,_inside
  for identity in ids:
   document=self.store.annotation(identity)
   for region in document.get('regions',[])+document.get('ignore_regions',[]):
    if region['kind']=='complete_review'and region['provenance']['source']not in VERIFIED_SOURCES:untrusted_complete.append(dict(photo_id=identity,region_id=region['region_id']))
   for item in document['instances']:
    supervision=item.get('supervision',{});center=item['center'];outer=item['outer'];present=item['presence']['state']=='present';closed=outer['state']in('complete','candidate_complete')
    if not present and any(supervision.values()):disabled_presence.append(dict(photo_id=identity,instance_id=item['instance_id'],presence=item['presence']['state']))
    if present:
     if supervision.get('center')and center.get('xy')is not None and center['state']in('candidate','confirmed')and center['provenance']['source']in allowed_sources:seg_count+=1
     if supervision.get('foreground')and closed and outer['provenance']['source']in allowed_sources:seg_count+=1
     if supervision.get('boundary'):
      paths=([outer]if closed and not approximate_geometry(item)else outer.get('arcs',[]))
      if any(path.get('provenance',outer['provenance'])['source']in allowed_sources for path in paths):seg_count+=1
    role=item.get('physical_role_annotation',{})
    if payload.get('class_training'):
     source=role.get('provenance',{}).get('source');label=item.get('physical_role','unknown')
     if role.get('state')=='confirmed'and source in VERIFIED_SOURCES:class_confirmed[identity+'/'+item['instance_id']]=role.get('label')
     if label not in('Jet','Drain')or role.get('supervision')is not True:continue
     reason=None
     if is_deleted_instance(item,document):reason='deleted_is_not_background'
     elif document.get('training_roi')and(item['center'].get('xy')is None or not _inside(item['center']['xy'],document['training_roi']['polygon'])):reason='outside_class_training_roi_ignore'
     if reason is None:
      try:box=context_box(item,2.5)
      except ValueError:box=None
      if box is None:reason='no_valid_measured_context_extent'
     if reason:class_excluded[reason]=class_excluded.get(reason,0)+1;continue
     class_records.append(dict(label=label,state=role.get('state'),source=source,evidence=role.get('identity_evidence',{})))
  class_counts={'Jet':0,'Drain':0}
  for role in class_records:
   evidence=role['evidence'];refs=evidence.get('confirmed_reference_ids',[])
   verified=role['state']=='confirmed'and role['source']in VERIFIED_SOURCES
   grounded=bool(refs)and evidence.get('kind')=='matched_confirmed_class_references'and all(class_confirmed.get(r)==role['label']for r in refs)
   pseudo=policy=='pseudo_diagnostic'and role['state']=='candidate'and role['source']in('algorithm_pseudo','agent_reviewed')and grounded
   if verified or pseudo:class_counts[role['label']]+=1
  class_count=sum(class_counts.values())
  if payload.get('class_training')and not all(class_counts.values()):
   missing=[name for name,count in class_counts.items()if not count]
   raise WorkspaceError('class_roles_missing','Classification needs eligible Jet and Drain labels before a training snapshot is created. Eligible counts: Jet='+str(class_counts['Jet'])+', Drain='+str(class_counts['Drain'])+'. Confirm or include '+', '.join(missing)+' source examples under the selected policy; unknown is ignored, never background.',details={'eligible_class_counts':class_counts,'missing_roles':missing,'excluded_context_counts':class_excluded,'policy':policy,'before_snapshot':True,'editing_drafts_not_used':True,'final_crop_dataset_validation_still_required':True,'pending_endpoint':'/api/ui/classes/pending'})
  if not seg_count and not(payload.get('class_training')and class_count):raise WorkspaceError('no_valid_supervision','No eligible supervision: segmentation requires present source objects, eligible head geometry and reviewed provenance; unknown presence is not a positive label.',details={'disabled_presence':disabled_presence,'editing_drafts_not_used':True})
  if seg_count and untrusted_complete:raise WorkspaceError('untrusted_complete_review','Nonhuman complete_review cannot establish exhaustive background. Keep explicit source labels and ignore regions; do not promote agent review to human truth.',details={'regions':untrusted_complete})
  def build(folder):
   snapshot=self.freeze({**payload,**values,'policy':policy});prepared=folder/'prepared';run=folder/'training';args=['--dataset',str(prepared/'index.json'),'--run-dir',str(run)]
   for key,value in values.items():args+=['--'+key.replace('_','-'),str(value)]
   if snapshot['base_model']:args+=['--init-checkpoint',snapshot['base_model']['snapshot_path']]
   steps=[];review_package=None
   if seg_count:
    steps=[dict(stage='prepare_dataset',operation='prepare_dataset',args=['--manifest',snapshot['manifest'],'--output',str(prepared),'--patch-size',str(values['patch_size']),'--policy',policy]),dict(stage='training',operation='train',args=args),dict(stage='evaluate',operation='evaluate',args=['--dataset',str(prepared/'index.json'),'--checkpoint',str(run/'last.pt'),'--output',str(folder/'evaluation.json'),'--threads',str(values['threads'])])]
    if payload.get('export_onnx',True):
     binding=snapshot['bindings'][0];review=folder/'segmentation_review'
     # Window limits protect WASM memory; original pixels are never resized.
     review_tile=min(512,max(64,values['patch_size']));review_threads=min(16,values['threads'])
     steps.append(dict(stage='export_onnx',operation='export_onnx',args=['--checkpoint',str(run/'last.pt'),'--out-dir',str(folder/'onnx'),'--image',binding['image_path'],'--tile-size',str(values['patch_size']),'--threads',str(values['threads'])]))
     steps.append(dict(stage='export_segmentation_review',operation='export_segmentation_review',args=['--checkpoint',str(run/'last.pt'),'--image',binding['image_path'],'--expected-image-sha256',binding['image_file_sha256'],'--output',str(review),'--tile-size',str(review_tile),'--overlap',str(review_tile//2),'--threads',str(review_threads)]))
     review_package=dict(directory=str(review),manifest=str(review/'segmentation-manifest.json'),weights=str(review/'model.onnx'),readme=str(review/'README.txt'),tile_size=review_tile,training_patch_size=values['patch_size'],source_pixels_resized=False,boundary_definition_source='checkpoint_only',candidate_only=True,automatic_when_onnx_export_enabled=True)
   if payload.get('class_training'):
    dataset=folder/'classification_dataset';classrun=folder/'classification'
    class_args=['--dataset',str(dataset/'index.json'),'--run-dir',str(classrun),'--steps',str(values['steps']),'--batch-size',str(values['batch_size']),'--threads',str(values['threads']),'--learning-rate',str(class_learning_rate)]
    if class_architecture:class_args+=['--architecture',class_architecture]
    if snapshot['class_base_model']:class_args+=['--init-checkpoint',snapshot['class_base_model']['snapshot_path']]
    steps.extend([
     dict(stage='prepare_classifier',operation='prepare_classifier',args=['--manifest',snapshot['manifest'],'--output',str(dataset),'--crop-size','96','--context-scale','2.5','--policy','verified_supervision'if policy=='verified_only'else policy]),
     dict(stage='train_classifier',operation='train_classifier',args=class_args)])
    if payload.get('export_onnx',True):steps.append(dict(stage='export_classifier',operation='export_classifier',args=['--checkpoint',str(classrun/'last.pt'),'--dataset',str(dataset/'index.json'),'--out-dir',str(folder/'classifier_onnx'),'--threads',str(values['threads'])]))
   return dict(snapshot=snapshot,parameters=values,class_architecture=class_architecture,class_learning_rate=class_learning_rate if payload.get('class_training')else None,class_role_preflight=dict(eligible_class_counts=class_counts,final_crop_dataset_validation_still_required=True)if payload.get('class_training')else None,training_policy=policy,model_becomes_candidate_only=True,registry_not_automatically_changed=True,segmentation_review_package=review_package),steps
  return self._start(payload,'workspace_training',build)

 def compare(self,payload):
  photo=self.store.photo(payload['photo_id']);checkpoint=self.store.artifact_path(payload['checkpoint']);parameters=payload.get('parameters_json',{})
  if checkpoint.suffix.lower()!='.pt'or not isinstance(parameters,dict):raise WorkspaceError('comparison_input_invalid','Comparison requires a trained checkpoint and one parameter object')
  def build(folder):
   parameter_path=folder/'parameters.json';self.store.write(parameter_path,parameters);pinned=folder/'candidate_checkpoint.pt';pinned.write_bytes(checkpoint.read_bytes());steps=[]
   for arm,engine in(('classic','classic'),('candidate','hybrid')):
    args=['--image',str(self.store.image_path(photo)),'--out-dir',str(folder/arm),'--classic-source',str(self.store.classic_source),'--parameters-json',str(parameter_path),'--engine',engine,'--threads','4']
    if arm=='candidate':args+=['--checkpoint',str(pinned),'--strict-model']
    steps.append(dict(stage=arm,operation='native_process',args=args))
   return dict(photo_id=photo['photo_id'],source_file_sha256=photo['image_file_sha256'],source_pixel_sha256=photo['source_pixel_sha256'],checkpoint=str(pinned),original_checkpoint=str(checkpoint),checkpoint_sha256=digest(pinned.read_bytes()),parameters=parameters,original_image_shared=True,same_roi_and_parameters=True,independent_accuracy_established=False),steps
  return self._start(payload,'workspace_comparison',build)

 def class_predict(self,payload):
  photo=self.store.photo(payload['photo_id']);registry=self.store.models().get('registry')or{};selected=registry.get('classifier',{}).get('selected');checkpoint=payload.get('checkpoint')or(selected or{}).get('checkpoint')
  if not checkpoint:raise WorkspaceError('classifier_required','Select a separately trained Jet/Drain classifier')
  checkpoint=self.store.artifact_path(checkpoint)
  if selected and Path(selected['checkpoint']).resolve()==checkpoint and digest(checkpoint.read_bytes())!=selected['sha256']:raise WorkspaceError('classifier_changed','Selected immutable classifier bytes changed')
  def build(folder):
   document=self.store.annotation(photo['photo_id']);annotation=folder/'annotation_input.json';self.store.write(annotation,document);pinned=folder/'classifier_checkpoint.pt';pinned.write_bytes(checkpoint.read_bytes());output=folder/'class_predictions.json'
   context=dict(photo_id=photo['photo_id'],source_pixel_sha256=photo['source_pixel_sha256'],source_file_sha256=photo['image_file_sha256'],annotation_revision=document['revision'],annotation_sha256=digest(annotation.read_bytes()),checkpoint_sha256=digest(pinned.read_bytes()),checkpoint=str(pinned),original_checkpoint=str(checkpoint),prediction_only=True,geometry_and_confirmed_classes_unchanged=True)
   steps=[dict(stage='class_prediction',operation='predict_classifier',args=['--checkpoint',str(pinned),'--image',str(self.store.image_path(photo)),'--instances',str(annotation),'--output',str(output),'--threads','4'])]
   return context,steps
  return self._start(payload,'workspace_class_prediction',build)

 def class_select(self,payload):
  def build(folder):
   args=['--registry',str(self.store.root/'model_registry.json')]
   modes=sum(bool(payload.get(key))for key in('checkpoint','disable','rollback'))
   if modes!=1:raise WorkspaceError('classifier_selection_invalid','Choose a candidate, disable, or rollback')
   if payload.get('disable'):args+=['--disable']
   elif payload.get('rollback'):args+=['--rollback']
   else:args+=['--checkpoint',str(self.store.artifact_path(payload['checkpoint']))]
   return dict(segmentation_selection_unchanged=True,classic_default_unchanged=True),[dict(stage='classifier_selection',operation='classifier_select',args=args)]
  return self._start(payload,'workspace_classifier_selection',build)

 def _check_source_search(self,result,photo,context):
  """Validate a completed original-image search, never a geometric owner."""
  from .contracts.annotations import blank_annotation
  if result.get('schema_version')!='imprint-source-search-positions-v1'or result.get('source_pixel_sha256')!=photo['source_pixel_sha256']or result.get('source_encoded_sha256')!=photo['image_file_sha256']or result.get('source_dimensions')!=[photo['width'],photo['height']]:raise WorkspaceError('source_search_frame_mismatch','Search output does not match this immutable upright source photo')
  if context.get('source_pixel_sha256')!=photo['source_pixel_sha256']or context.get('source_file_sha256')!=photo['image_file_sha256']:raise WorkspaceError('source_search_frame_mismatch','Search task was created for another source frame')
  rows=result.get('instances')
  if not isinstance(rows,list)or len(rows)>context['parameters']['max_candidates']:raise WorkspaceError('source_search_output_invalid','Search result exceeds its requested position budget')
  check=blank_annotation(photo['photo_id'],photo['source_pixel_sha256']);check['instances']=rows;self.validate_document(check,photo)
  for row in rows:
   outer=row['outer'];radius=row.get('source_radius');xy=row['center'].get('xy')
   if not isinstance(xy,list)or len(xy)!=2 or any(isinstance(v,bool)or not isinstance(v,(int,float))or not math.isfinite(v)for v in xy):raise WorkspaceError('source_search_output_invalid','Search must provide a finite source-pixel position')
   if row.get('physical_role')!='unknown'or row['presence']['state']!='unknown'or row['center']['state']!='candidate'or outer['state']!='unknown'or outer.get('polygon')is not None or outer.get('arcs')or any(row.get('supervision',{}).values())or row.get('createsOwner')is not False or row.get('annotationOnly')is not True or row.get('final_area')is not None or row.get('final_outer_polygon')is not None:raise WorkspaceError('source_search_output_invalid','Search positions cannot grant presence, class, geometry, area or supervision')
   if isinstance(radius,bool)or not isinstance(radius,(int,float))or not math.isfinite(radius)or not 1<=radius<=256:raise WorkspaceError('source_search_output_invalid','Search scale is not a measured object radius')
  return result

 def source_search(self,payload):
  from .server import HERE
  allowed={'photo_id','preset','max_candidates','threshold_mad','scales','request_id'}
  if set(payload)-allowed:raise WorkspaceError('source_search_parameter_invalid','Unsupported source-search option')
  preset=payload.get('preset','conservative')
  if preset not in('conservative','expanded'):raise WorkspaceError('source_search_parameter_invalid','Choose conservative or expanded review-only search')
  maximum=payload.get('max_candidates',512 if preset=='conservative'else 2048);threshold=payload.get('threshold_mad',3. if preset=='conservative'else 1.);scales=payload.get('scales',[4,8,16,24,40])
  if type(maximum)is not int or not 1<=maximum<=4096 or isinstance(threshold,bool)or not isinstance(threshold,(int,float))or not math.isfinite(threshold)or not 1<=threshold<=20:raise WorkspaceError('source_search_parameter_invalid','Position budget must be 1..4096 and MAD threshold 1..20')
  if not isinstance(scales,list)or not 1<=len(scales)<=12 or any(isinstance(s,bool)or not isinstance(s,(int,float))or not math.isfinite(s)or not 1<=s<=256 for s in scales)or len(set(scales))!=len(scales):raise WorkspaceError('source_search_parameter_invalid','Use distinct source-pixel search scales within 1..256')
  photo=self.store.photo(payload['photo_id'])
  if not photo.get('source_pixel_sha256'):raise WorkspaceError('pixels_not_bound','Bind original upright RGB before searching source positions')
  if digest(self.store.image_path(photo).read_bytes())!=photo['image_file_sha256']:raise WorkspaceError('source_changed','The immutable original changed')
  def build(folder):
   parameters=dict(preset=preset,max_candidates=maximum,threshold_mad=threshold,scales=scales);context=dict(photo_id=photo['photo_id'],source_pixel_sha256=photo['source_pixel_sha256'],source_file_sha256=photo['image_file_sha256'],source_dimensions=[photo['width'],photo['height']],parameters=parameters,
    detector_sha256=digest((HERE/'source_proposals.py').read_bytes()),prediction_only=True,source_presence_confirmed=False,closed_geometry_generated=False,registry_unchanged=True)
   args=['--image',str(self.store.image_path(photo)),'--output',str(folder/'source_search.json'),'--max-candidates',str(maximum),'--threshold-mad',str(threshold),'--scales',*[str(s)for s in scales]]
   return context,[dict(stage='source_search',operation='source_search',args=args)]
  return self._start(payload,'workspace_source_search',build)

 def apply_source_search(self,ident,payload):
  """Append only explicit source positions; never replace a local annotation."""
  from .server import draft,utc
  with self.store.lock:
   cached=self._cached(payload,'apply_source_search:'+ident)
   if cached:return {**cached['result'],'annotation':self.store.annotation(ident,cached['revision']),'idempotent_replay':True}
   photo=self.store.photo(ident);doc=self.store.annotation(ident)
   if payload.get('base_revision')!=doc['revision']:raise WorkspaceError('revision_conflict','Reload before appending search positions',409)
   job=read(self._path(payload['job_id']));context=job.get('context',{});path=self._path(payload['job_id']).parent/'source_search.json'
   if job.get('operation')!='workspace_source_search'or job.get('status')!='completed'or context.get('photo_id')!=ident:raise WorkspaceError('source_search_not_ready','Choose a completed source search for this original photo')
   if digest(path.read_bytes())!=job.get('source_search_result_sha256'):raise WorkspaceError('source_search_result_changed','Completed search artifact bytes changed')
   result=self._check_source_search(read(path),photo,context);selected=payload.get('instance_ids');radius=payload.get('dedup_radius_source_px',8.)
   if not isinstance(selected,list)or not selected or any(not isinstance(s,str)for s in selected)or len(set(selected))!=len(selected):raise WorkspaceError('source_search_selection_required','Explicitly select distinct current search position IDs')
   if isinstance(radius,bool)or not isinstance(radius,(int,float))or not math.isfinite(radius)or not 1<=radius<=32:raise WorkspaceError('source_search_parameter_invalid','Source-position deduplication tolerance must be 1..32 pixels')
   rows={a['instance_id']:a for a in result['instances']}
   if not set(selected)<=set(rows):raise WorkspaceError('source_search_selection_required','Selection contains positions outside the completed search')
   chosen=[a for a in result['instances']if a['instance_id']in set(selected)];existing={a['instance_id']:a for a in doc['instances']};cells={};retired_cells={}
   def add_cell(table,identity,xy):
    if isinstance(xy,(list,tuple))and len(xy)==2 and all(isinstance(v,(int,float))and not isinstance(v,bool)and math.isfinite(v)for v in xy):table.setdefault((math.floor(xy[0]/radius),math.floor(xy[1]/radius)),[]).append((identity,xy))
   def nearby(table,xy):
    cell=(math.floor(xy[0]/radius),math.floor(xy[1]/radius));found=[]
    for dx in(-1,0,1):
     for dy in(-1,0,1):
      for identity,other in table.get((cell[0]+dx,cell[1]+dy),[]):
       distance=math.hypot(xy[0]-other[0],xy[1]-other[1])
       if distance<=radius:found.append((distance,identity))
    return sorted(found)
   for a in doc['instances']:add_cell(cells,a['instance_id'],a['center'].get('xy'))
   for bucket in('deleted_instance_records','rejection_records'):
    for a in doc.get(bucket,[]):add_cell(retired_cells,a['instance_id'],a.get('position')or a.get('original_instance',{}).get('center',{}).get('xy'))
   edges=[];near={};suppressed=[];retired=[];aliases=[];added=[];used=set();matched=set()
   for index,a in enumerate(chosen):
    identity=a['instance_id'];xy=a['center']['xy'];blocked=nearby(retired_cells,xy)
    if blocked:retired.append(dict(candidate_id=identity,retained_record_id=blocked[0][1],distance_source_px=blocked[0][0]));continue
    if identity in existing:
     old_xy=existing[identity]['center'].get('xy');distance=math.hypot(xy[0]-old_xy[0],xy[1]-old_xy[1])if old_xy is not None else None
     matched.add(identity);used.add(identity);aliases.append(dict(candidate_id=identity,existing_instance_id=identity,distance_source_px=distance,match_role='stable_id_preserved_not_physical_identity'));continue
    matches=nearby(cells,xy)
    near[identity]=matches
    for distance,peer in matches:edges.append((distance,index,peer,identity))
   for distance,index,peer,identity in sorted(edges):
    if identity not in matched and peer not in used:matched.add(identity);used.add(peer);aliases.append(dict(candidate_id=identity,existing_instance_id=peer,distance_source_px=distance,match_role='spatial_queue_alias_not_physical_identity'))
   retired_ids={r['candidate_id']for r in retired};new_cells={}
   for a in chosen:
    identity=a['instance_id'];xy=a['center']['xy']
    if identity in retired_ids or identity in matched:continue
    if near.get(identity):suppressed.append(dict(candidate_id=identity,reason='another_selected_position_already_aliases_nearby_existing_anchor'));continue
    duplicate=nearby(new_cells,xy)
    if duplicate:suppressed.append(dict(candidate_id=identity,existing_instance_id=duplicate[0][1],distance_source_px=duplicate[0][0],reason='nearby_selected_search_position'));continue
    row=dict(instance_id=identity,visual_class='unresolved',physical_role='unknown',physical_role_annotation=dict(label='unknown',state='unknown',supervision=False,provenance=draft('source-search-no-class')),
     presence=dict(state='unknown',provenance=draft('multiscale-original-photo-search','algorithm_pseudo')),center=dict(state='candidate',xy=copy.deepcopy(xy),provenance=draft('multiscale-original-photo-search','algorithm_pseudo')),
     outer=dict(state='unknown',polygon=None,arcs=[],provenance=draft('source-search-no-boundary')),supervision={h:False for h in HEADS},review_ready=False,
     source_radius=a['source_radius'],classification_context=copy.deepcopy(a.get('classification_context')),annotationOnly=True,createsOwner=False,final_area=None,final_outer_polygon=None,
     source_search_reference=dict(job_id=job['job_id'],artifact_sha256=job['source_search_result_sha256'],source_pixel_sha256=photo['source_pixel_sha256'],evidence=copy.deepcopy(a.get('proposal_evidence')),origin='actual_original_rgb_multiscale_search'))
    doc['instances'].append(row);added.append(identity);add_cell(new_cells,identity,xy)
   if added:
    doc.setdefault('source_search_imports',[]).append(dict(job_id=job['job_id'],applied_at=utc(),selected_ids=selected,added_ids=added,artifact_sha256=job['source_search_result_sha256'],dedup_radius_source_px=radius,supervision_enabled=False));saved=self.store.save_annotation(ident,doc,doc['revision'])
   else:saved=doc
   response=dict(added=added,spatial_aliases=aliases,suppressed_duplicate_candidates=suppressed,retained_local_rejections=retired,revision=saved['revision'],predictions_are_not_truth=True,geometry_and_existing_annotations_unchanged=True,dedup_radius_source_px=radius)
   self._remember(payload,dict(revision=saved['revision'],result=response),'apply_source_search:'+ident);return {**response,'annotation':saved,'idempotent_replay':False}

 def refine_manual(self,ident,payload):
  """A source-bound proposal only; acceptance remains an explicit editor edit."""
  from .server import HERE
  from .manual_refinement import refine_manual_boundary
  with self.store.lock:
   cached=self._cached(payload,'refine_manual:'+ident)
   if cached:return {**cached['result'],'idempotent_replay':True}
   photo=self.store.photo(ident);canonical_doc=self.store.annotation(ident)
   if payload.get('base_revision')!=canonical_doc['revision']:raise WorkspaceError('revision_conflict','Reload before refining a manual source hint',409)
   if payload.get('source_pixel_sha256',photo['source_pixel_sha256'])!=photo['source_pixel_sha256']:raise WorkspaceError('source_mismatch','Manual hint belongs to another source frame')
   context=canonical_doc;draft_version=payload.get('base_draft_version',0)
   if draft_version:
    value=self.get_draft(ident)['draft']
    if value is None or value['draft_version']!=draft_version or value['base_revision']!=canonical_doc['revision']:raise WorkspaceError('draft_version_conflict','Reload the current editing draft before refinement',409)
    context=value['annotation']
   instance=payload.get('instance')
   if not isinstance(instance,dict)or not isinstance(instance.get('instance_id'),str)or not instance['instance_id']or not isinstance(instance.get('manual_geometry'),dict):raise WorkspaceError('manual_hint_required','Select an explicit source circle or ellipse hint')
   geometry=instance['manual_geometry']
   if geometry.get('type')not in('circle','ellipse')or geometry.get('coordinate_space')!='source':raise WorkspaceError('manual_hint_required','Only source-coordinate circle and ellipse hints can be refined')
   if not self.geometry(photo,context)['valid']:raise WorkspaceError('refinement_context_invalid','Resolve invalid neighboring geometry before proposing another boundary')
   image=self.store.image_path(photo)
   if digest(image.read_bytes())!=photo['image_file_sha256']:raise WorkspaceError('source_changed','The stored original changed')
   result=refine_manual_boundary(image,photo['source_pixel_sha256'],instance['instance_id'],geometry,context['instances'],self.store.classic_source)
   result.update(photo_id=ident,base_revision=canonical_doc['revision'],base_draft_version=draft_version,annotation_unchanged=True,supervision_unchanged=True,candidate_only=True,requires_explicit_editor_accept=True,
    helper_sha256=digest((HERE/'manual_refinement.py').read_bytes()))
   folder=self.store.root/'jobs'/uid('manual-refinement')/'artifacts';self.store.write(folder/'request.json',dict(photo_id=ident,source_pixel_sha256=photo['source_pixel_sha256'],source_file_sha256=photo['image_file_sha256'],base_revision=canonical_doc['revision'],base_draft_version=draft_version,instance=copy.deepcopy(instance),neighbor_ids=[a['instance_id']for a in context['instances']if a['instance_id']!=instance['instance_id']]));self.store.write(folder/'proposal.json',result)
   result['artifact_path']=str(folder/'proposal.json');self._remember(payload,dict(result=result),'refine_manual:'+ident);return {**result,'idempotent_replay':False}

 def apply_class_predictions(self,ident,payload):
  with self.store.lock:
   cached=self._cached(payload,'apply_class_predictions:'+ident)
   if cached:return dict(annotation=self.store.annotation(ident,cached['revision']),idempotent_replay=True)
   doc=self.store.annotation(ident);photo=self.store.photo(ident)
   if payload.get('base_revision')!=doc['revision']:raise WorkspaceError('revision_conflict','Reload before applying class predictions',409)
   job=read(self._path(payload['job_id']));context=job.get('context',{})
   if job['operation']!='workspace_class_prediction'or job['status']!='completed'or context.get('photo_id')!=ident:raise WorkspaceError('class_prediction_not_ready','Choose an actual completed classifier task for this photo')
   data=read(self._path(payload['job_id']).parent/'class_predictions.json')
   if data['source_pixel_sha256']!=photo['source_pixel_sha256']or data['checkpoint_sha256']!=context['checkpoint_sha256']:raise WorkspaceError('prediction_source_mismatch','Classifier prediction source/model binding differs')
   selected=set(payload.get('instance_ids',[]));predictions={a['instance_id']:a for a in data['predictions']};actual={a['instance_id']for a in doc['instances']}
   if not selected or not selected<=actual or not selected<=set(predictions):raise WorkspaceError('class_prediction_selection_required','Explicitly select current source instance IDs with predictions')
   prior=read(self._path(payload['job_id']).parent/'annotation_input.json');old={a['instance_id']:a for a in prior['instances']}
   for a in doc['instances']:
    if a['instance_id']in selected and any(a.get(k)!=old.get(a['instance_id'],{}).get(k)for k in('center','outer','inner_body','presence','manual_geometry')):raise WorkspaceError('class_prediction_geometry_stale','Source geometry changed after the classifier snapshot; predict this photo again',409)
   preserved=[];applied=[]
   for a in doc['instances']:
    if a['instance_id']not in selected:continue
    prediction=copy.deepcopy(predictions[a['instance_id']]);a['physical_role_prediction']={**prediction,'checkpoint_sha256':context['checkpoint_sha256'],'source_pixel_sha256':data['source_pixel_sha256'],'source':'algorithm_pseudo','confidence_role':'uncalibrated_class_score_not_presence_or_outer'}
    label=a.get('physical_role_annotation',{})
    if label.get('state')=='confirmed'and label.get('provenance',{}).get('source')in VERIFIED_SOURCES:preserved.append(a['instance_id']);continue
    role=prediction.get('physical_role','unknown');role=role if role in('Jet','Drain')else'unknown';a['physical_role']=role
    a['physical_role_annotation']=dict(label=role,state='candidate'if role!='unknown'else'unknown',provenance=dict(source='algorithm_pseudo',actor='local-instance-classifier',version=context['checkpoint_sha256']),supervision=False,review_ready=False);applied.append(a['instance_id'])
   saved=self.store.save_annotation(ident,doc,doc['revision']);self._remember(payload,dict(revision=saved['revision']),'apply_class_predictions:'+ident)
   return dict(annotation=saved,applied=applied,preserved_confirmed=preserved,predictions_are_not_training_truth=True,idempotent_replay=False)

 def detail(self,ident):
  job=read(self._path(ident));child_id=job.get('current_child_job_id')or next(iter(reversed(job.get('child_job_ids',[]))),None);child=read(self._path(child_id))if child_id else None;text='';progress={}
  if child:
   path=Path(child['log_path'])
   if path.exists():
    with path.open('rb')as stream:stream.seek(max(0,path.stat().st_size-64000));text=stream.read().decode('utf-8','replace')
    for line in text.splitlines():
     try:row=json.loads(line)
     except ValueError:continue
     if isinstance(row,dict)and('step'in row or'stage'in row):progress.update({k:v for k,v in row.items()if k in('step','loss','head_losses','stage','percent','current','total','elapsed_seconds')})
  artifacts=self.store.artifacts(ident);context=job.get('context',{});folder=self._path(ident).parent
  reports={name:read(path)for name,path in(('segmentation',folder/'training/training_report.json'),('classification',folder/'classification/training_report.json'))if path.is_file()}
  if reports and job['status']=='completed':
   report=reports.get('segmentation',reports.get('classification'));progress.update(step=report.get('trainedSteps'),loss=report.get('last_loss'))
  if job.get('operation')=='workspace_comparison'and job['status']=='completed':
   summaries={arm:read(folder/arm/'summary.json')for arm in('classic','candidate')}
   if summaries['classic']['sourcePixelSHA256']!=summaries['candidate']['sourcePixelSHA256']or summaries['classic']['rectifiedPixelSHA256']!=summaries['candidate']['rectifiedPixelSHA256']:raise WorkspaceError('comparison_frame_mismatch','Comparison outputs do not share the exact source/rectified frame')
   comparison=dict(summaries=summaries,independent_validation=None,counts_are_not_accuracy=True,artifacts={arm:{'overlay':str(folder/arm/'overlay.png'),'original':str(folder/arm/'rectified.png'),'mask':str(folder/arm/'accepted_contour_mask.png'),'model':str(folder/arm/'model.json.gz')}for arm in summaries})
  else:comparison=None
  prediction=read(folder/'class_predictions.json')if job.get('operation')=='workspace_class_prediction'and job['status']=='completed'else None
  search=None
  if job.get('operation')=='workspace_source_search'and job['status']=='completed':
   path=folder/'source_search.json'
   if digest(path.read_bytes())!=job.get('source_search_result_sha256'):raise WorkspaceError('source_search_result_changed','Completed search artifact bytes changed')
   search=self._check_source_search(read(path),self.store.photo(context['photo_id']),context)
  ownership_available=not job.get('is_workspace_workflow')or ident in self.owned_workflows
  return dict(job=job,child_job=child,stage=job.get('stage',job['status']),step=progress.get('step'),total=job.get('context',{}).get('parameters',{}).get('steps'),loss=progress.get('loss'),device=job.get('context',{}).get('parameters',{}).get('device'),progress=progress,log=text,artifacts=artifacts,comparison=comparison,
   can_cancel=ownership_available and job['status']in('starting','running','preparing'),pause_supported=False,reconnect_by_job_id=True,process_ownership_available=ownership_available,
   connection_notice=None if ownership_available else'Saved task belongs to another service or a previous process; its state is not changed or adopted',class_predictions=prediction,training_reports=reports,source_search=search)

 def cancel(self,ident):
  with self.store.lock:
   path=self._path(ident);job=read(path)
   if not job.get('is_workspace_workflow'):return self.store.cancel_job(ident)
   if ident not in self.owned_workflows:raise WorkspaceError('task_ownership_unavailable','This service holds no process handles for that saved task; no process will be stopped',409)
   if job['status']not in('starting','running','preparing'):raise WorkspaceError('job_not_running','No live workflow to cancel',409)
   job['cancel_requested']=True;job['status']='cancelling';self.store.write(path,job);child=job.get('current_child_job_id')
   stopped=False
   if child:
    try:stopped=self.store.cancel_job(child).get('cancellation',{}).get('tree_termination_succeeded',False)
    except ValueError:pass # A just-completed child is handled by the parent loop.
   return dict(ok=True,job_id=ident,status='cancellation_requested',actual_owned_child_cancelled=stopped)
