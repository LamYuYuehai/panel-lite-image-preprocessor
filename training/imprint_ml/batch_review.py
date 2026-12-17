"""Persistent local batches and review navigation, separate from annotation truth."""
from __future__ import annotations
import copy,hashlib,json,math,uuid
from collections import Counter
from pathlib import Path
from .contracts.annotations import VERIFIED_SOURCES
from .contracts.learning_workspace import is_deleted_instance

SCHEMA='imprint-batch-review-v1'
PROBLEMS=('unknown_presence','unconfirmed_center','outer_unknown','partial_outer','class_unknown','class_prediction_conflict','geometry_conflict','geometry_rejected','false_positive','merged_candidate','reflection','local_draft','missing_candidate','pending_ai','normal_sample','region_review','untrusted_complete_review')
DEFAULT_FILTERS=dict(batch_id='',photo_id='',physical_role='all',problem='all',review_state='all',include_regions=True,sample_per_photo=2)

def reject_practice(value):
 """A practice scene is never a formal photo, annotation or task request."""
 from .workspace import WorkspaceError
 def walk(v):
  if isinstance(v,dict):
   if any(v.get(k)is True for k in ('practice','is_practice','practice_only','practice_mode','demo_only'))or v.get('practice_session_id')or v.get('format')=='imprint-correction-practice-v1'or v.get('workspace_mode')=='practice'or v.get('mode')=='practice':
    raise WorkspaceError('practice_not_formal','Practice data cannot enter the formal photo, annotation, dataset or model workspace')
   ident=v.get('photo_id')
   if isinstance(ident,str)and ident.startswith(('practice-','demo-')):raise WorkspaceError('practice_not_formal','Practice scenes have no formal photo ID')
   for child in v.values():walk(child)
  elif isinstance(v,list):
   for child in v:walk(child)
 walk(value)

