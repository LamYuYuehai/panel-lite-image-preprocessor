"""Local rectified-plane geometry. No source or predicted pixels are painted in."""
import numpy as np,cv2,time,hashlib,json,base64
from scipy import ndimage as nd,fft
from scipy.spatial import cKDTree
from scipy.optimize import linear_sum_assignment
from collections import Counter
norm=np.linalg.norm
def thumb(x):
 x=cv2.resize(x,(256,256),interpolation=cv2.INTER_AREA)
 return base64.b64encode(cv2.imencode('.png',cv2.normalize(x,None,0,255,cv2.NORM_MINMAX,cv2.CV_8U))[1]).decode()
def spectrum(z,ok,ref):
 h,w=z.shape
 scale=min(1,768/max(h,w));H,W=round(h*scale),round(w*scale)
 x=cv2.resize(z,(W,H),interpolation=cv2.INTER_AREA);m=cv2.resize(ok.astype('float32'),(W,H))
 x=(x-(x*m).sum()/max(1,m.sum()))*m
 shape=(fft.next_fast_len(2*H),fft.next_fast_len(2*W))
 def corr(a):return fft.irfft2(abs(fft.rfft2(a,shape))**2,shape)
 ac=corr(x)/np.maximum(.16*H*W,corr(m));ac/=max(1e-6,ac[0,0])
 F=fft.fftshift(fft.fft2(x*np.outer(np.hanning(H),np.hanning(W)).astype('f'),shape))
 L=np.log1p(abs(F));cy,cx=np.array(shape)//2
 yy,xx=np.where(nd.maximum_filter(L,5)==L)
 peaks=[];mask=np.zeros(shape,'uint8')
 for i in np.argsort(-L[yy,xx])[:160]:
  y,x0=yy[i],xx[i];u,v=x0-cx,y-cy
  if v<0 or (v==0 and u<=0) or np.hypot(u,v)<5 or not(1<=y<2*cy-1 and 1<=x0<2*cx-1):continue
  if L[y,x0]<np.median(L[::8,::8])+1.9:break
  def sub(a,b,c):return float(np.clip(.5*(a-c)/min(-1e-6,a-2*b+c),-.5,.5))
  a=u+sub(*L[y,x0-1:x0+2]);b=v+sub(*L[y-1:y+2,x0])
  peaks.append([float(a*W/w/shape[1]),float(b*H/h/shape[0]),float(L[y,x0])])
  for sign in (1,-1):cv2.circle(mask,(int(cx+sign*u),int(cy+sign*v)),4,1,-1)
  if len(peaks)>=22:break
 diag=dict(peaks=peaks,fft_shape=shape,spectrum=thumb(L))
 if ref:
  pred=fft.ifft2(fft.ifftshift(F*mask)).real[:H,:W]
  diag['residual']=thumb(abs(x/(x.std()+1e-5)-pred/(pred.std()+1e-5)))
 vec=[]
 for i,p in enumerate(peaks):
  for q in peaks[:i]:
   G=np.array([p[:2],q[:2]])
   if np.linalg.cond(G)>5:continue
   a,b=np.linalg.inv(G).T
   for v in (a,b,a+b,a-b):
    for f in (.5,1,2):
     d=v*f
     if 7<norm(d)<min(w,h)*.34:vec.append(d)
 def score(v):
  u,t=np.rint(v*[W/w,H/h]).astype(int)
  return float(ac[t,u])
 return diag,np.array(vec).reshape(-1,2),score

def observations(polys):
 out=[]
 for i,c in enumerate(polys):
  a=np.asarray(c,'f');m=cv2.moments(a)
  if m['m00']<4:continue
  out.append(dict(id=i,xy=[m['m10']/m['m00'],m['m01']/m['m00']],r=float(np.sqrt(m['m00']/np.pi)),contour=a.tolist()))
 return out

