"""Class-agnostic original-photo search positions, never filled instances.

 Both response signs and multiple scales are retained. A dark peak is not a
 Drain label; a bright peak is not a Jet label. Native-pixel peak verification
 supplies only a search location, with unknown presence and no polygon/area.
"""
import argparse,hashlib,io,json,math
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter,maximum_filter,map_coordinates

def propose_source_centers(rgb,scales=(4,8,16,24,40),max_candidates=512,threshold_mad=3.,max_side=1536):
 a=np.asarray(rgb)
 if a.dtype!=np.uint8 or a.ndim!=3 or a.shape[2]!=3:raise ValueError('Original upright RGB uint8 required')
 scales=tuple(float(x)for x in scales)
 if not scales or any(not math.isfinite(x)or x<1 or x>256 for x in scales):raise ValueError('Source scales must be finite 1..256 px')
 if not 1<=max_candidates<=10000 or not 1<=threshold_mad<=20:raise ValueError('Invalid diagnostic proposal budget / threshold')
 factor=min(1.,float(max_side)/max(a.shape[:2]));h=max(1,int(round(a.shape[0]*factor)));w=max(1,int(round(a.shape[1]*factor)))
 # Resampling is only a window survey; final positions are measured again in
 # the original image below, with no scaled coarse contour output.
 yy,xx=np.mgrid[:h,:w];sx=(xx+.5)/factor-.5;sy=(yy+.5)/factor-.5
 gb=(a[:,:,1].astype(np.float32)+a[:,:,2].astype(np.float32))*.5;red=a[:,:,0].astype(np.float32)
 fields={'GB':gb,'R':red};windows=[];survey_counts={}
 for name,field in fields.items():
  small=map_coordinates(field,[sy,sx],order=1,mode='nearest',prefilter=False).astype(np.float32)
  for scale in scales:
   sigma=max(.5,scale*factor*.5);dog=gaussian_filter(small,sigma)-gaussian_filter(small,sigma*1.8)
   med=float(np.median(dog));mad=float(np.median(abs(dog-med)))*1.4826;floor=max(.6,mad*threshold_mad)
   for sign in (1,-1):
    response=sign*(dog-med);peaks=(response==maximum_filter(response,size=max(3,int(round(scale*factor))|1),mode='nearest'))&(response>floor)
    ys,xs=np.nonzero(peaks);survey_counts[f'{name}:{scale:g}:{sign}']=len(xs)
    for x,y in zip(xs,ys):windows.append((float(response[y,x]/floor),name,sign,scale,(x+.5)/factor-.5,(y+.5)/factor-.5))
 windows.sort(key=lambda z:(-z[0],z[5],z[4],z[1],z[2],z[3]));out=[];verified_windows=0
 # A bounded diagnostic budget is explicit; it never changes a production
 # detector, existing owner, foreground pixel, or annotation confirmation.
 for score,name,sign,scale,x,y in windows:
  if len(out)>=max_candidates:break
  if any((x-c['center']['xy'][0])**2+(y-c['center']['xy'][1])**2<(.4*min(scale,c['source_radius']))**2 for c in out):continue
  radius=max(3,int(math.ceil(2*scale)));x0=max(0,int(x)-radius);y0=max(0,int(y)-radius);x1=min(a.shape[1],int(x)+radius+1);y1=min(a.shape[0],int(y)+radius+1)
  patch=fields[name][y0:y1,x0:x1];native=sign*(gaussian_filter(patch,max(.5,scale*.5))-gaussian_filter(patch,max(.9,scale*.9)))
  yy0,xx0=np.mgrid[:native.shape[0],:native.shape[1]];near=(xx0+x0-x)**2+(yy0+y0-y)**2<max(2,.45*scale)**2
  if not near.any():continue
  masked=np.where(near,native,-np.inf);iy,ix=np.unravel_index(np.argmax(masked),masked.shape);response=float(native[iy,ix]);verified_windows+=1
  if not math.isfinite(response)or response<=.6:continue
  point=[float(ix+x0),float(iy+y0)];ident='source-proposal-'+hashlib.sha256((str(point)+name+str(sign)+str(scale)).encode()).hexdigest()[:16]
  out.append(dict(instance_id=ident,physical_role='unknown',visual_class='unresolved',presence=dict(state='unknown',provenance=dict(source='algorithm_pseudo',actor='multiscale-original-photo-search')),
   center=dict(state='candidate',xy=point,provenance=dict(source='algorithm_pseudo',actor='multiscale-original-photo-search')),outer=dict(state='unknown',polygon=None,arcs=[],provenance=dict(source='unresolved',actor='source-search-no-boundary')),
   supervision=dict(center=False,foreground=False,boundary=False),source_radius=scale,classification_context=dict(coordinate_space='source',radius=scale),
   proposal_evidence=dict(field=name,sign='bright'if sign>0 else'dark',survey_score=score,native_response=response,native_window=[x0,y0,x1,y1],
    evidence_role='search_position_not_object_identity',source_scale=scale),annotationOnly=True,createsOwner=False,final_area=None,final_outer_polygon=None))
 return dict(schema_version='imprint-source-search-positions-v1',source_pixel_sha256=hashlib.sha256(a.tobytes()).hexdigest(),source_dimensions=[a.shape[1],a.shape[0]],
  instances=out,diagnostics=dict(survey_factor=factor,source_scales=list(scales),survey_peak_counts=survey_counts,total_windows=len(windows),native_verified_windows=verified_windows,
   max_candidates=max_candidates,truncated=len(out)>=max_candidates and verified_windows<len(windows),class_assignment_performed=False,closed_geometry_generated=False,training_supervision_enabled=False))

def main(argv=None):
 from PIL import Image,ImageOps
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--image',required=True);p.add_argument('--output',required=True);p.add_argument('--scales',type=float,nargs='+',default=[4,8,16,24,40]);p.add_argument('--max-candidates',type=int,default=512);p.add_argument('--threshold-mad',type=float,default=3.);a=p.parse_args(argv)
 blob=Path(a.image).read_bytes()
 with Image.open(io.BytesIO(blob))as im:rgb=np.asarray(ImageOps.exif_transpose(im).convert('RGB')).copy()
 result=propose_source_centers(rgb,a.scales,a.max_candidates,a.threshold_mad);result['source_encoded_sha256']=hashlib.sha256(blob).hexdigest()
 Path(a.output).parent.mkdir(parents=True,exist_ok=True);Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8');return result

if __name__=='__main__':main()
