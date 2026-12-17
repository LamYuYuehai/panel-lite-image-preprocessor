"""Annotation v1 structure/policy validation using Python's standard library.

Structural validation cannot authenticate a claimed reviewer. The local UI
must bind a human confirmation to its own saved explicit-action audit record.
No imported candidate, Codex review or algorithm 'accepted' flag is human truth.
"""
from __future__ import annotations
import copy
import datetime as _dt
import json
import math
from pathlib import Path

SCHEMA_VERSION = 'imprint-annotation-v1'
DATASET_VERSION = 'imprint-dataset-v1'
SOURCES = frozenset(('human_verified','user_accepted','agent_reviewed','algorithm_pseudo','unresolved'))
VERIFIED_SOURCES = frozenset(('human_verified','user_accepted'))
HEADS = ('center','foreground','boundary')
HEAD_SEMANTICS = {
 'center':'object-center/presence heatmap; unknown identity is not true missing',
 'foreground':'complete outer target including visible dark rim; no closure of unknown/partial exterior',
 'boundary':'visible outer boundary; partial arcs have no closing segment',
}

class AnnotationError(ValueError): pass

def _need(ok, message):
 if not ok: raise AnnotationError(message)

def _point(value, where):
 _need(isinstance(value,(list,tuple)) and len(value)==2,where+' must be [x,y]')
 _need(all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)for x in value),where+' must contain finite numeric pixel-center coordinates')

def _points(value, where, minimum):
 _need(isinstance(value,list) and len(value)>=minimum,where+f' needs at least {minimum} points')
 for i,p in enumerate(value):_point(p,f'{where}[{i}]')

def _simple_polygon(points,where):
 """Reject invalid full labels without constructing a hull/buffer repair."""
 p=[tuple(x)for x in points]
 if p[0]==p[-1]:p.pop()
 _need(len(p)>=3 and len(set(p))==len(p),where+' has repeated/insufficient vertices')
 area=sum(a[0]*b[1]-a[1]*b[0]for a,b in zip(p,p[1:]+p[:1]))
 _need(abs(area)>1e-8,where+' has zero area')
 def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
 def hits(a,b,c,d):
  if max(a[0],b[0])<min(c[0],d[0])-1e-9 or max(c[0],d[0])<min(a[0],b[0])-1e-9 or max(a[1],b[1])<min(c[1],d[1])-1e-9 or max(c[1],d[1])<min(a[1],b[1])-1e-9:return False
  u,v,w,z=cross(a,b,c),cross(a,b,d),cross(c,d,a),cross(c,d,b)
  return u*v<=1e-16 and w*z<=1e-16
 edges=list(zip(p,p[1:]+p[:1]));n=len(edges)
 for i,(a,b)in enumerate(edges):
  for j in range(i+1,n):
   if j==i+1 or(i==0 and j==n-1):continue
   _need(not hits(a,b,*edges[j]),where+' is self-intersecting/self-touching')

def validate_provenance(value, where='provenance'):
 _need(isinstance(value,dict),where+' must be an object')
 _need(value.get('source')in SOURCES,where+'.source is invalid')
 _need(isinstance(value.get('actor'),str)and value['actor'].strip(),where+'.actor is required')
 if value['source']in VERIFIED_SOURCES:
  _need(isinstance(value.get('reviewer'),str)and value['reviewer'].strip(),where+'.reviewer is required for a human confirmation')
  stamp=value.get('confirmed_at');_need(isinstance(stamp,str)and stamp,where+'.confirmed_at is required')
  try:_dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))
  except ValueError:raise AnnotationError(where+'.confirmed_at must be an ISO timestamp')
  action=value.get('confirmation')
  _need(isinstance(action,dict)and action.get('kind')=='explicit_user_action'and bool(action.get('action_id'))and bool(action.get('audit_ref')),where+' needs a traceable explicit confirmation action; an algorithm accepted flag is insufficient')
 return value

def provenance_allowed(value, policy):
 if policy in ('verified_only','verified_supervision'):return value.get('source')in VERIFIED_SOURCES
 if policy=='pseudo_diagnostic':return value.get('source')in SOURCES-{'unresolved'}
 raise AnnotationError('Unknown training policy: '+str(policy))