def fit(P,R,V,ac,cfg,stage):
 anchors=np.asarray(cfg.get('anchors',[]),float);manual=len(anchors)>=3
 T=cKDTree(P);sample=P[::max(1,len(P)//500)]
 dist,idx=T.query(sample,min(14,len(P)));pitch=np.median(dist[:,1])
 delta=(P[idx[:,1:]]-sample[:,None,:]).reshape(-1,2)
 hist=Counter(map(tuple,np.rint(delta/1.5).astype(int)))
 space=np.array([np.median(delta[norm(delta-np.array(k)*1.5,axis=1)<1.2],axis=0) for k,_ in hist.most_common(60)])
 if manual:
  o=anchors[0];B=(anchors[1:3]-o).T
  if np.linalg.cond(B)>6 or min(norm(B,axis=0))<7:return
  ds=np.vstack(([0.,0.],anchors[3:]-o))
 else:
  if pitch<4:return
  o=P[np.argmin(norm(P-np.median(P,axis=0),axis=1))]
  B=np.eye(2)*pitch;ds=np.zeros((1,2))
 vectors=[]
 for axis in range(2):
  a=B[:,axis];l=norm(a);candidates=[]
  for kind,values in [('points',space),('FFT',V if stage>=1 else [])]:
   if not len(values):continue
   err=norm(values-a,axis=1)/l
   for i in np.argsort(err)[:(32 if manual else 80)]:
    if err[i]>(.23 if manual else 1.6):break
    v=values[i]
    if v[axis]<.43*l or norm(v)<.65*l:continue
    if any(norm(v-q[1])<.25 for q in candidates):continue
    e,j=T.query(sample+v)
    support=np.mean((e<.16*l)&(abs(R[j]-R[T.query(sample)[1]])<.37*np.median(R)))
    s=support+(.32*ac(v) if stage else 0)-(.65 if manual else .09)*err[i]
    candidates.append((s,v,kind,support))
  if not candidates:return
  best=max(candidates,key=lambda q:q[0])
  if best[3]<.19:return
  vectors.append(best)
 A=np.array([q[1] for q in vectors]).T
 if np.linalg.cond(A)>5 or np.linalg.det(A)<25:return
 if not manual and stage and min(ac(v) for v in A.T)<.10:return
 # RANSAC translation on lattice phases, followed by robust joint basis regression
 def assign():
  D=P[:,None,:]-o-ds
  ij=np.rint(D@np.linalg.inv(A).T)
  rem=D-ij@A.T;k=norm(rem,axis=2).argmin(1);ix=np.arange(len(P))
  return ij[ix,k],k,rem[ix,k]
 L=min(norm(A,axis=0));ij,k,rem=assign()
 if not manual:
  votes=rem[::max(1,len(rem)//96)]
  o=o+max(votes,key=lambda v:np.sum(norm(rem-v,axis=1)<.15*L))
 for step in range(5):
  ij,k,rem=assign();e=norm(rem,axis=1);good=e<.22*L
  if good.sum()<max(7,.23*len(P)):return
  X=np.c_[ij,np.eye(len(ds))[k]]
  weights=np.minimum(1,.06*L/(e+1e-3))[:,None]*good[:,None]
  beta,_,rank,_=np.linalg.lstsq(X*weights,P*weights,rcond=None)
  if rank<X.shape[1]:return
  A=beta[:2].T;o=beta[2];ds=beta[2:]-o
  if np.linalg.cond(A)>5 or min(norm(A,axis=0))<6:return
 if not manual and stage>=2:
  # Search for repeatable extra phases on a torus, without assigning physical roles.
  phase=((P-o)@np.linalg.inv(A).T)%1
  free=np.ones(len(P),bool)
  for _ in range(4):
   d=(phase-ds[-1]@np.linalg.inv(A).T+.5)%1-.5
   free &= norm(d@A.T,axis=1)>.26*min(norm(A,axis=0))
   if free.sum()<max(9,.13*len(P)):break
   q=phase[free];tree=cKDTree(q,boxsize=1)
   probes=q[::max(1,len(q)//160)]
   candidate=max(probes,key=lambda v:len(tree.query_ball_point(v,.115)))
   shift=(q-candidate+.5)%1-.5;inlier=norm(shift,axis=1)<.115
   if inlier.sum()<max(9,.115*len(P)):break
   off=(candidate+np.median(shift[inlier],axis=0)+.5)%1-.5
   ds=np.vstack([ds,A@off])
 return o,A,ds,[dict(source=q[2],support=float(q[3]),acf=ac(q[1])) for q in vectors]

def match(Q,P,r,R,limit):
 links=cKDTree(Q).query_ball_tree(cKDTree(P),limit)
 back={}
 for i,row in enumerate(links):
  for j in row:back.setdefault(j,[]).append(i)
 seen=set();out={}
 for i,row in enumerate(links):
  if not row or i in seen:continue
  left={i};right=set();stack=[i]
  while stack:
   for j in links[stack.pop()]:
    if j in right:continue
    right.add(j)
    for t in back[j]:
     if t not in left:left.add(t);stack.append(t)
  seen.update(left);u,v=sorted(left),sorted(right)
  if len(u)>300:continue
  cost=norm(Q[u,None]-P[v],axis=2)/limit+.23*abs(np.log(R[v]/r[u,None]))
  cost=np.c_[cost,np.ones((len(u),len(u)))]
  for a,b in zip(*linear_sum_assignment(cost)):
   if b<len(v) and cost[a,b]<1:out[u[a]]=v[b]
 return out
def logs(g,r):
 return [(-s*s*nd.gaussian_laplace(g,s,mode='reflect')).astype('f') for s in (.46*r,.7071*r,.95*r)]
def trace(g,p,r,field):
 h,w=g.shape;x,y=np.rint(p).astype(int);m=max(2,int(.6*r));sl=np.s_[y-m:y+m+1,x-m:x+m+1]
 patch=field[sl];v,u=np.unravel_index(patch.argmax(),patch.shape)
 if patch[v,u]<5:return
 center=np.array([u+x-m,v+y-m])
 a=np.arange(48)*np.pi/24;rad=np.arange(0,1.62*r,.25)
 xy=center+np.stack([np.cos(a),np.sin(a)],1)[:,None,:]*rad[None,:,None]
 profile=nd.map_coordinates(g,xy[:,:,::-1].transpose(2,0,1),order=1,mode='reflect')
 grad=-np.gradient(nd.gaussian_filter1d(profile,1.4,axis=1),axis=1)
 valid=(rad>.52*r)&(rad<1.43*r)
 hit=(grad==nd.maximum_filter1d(grad,5,axis=1))&valid&(grad>np.maximum(1.45,.5*grad.max(1,keepdims=True)))
 ii=np.max(np.where(hit,np.arange(len(rad)),-1),axis=1)
 if np.mean(ii>=0)<.72:return
 arc=[q.tolist() if i>=0 else None for i,q in zip(ii,xy[np.arange(48),ii])]
 return center,arc,float(patch[v,u])
def analyze(im,polys,cfg=None,stage=3):
 start=time.perf_counter();cfg=cfg or {};h,w=im.shape[:2]
 g=cv2.cvtColor(im,cv2.COLOR_RGB2GRAY).astype('f')
 if cfg.get('dark'):g=255-g
 z=g-nd.gaussian_filter(g,9)
 bad=(nd.uniform_filter(((g>248)|(g<5)).astype('f'),13)>.55)
 # Broad specular bands and local wash-out, independent of bright dot cores.
 bg=nd.uniform_filter(g,31);rms=np.sqrt(np.maximum(0,nd.uniform_filter((g-bg)**2,25)))
 bad |= (bg>np.median(bg)+max(29,2.8*np.median(abs(bg-np.median(bg))))) & (rms<max(12,.93*np.median(rms)))
 diag,V,ac=spectrum(z,~bad,cfg.get('reference',False))
 diag['mask']=thumb(bad.astype('f'))
 obs=observations(polys)
 result=dict(schema_version='imprint.geometry.1',algorithm='V2.7-lab',shape=[h,w],image_id=hashlib.sha256(im.tobytes()).hexdigest(),config=cfg,diagnostics=diag,sites=[],flow=None,calibration=dict(board=None,role=None,conditions=None,measured_flow=None,unit=None,features=None,version=None,domain=None),groups=[],grid=None)
 used=set()
 def finish():
  result['unmatched']=[dict(a,status='UNMATCHED_OBSERVATION') for i,a in enumerate(obs) if i not in used]
  result['seconds']=time.perf_counter()-start
  return result
 if len(obs)<8:return finish()
 P=np.array([a['xy'] for a in obs]);R=np.array([a['r'] for a in obs])
 f=fit(P,R,V,ac,cfg,stage)
 if f is None:return finish()
 o,A,ds,votes=f;L=norm(A,axis=0)
 result['grid']=dict(origin=o.tolist(),A=A.tolist(),offsets=ds.tolist(),pitch_px=L.tolist(),angle=float(np.degrees(np.arccos(A[:,0]@A[:,1]/np.prod(L)))),direction=np.degrees(np.arctan2(A[1],A[0])).tolist(),votes=votes)
 bounds=(np.array([[0,0],[w,0],[0,h],[w,h]])-o)@np.linalg.inv(A).T
 rows=[];Q=[]
 lo=np.floor(bounds.min(0)).astype(int)-2;hi=np.ceil(bounds.max(0)).astype(int)+3
 if np.prod(hi-lo)*len(ds)>120000:raise ValueError('ROI too large')
 for j in range(lo[1],hi[1]):
  for i in range(lo[0],hi[0]):
   for k,d in enumerate(ds):
    p=o+A@[i,j]+d
    if 0<=p[0]<w and 0<=p[1]<h:
     rows.append([j,i,k]);Q.append(p)
 if len(Q)<6:return finish()
 Q=np.array(Q);K=np.array(rows)[:,2];sep=np.median(cKDTree(Q).query(Q,2)[0][:,1])
 if sep<4:return finish()
 E,J=cKDTree(P).query(Q);radii=[]
 for k in range(len(ds)):
  good=R[J[(K==k)&(E<.24*sep)]]
  radii.append(cfg['radii'][k] if k<len(cfg.get('radii',[])) else float(np.median(good if len(good) else R)))
 radii=np.clip(radii,1.6,.46*sep);r=radii[K]
 pairs=match(Q,P,r,R,.35*sep)
 confirmed=bool(cfg.get('confirmed') and len(cfg.get('anchors',[]))>=3)
 trees=[];support=[]
 for k in range(len(ds)):
  ids=np.array([i for i,j in pairs.items() if K[i]==k and norm(P[j]-Q[i])<.20*sep and abs(R[j]/r[i]-1)<.4],int)
  trees.append((cKDTree(Q[ids]),ids));support.append(dict(n=len(ids),span=np.ptp(Q[ids],axis=0).tolist() if len(ids) else [],median=float(np.median(E[ids])) if len(ids) else None))
 # Independent affine hold-outs: each target is predicted from other observations only.
 for k,(_,ids) in enumerate(trees):
  if len(ids)<8:continue
  X=np.c_[np.array(rows)[ids,:2],np.ones(len(ids))];Y=P[[pairs[b] for b in ids]]
  beta=np.linalg.lstsq(X,Y,rcond=None)[0]
  leverage=np.sum((X@np.linalg.pinv(X.T@X))*X,axis=1)
  errors=norm(Y-X@beta,axis=1)/np.maximum(1e-6,1-leverage)
  support[k]['loo_px']=np.percentile(errors,[50,95]).tolist()
  support[k]['cross']=[]
  for l,(_,other) in enumerate(trees):
   if k==l or not len(other):continue
   target=np.c_[np.array(rows)[other,:2],np.ones(len(other))]@beta+ds[l]-ds[k]
   residual=norm(target-P[[pairs[b] for b in other]],axis=1)
   support[k]['cross'].append(dict(to=l,n=len(other),p50_p95=np.percentile(residual,[50,95]).tolist()))
 diag['support']=support
 fields={};taken=[];stats=[]
 for t,(j,i,k) in enumerate(rows):
  p=Q[t].copy();rad=r[t];check=[];deltas=[]
  for l,(tree,ids) in enumerate(trees):
   if stage<2 and l!=k:continue
   ix=ids[tree.query_ball_point(p,2.6*max(L))];ix=ix[ix!=t]
   if len(ix)<3:continue
   off=np.array([P[pairs[b]]-Q[b] for b in ix]);delta=np.median(off,0);err=np.median(norm(off-delta,axis=1))
   check.append([l,len(ix),float(err),delta.tolist()]);deltas.append(delta)
  conflict=len(deltas)>1 and norm(np.ptp(deltas,axis=0))>.14*sep
  if stage>=2 and deltas:
   shift=np.mean(deltas,axis=0);p+=shift*min(1,.09*sep/(norm(shift)+1e-6))
  x,y=np.rint(p).astype(int);m=int(np.ceil(1.55*rad))
  sl=np.s_[max(0,y-m):y+m+1,max(0,x-m):x+m+1]
  sat=float(bad[sl].mean());contrast=float(g[sl].std())
  cid=pairs.get(t);a=obs[cid] if cid is not None else None
  role=(cfg.get('roles') or ['Jet','Drain'])[k] if confirmed and k<len(cfg.get('roles') or ['Jet','Drain']) else 'Unknown'
  site=dict(site_id=f'{j}:{i}:{k}',row=j,col=i,basis_id=k,role=role,theory=p.tolist(),observed=None,area=None,diameter=None,contour=[],error=None,quality=[sat,contrast],support=check,manual=None,recovered=False,observation_id=None,flow=None,radius=float(rad))
  result['sites'].append(site)
  def mark(status,reason):site.update(status=status,reason=reason)
  if rows[t] in cfg.get('disabled',[]):mark('EXCLUDED','DESIGN');continue
  if not confirmed:mark('UNDETERMINED','UNCONFIRMED')
  elif min(x,y,w-1-x,h-1-y)<max(m,cfg.get('margin',10)):mark('UNDETERMINED','CROP')
  elif sat>.1 or contrast<.8:mark('UNDETERMINED','GLARE_OR_FLAT')
  elif conflict or len(check)<(min(2,len(ds)) if stage>=2 else 1):mark('UNDETERMINED','SUPPORT')
  else:mark('NORMAL','CLASSIC')
  if site['status']=='UNDETERMINED':
   if a and site['reason']=='UNCONFIRMED':
    site.update(observed=a['xy'],contour=a['contour'],observation_id=a['id'],error=float(norm(p-a['xy'])));used.add(cid)
   continue
  arc=None;center=None
  if a is not None:
   center=np.array(a['xy']);arc=a['contour'];used.add(cid);site['observation_id']=a['id']
  if stage>=3 and (not a or abs(a['r']/rad-1)>.18 or contrast<18):
   if k not in fields:fields[k]=np.maximum.reduce(logs(g,rad)+logs(z,rad))
   b=trace(g,p,rad,fields[k])
   if b and norm(b[0]-p)<.35*sep:
    center,arc,site['log']=b;site['recovered']=not bool(a);site['reason']='LoG'
  if center is None:
   if role=='Unknown' or contrast>10 or np.max(abs(z[sl]))>28:mark('UNDETERMINED','CONFLICT')
   else:mark('SUSPECTED_MISSING','CLEAR_NO_TRACE')
   continue
  e=float(norm(center-p));site.update(observed=center.tolist(),error=e,contour=arc)
  if None in arc:mark('UNDETERMINED','PARTIAL');continue
  c=np.asarray(arc,'f');area=cv2.contourArea(c);dia=float(2*np.sqrt(area/np.pi));circ=4*np.pi*area/max(.01,cv2.arcLength(c,True)**2)
  if e>.20*sep or abs(dia/(2*rad)-1)>.27 or circ<.68:mark('ABNORMAL','OFFSET_SIZE_SHAPE')
  site.update(area=area,diameter=dia)
 for k in range(len(ds)):
  group=[a for a in result['sites'] if a['basis_id']==k and a['status']!='EXCLUDED']
  if not group:continue
  ok=[a for a in group if a['area'] is not None]
  mask=np.zeros((h,w),'uint8')
  for a in ok:cv2.fillPoly(mask,[np.rint(a['contour']).astype('int32')],1)
  result['groups'].append(dict(role=group[0]['role'],basis=k,n=len(group),observed=sum(a['observed'] is not None for a in group),measurable=len(ok),coverage=len(ok)/len(group),mean_diameter=float(np.mean([a['diameter'] for a in ok])) if ok else None,area=sum(a['area'] for a in ok) if ok else None,union_pixels=int(mask.sum()),roi_pixels=w*h,union_ratio=float(mask.mean()),counts=dict(Counter(a['status'] for a in group))))
 return finish()

def cnn_inputs(im,obs,ref=(6,4)):
 # size-calibrated role priors from repeated translations of other observed centres
 from classifier_preprocess import crop_context
 if len(obs)<6:return
 P=np.array([o['xy'] for o in obs]);R=np.array([o['r'] for o in obs]);T=cKDTree(P)
 nb=T.query(P,min(14,len(P)))[1][:,1:];delta=P[nb]-P[:,None]
 votes=Counter(map(tuple,np.rint(delta[abs(R[nb]-R[:,None])<1.1]/2).astype(int)))
 vectors=[np.median(delta[norm(delta-2*np.array(v),axis=2)<1.5],axis=0) for v,n in votes.most_common(10) if n>=max(4,.12*len(obs)) and norm(v)>3]
 yy,xx=np.indices((96,96));grid=np.stack([xx,yy],-1)
 for i,o in enumerate(obs):
  side=2.5*R[i];rgb,meta=crop_context(im,[*(P[i]-side),*(P[i]+side)])
  maps=np.zeros((2,96,96),'f');M=np.array(meta['source_to_crop'])
  if len(vectors) and abs(ref[0]-ref[1])>.8 and rgb.std()>9:
   e,ix=T.query(P[i]+vectors)
   for k in (0,1):
    good=(e<max(3,R[i]))&(abs(R[ix]-ref[k])<.95)&(ix!=i)
    if good.sum()<2:continue
    q=P[ix[good]]-np.array(vectors)[good];mu=np.median(q,axis=0)
    sigma=(1.4+np.median(norm(q-mu,axis=1)))*M[0,0]
    maps[k]=min(1,len(q)/4)*np.exp(-np.sum((grid-(M@[*mu,1])[:2])**2,axis=2)/(2*sigma**2))
  yield np.concatenate([rgb.transpose(2,0,1).astype('f')/255,maps])
