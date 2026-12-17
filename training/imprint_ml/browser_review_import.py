"""Import source-bound browser reviews as unconfirmed local candidates.

No imported class, source footprint, geometric edit or browser checkbox is a
local human confirmation. Existing annotations/drafts are preserved by ID.
"""
from __future__ import annotations
import base64, copy, hashlib, io, json, math, re
from pathlib import Path
from .contracts.annotations import HEADS
from .contracts.learning_workspace import validate_annotation, deleted_instance_ids

FORMAT='panel-lite-browser-review-v1'
MAX_SOURCE=24*1024*1024

def digest(data):return hashlib.sha256(data).hexdigest()

def require(value,message):
    if not value:raise ValueError(message)

def point(value,width,height):
    return isinstance(value,list)and len(value)==2 and all(isinstance(v,(int,float))and not isinstance(v,bool)and math.isfinite(v)for v in value)and 0<=value[0]<width and 0<=value[1]<height

def _base_center(row):
    return row.get('sourceReviewCenter',row.get('sourceFittedCenter',[row.get('x'),row.get('y')]if row.get('kind')=='source_position_review'else[row.get('centroidX'),row.get('centroidY')]))

def preflight(store,bundle):
    require(isinstance(bundle,dict)and bundle.get('format')==FORMAT,'Unsupported browser review package')
    encoded=json.dumps(bundle,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
    require(len(encoded)<=64*1024*1024,'Browser review package exceeds 64 MiB')
    s=bundle.get('source',{});c=bundle.get('classic',{});d=bundle.get('draft',{});binding=d.get('binding',{})
    require(d.get('schema_version')=='imprint-browser-review-v1'and d.get('draft_only')is True and d.get('supervision_enabled')is False,'Browser review must remain an unconfirmed draft')
    value=s.get('bytes_base64');require(isinstance(value,str)and len(value)<=((MAX_SOURCE+2)//3)*4,'Original image exceeds 24 MiB')
    try:raw=base64.b64decode(value,validate=True)
    except (ValueError,TypeError)as error:raise ValueError('Original image encoding is invalid')from error
    require(0<len(raw)<=MAX_SOURCE and digest(raw)==s.get('file_sha256'),'Original file checksum mismatch')
    require(all(isinstance(s.get(k),str)and re.fullmatch('[a-f0-9]{64}',s[k])for k in ['file_sha256','pixel_sha256']),'Invalid original SHA256')
    require(s['file_sha256']==c.get('sourceFileSHA256')==binding.get('source_file_sha256')and s['pixel_sha256']==c.get('sourcePixelSHA256')==binding.get('source_pixel_sha256'),'Browser original/result/draft hashes differ')
    from PIL import Image,ImageOps
    with Image.open(io.BytesIO(raw))as image:
        require(image.width*image.height<=36000000,'Original dimensions exceed 36 million pixels')
        rgb=ImageOps.exif_transpose(image).convert('RGB');width,height=rgb.size
        require(digest(rgb.tobytes())==s['pixel_sha256'],'Independent original RGB/EXIF checksum differs')
    require([width,height]==[s.get('width'),s.get('height')]==[c.get('sourceWidth'),c.get('sourceHeight')]==binding.get('source_dimensions'),'Upright source dimensions differ')
    for key,other in [('roi','roiCorners'),('parameters','parameters'),('module_hashes','moduleHashes')]:
        require(binding.get(key)==c.get(other),'Browser draft '+key+' binding differs')
    rows=[]
    for key in ['contours','outerBoundaryReviews','sourcePositionReviews']:
        require(isinstance(c.get(key,[]),list),'Browser source rows must be arrays');rows+=c.get(key,[])
    edits=d.get('edits');require(isinstance(edits,dict)and len(rows)<=20000 and len(edits)<=20000,'Invalid browser edit list')
    fake_photo={'photo_id':'photo-'+s['file_sha256'][:24],'source_pixel_sha256':s['pixel_sha256'],'width':width,'height':height}
    prepared=[];seen=set()
    for original in rows:
        require(isinstance(original,dict),'Invalid browser source row')
        identity=str(original.get('instanceId',original.get('stableInstanceId',original.get('id',''))))
        require(identity and identity not in seen,'Duplicate/missing browser instance ID');seen.add(identity)
        require(identity in edits,'Browser package contains a row without a matching manual edit')
        edit=edits[identity];require(isinstance(edit,dict)and set(edit)<= {'role','center','polygon','base_center'},'Unknown browser edit fields')
        require(edit.get('base_center')==_base_center(original),'Browser edit base center does not match its stable source ID')
        row=copy.deepcopy(original);row['instanceId']=identity
        if 'center'in edit:
            require(point(edit['center'],width,height),'Edited center is outside the original image')
            row['sourceReviewCenter']=copy.deepcopy(edit['center']);row['centroidX'],row['centroidY']=edit['center']
        if 'polygon'in edit:
            poly=edit['polygon'];require(isinstance(poly,list)and 3<=len(poly)<=20000 and all(isinstance(p,list)and len(p)==2 and all(isinstance(v,(int,float))and not isinstance(v,bool)and math.isfinite(v)for v in p)and-.500001<=p[0]<=width-.499999 and-.500001<=p[1]<=height-.499999 for p in poly),'Edited polygon is malformed/outside original pixels')
            row['contourPoints']=copy.deepcopy(poly)
        item=store.candidate_item(fake_photo,row)
        p={'source':'unresolved','actor':'imported-browser-draft'}
        if 'center'in edit:item['center'].update(xy=copy.deepcopy(edit['center']),state='candidate',provenance=copy.deepcopy(p))
        if 'polygon'in edit:item['outer']['provenance']=copy.deepcopy(p)
        role=edit.get('role','unknown');require(role in ('Jet','Drain','unknown'),'Invalid browser Jet/Drain label')
        item['physical_role']=role
        item['physical_role_annotation']={'label':role,'state':'candidate'if role!='unknown'else'unknown','supervision':role!='unknown','provenance':copy.deepcopy(p),'review_ready':False}
        item['supervision']={h:False for h in HEADS};item['review_ready']=False
        # Measured source geometry defines a crop extent, not an outer truth.
        geometry=item['outer'].get('polygon')or item.get('observed_source_polygon')
        if geometry:
            lo=[min(v[k]for v in geometry)for k in (0,1)];hi=[max(v[k]for v in geometry)for k in (0,1)];center=[(lo[k]+hi[k])/2 for k in (0,1)];side=max(hi[k]-lo[k]for k in(0,1))*2.5
        else:
            center=item['center'].get('xy');w=row.get('width');h=row.get('height');side=max(w,h)*2.5 if all(isinstance(v,(int,float))and not isinstance(v,bool)and math.isfinite(v)and v>0 for v in(w,h))else 0
        if center and side>0:item['classification_context']={'coordinate_space':'source','bbox':[center[0]-side/2,center[1]-side/2,center[0]+side/2,center[1]+side/2],'source':'measured_browser_source_extent_not_boundary_confirmation'}
        item['browser_review_import']={'package_id':bundle.get('id'),'package_sha256':digest(encoded),'source_instance_id':identity,'manual_draft':copy.deepcopy(edit),'confirmation_required':True,'classic_module_hashes':copy.deepcopy(c.get('moduleHashes'))}
        probe={'schema_version':'imprint-annotation-v1','photo_id':fake_photo['photo_id'],'source_pixel_sha256':s['pixel_sha256'],'coordinate_space':'source','revision':1,'provenance':p,'instances':[item],'regions':[],'ignore_regions':[]}
        validate_annotation(probe,fake_photo['photo_id'],s['pixel_sha256']);store._bounds(probe,fake_photo);prepared.append(item)
    require(set(edits)==seen,'A browser edit has no matching original instance')
    return encoded,raw,s,prepared

def import_browser_review(store,bundle):
    from .workspace_io import read_json
    from .server import utc
    from .batch_review import reject_practice
    reject_practice(bundle)
    encoded,raw,source,prepared=preflight(store,bundle);package_sha=digest(encoded)
    with store.lock:
        archive=store.root/'browser_review_imports'/package_sha
        receipt_path=archive/'receipt.json'
        if receipt_path.exists():return {**read_json(receipt_path),'idempotent_replay':True}
        photo=store.import_image(raw,Path(source.get('filename')or'original').name,source['pixel_sha256'],'Independently verified Pillow EXIF-upright RGB; browser review package v1')
        original=store.annotation(photo['photo_id']);document=copy.deepcopy(original)
        existing={item['instance_id']:item for item in document['instances']};deleted=deleted_instance_ids(document)
        editing_path=store.root/'drafts'/photo['photo_id']/'current.json'
        editing=read_json(editing_path)if editing_path.exists()else{}
        editing_ids={item['instance_id']for item in editing.get('annotation',{}).get('instances',[])if existing.get(item['instance_id'])!=item}
        if editing.get('annotation'):editing_ids|=deleted_instance_ids(editing['annotation'])
        held=[];imported=[]
        pending=document.setdefault('candidate_pending_proposals',[])
        for item in prepared:
            identity=item['instance_id']
            if identity in existing or identity in deleted or identity in editing_ids:
                pending.append({'instance_id':identity,'reason':'Existing local annotation, confirmation or editing draft is preserved; browser proposal needs explicit review','received_at':utc(),'candidate':item,'supervision_authority':False});held.append(identity)
            else:document['instances'].append(item);imported.append(identity)
        archive.mkdir(parents=True,exist_ok=True);(archive/'package.json').write_bytes(encoded)
        document.update(revision=original['revision']+1,parent_revision=original['revision'],provenance={'source':'unresolved','actor':'imported-browser-draft'},annotation_status='browser_drafts_imported')
        validate_annotation(document,photo['photo_id'],photo['source_pixel_sha256']);store._bounds(document,photo)
        store._commit(photo,document,'browser_review_import_unconfirmed')
        receipt={'ok':True,'photo_id':photo['photo_id'],'photo_ids':[photo['photo_id']],'package_id':bundle.get('id'),'package_sha256':package_sha,'original_file_sha256':source['file_sha256'],'original_rgb_independently_verified':True,'imported_ids':imported,'preserved_ids':held,'manual_class_drafts':sum(x['physical_role']in('Jet','Drain')for x in prepared),'human_confirmation_required':True,'starts_training':False,'idempotent_replay':False}
        store.write(receipt_path,receipt);return receipt