def validate_annotation(doc, expected_photo_id=None, expected_source_pixel_sha256=None):
 _need(isinstance(doc,dict),'annotation must be an object')
 _need(doc.get('schema_version')==SCHEMA_VERSION,'unsupported annotation schema_version')
 _need(isinstance(doc.get('photo_id'),str)and doc['photo_id'],'photo_id is required')
 _need(doc.get('coordinate_space')=='source','v1 annotation geometry uses upright original source coordinates')
 digest=doc.get('source_pixel_sha256');_need(isinstance(digest,str)and len(digest)==64 and all(c in '0123456789abcdef'for c in digest),'source_pixel_sha256 must be SHA-256')
 if expected_photo_id is not None:_need(doc['photo_id']==expected_photo_id,'photo_id mismatch')
 if expected_source_pixel_sha256 is not None:_need(digest==expected_source_pixel_sha256,'source pixel hash mismatch')
 _need(isinstance(doc.get('revision'),int)and doc['revision']>=1,'revision must be a positive integer')
 validate_provenance(doc.get('provenance'))
 _need(isinstance(doc.get('instances',[]),list),'instances must be a list')
 ids=set()
 for i,instance in enumerate(doc.get('instances',[])):
  w=f'instances[{i}]';ident=instance.get('instance_id');_need(isinstance(ident,str)and ident and ident not in ids,w+'.instance_id must be unique and stable');ids.add(ident)
  presence=instance.get('presence',{});_need(presence.get('state')in ('present','absent','unknown','unobservable'),w+'.presence.state invalid');validate_provenance(presence.get('provenance'),w+'.presence.provenance')
  if instance.get('missing_kind')=='true_missing':
   _need(presence['state']=='absent'and presence['provenance']['source']in VERIFIED_SOURCES,w+' true_missing needs independently confirmed human absence')
  _need(instance.get('missing_kind','none')in ('none','true_missing','algorithm_miss','not_observable'),w+'.missing_kind invalid')
  center=instance.get('center',{'state':'unknown','xy':None,'provenance':{'source':'unresolved','actor':'unspecified'}})
  _need(center.get('state')in ('confirmed','candidate','unknown'),w+'.center.state invalid');validate_provenance(center.get('provenance'),w+'.center.provenance')
  if center.get('xy')is not None:_point(center['xy'],w+'.center.xy')
  if center.get('state')=='confirmed':_need(center['provenance']['source']in VERIFIED_SOURCES,w+' a confirmed center requires actual human confirmation')
  outer=instance.get('outer',{});state=outer.get('state')
  _need(state in ('complete','candidate_complete','partial','unknown','unobservable','truncated'),w+'.outer.state invalid');validate_provenance(outer.get('provenance'),w+'.outer.provenance')
  polygon=outer.get('polygon')
  if state in ('complete','candidate_complete'):
   _points(polygon,w+'.outer.polygon',3)
   _simple_polygon(polygon,w+'.outer.polygon')
   if state=='complete':_need(outer['provenance']['source']in VERIFIED_SOURCES,w+' complete outer cannot be claimed from agent/algorithm review')
  else:_need(polygon is None,w+' partial/unknown outer must not carry a closed outer polygon; use observed_source_polygon or arcs')
  for j,arc in enumerate(outer.get('arcs',[])):
   _points(arc.get('points'),f'{w}.outer.arcs[{j}].points',2);validate_provenance(arc.get('provenance',outer['provenance']),f'{w}.outer.arcs[{j}].provenance')
   _need(not arc.get('closed',False),w+' a partial arc cannot be closed implicitly')
  # An inner appearance is an independent label, never implicit outer truth.
  # The local service applies image bounds; this stdlib validator checks shape
  # and provenance without trusting optional client-side supervision flags.
  if 'inner_body'in instance:
   inner=instance['inner_body'];_need(isinstance(inner,dict),w+'.inner_body must be an object')
   _need(inner.get('state')in ('candidate_complete','complete','unknown'),w+'.inner_body.state invalid')
   validate_provenance(inner.get('provenance'),w+'.inner_body.provenance')
   if inner['state']=='unknown':_need(inner.get('polygon')is None,w+'.inner_body unknown must not carry a polygon')
   else:
    _points(inner.get('polygon'),w+'.inner_body.polygon',3);_simple_polygon(inner['polygon'],w+'.inner_body.polygon')
    if inner['state']=='complete':_need(inner['provenance']['source']in VERIFIED_SOURCES,w+' complete inner body requires actual human confirmation')
  if instance.get('observed_source_polygon')is not None:_points(instance['observed_source_polygon'],w+'.observed_source_polygon',3)
  supervision=instance.get('supervision',{})
  _need(isinstance(supervision,dict)and all(k in HEADS and isinstance(v,bool)for k,v in supervision.items()),w+'.supervision must contain only explicit per-head booleans')
  if supervision.get('foreground'):_need(state in ('complete','candidate_complete'),w+' foreground supervision needs a complete outer annotation, never a partial/unknown footprint')
  if supervision.get('boundary'):_need(state in ('complete','candidate_complete')or bool(outer.get('arcs')),w+' boundary supervision needs a complete path or explicit open arcs')
 for key in ('regions','ignore_regions'):
  _need(isinstance(doc.get(key,[]),list),key+' must be a list')
  seen=set()
  for i,r in enumerate(doc.get(key,[])):
   w=f'{key}[{i}]';rid=r.get('region_id');_need(isinstance(rid,str)and rid and rid not in seen,w+'.region_id must be unique');seen.add(rid)
   _points(r.get('polygon'),w+'.polygon',3);_need(r.get('kind')in ('complete_review','negative','ignore','unobservable'),w+'.kind invalid')
   _simple_polygon(r['polygon'],w+'.polygon')
   hs=r.get('heads');_need(isinstance(hs,list)and hs and len(set(hs))==len(hs)and all(h in HEADS for h in hs),w+'.heads invalid')
   validate_provenance(r.get('provenance'),w+'.provenance')
   if r['kind']=='complete_review':_need(r.get('all_visible_instances_annotated')is True,w+' complete_review needs explicit all-visible-instance accounting')
 return doc

