"""Source-pixel geometric gap/deviation proposals, with no annotation authority.

Jet and Drain are independent input labels, never inferred from color or size.
An empty, supported lattice slot can mean missed detection, occlusion, incomplete
review or true absence. This module cannot choose among those interpretations.
It never creates an object, a closed outline, supervision or a training model.
"""
from __future__ import annotations
import argparse,hashlib,json,math
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree,ConvexHull,Delaunay,QhullError

VERSION='imprint-spatial-review-1.0.0'
SCHEMA='imprint-spatial-review-v1'
ROLES=('Jet','Drain')
VERIFIED={'human_verified','user_accepted'}
DEFAULTS=dict(min_class_points=12,min_fit_fraction=.75,max_residual_fraction=.18,
              max_basis_vectors=12,occupancy_fraction=.35,hull_margin_fraction=.35,
              min_opposing_pairs=2,minimum_distribution_samples=8,anomaly_z=3.5)

def _need(value,message):
 if not value:raise ValueError(message)

def _point(value):
 a=np.asarray(value,dtype=float)
 _need(a.shape==(2,)and np.isfinite(a).all(),'Finite source point [x,y] required')
 return a

def _inside(point,polygon):
 q=np.asarray(polygon,dtype=float)
 _need(q.ndim==2 and q.shape[1]==2 and len(q)>=3 and np.isfinite(q).all(),'Invalid source region polygon')
 x,y=point;a=q;b=np.roll(q,-1,axis=0)
 segment=b-a;length=np.sum(segment*segment,axis=1)
 t=np.clip(np.sum((np.asarray(point)-a)*segment,axis=1)/np.maximum(length,1e-30),0,1)
 if np.min(np.linalg.norm(a+t[:,None]*segment-point,axis=1))<=1e-8:return True
 cross=(a[:,1]>y)!=(b[:,1]>y)
 return bool(np.count_nonzero(cross&(x<(b[:,0]-a[:,0])*(y-a[:,1])/(b[:,1]-a[:,1]+1e-300)+a[:,0]))%2)

def _source_center(row):
 if isinstance(row.get('center'),dict)and row['center'].get('xy')is not None:return _point(row['center']['xy'])
 for key in ('sourceFittedCenter','sourceReviewCenter'):
  if row.get(key)is not None:return _point(row[key])
 return None

def _normal_reference(row):
 label=row.get('physical_role_annotation',{});ref=label.get('reference_sample',{})
 return (label.get('state')=='confirmed'and label.get('provenance',{}).get('source')in VERIFIED and
         ref.get('enabled')is True and ref.get('normal_status')=='normal'and
         ref.get('provenance',{}).get('source')in VERIFIED)

def _geometry(row):
 outer=row.get('outer',{});points=outer.get('polygon')
 if outer.get('state')not in ('complete','candidate_complete'):return None
 if points is None:return None
 q=np.asarray(points,dtype=float)
 if q.ndim!=2 or q.shape[1]!=2 or len(q)<3 or not np.isfinite(q).all():return None
 area=abs(float(np.sum(q[:,0]*np.roll(q[:,1],-1)-q[:,1]*np.roll(q[:,0],-1)))/2)
 perimeter=float(np.linalg.norm(q-np.roll(q,-1,axis=0),axis=1).sum())
 if area<=1e-8 or perimeter<=1e-8:return None
 eigen=np.linalg.eigvalsh(np.cov((q-q.mean(0)).T));elongation=math.sqrt(float(max(eigen[-1],1e-12)/max(eigen[0],1e-12)))
 return dict(area=area,circularity=float(np.clip(4*math.pi*area/perimeter**2,0,1)),elongation=elongation,
             approximate=bool(row.get('manual_geometry',{}).get('approximate',False)),
             measurement_role='input_candidate_geometry_not_confirmed_physical_outer')

