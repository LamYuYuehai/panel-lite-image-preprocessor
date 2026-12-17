"""Learning-workspace extensions; the frozen daily Native v1 contract is untouched.

Physical class, approximate drawing and ROI/deletion validity are independent of
three-head segmentation. Imported/AI candidates never become human labels here.
"""
from __future__ import annotations
import copy,math,datetime
from .annotations import (AnnotationError,SCHEMA_VERSION,DATASET_VERSION,SOURCES,VERIFIED_SOURCES,HEADS,HEAD_SEMANTICS,
 validate_provenance,provenance_allowed,validate_dataset_manifest,blank_annotation,
 _need,_point,_points,_simple_polygon,validate_annotation as validate_base_annotation)
PHYSICAL_ROLES=('unknown','Jet','Drain')
ROLE_CONTRACT='imprint-physical-role-v1'

def validate_class_provenance(value,where='class.provenance'):
 """Only the class head accepts a traceable user-supplied reference mark.

 This does not authorize presence, a center, a polygon, or normal-reference
 status. Those blocks continue through the original provenance validator.
 """
 action=value.get('confirmation',{})if isinstance(value,dict)else{}
 if action.get('kind')!='user_supplied_reference_annotation':return validate_provenance(value,where)
 _need(value.get('source')=='user_accepted',where+' reference evidence must use user_accepted')
 _need(isinstance(value.get('actor'),str)and value['actor'].strip(),where+'.actor required')
 _need(isinstance(value.get('reviewer'),str)and value['reviewer'].strip(),where+'.reviewer required')
 try:datetime.datetime.fromisoformat(value.get('confirmed_at','').replace('Z','+00:00'))
 except (ValueError,AttributeError):raise AnnotationError(where+'.confirmed_at must be ISO timestamp')
 for key in ('attachment_sha256','source_pixel_sha256','registration_sha256'):
  v=action.get(key);_need(isinstance(v,str)and len(v)==64 and all(c in '0123456789abcdef'for c in v),where+'.confirmation.'+key+' required')
 for key in ('mark_id','registration_id','instance_id','photo_id','audit_ref'):
  _need(isinstance(action.get(key),str)and action[key].strip(),where+'.confirmation.'+key+' required')
 _need(action.get('label')in ('Jet','Drain'),where+' confirmed reference label invalid')
 _point(action.get('source_xy'),where+'.confirmation.source_xy')
 return value

def manual_geometry_points(instance):
 """Resolve explicitly drawn SOURCE geometry; never infer a shape from class."""
 g=instance.get('manual_geometry')
 if g is None:
  action=instance.get('annotation_action',{})
  if action.get('kind')=='manual_circle'and action.get('center')is not None and action.get('radius')is not None:
   g=dict(type='circle',center=action['center'],radius=action['radius'],approximate=action.get('approximate',True),coordinate_space='source')
 if not isinstance(g,dict):return None
 kind=g.get('type')
 if kind=='polygon':return copy.deepcopy(g.get('points'))
 if kind not in ('circle','ellipse'):return None
 center=g['center'];radii=[g['radius'],g['radius']]if kind=='circle'else g['radii'];angle=math.radians(g.get('rotation_degrees',0.));ca,sa=math.cos(angle),math.sin(angle)
 return [[center[0]+ca*radii[0]*math.cos(t)-sa*radii[1]*math.sin(t),center[1]+sa*radii[0]*math.cos(t)+ca*radii[1]*math.sin(t)]for t in [2*math.pi*i/96 for i in range(96)]]

def approximate_geometry(instance):
 return bool(instance.get('manual_geometry',{}).get('approximate')or instance.get('annotation_action',{}).get('approximate')or instance.get('outer',{}).get('precision')=='approximate')

def outer_geometry(instance):
 # Explicit manual controls are the training geometry for an approximate draw;
 # their source is recorded separately from an actual photograph-traced path.
 manual=manual_geometry_points(instance)
 if manual is not None and approximate_geometry(instance):return manual
 return instance.get('outer',{}).get('polygon')or manual

def deleted_instance_ids(doc):
 ids=set()
 for key in ('deleted_instance_records','rejection_records'):
  for record in doc.get(key,[]):
   original=record.get('original_instance',{})
   ident=record.get('instance_id',original.get('instance_id'))
   if ident:ids.add(ident)
 return ids

def is_deleted_instance(instance,doc=None):
 return bool(instance.get('deleted')is True or instance.get('annotation_status')=='deleted'or(doc is not None and instance.get('instance_id')in deleted_instance_ids(doc)))

