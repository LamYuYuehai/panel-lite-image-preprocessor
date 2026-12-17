"""Class-only registration of explicit user marks; no image or geometry repair.

 The caller loads registered_attachments from its trusted, immutable registration
 package. A client-supplied `registered=True` flag is never consulted. The
 package mapping key is the actual attachment SHA256; each registration stores
 a proof SHA256 and exact mark bindings. Raw RGB is verified again by dataset
 preparation; marked screenshots can never be classifier input through here.
"""
import copy,hashlib,json,math
from .learning_workspace import AnnotationError,validate_annotation,_need,_point

def canonical_sha(value):
 return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')).hexdigest()

def _validate_bound_reference(reference,annotation,photo,registered_attachments):
 _need(isinstance(reference,dict),'reference must be an object')
 digest=reference.get('attachment_sha256');record=registered_attachments.get(digest)if isinstance(registered_attachments,dict)else None
 _need(isinstance(record,dict)and record.get('attachment_sha256')==digest,'attachment is not in trusted registration registry')
 registration_id=reference.get('registration_id');registration=record.get('registrations',{}).get(registration_id)
 _need(isinstance(registration,dict),'registration ID is not registered')
 proof=registration.get('proof');_need(isinstance(proof,dict)and canonical_sha(proof)==registration.get('registration_sha256'),'immutable registration proof hash mismatch')
 _need(proof.get('input_attachment_sha256')==digest,'registration input attachment mismatch')
 _need(proof.get('source_pixel_sha256')==annotation['source_pixel_sha256']==photo['source']['pixel_sha256'],'registration original RGB frame mismatch')
 _need(reference.get('photo_id')==annotation['photo_id']==photo['photo_id']==proof.get('photo_id'),'reference photo mismatch')
 _need(reference.get('source_pixel_sha256')==annotation['source_pixel_sha256'],'reference RGB SHA mismatch')
 mark=registration.get('marks',{}).get(reference.get('mark_id'));_need(isinstance(mark,dict),'mark ID is not explicitly registered')
 for key in ('instance_id','label','source_xy'):_need(reference.get(key)==mark.get(key),'reference '+key+' differs from registered user mark')
 _need(mark['label']in ('Jet','Drain'),'registered class is invalid')
 _point(mark['source_xy'],'registered mark source_xy')
 ids=[c['instance_id']for c in annotation.get('instances',[])];_need(mark['instance_id']in ids,'registered source instance not present in current annotation')
 dims=photo.get('source',{}).get('upright_dimensions',photo.get('image_dimensions'))
 if dims:_need(0<=mark['source_xy'][0]<=dims[0]-1 and 0<=mark['source_xy'][1]<=dims[1]-1,'reference source point outside upright RGB')
 _need(isinstance(reference.get('reviewer'),str)and reference['reviewer'].strip(),'explicit reference reviewer required')
 action=dict(kind='user_supplied_reference_annotation',attachment_sha256=digest,mark_id=reference['mark_id'],registration_id=registration_id,
  registration_sha256=registration['registration_sha256'],instance_id=mark['instance_id'],photo_id=annotation['photo_id'],label=mark['label'],source_xy=copy.deepcopy(mark['source_xy']),
  source_pixel_sha256=annotation['source_pixel_sha256'],audit_ref=reference.get('audit_ref')or'dataset registration:'+registration_id+'/'+reference['mark_id'])
 provenance=dict(source='user_accepted',actor='registered-user-reference',reviewer=reference['reviewer'],confirmed_at=reference.get('confirmed_at'),confirmation=action)
 from .learning_workspace import validate_class_provenance
 validate_class_provenance(provenance)
 return dict(instance_id=mark['instance_id'],label=mark['label'],provenance=provenance,registered_mark=copy.deepcopy(mark))

def validate_user_class_reference(reference,annotation,photo,registered_attachments):
 validate_annotation(annotation)
 return _validate_bound_reference(reference,annotation,photo,registered_attachments)

def apply_user_class_references(references,annotation,photo,registered_attachments):
 """Atomic bulk class-only update; every mark uses the same strict binding.

 Validate/copy the potentially large photo annotation once, not once per mark.
 No incoming item can bypass the registry or broaden a geometric permission.
 """
 validate_annotation(annotation);_need(isinstance(references,list)and references,'references must be a nonempty list')
 bindings=[_validate_bound_reference(r,annotation,photo,registered_attachments)for r in references]
 _need(len({b['instance_id']for b in bindings})==len(bindings),'Supply one selected user mark per instance in a bulk transaction')
 out=copy.deepcopy(annotation);rows={c['instance_id']:c for c in out['instances']}
 for binding in bindings:
  c=rows[binding['instance_id']]
  prior=c.get('physical_role_annotation')
  if prior:c.setdefault('physical_role_history',[]).append(copy.deepcopy(prior))
  c['physical_role']=binding['label'];c['physical_role_annotation']=dict(label=binding['label'],state='confirmed',supervision=True,provenance=binding['provenance'])
  mark=binding['registered_mark']
  if mark.get('context_bbox')is not None:c['physical_role_annotation']['context']=dict(coordinate_space='source',bbox=copy.deepcopy(mark['context_bbox']))
  elif mark.get('context_radius')is not None:c['physical_role_annotation']['context']=dict(coordinate_space='source',radius=mark['context_radius'])
  # This registration never confirms normality, presence, center or outer.
 validate_annotation(out)
 return out

def apply_user_class_reference(reference,annotation,photo,registered_attachments):
 return apply_user_class_references([reference],annotation,photo,registered_attachments)