def validate_dataset_manifest(doc):
 _need(doc.get('schema_version')==DATASET_VERSION,'unsupported dataset manifest')
 _need(isinstance(doc.get('photos'),list)and doc['photos'],'photos required')
 ids=set();groups={}
 for p in doc['photos']:
  ident=p.get('photo_id');_need(isinstance(ident,str)and ident and ident not in ids,'photo IDs must be unique');ids.add(ident)
  group=p.get('panel_id');split=p.get('split');_need(group and split in ('development','train','validation','test'),'panel_id and valid split required')
  _need(group not in groups or groups[group]==split,'same panel crosses dataset splits');groups[group]=split
  _need(p.get('capture_session_id'),'capture_session_id required; use explicit unknown when unavailable')
  _need(isinstance(p.get('source'),dict)and p['source'].get('pixel_sha256'),'source pixel hash required')
  _need(p.get('image_space')in ('source','rectified'),'image_space must be source or rectified')
  _need(p.get('image_path')and p.get('image_file_sha256'),'unmodified RGB image path/hash required')
  for key in ('H','H_inverse'):_need(isinstance(p.get(key),list)and len(p[key])==3 and all(len(row)==3 for row in p[key]),key+' must be a 3x3 matrix')
 _need(not doc.get('independent_test_available',False)or any(p['split']=='test'for p in doc['photos']),'independent test availability needs an actual separate grouped test')
 return doc

def load_annotation(path, **expected):
 return validate_annotation(json.loads(Path(path).read_text(encoding='utf-8')),**expected)

def blank_annotation(photo_id,source_pixel_sha256,actor='local-user'):
 p={'source':'unresolved','actor':actor}
 return dict(schema_version=SCHEMA_VERSION,photo_id=photo_id,source_pixel_sha256=source_pixel_sha256,coordinate_space='source',revision=1,annotation_status='draft',provenance=p,instances=[],regions=[],ignore_regions=[])