def _rows(annotation,dimensions):
 values=annotation.get('instances')
 _need(isinstance(values,list),'annotation.instances must be a list of source-coordinate rows')
 result=[];seen=set();skipped=[];w,h=dimensions
 for row in values:
  _need(isinstance(row,dict),'Instance must be an object')
  ident=row.get('instance_id',row.get('instanceId'))
  _need(isinstance(ident,str)and ident and ident not in seen,'Every source row needs a unique stable instance ID')
  seen.add(ident)
  if row.get('deleted')or row.get('is_deleted')or row.get('presence',{}).get('state')=='absent':
   skipped.append({'instance_id':ident,'reason':'deleted_or_explicitly_absent_not_background'});continue
  center=_source_center(row)
  if center is None:skipped.append({'instance_id':ident,'reason':'no_explicit_source_center'});continue
  _need(0<=center[0]<=w-1 and 0<=center[1]<=h-1,'Source center outside original dimensions: '+ident)
  role=row.get('physical_role','unknown');_need(role in (*ROLES,'unknown'),'physical_role must be Jet/Drain/unknown')
  label=row.get('physical_role_annotation')
  if label is not None:_need(label.get('label')==role,'Independent class annotation disagrees with physical_role')
  result.append(dict(id=ident,point=center,role=role,row=row,geometry=_geometry(row)if role in ROLES else None,normal_reference=_normal_reference(row)))
 return sorted(result,key=lambda r:(r['point'][1],r['point'][0],r['id'])),skipped

def _vectors(xy,pitch,limit):
 _,ids=cKDTree(xy).query(xy,k=min(9,len(xy)))
 v=(xy[np.asarray(ids)[:,1:]]-xy[:,None,:]).reshape(-1,2)
 length=np.linalg.norm(v,axis=1);v=v[(length>.65*pitch)&(length<2.8*pitch)]
 if not len(v):return []
 sign=(v[:,0]<-1e-9)|((abs(v[:,0])<=1e-9)&(v[:,1]<0));v[sign]*=-1
 bins=np.rint(v/(.18*pitch)).astype(np.int64);groups={}
 for i,key in enumerate(map(tuple,bins)):groups.setdefault(key,[]).append(i)
 proposals=sorted(((len(ids),np.median(v[ids],axis=0))for ids in groups.values()),key=lambda a:(-a[0],float(a[1]@a[1]),float(a[1][1]),float(a[1][0])))
 chosen=[]
 for count,vector in proposals:
  if count<max(3,int(.045*len(xy))):continue
  if any(np.linalg.norm(vector-old)<.25*pitch for old in chosen):continue
  chosen.append(vector)
  if len(chosen)>=limit:break
 return chosen