def _validate_manual(instance,where):
 g=instance.get('manual_geometry')
 if g is None:return
 _need(isinstance(g,dict),where+'.manual_geometry must be an object')
 _need(g.get('type')in ('circle','ellipse','polygon'),where+'.manual_geometry.type invalid')
 _need(g.get('coordinate_space')=='source',where+'.manual_geometry must use source pixels')
 _need(isinstance(g.get('approximate'),bool),where+'.manual_geometry.approximate must be explicit')
 if g['type']=='polygon':_points(g.get('points'),where+'.manual_geometry.points',3);_simple_polygon(g['points'],where+'.manual_geometry.points')
 else:
  _point(g.get('center'),where+'.manual_geometry.center')
  values=[g.get('radius')]if g['type']=='circle'else g.get('radii')
  _need(isinstance(values,(list,tuple))and len(values)==(1 if g['type']=='circle'else 2)and all(isinstance(x,(int,float))and not isinstance(x,bool)and math.isfinite(x)and x>0 for x in values),where+'.manual_geometry radius/radii must be positive finite pixels')
  angle=g.get('rotation_degrees',0.);_need(isinstance(angle,(int,float))and math.isfinite(angle),where+'.manual_geometry rotation invalid')
 if 'uncertainty_px'in g:_need(isinstance(g['uncertainty_px'],(int,float))and math.isfinite(g['uncertainty_px'])and g['uncertainty_px']>=0,where+'.manual_geometry.uncertainty_px invalid')

def _validate_role(instance,where):
 role=instance.get('physical_role','unknown');_need(role in PHYSICAL_ROLES,where+'.physical_role must be unknown/Jet/Drain')
 label=instance.get('physical_role_annotation')
 if label is None:return
 _need(isinstance(label,dict),where+'.physical_role_annotation must be an object')
 _need(label.get('label')==role,where+' physical_role and independently annotated label disagree')
 _need(label.get('state')in ('unknown','candidate','confirmed'),where+'.physical_role_annotation.state invalid')
 validate_class_provenance(label.get('provenance'),where+'.physical_role_annotation.provenance')
 _need(isinstance(label.get('supervision',False),bool),where+'.physical_role_annotation.supervision must be bool')
 if role=='unknown':_need(label['state']=='unknown'and not label.get('supervision',False),where+' unknown class is ignore/abstention, never a background label')
 if label['state']=='confirmed':_need(label['provenance']['source']in VERIFIED_SOURCES,where+' confirmed physical class requires actual human confirmation')
 action=label.get('provenance',{}).get('confirmation',{})
 if action.get('kind')=='user_supplied_reference_annotation':
  _need(action['label']==role and action['instance_id']==instance.get('instance_id'),where+' class reference binding mismatch')
 reference=label.get('reference_sample')
 if reference is not None:
  _need(isinstance(reference,dict)and isinstance(reference.get('enabled'),bool),where+'.reference_sample.enabled invalid')
  _need(reference.get('normal_status')in ('normal','defect','unknown'),where+'.reference_sample.normal_status invalid')
  _need(reference.get('condition','unknown')in ('clear','reflection','shadow','ambiguous','unknown'),where+'.reference_sample.condition invalid')
  if reference.get('provenance')is not None:validate_provenance(reference['provenance'],where+'.reference_sample.provenance')

def validate_annotation(doc,expected_photo_id=None,expected_source_pixel_sha256=None):
 _need(isinstance(doc,dict),'annotation must be an object')
 checked=dict(doc);checked['instances']=[]
 for i,instance in enumerate(doc.get('instances',[])):
  where=f'instances[{i}]';_validate_manual(instance,where);_validate_role(instance,where)
  row=instance
  if instance.get('outer',{}).get('state')in ('complete','candidate_complete'):
   points=outer_geometry(instance)
   if points is not instance['outer'].get('polygon'):
    row={**instance,'outer':{**instance['outer'],'polygon':points}}
  checked['instances'].append(row)
 validate_base_annotation(checked,expected_photo_id,expected_source_pixel_sha256)
 for instance in doc.get('instances',[]):
  action=instance.get('physical_role_annotation',{}).get('provenance',{}).get('confirmation',{})
  if action.get('kind')=='user_supplied_reference_annotation':
   _need(action['photo_id']==doc['photo_id']and action['source_pixel_sha256']==doc['source_pixel_sha256'],'class reference frame binding mismatch')
 if doc.get('training_roi')is not None:
  roi=doc['training_roi'];_need(isinstance(roi,dict)and roi.get('coordinate_space')=='source','training_roi must explicitly use source coordinates')
  _points(roi.get('polygon'),'training_roi.polygon',3);_simple_polygon(roi['polygon'],'training_roi.polygon')
 for key in ('deleted_instance_records','rejection_records'):
  _need(isinstance(doc.get(key,[]),list),key+' must be a list')
  for i,record in enumerate(doc.get(key,[])):
   _need(isinstance(record,dict),f'{key}[{i}] must be an object')
   if record.get('position')is not None:_point(record['position'],f'{key}[{i}].position')
 return doc
