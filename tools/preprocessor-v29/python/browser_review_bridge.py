"""Adapt a current browser Classic result to read-only spatial review inputs."""
import hashlib,json,math
from spatial_review import analyze_spatial_review

def need(v,message):
 if not v:raise ValueError(message)

def center(row):
 if row.get('sourceReviewCenter')is not None:return row['sourceReviewCenter']
 if row.get('sourceFittedCenter')is not None:return row['sourceFittedCenter']
 if row.get('kind')=='source_position_review':return [row.get('x'),row.get('y')]
 return [row.get('centroidX'),row.get('centroidY')]

def ident(row):return str(row.get('instanceId',row.get('stableInstanceId',row.get('id'))))

def binding(result):
 return dict(source_pixel_sha256=result['sourcePixelSHA256'],source_file_sha256=result['sourceFileSHA256'],
  rectified_pixel_sha256=result['rectifiedPixelSHA256'],source_dimensions=[result['sourceWidth'],result['sourceHeight']],
  roi=result['roiCorners'],parameters=result['parameters'],module_hashes=result['moduleHashes'])

def calculate(result,request,source_rgb):
 need(request.get('binding')==binding(result),'Review original/ROI/parameters/Classic binding changed')
 need(request.get('kind')in('missing','anomaly'),'Invalid review kind')
 changes=request.get('edits',{})
 need(isinstance(changes,dict),'Invalid draft changes')
 predictions=request.get('use_predictions')is True
 if predictions:
  report=result.get('classification',{})
  need(report.get('onnx_sha256')==request.get('classification_sha256')and report.get('source_pixel_sha256')==result['sourcePixelSHA256'],'Classifier source/model binding changed')
 rows=[];seen=set()
 for bucket in ('contours','outerBoundaryReviews','sourcePositionReviews'):
  for raw in result.get(bucket,[]):
   key=ident(raw)
   need(key not in seen,'Duplicate source instance IDs');seen.add(key)
   xy=center(raw)
   if not(isinstance(xy,(list,tuple))and len(xy)==2 and all(isinstance(v,(int,float))and math.isfinite(v)for v in xy)):continue
   w,h=result['sourceWidth'],result['sourceHeight']
   if not(0<=xy[0]<=w-1 and 0<=xy[1]<=h-1):continue
   e=changes.get(key,{})
   need(isinstance(e,dict)and set(e)<={'role','center','polygon','base_center'},'Unsupported draft field')
   if e:need(e.get('base_center')==list(xy),'Draft source center changed')
   role=raw.get('physicalRole',raw.get('physical_role','unknown'))
   if role not in ('Jet','Drain'):role=raw.get('physical_role_prediction',{}).get('physical_role','unknown')if predictions else'unknown'
   role=e.get('role',role)
   need(role in ('Jet','Drain','unknown'),'Invalid independent class')
   outer=raw.get('contourPoints')if bucket=='contours'and raw.get('filledInstance')is not False else None
   if 'polygon'in e:
    q=e['polygon'];need(isinstance(q,list)and 3<=len(q)<=20000,'Invalid edited polygon')
    need(all(isinstance(p,list)and len(p)==2 and all(isinstance(x,(int,float))and math.isfinite(x)for x in p)and -.500001<=p[0]<=w-.499999 and -.500001<=p[1]<=h-.499999 for p in q),'Edited geometry outside source')
    outer=q
   xy=e.get('center',xy)
   need(isinstance(xy,(list,tuple))and len(xy)==2 and all(isinstance(x,(int,float))and math.isfinite(x)for x in xy)and 0<=xy[0]<=w-1 and 0<=xy[1]<=h-1,'Edited center outside source')
   rows.append(dict(instance_id=key,center=dict(xy=list(xy)),physical_role=role,
     outer=dict(state='candidate_complete'if outer else'unknown',polygon=outer),
     manual_geometry=dict(approximate=bool(e.get('polygon')))))
 need(set(changes)<=seen,'Unknown edited source instance ID')
 doc=dict(schema_version='imprint-annotation-v1',photo_id='photo-'+result['sourceFileSHA256'][:24],
  source_pixel_sha256=result['sourcePixelSHA256'],source_dimensions=[result['sourceWidth'],result['sourceHeight']],
  coordinate_space='source',instances=rows,regions=[],ignore_regions=[])
 response=analyze_spatial_review(doc,kind=request['kind'],source_dimensions=doc['source_dimensions'],
   source_pixel_sha256=doc['source_pixel_sha256'],source_rgb=source_rgb)
 response['browser_binding']=dict(binding=binding(result),draft_revision=request.get('draft_revision'),
   result_revision=request.get('resultRevision'),classification_sha256=request.get('classification_sha256')if predictions else None,
   edits_sha256=hashlib.sha256(json.dumps(changes,sort_keys=True,separators=(',',':')).encode()).hexdigest())
 return response