def _fit_lattice(xy,options):
 """Robust local displacements -> two affine basis vectors -> integer occupancy."""
 if len(xy)<options['min_class_points']:return None,'insufficient_class_positions'
 # Exact duplicate centers cannot inflate spatial support or define zero pitch.
 xy=np.unique(np.round(xy,9),axis=0)
 if len(xy)<options['min_class_points']or np.linalg.matrix_rank(xy-xy.mean(0))<2:return None,'insufficient_two_dimensional_support'
 nearest=cKDTree(xy).query(xy,k=2)[0][:,1]
 pitch=float(np.median(nearest));
 if pitch<=1e-8:return None,'no_finite_spatial_period'
 vectors=_vectors(xy,pitch,int(options['max_basis_vectors']));best=None
 origins=xy[np.unique(np.linspace(0,len(xy)-1,min(8,len(xy))).astype(int))]
 for i,a in enumerate(vectors):
  for b in vectors[i+1:]:
   B=np.column_stack([a,b]);det=float(np.linalg.det(B))
   if abs(det)<.35*np.linalg.norm(a)*np.linalg.norm(b):continue
   if det<0:B[:,1]*=-1
   for origin in origins:
    basis=B.copy();anchor=origin.copy();mask=np.zeros(len(xy),bool)
    for _ in range(3):
     uv=np.rint((xy-anchor)@np.linalg.inv(basis).T)
     residual=np.linalg.norm(xy-(anchor+uv@basis.T),axis=1)
     mask=residual<options['max_residual_fraction']*pitch
     if mask.sum()<options['min_class_points']:break
     design=np.c_[np.ones(mask.sum()),uv[mask]]
     if np.linalg.matrix_rank(design)<3:break
     fitted=np.linalg.lstsq(design,xy[mask],rcond=None)[0];anchor=fitted[0];basis=fitted[1:].T
     if abs(np.linalg.det(basis))<.25*pitch*pitch:break
    else:
     uv=np.rint((xy-anchor)@np.linalg.inv(basis).T).astype(int)
     residual=np.linalg.norm(xy-(anchor+uv@basis.T),axis=1);mask=residual<options['max_residual_fraction']*pitch
     count=int(mask.sum());fraction=count/len(xy)
     if count<options['min_class_points']or fraction<options['min_fit_fraction']:continue
     # One observed point per integer slot; duplicate/fragment clouds cannot
     # create a dense independent array by repeatedly voting at one slot.
     if len(np.unique(uv[mask],axis=0))<.95*count:continue
     median=float(np.median(residual[mask]));p95=float(np.percentile(residual[mask],95))
     if median>.08*pitch or p95>.18*pitch:continue
     score=(count,-round(median/pitch,10),-round(abs(np.linalg.det(basis))/(pitch*pitch),10))
     if best is None or score>best['rank']:
      best=dict(rank=score,xy=xy,basis=basis,anchor=anchor,uv=uv,inlier=mask,residual=residual,pitch=pitch)
 if best is None:return None,'no_reliable_periodic_class_layout'
 return best,None

def _model_record(fit):
 mask=fit['inlier'];basis=fit['basis'];lengths=np.linalg.norm(basis,axis=0)
 return dict(status='supported',anchor=fit['anchor'].tolist(),basis_vectors=basis.T.tolist(),pitch=float(fit['pitch']),
             basis_lengths=lengths.tolist(),support=int(mask.sum()),input_positions=len(mask),
             support_fraction=float(mask.mean()),residual_median_px=float(np.median(fit['residual'][mask])),
             residual_p95_px=float(np.percentile(fit['residual'][mask],95)),
             coordinate_space='source',model_role='geometric_periodicity_not_object_identity')

def _review_candidate(kind,role,point,reasons,score,evidence,ident=None):
 seed=json.dumps([kind,role,[round(float(x),6)for x in point],ident],separators=(',',':'))
 result=dict(candidate_id='spatial-'+hashlib.sha256(seed.encode()).hexdigest()[:20],kind=kind,physical_role=role,
             source_xy=[float(x)for x in point],coordinate_space='source',score=float(np.clip(score,0,1)),
             score_role='uncalibrated_geometry_review_support',reasons=reasons,evidence=evidence,
             annotationOnly=True,createsOwner=False,final_area=None,final_outer_polygon=None,
             human_confirmed=False,training_supervision_enabled=False)
 if ident is not None:result['instance_id']=ident
 if kind=='missing':result['missing_state']='unknown'
 return result

def _region_context(annotation,point):
 ignored=[];reviewed=False
 for region in annotation.get('ignore_regions',[])+annotation.get('regions',[]):
  polygon=region.get('polygon')
  if not polygon or not _inside(point,polygon):continue
  kind=region.get('kind','ignore'if region in annotation.get('ignore_regions',[])else'unknown')
  if kind in ('ignore','unknown','occluded','reflection','shadow','truncated'):ignored.append(kind)
  if kind=='complete_review'and region.get('all_visible_instances_annotated')is True:reviewed=True
 return ignored,reviewed