def _sha(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def _read(path):
 from .workspace_io import read_json
 return read_json(path)
def _box(points,center=None):
 q=[p for p in points or[]if isinstance(p,(list,tuple))and len(p)==2 and all(isinstance(x,(int,float))and not isinstance(x,bool)and math.isfinite(x)for x in p)]
 if q:
  xs,ys=zip(*q);return[min(xs),min(ys),max(xs)-min(xs),max(ys)-min(ys)]
 if isinstance(center,(list,tuple))and len(center)==2 and all(isinstance(x,(int,float))and math.isfinite(x)for x in center):return[center[0]-8,center[1]-8,16,16]
 return None
def _verified(block):return isinstance(block,dict)and block.get('provenance',{}).get('source')in VERIFIED_SOURCES

class BatchReview:
 def __init__(self,store):
  self.store=store;self._photo_indexes={}
  for name in('batches','review_queues'):(store.root/name).mkdir(exist_ok=True)
 def _id(self,value):
  from .server import safe_id
  return safe_id(value)
 def _error(self,code,message,status=400):
  from .workspace import WorkspaceError
  raise WorkspaceError(code,message,status)
 def _photo(self,ident):
  reject_practice(dict(photo_id=ident));p=self.store.photo(ident)
  if not p.get('source_pixel_sha256'):self._error('pixels_not_bound','Bind the actual original RGB before registering or reviewing this photo')
  return p
 def _state(self,ident):
  path=self.store.root/'review_queues'/(self._id(ident)+'.json')
  return _read(path)if path.exists()else dict(schema=SCHEMA,queue_id=ident,version=0,filters=copy.deepcopy(DEFAULT_FILTERS),cursor_key=None,skipped={},visited={},events=[])
 def _batch(self,ident):return _read(self.store.root/'batches'/(self._id(ident)+'.json'))
 def _photo_info(self,p):
  result={k:copy.deepcopy(p.get(k))for k in('photo_id','filename','panel_id','capture_session_id','split','source_pixel_sha256','width','height')}
  path=self.store.root/'annotations'/p['photo_id']/'current.json';doc=self.store.annotation(p['photo_id'])
  draft=self.store.root/'drafts'/p['photo_id']/'current.json'
  result.update(annotation_revision=doc['revision'],annotation_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),has_draft=draft.exists(),counts=dict(instances=len(doc['instances']),class_confirmed=sum(a.get('physical_role_annotation',{}).get('state')=='confirmed'and _verified(a.get('physical_role_annotation'))for a in doc['instances']),outer_confirmed=sum(a['outer']['state']=='complete'and _verified(a['outer'])for a in doc['instances'])))
  return result
 def _versions(self,photo_ids):
  values=[]
  for path in sorted((self.store.root/'snapshots').glob('snapshot-*/snapshot.json')):
   s=_read(path);bindings=[p for p in s.get('bindings',[])if p['photo_id']in photo_ids]
   if bindings:values.append(dict(snapshot_id=s.get('snapshot_id'),created_at=s.get('created_at'),manifest_sha256=s.get('manifest_sha256'),bindings=[{k:p.get(k)for k in('photo_id','annotation_revision','annotation_sha256','source_pixel_sha256','panel_id','split')}for p in bindings],base_model_sha256=(s.get('base_model')or{}).get('sha256'),class_base_model_sha256=(s.get('class_base_model')or{}).get('sha256')))
  return values
 def batches(self):return dict(schema=SCHEMA,batches=[self.detail(p.stem)for p in sorted((self.store.root/'batches').glob('*.json'))])
 def registry_summary(self):return[{**self._batch(p.stem),'photo_count':len(self._batch(p.stem)['photo_ids'])}for p in sorted((self.store.root/'batches').glob('*.json'))]
 def detail(self,ident):
  b=self._batch(ident);photos=[self._photo_info(self._photo(p))for p in b['photo_ids']]
  registry=self.store.root/'model_registry.json';models=_read(registry)if registry.exists()else dict(default='classic',selected=None)
  return{**b,'photos':photos,'training_versions':self._versions(set(b['photo_ids'])),'model_versions':dict(default=models.get('default','classic'),segmentation=(models.get('selected')or{}).get('sha256'),classifier=((models.get('classifier')or{}).get('selected')or{}).get('sha256')),'metadata_is_not_confirmation':True}
 def save_batch(self,payload,ident=None):
  from .server import utc
  reject_practice(payload)
  allowed={'request_id','batch_id','name','photo_ids','group','status','base_version','note'}
  if set(payload)-allowed:self._error('batch_option_invalid','Unknown batch option')
  scope='batch:'+str(ident or payload.get('batch_id')or'create')
  with self.store.lock:
   cached=self.store.workspace._cached(payload,scope)
   if cached:return dict(batch=self.detail(cached['batch_id']),idempotent_replay=True)
   creating=ident is None;ident=self._id(ident or payload.get('batch_id')or'batch-'+uuid.uuid4().hex)
   path=self.store.root/'batches'/(ident+'.json')
   if creating and path.exists():self._error('batch_exists','This batch ID already exists',409)
   old=None if creating else self._batch(ident)
   if old and payload.get('base_version')!=old['version']:self._error('batch_version_conflict','Reload the batch before changing it',409)
   ids=payload.get('photo_ids',old['photo_ids']if old else[])
   if not isinstance(ids,list)or not ids or len(ids)>1000 or any(not isinstance(p,str)for p in ids)or len(set(ids))!=len(ids):self._error('batch_photos_invalid','Choose distinct existing original photo IDs')
   photos=[self._photo(p)for p in ids]
   name=payload.get('name',old.get('name')if old else'')
   status=payload.get('status',old.get('status')if old else'new');group=payload.get('group',old.get('group','')if old else'')
   if not isinstance(name,str)or not name.strip()or len(name)>200 or status not in('new','reviewing','ready','archived')or not isinstance(group,str)or len(group)>200:self._error('batch_metadata_invalid','Batch needs a name, bounded display group and supported status')
   value=dict(schema=SCHEMA,batch_id=ident,version=(old['version']if old else 0)+1,name=name.strip(),photo_ids=ids,group=group,status=status,note=str(payload.get('note',old.get('note','')if old else''))[:2000],created_at=old['created_at']if old else utc(),updated_at=utc(),registered_photo_bindings=[dict(photo_id=p['photo_id'],source_pixel_sha256=p['source_pixel_sha256'],source_file_sha256=p['image_file_sha256'])for p in photos],panel_assignments_unchanged=True)
   self.store.write(path,value);self.store.workspace._remember(payload,dict(batch_id=ident),scope)
   return dict(batch=self.detail(ident),idempotent_replay=False)
 def filters(self,values):
  values=values or{}
  if set(values)-set(DEFAULT_FILTERS):self._error('queue_filter_invalid','Unsupported review queue filter')
  f={**DEFAULT_FILTERS,**values}
  for key in('batch_id','photo_id'):
   if f[key]:self._id(f[key])
  if f['physical_role']not in('all','Jet','Drain','unknown')or f['problem']not in('all',*PROBLEMS)or f['review_state']not in('all','pending','draft','confirmed','skipped'):self._error('queue_filter_invalid','Unsupported class, issue or review state')
  f['include_regions']=f['include_regions']in(True,1,'1','true')
  try:f['sample_per_photo']=int(f['sample_per_photo'])
  except(ValueError,TypeError):self._error('queue_filter_invalid','Sample count must be an integer')
  if not 0<=f['sample_per_photo']<=20:self._error('queue_filter_invalid','Sample count must be 0..20')
  return f
 def _items(self,filters,state):
  batches={p.stem:self._batch(p.stem)for p in sorted((self.store.root/'batches').glob('*.json'))}
  batch_ids={}
  for b in batches.values():
   for pid in b['photo_ids']:batch_ids.setdefault(pid,[]).append(b['batch_id'])
  if filters['batch_id']and filters['batch_id']not in batches:self._error('batch_not_found','Unknown batch',404)
  items=[]
  for photo in self.store.photos():
   pid=photo['photo_id']
   if not photo.get('source_pixel_sha256')or(filters['photo_id']and pid!=filters['photo_id'])or(filters['batch_id']and pid not in batches[filters['batch_id']]['photo_ids']):continue
   ann_path=self.store.root/'annotations'/pid/'current.json';draft_path=self.store.root/'drafts'/pid/'current.json'
   def stamp(path):
    if not path.exists():return None
    s=path.stat();return(s.st_size,s.st_mtime_ns,s.st_ctime_ns)
   signature=(stamp(ann_path),stamp(draft_path),_sha(photo),tuple(batch_ids.get(pid,[])),filters['sample_per_photo'],filters['include_regions'])
   cached=self._photo_indexes.get(pid)
   if cached and cached['signature']==signature:
    items.extend(copy.deepcopy(cached['items']));continue
   first=len(items)
   reject_practice(photo);doc=self.store.annotation(pid);draft_path=self.store.root/'drafts'/pid/'current.json';draft=_read(draft_path)if draft_path.exists()else None
   draft_rows={a['instance_id']:a for a in(draft or{}).get('annotation',{}).get('instances',[])}
   draft_current=bool(draft and draft.get('base_revision')==doc['revision'])
   population=[a for a in doc['instances']if not is_deleted_instance(a,doc)]
   sampled={a['instance_id']for a in sorted(population,key=lambda a:_sha([pid,a['instance_id']]))[:filters['sample_per_photo']]}
   overlap_ids={ident for r in(draft or{}).get('geometry',{}).get('overlaps',[])for ident in r.get('instance_ids',[])}
   pending=Counter(a['instance_id']for name in('teacher_pending_proposals','candidate_pending_proposals')for a in doc.get(name,[]))
   common=dict(photo_id=pid,photo_filename=photo['filename'],panel_id=photo['panel_id'],capture_session_id=photo.get('capture_session_id'),split=photo['split'],batch_ids=batch_ids.get(pid,[]),source_pixel_sha256=photo['source_pixel_sha256'],annotation_revision=doc['revision'],has_draft=bool(draft),draft_version=(draft or{}).get('draft_version'),source_dimensions=[photo['width'],photo['height']])
   for canonical_row in population:
    ident=canonical_row['instance_id'];changed=ident in draft_rows and draft_rows[ident]!=canonical_row
    a=draft_rows[ident]if draft_current and ident in draft_rows else canonical_row
    center=a.get('center',{});outer=a['outer'];presence=a['presence'];role=a.get('physical_role','unknown');label=a.get('physical_role_annotation',{});codes=[]
    if presence['state']=='unknown':codes.append('unknown_presence')
    if center.get('state')!='confirmed'or not _verified(center):codes.append('unconfirmed_center')
    if outer['state']in('partial','truncated'):codes.append('partial_outer')
    elif outer['state']not in('complete',)or not _verified(outer):codes.append('outer_unknown')
    if role=='unknown'or label.get('state')!='confirmed'or not _verified(label):codes.append('class_unknown')
    prediction=a.get('physical_role_prediction',{}).get('physical_role')
    if prediction in('Jet','Drain')and role in('Jet','Drain')and prediction!=role:codes.append('class_prediction_conflict')
    if a.get('candidate_import_rejections'):codes.append('geometry_rejected')
    if ident in overlap_ids or a.get('geometry_conflicts'):codes.append('geometry_conflict')
    reasons=' '.join(str(x)for x in a.get('review_reasons',[])).lower()
    visibility=str(a.get('visibility','')).lower()
    if a.get('mergedReview')is True or any(x in reasons for x in('merged','multiple_center','connected_source')):codes.append('merged_candidate')
    if any(x in visibility+' '+reasons for x in('reflection','glare')):codes.append('reflection')
    if a.get('annotation_action')=='rejected_false_object'or any(r.get('kind',r.get('action',r.get('operation')))in('false_positive','not_object','reject_false_object')for r in a.get('correction_history',[])if isinstance(r,dict)):codes.append('false_positive')
    if a.get('missing_kind')not in(None,'none'):codes.append('missing_candidate')
    if changed:codes.append('local_draft')
    if pending[ident]:codes.append('pending_ai')
    if ident in sampled:codes.append('normal_sample')
    confirmed=(_verified(presence)and presence['state']=='absent')or(_verified(presence)and presence['state']=='present'and _verified(center)and center.get('state')=='confirmed'and outer['state']=='complete'and _verified(outer)and label.get('state')=='confirmed'and _verified(label))
    review='draft'if changed else'confirmed'if confirmed else'pending'
    points=outer.get('polygon')or a.get('observed_source_polygon');xy=center.get('xy');priority=110 if'missing_candidate'in codes else 105 if'geometry_rejected'in codes else 100 if'class_prediction_conflict'in codes else 95 if'local_draft'in codes else 90 if'pending_ai'in codes else 80 if'partial_outer'in codes else 70 if review=='pending'else 10
    cp=canonical_row['presence'];cc=canonical_row.get('center',{});co=canonical_row['outer'];cl=canonical_row.get('physical_role_annotation',{})
    items.append({**common,'queue_key':pid+'/instance/'+ident,'item_type':'instance','bucket':'instances','instance_id':ident,'region_id':None,'source_center':xy,'source_bbox':_box(points,xy),'physical_role':role,'problem_codes':codes,'review_state':review,'priority':priority,'display_source':'matching_base_draft'if draft_current and changed else'canonical','draft_preview_only':bool(draft_current and changed),'sampling_role':'ordinary_deterministic_review_sample_not_normal_truth'if ident in sampled else None,'pending_proposal_count':pending[ident],'confirmation':dict(presence=_verified(cp),center=cc.get('state')=='confirmed'and _verified(cc),foreground=co['state']=='complete'and _verified(co),boundary=co['state']=='complete'and _verified(co),physical_role=cl.get('state')=='confirmed'and _verified(cl))})
   # New unsaved instances stay drafts; no row is silently promoted to canonical.
   for ident,a in draft_rows.items():
    if any(x['instance_id']==ident for x in population)or is_deleted_instance(a,(draft or{}).get('annotation')):continue
    xy=a.get('center',{}).get('xy');points=a.get('outer',{}).get('polygon')or a.get('observed_source_polygon')
    items.append({**common,'queue_key':pid+'/draft/'+ident,'item_type':'instance','bucket':'draft','instance_id':ident,'region_id':None,'source_center':xy,'source_bbox':_box(points,xy),'physical_role':a.get('physical_role','unknown')if draft_current else'unknown','problem_codes':['local_draft'],'review_state':'draft','priority':96,'canonical_instance':False,'display_source':'matching_base_draft'if draft_current else'stale_draft_requires_resolution','draft_preview_only':True})
   if filters['include_regions']:
    items.append({**common,'queue_key':pid+'/photo_region','item_type':'photo_region','bucket':'photo_region','instance_id':None,'region_id':None,'source_center':[photo['width']/2,photo['height']/2],'source_bbox':[0,0,photo['width'],photo['height']],'physical_role':'unknown','problem_codes':['region_review'],'review_state':'pending','priority':40,'reviewed_regions':len(doc.get('regions',[])),'whole_photo_review_confirmed':False})
    for bucket in('regions','ignore_regions'):
     for r in doc.get(bucket,[]):
      codes=['region_review']
      if r['kind']=='complete_review'and not _verified(r):codes.append('untrusted_complete_review')
      box=_box(r['polygon']);items.append({**common,'queue_key':pid+'/'+bucket+'/'+r['region_id'],'item_type':'region','bucket':bucket,'instance_id':None,'region_id':r['region_id'],'source_center':[box[0]+box[2]/2,box[1]+box[3]/2]if box else None,'source_bbox':box,'physical_role':'unknown','problem_codes':codes,'review_state':'confirmed'if _verified(r)else'pending','priority':108 if'untrusted_complete_review'in codes else 45,'region_kind':r['kind']})
   # Only small source-position records remain cached. No full source polygons
   # or parsed annotation documents are retained between queue requests.
   if signature[0]==stamp(ann_path)and signature[1]==stamp(draft_path):
    from .candidate_archive import file_sha
    self._photo_indexes[pid]=dict(signature=signature,annotation_sha256=file_sha(ann_path),annotation_revision=doc['revision'],draft_version=(draft or{}).get('draft_version'),items=copy.deepcopy(items[first:]))
   del doc,population,draft_rows,draft
  result=[]
  for item in items:
   key=item['queue_key'];item['queue_state']='skipped'if key in state['skipped']else'visited'if key in state['visited']else'pending'
   if filters['physical_role']!='all'and item['physical_role']!=filters['physical_role']:continue
   if filters['problem']!='all'and filters['problem']not in item['problem_codes']:continue
   if filters['review_state']=='skipped':
    if item['queue_state']!='skipped':continue
   elif filters['review_state']!='all'and item['review_state']!=filters['review_state']:continue
   result.append(item)
  return sorted(result,key=lambda a:(-a['priority'],a['photo_id'],a['queue_key']))
 def queue(self,ident='default',query=None,state=None):
  state=state or self._state(ident);query=query or{};f=self.filters({**state['filters'],**{k:v for k,v in query.items()if k in DEFAULT_FILTERS}})
  try:limit=int(query.get('limit',100))
  except(ValueError,TypeError):self._error('queue_page_invalid','Queue page size must be an integer')
  if not 1<=limit<=500:self._error('queue_page_invalid','Queue page size must be 1..500')
  items=self._items(f,state);keys=[a['queue_key']for a in items];cursor=state.get('cursor_key');index=keys.index(cursor)if cursor in keys else 0 if items else-1;current=items[index]if index>=0 else None
  try:offset=int(query.get('offset',(max(index,0)//limit)*limit))
  except(ValueError,TypeError):self._error('queue_page_invalid','Queue offset must be an integer')
  if offset<0:self._error('queue_page_invalid','Queue offset cannot be negative')
  return dict(schema=SCHEMA,queue_id=ident,version=state['version'],filters=f,items=items[offset:offset+limit],total=len(items),offset=offset,limit=limit,cursor_key=current['queue_key']if current else None,cursor_index=index,cursor_item=current,saved_cursor_key=cursor,cursor_found=cursor in keys,has_next=index>=0 and index<len(items)-1,has_previous=index>0,progress=dict(visited_count=len(state['visited']),skipped_count=len(state['skipped']),skipped_keys=sorted(state['skipped']),annotation_truth_unchanged=True),problem_codes=list(PROBLEMS),problem_codes_are_review_hints_not_physical_decisions=True,skip_never_rejects_or_labels_background=True)
 def update_queue(self,ident,payload):
  from .server import utc
  reject_practice(payload);ident=self._id(ident)
  if set(payload)-{'request_id','base_version','action','queue_key','filters','photo_id','annotation_revision','draft_version','note'}:self._error('queue_option_invalid','Unknown queue progress option')
  with self.store.lock:
   cached=self.store.workspace._cached(payload,'queue:'+ident)
   if cached:return{**self.queue(ident),'idempotent_replay':True}
   state=self._state(ident)
   if payload.get('base_version')!=state['version']:self._error('queue_version_conflict','Reload the saved review cursor before changing it',409)
   action=payload.get('action')
   if action not in('select','skip','next','previous','resume','set_filters','reset_skips','save_next'):self._error('queue_action_invalid','Unsupported queue progress action')
   if payload.get('filters')is not None:state['filters']=self.filters(payload['filters'])
   items=self._items(state['filters'],state);keys=[a['queue_key']for a in items];key=payload.get('queue_key')or state.get('cursor_key')or(keys[0]if keys else None)
   if key not in keys and action in('set_filters','resume','reset_skips')and payload.get('queue_key')is None:key=keys[0]if keys else None
   if key is not None and key not in keys:self._error('queue_item_stale','This stable source record is no longer in the current filtered queue',409)
   index=keys.index(key)if key in keys else-1
   if payload.get('photo_id')and index>=0 and payload['photo_id']!=items[index]['photo_id']:self._error('queue_photo_conflict','The saved editor photo differs from the selected queue source',409)
   if action=='save_next':
    if index<0:self._error('queue_item_stale','No source record is selected',409)
    item=items[index];pid=item['photo_id'];version=payload.get('annotation_revision');draft_version=payload.get('draft_version')
    if version is None and draft_version is None:self._error('queue_save_not_bound','Save the actual annotation or draft, then provide its current revision/version')
    if version is not None and version!=self.store.annotation(pid)['revision']:self._error('revision_conflict','Saved annotation revision differs',409)
    if draft_version is not None:
     path=self.store.root/'drafts'/pid/'current.json'
     if not path.exists()or _read(path)['draft_version']!=draft_version:self._error('draft_version_conflict','Saved draft version differs',409)
   if action in('skip','next','previous','save_next')and key:
    state['visited'][key]=utc()
    if action=='skip':state['skipped'][key]=dict(at=utc(),note=str(payload.get('note',''))[:1000],annotation_state_unchanged=True)
    index=min(index+1,len(keys)-1)if action!='previous'else max(0,index-1)
    key=keys[index]if index>=0 else None
   if action=='reset_skips':state['skipped']={}
   state.update(version=state['version']+1,cursor_key=key,updated_at=utc())
   state['events']=(state['events']+[dict(action=action,queue_key=payload.get('queue_key'),at=utc(),annotation_truth_changed=False)])[-500:]
   self.store.write(self.store.root/'review_queues'/(ident+'.json'),state);self.store.workspace._remember(payload,dict(queue_id=ident),'queue:'+ident)
   return{**self.queue(ident,state=state),'idempotent_replay':False}
