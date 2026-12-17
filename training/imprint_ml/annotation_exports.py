"""Faithful source-space annotation raster export, separate from Classic output."""
from __future__ import annotations
import hashlib,json
import numpy as np
from PIL import Image
from shapely.geometry import Polygon,Point
from shapely import contains_xy
from .contracts.learning_workspace import outer_geometry,validate_annotation,VERIFIED_SOURCES

def export_annotations(document,photo,directory,policy='confirmed_only',scale=1):
 if policy not in('confirmed_only','draft_diagnostic')or type(scale)is not int or not 1<=scale<=4:raise ValueError('Invalid annotation export policy/scale')
 validate_annotation(document,photo['photo_id'],photo['source_pixel_sha256'])
 selected=[]
 for row in document['instances']:
  outer=row['outer']
  if outer['state']not in('complete','candidate_complete'):continue
  if policy=='confirmed_only'and(outer['state']!='complete'or outer['provenance']['source']not in VERIFIED_SOURCES):continue
  points=outer_geometry(row);shape=Polygon(points)
  if not shape.is_valid or shape.area<=1e-8:raise ValueError('Invalid annotation polygon: '+row['instance_id'])
  center=row.get('center',{}).get('xy')
  if center is not None and not shape.contains(Point(center)):raise ValueError('Annotation center lies outside its complete footprint')
  selected.append((row,shape,np.asarray(points,float)))
 for i,(row,shape,_)in enumerate(selected):
  for peer,other,_ in selected[i+1:]:
   if shape.intersects(other):raise ValueError('Overlapping/touching annotation outlines must be resolved before raster export: '+row['instance_id']+' / '+peer['instance_id'])
 width,height=photo['width'],photo['height'];labels=np.zeros((height*scale,width*scale),np.uint32);mapping={};records=[]
 for label,(row,shape,points)in enumerate(selected,1):
  lo=points.min(0);hi=points.max(0);x0=max(0,int(np.floor((lo[0]+.5)*scale-.5)));x1=min(width*scale,int(np.ceil((hi[0]+.5)*scale-.5))+1);y0=max(0,int(np.floor((lo[1]+.5)*scale-.5)));y1=min(height*scale,int(np.ceil((hi[1]+.5)*scale-.5))+1)
  x=(np.arange(x0,x1)+.5)/scale-.5;y=(np.arange(y0,y1)+.5)/scale-.5;inside=contains_xy(shape,x[None,:],y[:,None]);view=labels[y0:y1,x0:x1]
  if np.any(view[inside]!=0):raise ValueError('Annotation raster overwrite; no output was committed')
  if not inside.any():raise ValueError('Annotation footprint has no sampled pixels at this export scale')
  view[inside]=label;mapping[str(label)]=row['instance_id'];records.append(dict(instance_id=row['instance_id'],label=label,polygon=points.tolist(),area=float(shape.area),raster_area=int(inside.sum()),annotation_method=row.get('annotation_method'),approximate=bool(row.get('manual_geometry',{}).get('approximate',False)),physical_role=row.get('physical_role','unknown'),provenance=row['outer']['provenance']))
 directory.mkdir(parents=True,exist_ok=False);mask=np.uint8(labels>0)*255;Image.fromarray(mask).save(directory/'annotation_mask.png');np.save(directory/'instance_labels.npy',labels,allow_pickle=False)
 (directory/'label_to_instance.json').write_text(json.dumps(mapping,ensure_ascii=False,indent=2),encoding='utf-8')
 record=dict(schema_version='imprint-annotation-raster-v1',photo_id=photo['photo_id'],annotation_revision=document['revision'],source_pixel_sha256=photo['source_pixel_sha256'],source_file_sha256=photo['image_file_sha256'],policy=policy,
  diagnostic=policy=='draft_diagnostic',image_space='source',analysis_scale=scale,pixel_center_transform='q=(index+.5)/scale-.5',mask_foreground_value=255,labels_dtype='uint32',instances=records,
  selected_instance_count=len(records),review_or_partial_instances_never_filled=True,neighbors_modified=False,Classic_outputs_modified=False,physical_accuracy_established=False)
 (directory/'geometry.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8');files={p.name:dict(sha256=hashlib.sha256(p.read_bytes()).hexdigest(),bytes=p.stat().st_size)for p in directory.iterdir()if p.is_file()}
 (directory/'manifest.json').write_text(json.dumps(dict(**{k:v for k,v in record.items()if k!='instances'},files=files),ensure_ascii=False,indent=2),encoding='utf-8');return dict(**record,artifacts={p.name:str(p.resolve())for p in directory.iterdir()if p.is_file()})