def _missing(role,fit,all_points,annotation,dimensions,options):
 xy=fit['xy'][fit['inlier']];uv=fit['uv'][fit['inlier']];basis=fit['basis'];anchor=fit['anchor'];pitch=fit['pitch']
 try:hull=ConvexHull(xy);tri=Delaunay(xy)
 except QhullError:return [],{'reason':'triangular_neighborhood_degenerate'}
 lo=uv.min(0);hi=uv.max(0);slots=int(np.prod(hi-lo+1))
 if slots>max(256,4*len(xy)):return [],{'reason':'sampling_too_sparse_for_bounded_internal_grid','potential_slots':slots}
 occupied={tuple(q)for q in uv};all_tree=cKDTree(all_points);out=[];suppressed={};w,h=dimensions
 def reject(reason):suppressed[reason]=suppressed.get(reason,0)+1
 offsets=[(1,0),(0,1),(1,1),(1,-1)];min_length=float(np.linalg.norm(basis,axis=0).min())
 for u in range(int(lo[0]),int(hi[0])+1):
  for v in range(int(lo[1]),int(hi[1])+1):
   if(u,v)in occupied:continue
   point=anchor+basis@np.array([u,v]);margin=options['hull_margin_fraction']*min_length
   if not(margin<point[0]<w-1-margin and margin<point[1]<h-1-margin):reject('source_image_edge');continue
   if np.max(hull.equations[:,:2]@point+hull.equations[:,2])>-margin or tri.find_simplex(point)<0:reject('class_support_edge');continue
   if all_tree.query(point)[0]<options['occupancy_fraction']*min_length:reject('occupied_by_existing_source_of_any_class');continue
   pairs=sum((u+a,v+b)in occupied and(u-a,v-b)in occupied for a,b in offsets)
   if pairs<options['min_opposing_pairs']:reject('insufficient_opposing_neighbors');continue
   local=xy[np.linalg.norm(xy-point,axis=1)<1.6*np.linalg.norm(basis,axis=0).max()]-point
   angles=np.sort(np.arctan2(local[:,1],local[:,0]))
   if len(local)<4 or np.diff(np.r_[angles,angles[0]+2*np.pi]).max()>np.pi*.96:reject('neighborhood_not_surrounding');continue
   ignored,reviewed=_region_context(annotation,point)
   if ignored:reject('ignored_or_visibility_uncertain_region');continue
   score=min(.9,.45+.08*pairs+.15*fit['inlier'].mean())
   if not reviewed:score=min(score,.65)
   out.append(_review_candidate('missing',role,point,['internal_geometric_gap','not_confirmed_missing'],score,
     dict(opposing_neighbor_pairs=pairs,triangulation_inside=True,existing_source_distance_px=float(all_tree.query(point)[0]),
          pitch_px=pitch,lattice_index=[u,v],sampling_reviewed=reviewed,
          interpretations=['untraced_object','incomplete_sampling','occlusion','possible_physical_absence'],
          photo_evidence_evaluated=False)))
 return out,dict(potential_slots=slots,suppressed=suppressed)

def _anomalies(role,rows,fit,annotation,options):
 if len(rows)<options['minimum_distribution_samples']:return [],{'reason':'insufficient_same_class_distribution'}
 xy=np.array([r['point']for r in rows]);nearest=cKDTree(xy).query(xy,k=2)[0][:,1]
 geometries=[r for r in rows if r['geometry']is not None]
 normal=[r for r in geometries if r['normal_reference']]
 baseline=normal if len(normal)>=5 else geometries
 source='human_confirmed_normal_references'if len(normal)>=5 else'same_class_distribution_unconfirmed_normality'
 statistics={}
 if len(baseline)>=options['minimum_distribution_samples']or(source=='human_confirmed_normal_references'and len(baseline)>=5):
  for feature,floor in [('area',.12),('circularity',.10),('elongation',.10)]:
   values=np.array([math.log(max(r['geometry'][feature],1e-8))for r in baseline]);median=float(np.median(values))
   statistics[feature]=(median,max(floor,float(1.4826*np.median(abs(values-median)))))
 positive=nearest[nearest>1e-8];nnmedian=float(np.median(positive))if len(positive)else 0
 nnscale=max(.12*nnmedian,float(1.4826*np.median(abs(positive-nnmedian))))if len(positive)else 1
 out=[]
 for i,row in enumerate(rows):
  if _region_context(annotation,row['point'])[0]:continue
  reasons=[];details={}
  for feature,(median,scale)in statistics.items():
   if row['geometry']is None:continue
   z=abs(math.log(max(row['geometry'][feature],1e-8))-median)/scale
   if z>options['anomaly_z']:reasons.append('same_class_'+feature+'_deviation');details[feature]={'robust_z':float(z),'value':row['geometry'][feature]}
  if nnmedian>0:
   z=abs(float(nearest[i])-nnmedian)/nnscale
   if z>options['anomaly_z']:reasons.append('same_class_spacing_deviation');details['spacing']={'robust_z':float(z),'distance_px':float(nearest[i])}
  if fit is not None:
   coordinate=np.linalg.solve(fit['basis'],row['point']-fit['anchor']);residual=float(np.linalg.norm(row['point']-(fit['anchor']+fit['basis']@np.rint(coordinate))))
   if residual>options['max_residual_fraction']*fit['pitch']:
    reasons.append('same_class_layout_residual');details['layout']={'residual_px':residual,'pitch_px':fit['pitch']}
  if reasons:
   out.append(_review_candidate('anomaly',role,row['point'],reasons,.65,dict(baseline_source=source,
     baseline_geometry_count=len(baseline),metrics=details,geometry=row['geometry'],
     interpretation='distribution_deviation_not_confirmed_defect'),row['id']))
 return out,dict(baseline_source=source,normal_reference_count=len(normal),baseline_geometry_count=len(baseline),
                statistics={k:{'log_median':m,'robust_scale':s}for k,(m,s)in statistics.items()})

def analyze_spatial_review(annotation,*,kind='both',source_dimensions,source_pixel_sha256,source_rgb=None,options=None):
 """Compute read-only source-coordinate proposals from a full saved annotation.

``source_dimensions`` is original EXIF-upright (width,height). Without RGB this
function checks binding claims but cannot independently verify pixels or glare.
The server should verify original bytes/RGB before calling it.
"""
 _need(isinstance(annotation,dict),'Full saved source annotation required')
 _need(kind in ('missing','anomaly','both'),'kind must be missing/anomaly/both')
 _need(annotation.get('coordinate_space','source')=='source','Only original source-coordinate annotations are accepted')
 dimensions=tuple(source_dimensions)
 _need(len(dimensions)==2 and all(type(x)is int and x>1 for x in dimensions),'Original source dimensions (width,height) required')
 _need(isinstance(source_pixel_sha256,str)and len(source_pixel_sha256)==64 and all(x in '0123456789abcdef'for x in source_pixel_sha256),'Original RGB SHA256 required')
 claim=annotation.get('source_pixel_sha256',annotation.get('image_pixel_sha256'))
 _need(claim==source_pixel_sha256,'Annotation/source RGB hash mismatch')
 dims=annotation.get('source_dimensions',annotation.get('image_dimensions'))
 if dims is not None:_need(list(dims)==list(dimensions),'Annotation/source dimensions mismatch')
 verified=False
 if source_rgb is not None:
  a=np.asarray(source_rgb);_need(a.dtype==np.uint8 and a.shape==(dimensions[1],dimensions[0],3),'Original upright RGB uint8 dimensions required')
  _need(hashlib.sha256(a.tobytes()).hexdigest()==source_pixel_sha256,'Actual original RGB hash mismatch');verified=True
 parameters={**DEFAULTS,**(options or{})}
 _need(set(parameters)==set(DEFAULTS),'Unknown spatial review option')
 for name,value in parameters.items():_need(isinstance(value,(int,float))and not isinstance(value,bool)and math.isfinite(value)and value>0,'Finite positive option required: '+name)
 _need(parameters['min_class_points']>=8 and .5<=parameters['min_fit_fraction']<=1 and
       .05<=parameters['max_residual_fraction']<=.25 and 2<=parameters['max_basis_vectors']<=24 and
       .2<=parameters['occupancy_fraction']<=.5 and parameters['min_opposing_pairs']>=2,'Unsafe spatial review option range')
 rows,skipped=_rows(annotation,dimensions);all_points=np.array([r['point']for r in rows]).reshape(-1,2)
 result=[];models={};diagnostics={}
 for role in ROLES:
  group=[r for r in rows if r['role']==role]
  points=np.array([r['point']for r in group]).reshape(-1,2)
  fit,reason=_fit_lattice(points,parameters)
  models[role]=_model_record(fit)if fit is not None else dict(status='unknown',reason=reason,support=len(group))
  diagnostics[role]={'input_class_positions':len(group)}
  if fit is not None and kind in ('missing','both'):
   proposals,detail=_missing(role,fit,all_points,annotation,dimensions,parameters);result.extend(proposals);diagnostics[role]['missing']=detail
  if kind in ('anomaly','both'):
   proposals,detail=_anomalies(role,group,fit,annotation,parameters);result.extend(proposals);diagnostics[role]['anomaly']=detail
 result.sort(key=lambda r:(r['kind'],r['physical_role'],r['source_xy'][1],r['source_xy'][0],r['candidate_id']))
 warnings=['geometry_only_no_visibility_or_absence_evidence']
 warnings.extend(role+':'+model['reason']for role,model in models.items()if model.get('status')=='unknown')
 diagnostics['warnings']=warnings
 classes={role:dict(status=models[role]['status'],input_positions=sum(r['role']==role for r in rows),
                   support=models[role]['support'],pitch=models[role].get('pitch'),
                   residual_median_px=models[role].get('residual_median_px'),
                   reason=models[role].get('reason'),
                   missing_count=sum(c['kind']=='missing'and c['physical_role']==role for c in result),
                   anomaly_count=sum(c['kind']=='anomaly'and c['physical_role']==role for c in result),
                   anomaly_baseline_source=diagnostics[role].get('anomaly',{}).get('baseline_source'))for role in ROLES}
 return dict(schema_version=SCHEMA,algorithm=dict(version=VERSION,source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),parameters=parameters),
   photo_id=annotation.get('photo_id'),source_pixel_sha256=source_pixel_sha256,source_dimensions=list(dimensions),coordinate_space='source',kind=kind,
   candidates=result,missing_candidates=[r for r in result if r['kind']=='missing'],anomaly_candidates=[r for r in result if r['kind']=='anomaly'],
   class_models=models,diagnostics=diagnostics,skipped_instances=skipped,warnings=warnings,
   summary=dict(input_positions=len(rows),unknown_class_positions=sum(r['role']=='unknown'for r in rows),
                known_class_positions=sum(r['role']in ROLES for r in rows),missing_count=sum(c['kind']=='missing'for c in result),
                anomaly_count=sum(c['kind']=='anomaly'for c in result),classes=classes),
   original_rgb_independently_verified=verified,calculation_only=True,annotation_unchanged=True,
   limitations=['No physical missing/defect confirmation, polygon, area, label, supervision or model adoption.',
    'A geometric gap may be an untraced object, incomplete sampling, occlusion or physical absence.',
    'Class labels are independent caller annotations; unknown labels are never inferred from appearance.',
    'Geometry-only computation cannot establish reflection visibility or independently verify absence.',
    'Source-space projective distortion/nonperiodic patterns may prevent a reliable lattice; abstention is expected.'])

def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--annotation',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
 p.add_argument('--source-dimensions',type=int,nargs=2,required=True);p.add_argument('--source-pixel-sha256',required=True);p.add_argument('--kind',choices=('missing','anomaly','both'),default='both')
 a=p.parse_args(argv);_need(not a.output.exists(),'Use a new output file; prior review evidence is preserved')
 result=analyze_spatial_review(json.loads(a.annotation.read_text(encoding='utf-8')),kind=a.kind,source_dimensions=a.source_dimensions,source_pixel_sha256=a.source_pixel_sha256)
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
 return result

if __name__=='__main__':main()
