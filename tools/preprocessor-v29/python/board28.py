"""Whole-board relative geometry, image-only observations and independent verification.
All lengths below are measured in rectified, zero-based pixel centres.
"""
import time,hashlib,json,base64
from collections import Counter
import cv2,numpy as np
from scipy import fft,ndimage as ndi
from scipy.spatial import cKDTree
from geometry import thumb, trace, match
from numpy.linalg import norm
cv2.setNumThreads(1)
VERSION='2.8.0-lab'
def native(x):
 if isinstance(x,np.ndarray):return x.tolist()
 if isinstance(x,np.generic):return x.item()
 raise TypeError(str(type(x)))
def unit(x):return x/max(1e-6,norm(x))
def angle(v):return float(np.degrees(np.arctan2(v[1],v[0])))
def gauss(x,s):return cv2.GaussianBlur(x,(0,0),s,borderType=cv2.BORDER_REFLECT)
def cvmean(x,k):return cv2.boxFilter(x,-1,(k,k),borderType=cv2.BORDER_REFLECT)
def maskthumb(m):return base64.b64encode(cv2.imencode('.png',cv2.resize(m.astype('uint8')*255,(256,256),interpolation=cv2.INTER_AREA))[1]).decode()
def wavelet(g):
 # Non-decimated B3 spline a trous, symmetric extension. No decimation or phase shifts.
 a=g;acc=np.zeros_like(g)
 for j,weight in enumerate((.15,.85,1.,.64)):
  k=np.zeros(4*2**j+1,'f');k[::2**j]=np.array([1,4,6,4,1])/16
  b=cv2.sepFilter2D(a,-1,k,k,borderType=cv2.BORDER_REFLECT)
  acc+=weight*(a-b);a=b
 return acc
def prepare(im,dark,wave):
 g=cv2.cvtColor(im,cv2.COLOR_RGB2GRAY).astype('f')
 if dark:g=255-g
 bg=gauss(g,9);r=g-bg;sig=np.sqrt(np.maximum(cvmean(r*r,23),0))
 sharp=np.abs(cv2.Laplacian(gauss(g,.7),cv2.CV_32F))
 sat=cvmean(((g>248)|(g<4)).astype('f'),7)>.51
 glare=(bg>np.median(bg[::4,::4])+max(36,3*np.median(abs(bg[::4,::4]-np.median(bg[::4,::4])))))&(sig<12)
 blur=(cvmean(sharp,43)<.74)&(sig>9)&(cvmean((sig>9).astype('f'),43)>.67)
 ink=(g<np.minimum(37,bg-23))
 low=sig<2.1
 masks=dict(saturation=sat,glare=glare,low=low,blur=blur,ink=ink)
 a=wavelet(g) if wave else r
 # Mask before frequency analysis, but keep the untouched image for all measurements.
 z=a/(sig+4);z[sat|glare]=0
 return g,z,masks
def detect(g,z):
 # Independent, full resolution source contours; no coordinates from the pitch estimator.
 sharp=np.hypot(cv2.Sobel(g,cv2.CV_32F,1,0),cv2.Sobel(g,cv2.CV_32F,0,1))*.125
 mask=(z>.56).astype('uint8')
 cs=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
 coords=[];polys=[];weights=[]
 for c in cs:
  x,y,w,h=cv2.boundingRect(c)
  if min(w,h)<4 or max(w,h)>105 or min(w,h)<.49*max(w,h):continue
  M=cv2.moments(c);a=M['m00']
  if a<7 or a/(w*h)<.33 or cv2.arcLength(c,True)**2>26*a:continue
  center=(M['m10']/a,M['m01']/a)
  edge=float(np.max(sharp[y:y+h,x:x+w]))
  if edge<4:continue
  coords.append((*center,np.sqrt(a/np.pi)+.5));polys.append(c[:,0,:]);weights.append(edge)
 return np.asarray(coords,float).reshape(-1,3),polys,np.array(weights),mask
def spectrum(z,ok,target,pad):
 h,w=z.shape;sc=min(1.,target/max(h,w));H,W=round(h*sc),round(w*sc)
 shape=(fft.next_fast_len(int(pad*H)),fft.next_fast_len(int(pad*W)))
 v=cv2.resize(z,(W,H),interpolation=cv2.INTER_AREA)
 mask=cv2.resize(ok.astype('float32'),(W,H),interpolation=cv2.INTER_AREA)
 mask=gauss(mask,1.3)
 v=(v-(v*mask).sum()/max(1,mask.sum()))*mask
 win=np.outer(np.hanning(H),np.hanning(W)).astype('f')
 F=fft.fftshift(fft.fft2(v*win,shape))
 L=np.log1p(abs(F));cy,cx=np.array(shape)//2
 floor=float(np.median(L[::6,::6]));peaks=[]
 def offset(a,b,c):return float(np.clip(.5*(a-c)/min(-1e-5,a-2*b+c),-.5,.5))
 yy,xx=np.where((cv2.dilate(L,np.ones((5,5),'uint8'))==L)&(L>floor+1.8))
 for i in np.argsort(-L[yy,xx])[:180]:
  y,x=int(yy[i]),int(xx[i]);u=x-cx;v0=y-cy
  if (v0<0 or (v0==0 and u<0)) or np.hypot(v0,u)<4 or not(1<=y<shape[0]-1 and 1<=x<shape[1]-1):continue
  f=(u+offset(*L[y,x-1:x+2]))*W/w/shape[1];b=(v0+offset(*L[y-1:y+2,x]))*H/h/shape[0]
  if np.hypot(f,b)<1/(min(h,w)*.40):continue
  peaks.append([float(f),float(b),float(L[y,x]-floor)])
  if len(peaks)==24:break
 diag=dict(scale=[W/w,H/h],fft_shape=[int(a) for a in shape],min_pitch=4/sc,peaks=peaks,spectrum=thumb(L))
 del F,L
 if pad==1:return diag,None
 # Linear autocorrelation over the actual search domain. Zero pad at least the max lag.
 def corr(a):return fft.irfft2(abs(fft.rfft2(a,shape))**2,shape)
 ac=corr(v)/np.maximum(corr(mask),.15*H*W);ac/=max(ac[0,0],1e-7)
 def value(t):
  u,b=np.rint(t*[W/w,H/h]).astype(int)
  return float(ac[b,u])
 return diag,value

def periods(peaks,minp,maxp):
 out=[]
 for i,p in enumerate(peaks[:11]):
  for q in peaks[:i]:
   G=np.array([p[:2],q[:2]])
   if np.linalg.cond(G)>4:continue
   a,b=np.linalg.inv(G).T
   for v in (a,b,a+b,a-b):
    for k in (.5,1,2):
     d=k*v
     if minp<norm(d)<maxp:out.append(d)
 return out
def find_basis(P,R,shape,spec,ac,mode,clicks):
 h,w=shape;T=cKDTree(P);idx=np.linspace(0,len(P)-1,min(320,len(P)),dtype=int)
 D,J=T.query(P[idx],min(16,len(P)));r0=float(np.median(R))
 nn=float(np.median(D[:,1]));low=max(6,nn*.76);hi=min(.38*min(h,w),nn*2.55)
 V=(P[J[:,1:]]-P[idx,None]).reshape(-1,2)
 if mode=='U2':
  B=(clicks[1:3]-clicks[0]).T;hi=1.25*max(norm(B,axis=0));low=.7*min(norm(B,axis=0))
 # robust modes of displacement votes
 step=max(1,nn*.09);hist=Counter(map(tuple,np.rint(V/step).astype(int)))
 arr=[]
 for v,count in hist.most_common(40):
  q=np.asarray(v)*step
  if low<norm(q)<hi:
   arr.append((np.median(V[norm(V-q,axis=1)<step*.96],axis=0),'spatial'))
 if spec:arr.extend((v,'FFT') for v in periods(spec['peaks'],low,hi))
 if mode=='U2':arr.extend((v,'click') for v in B.T)
 if not arr:return None,[]
 keep={};r_tol=max(.7,r0*.225)
 for v,kind in arr:
  if v[np.argmax(abs(v))]<0:v=-v
  k=tuple(np.rint(v/(step*.47)).astype(int))
  if k in keep:continue
  keep[k]=(v,kind)
 candidates=[]
 for v,kind in keep.values():
  # Same-scale neighbours prevent the half-period of alternating sizes from prevailing.
  e,j=T.query(P[idx]+v);ok=e<.19*nn
  if ok.sum()<max(3,.075*len(e)):continue
  same=np.minimum(1,abs(R[idx]-R[j])/r_tol)
  raw=np.maximum(0,1-(e/(.21*nn))**2)*(1-.76*same)
  support=float(raw.mean())
  auto=ac(v) if spec else 0
  strength=0
  if spec and spec['peaks']:
   p=np.array(spec['peaks'][:9]);f=p[:,:2]@v
   strength=np.average(np.cos(2*np.pi*f),weights=p[:,2]**2)
  coverage=len(set(map(tuple,(P[idx[ok]]/[w,h]*3).astype(int))))/9
  score=support+.09*coverage-.048*norm(v)/nn+(.22*auto+.115*strength if spec else 0)
  candidates.append((score,v,kind,support,auto,coverage))
 candidates.sort(key=lambda q:-q[0]);uniq=[]
 for c in candidates:
  if any(min(norm(c[1]-v[1]),norm(c[1]+v[1]))<.21*nn for v in uniq):continue
  uniq.append(c)
  if len(uniq)>=12:break
 ranked=[]
 for i,c in enumerate(uniq):
  for b in uniq[:i]:
   a,d=c[1].copy(),b[1].copy()
   if abs(unit(a)@unit(d))>.68:continue
   if mode=='U2':
    if abs(unit(d)@unit(B[:,0]))>abs(unit(a)@unit(B[:,0])):a,d=d,a
    if a@B[:,0]<0:a=-a
    if d@B[:,1]<0:d=-d
    if max(norm(np.array([a,d])-B.T,axis=1))>.23*max(norm(B,axis=0)):continue
   else:
    if abs(unit(d)[0])>abs(unit(a)[0]):a,d=d,a
    if a[0]<0:a=-a
    if d[1]<0:d=-d
   A=np.column_stack((a,d))
   if np.linalg.det(A)<25 or np.linalg.cond(A)>3:continue
   density=abs(np.linalg.det(A))/nn**2
   val=c[0]+b[0]-.14*abs(unit(a)@unit(d))-.08*abs(np.log(norm(a)/norm(d)))-.08*max(0,density-3)
   ranked.append(dict(A=A,score=float(val),support=[c[3],b[3]],acf=[c[4],b[4]],spread=[c[5],b[5]],source=[c[2],b[2]]))
 ranked.sort(key=lambda a:-a['score'])
 if not ranked:return None,[]
 return ranked[0]['A'],ranked[:6]

def phases(P,A,cfg,clicks):
 if cfg['mode']=='U1':
  t=cfg['template'];return np.array(t['origin'],float),np.array(t['offsets'],float)
 if cfg['mode']=='U2':return clicks[0],np.vstack(([0.,0.],clicks[3:]-clicks[0]))
 # RANSAC over translation hypotheses in the quotient cell.
 S=P[::max(1,len(P)//3000)]
 base=np.median(P,axis=0);phase=((S-base)@np.linalg.inv(A).T)%1
 free=np.ones(len(S),bool);offsets=[]
 for i in range(4):
  if free.sum()<max(4,.11*len(S)):break
  q=phase[free];T=cKDTree(np.minimum(q,1-1e-12),boxsize=1.)
  probes=q[::max(1,len(q)//100)]
  pick=probes[np.argmax(T.query_ball_point(probes,.132,return_length=True))]
  err=(phase-pick+.5)%1-.5;inlier=(norm(err,axis=1)<.155)&free
  if inlier.sum()<max(4,.09*len(S)):break
  d=(pick+np.median(err[inlier],axis=0)+.5)%1-.5
  offsets.append(A@d);free&=norm((phase-d+.5)%1-.5,axis=1)>.255
 if not offsets:return None,None
 return base+offsets[0],np.array(offsets)-offsets[0]
def refine(P,A,o,ds,loops=5):
 for step in range(loops):
  d=P[:,None]-o-ds;ij=np.rint(d@np.linalg.inv(A).T)
  e=norm(d-ij@A.T,axis=2);k=e.argmin(1);i=np.arange(len(P));e=e[i,k];scale=min(norm(A,axis=0))
  good=e<.224*scale
  X=np.c_[ij[i,k],np.eye(len(ds))[k]]
  weight=(good*np.minimum(1,.048*scale/(e+.001)))[:,None]
  beta,_,rank,_=np.linalg.lstsq(X*weight,P*weight,rcond=None)
  if rank<X.shape[1] or np.linalg.cond(beta[:2])>4:break
  A=beta[:2].T;o=beta[2];ds=beta[2:]-o
 return A,o,ds

def spectral_refine(A,peaks):
 # Identify observed reciprocal indices; prefer a well-conditioned primitive pair.
 best=None
 for i,(x,y,s) in enumerate(peaks[:10]):
  for u,v,w in peaks[:i]:
   G=np.array([[x,y],[u,v]])
   M=G@A;N=np.rint(M);e=abs(M-N).max()
   if e>.115 or abs(np.linalg.det(N))<.9 or np.linalg.cond(G)>3:continue
   score=s+w-3*e-.5*abs(np.linalg.det(N))-.3*np.linalg.cond(G)
   if best is None or score>best[0]:best=(score,np.linalg.solve(G,N),G,[[x,y],[u,v]])
 return best

def displacement(z,A,G):
 # Estimate local phase relative to global Fourier carriers. Unwrap near the board centre.
 h,w=z.shape;L=min(norm(A,axis=0));step=max(2,int(L*.92));H,W=int(np.ceil(h/step)),int(np.ceil(w/step))
 y,x=np.ogrid[:h,:w];out=[];quality=[]
 for u,v in G:
  phase=np.float32(-2*np.pi)*(x.astype('f')*np.float32(u)+y.astype('f')*np.float32(v))
  def smooth(a):
   b=cv2.resize(a,(W,H),interpolation=cv2.INTER_AREA)
   return gauss(b,1.62)
  C=smooth(z*np.cos(phase));S=smooth(z*np.sin(phase))
  q=np.hypot(C,S);quality.append(q/(np.median(q)+1e-6))
  p=np.arctan2(S,C);mid=H//2
  # Integrate along the centre line first; each column inherits a common phase.
  a=np.unwrap(p,axis=0);a+=np.unwrap(p[mid],axis=0)-a[mid]
  out.append((a-np.median(a))/(-2*np.pi))
 raw=np.stack(out,-1)@np.linalg.inv(G).T
 reliability=np.minimum(*quality);d=norm(raw,axis=2)
 ok=(reliability>.22)&(d<.85*L)
 bounded=raw*np.minimum(1,.64*L/np.maximum(d,.01))[:,:,None]
 return bounded.astype('f'),ok.astype('f')
def interpolate(arr,P,shape):
 h,w=shape;H,W=arr.shape[:2]
 uv=np.float32((P+.5)*[W/w,H/h]-.5)
 return cv2.remap(arr,uv.reshape(-1,1,2),None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE).reshape(len(P),-1)

def localfft(z,A,windows=(8,16,32)):
 h,w=z.shape;L=np.mean(norm(A,axis=0));freq=np.linalg.inv(A)
 records=[];sizes=sorted(set(min(min(h,w),max(40,round(k*L))) for k in windows))
 for n in sizes:
  # 50 percent overlap, no independent origin or numbering.
  def starts(m):
   return np.unique(np.rint(np.linspace(0,m-n,1+int(np.ceil((m-n)/(n*.5))))).astype(int))
  work=min(256,n);size=work*2;win=np.float32(np.outer(np.hanning(work),np.hanning(work)))
  for y in starts(h):
   for x in starts(w):
    a=cv2.resize(z[y:y+n,x:x+n],(work,work),interpolation=cv2.INTER_AREA)
    M=np.abs(fft.fftshift(fft.fft2((a-a.mean())*win,(size,size))))
    pair=[];sn=[];r=max(2,round(.14*n/L*2))
    for f in freq:
     i,j=np.rint(f*n*2).astype(int)+work
     y0,x0=j-r,i-r;patch=M[y0:j+r+1,x0:i+r+1]
     if not patch.size:continue
     b,c=np.unravel_index(patch.argmax(),patch.shape);u,v=c+x0,b+y0
     if min(u,v)<1 or max(u,v)>=size-1:continue
     block=M[v-1:v+2,u-1:u+2];ay,ax=ndi.center_of_mass(block**2)
     pair.append([(u+ax-1-work)/(2*n),(v+ay-1-work)/(2*n)])
     sn.append(float(M[v,u]/max(1.,np.mean(M))))
    if len(pair)!=2 or np.linalg.cond(pair)>4:continue
    B=np.linalg.inv(pair);dev=norm(B-A)/norm(A)
    records.append(dict(x=int(x+n//2),y=int(y+n//2),size=int(n),pitch=float(norm(B[:,0])),angle=angle(B[:,0]),deviation=float(dev),strength=min(sn),quality=float(min(1,min(sn)/14)*np.exp(-35*dev**2))))
 return records

def grid_points(A,o,ds,shape,template):
 h,w=shape
 low,high=np.min, np.max
 corners=(np.array([[0,0],[w,0],[0,h],[w,h]])-o)@np.linalg.inv(A).T
 lo=np.floor(low(corners,0)).astype(int)-3;hi=np.ceil(high(corners,0)).astype(int)+3
 if np.prod(hi-lo)*len(ds)>160000:raise ValueError('Excessive lattice density')
 j,i,k=np.mgrid[lo[1]:hi[1],lo[0]:hi[0],:len(ds)]
 rows=np.stack([j,i,k],axis=-1).reshape(-1,3);Q=o+rows[:,[1,0]]@A.T+ds[rows[:,2]]
 keep=(Q[:,0]>=0)&(Q[:,1]>=0)&(Q[:,0]<w)&(Q[:,1]<h)
 return rows[keep],Q[keep]

def associate(Q,P,r,R,sep):
 # With a cap below 0.5 times the smallest adjacent distance, feasible disks
 # are disjoint. Resolve local alternatives by distance and log-scale difference.
 dist,ids=cKDTree(P).query(Q,3);cost=dist/sep[:,None]+.078*abs(np.log(R[ids]/r[:,None]))
 best=np.argmin(cost,axis=1);idx=np.arange(len(Q));obs=ids[idx,best];ok=cost[idx,best]<.36
 obs[~ok]=-1
 if len(np.unique(obs[ok]))!=ok.sum():
  raise RuntimeError('Non-disjoint assignment')
 return obs

def supports(Q,K,P,obs,L,dual):
 # Exclude the target and all unassigned duplicates. Predictions never enter the tree.
 n=len(Q);nrole=K.max()+1
 good=(obs>=0)&(norm(P[obs]-Q,axis=1)<.175*L)
 pred=np.zeros((n,nrole,2),'f');hits=np.zeros((n,nrole),'i');summary=[]
 for k in range(nrole):
  ids=np.where(good&(K==k))[0]
  if len(ids)<3:continue
  d,j=cKDTree(Q[ids]).query(Q,k=min(9,len(ids)))
  sel=ids[j];keep=(d>.001)&(d<2.85*L)
  residual=P[obs[sel]]-Q[sel]
  weight=keep/(1+(d/L)**2)
  hits[:,k]=keep.sum(1)
  pred[:,k]=(residual*weight[:,:,None]).sum(1)/np.maximum(.01,weight.sum(1)[:,None])
  # Independent held-site and opposite-basis local translation predictions.
  for l in range(nrole):
   if not dual and k!=l:continue
   val=good&(K==l)&(hits[:,k]>=3)
   err=norm(Q[val]+pred[val,k]-P[obs[val]],axis=1)
   summary.append(dict(source=int(k),target=int(l),anchors=len(ids),span=np.ptp(Q[ids],axis=0).tolist(),n=len(err),p50_p95=np.percentile(err,[50,95]).tolist() if len(err) else None))
 ready=hits>=3;den=np.maximum(ready.sum(1),1)
 combined=(pred*ready[:,:,None]).sum(1)/den[:,None]
 diff=norm(pred-combined[:,None,:],axis=2);diff[~ready]=0
 if not dual:combined=pred[np.arange(n),K]
 return combined,hits,diff.max(1)*2,summary

def verify(g,Q,r,obs,P,mask,cfg,sep,usable):
 # Batched normalized LoG per radius group and raw-gray radial arc search.
 # The isolated patch halo is independent of core order and tile size.
 h,w=g.shape;n=len(Q);step=int(cfg['tile']);pad=max(int(cfg['halo']),int(np.ceil(max(r)*6+6)))
 if not 32<=step<=8192 or pad>1024:raise ValueError('Invalid tile geometry')
 theta=np.arange(32)*np.pi/16;direction=np.float32(np.stack([np.cos(theta),np.sin(theta)],1))
 radial=np.linspace(.5,1.43,23,dtype='f')
 keys=np.floor(Q/step).astype(int);keys=keys[:,1]*((w+step-1)//step)+keys[:,0]
 order=np.unique(keys);order=order[::-1] if cfg.get('reverse') else order
 centre=P[obs].copy();centre[obs<0]=Q[obs<0];seen=obs>=0
 area=np.full(n,np.nan);cov=np.zeros(n);strength=np.zeros(n);contour=[[] for _ in range(n)]
 fieldstrength=np.zeros(n);conflict=np.zeros(n,bool);log_calls=0;ncalls=0
 for key in order:
  ids=np.where((keys==key)&usable)[0]
  if not len(ids):continue
  tx,ty=np.floor(Q[ids[0]]/step).astype(int)*step
  x0=max(0,tx-pad);y0=max(0,ty-pad);start=np.array([x0,y0])
  a=g[y0:ty+step+pad,x0:tx+step+pad]
  if cfg['log']:
   low=ids[(obs[ids]<0)|(norm(P[obs[ids]]-Q[ids],axis=1)>.16*sep[ids])|(ids%37==0)]
   for rad in np.unique(np.round(r[low])):
    group=low[np.round(r[low])==rad]
    if not len(group):continue
    # Gaussian derivative, second-order symmetric finite differences on the blurred image.
    best=None
    for sigma in np.maximum(1.,rad*np.array([.46,.70710678,.95])):
     f=-sigma**2*cv2.Laplacian(gauss(a,sigma),cv2.CV_32F,ksize=1,borderType=cv2.BORDER_REFLECT)
     best=f if best is None else np.maximum(best,f)
     log_calls+=1
    span=max(1,int(.6*rad));yy,xx=np.mgrid[-span:span+1,-span:span+1]
    probes=np.rint(Q[group]-start).astype(int)[:,None,:]+np.stack([xx.ravel(),yy.ravel()],axis=1)
    vals=best[np.clip(probes[:,:,1],0,len(a)-1),np.clip(probes[:,:,0],0,a.shape[1]-1)]
    pick=vals.argmax(1);v=vals[np.arange(len(pick)),pick]
    peak=probes[np.arange(len(pick)),pick]+start
    fieldstrength[group]=v;recover=(obs[group]<0)&(v>4.4)&(norm(peak-Q[group],axis=1)<.34*sep[group])
    centre[group[recover]]=peak[recover];seen[group[recover]]=True
  for block in np.array_split(ids[seen[ids]],max(1,int(np.ceil(len(ids)/384)))):
   if not len(block):continue
   ncalls+=1
   center=centre[block];radius=r[block].astype('f')
   # Keep the common pixel-centre origin. Each tile reads its own sample batches
   # directly from the immutable full-size buffer without rounding or resampling.
   xy=np.float32(center[:,None,None,:]+direction[None,:,None]*radius[:,None,None,None]*radial[None,None,:,None])
   profiles=cv2.remap(g,xy.reshape(-1,len(radial),2),None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT).reshape(len(block),len(theta),-1)
   gradients=(profiles[:,:,:-4]-profiles[:,:,4:])
   pick=gradients.argmax(2);mx=gradients.max(2);edge=radial[pick+2]*radius[:,None]
   contrast=np.median(profiles[:,:,:3]-profiles[:,:,-3:],axis=2)
   good=(mx>np.maximum(2.0,.20*np.median(mx,axis=1,keepdims=True)))&(contrast>1.3)
   coords=center[:,None,:]+direction*edge[:,:,None]
   cover=good.mean(1);cov[block]=cover;strength[block]=np.median(mx,axis=1)
   valid=(cover>=.94)&(np.std(edge,axis=1)<radius*.22)&(strength[block]>=3.2)
   ar=(edge*np.roll(edge,1,axis=1)).sum(1)*(.5*np.sin(2*np.pi/len(theta)))
   area[block[valid]]=ar[valid]
   for j,i in enumerate(block):
    if valid[j]:contour[i]=np.round(coords[j],3).tolist()
    elif cover[j]>.32:contour[i]=[pt if ok else None for pt,ok in zip(np.round(coords[j],3).tolist(),good[j])]
   # Visible open arcs provide observations without manufacturing a closed polygon.
   weak=(obs[block]<0)&~valid&((cover<.70)|(strength[block]<6));seen[block[weak]]=False
 # Independent marks too close to share visible contours are flagged, not fused.
 ii=np.where(np.isfinite(area))[0]
 if len(ii)>1:
  d,j=cKDTree(centre[ii]).query(centre[ii],2)
  overlap=d[:,1]<.86*(np.sqrt(area[ii]/np.pi)+np.sqrt(area[ii[j[:,1]]]/np.pi))
  conflict[ii[overlap]]=True
 return centre,seen,area,cov,contour,fieldstrength,conflict,dict(LoG=log_calls,contour_batches=ncalls,tiles=len(order),halo=pad)

def suppress_texture(g,z,spec):
 # Reject smooth metal-only backgrounds; for mixed texture remove a fitted sinusoidal
 # pair for detection only. Never modify source measurements or output evidence.
 if len(spec['peaks'])<2:return 0,None
 h,w=g.shape;ss=max(1,int(np.ceil(max(h,w)/384)))
 a=z[::ss,::ss];a=a-a.mean();y,x=np.ogrid[:h:ss,:w:ss]
 energies=[];waves=[]
 for u,v,_ in spec['peaks'][:8]:
  f=(2*np.pi*(x.astype('f')*u+y.astype('f')*v))
  co,si=np.cos(f),np.sin(f)
  energy=float(2*(np.mean(co*a)**2+np.mean(si*a)**2)/(a.var()+1e-6))
  energies.append(energy);waves.append([u,v])
 indices=np.argsort(-np.array(energies))[:2];power=sum(energies[i] for i in indices)
 if power<.72 or ss>1:return power,None
 design=[];yy,xx=np.ogrid[:h,:w]
 for i in indices:
  u,v=waves[i];f=2*np.pi*(xx*u+yy*v)
  design.extend([np.cos(f).ravel(),np.sin(f).ravel()])
 B=np.stack(design,1);b=(g-gauss(g,10)).ravel()
 beta=np.linalg.lstsq(B,b,rcond=None)[0]
 return power,(g-(B@beta).reshape(g.shape)).astype('f')
def analyze(rgb,cfg=None):
 start=tmark=time.perf_counter();timing={}
 def stamp(name):
  nonlocal tmark
  now=time.perf_counter();timing[name]=now-tmark;tmark=now
 cfg=dict(dict(mode='U0',fft=True,cross=True,local=True,wave=False,log=True,tile=344,halo=32,direction='camera',dark=False,board='relative',reverse=False),**(cfg or {}))
 mode=cfg['mode'];temp=cfg.get('template') if mode=='U1' else {}
 clicks=np.array(cfg.get('anchors',[]) if mode=='U2' else [],float)
 if mode not in ('U0','U1','U2'):raise ValueError('Mode')
 if mode=='U0':
  for key in ['template','anchors','radii','disabled','pitch']:cfg.pop(key,None)
 if mode=='U2' and (clicks.ndim!=2 or clicks.shape[0]<3 or clicks.shape[1]!=2 or not np.all(np.isfinite(clicks))):raise ValueError('Require origin + two neighbours')
 if mode=='U1' and (not temp or temp.get('unit','px')!='px'):raise ValueError('Provide rectified pixel template')
 h,w=rgb.shape[:2];shape=(h,w)
 g,z,masks=prepare(rgb,cfg['dark'],cfg['wave']);bad=masks['saturation']|masks['glare']
 stamp('prepare')
 diag=dict(background=thumb(z),mask=maskthumb(bad|masks['blur']),masks={k:maskthumb(v) for k,v in masks.items()})
 out=dict(schema_version='imprint.board.2.8',algorithm=VERSION,image_id=hashlib.sha256(rgb.tobytes()).hexdigest(),config=cfg,shape=[h,w],diagnostics=diag,groups=[],grid=None,sites=[],windows=[],reason='',scores=[],timing=timing,unit='px',flow=None,calibration=None,calls=dict(fft=0,wave=int(cfg['wave']),local=0,cross=0,LoG=0),unmatched=[])
 spec=ac=None
 if cfg['fft']:
  spec,ac=spectrum(z,~bad,1024,1.5);out['calls']['fft']+=1
  if max(h,w)>1024:
   other,_=spectrum(z,~bad,max(h,w),1);out['calls']['fft']+=1
   a=np.array(spec['peaks']);b=np.array(other['peaks'])
   if len(a) and len(b):
    D=cKDTree(np.vstack([b[:,:2],-b[:,:2]])).query(a[:6,:2])[0];spec['fullscale_drift']=float(np.median(D))
    if np.median(D)>.0018 or norm(a[0,:2])>1/spec['min_pitch']:
     spec,ac=spectrum(z,~bad,max(h,w),1.4);out['calls']['fft']+=1
   spec['native_peaks']=other['peaks'][:10]
  diag.update(spec)
 detection=g;power=0
 if spec and cfg.get("texture",True):
  power,clean=suppress_texture(g,z,spec);diag['harmonic_share']=power
  if clean is not None:
   DC=clean-gauss(clean,9)
   if np.percentile(abs(DC),97)>11:
    detection=clean;z=DC/(np.sqrt(np.maximum(cvmean(DC*DC,23),0))+4);z[bad]=0
    z[bad]=0;diag['pre_suppression_peaks']=spec['peaks']
    spec,ac=spectrum(z,~bad,1024,1.5);out['calls']['fft']+=1;diag.update(spec);diag['background']=thumb(z)
 stamp('fft')
 obs,polys,edges,binary=detect(detection,z)
 P,R=obs[:,:2],obs[:,2];out['candidate_count']=len(P)
 stamp('candidates')
 def finish(reason,used=None):
  out['reason']=reason
  used=set() if used is None else used
  out['unmatched']=[dict(id=i,xy=p.tolist(),r=float(R[i]),status='UNMATCHED_OBSERVATION') for i,p in enumerate(P) if i not in used]
  out['seconds']=time.perf_counter()-start
  return out
 if power>.965 or (detection is not g and len(edges) and np.median(edges)<8):return finish('PERIODIC_BACKGROUND')
 if len(P)<8:return finish('FEW_OBSERVATIONS')
 A,scores=find_basis(P,R,shape,spec,ac,mode,clicks)
 for s in scores:s['A']=s['A'].tolist()
 out['scores']=scores
 diag['score_gap']=scores[0]['score']-scores[1]['score'] if len(scores)>1 else None
 if mode=='U0' and len(scores)>1 and diag['score_gap']<.012:
  ratio=abs(np.linalg.det(A)/np.linalg.det(scores[1]['A']))
  if ratio<.8 or ratio>1.25:return finish('DENSITY_AMBIGUITY')
 if mode=='U1':
  A=np.array(temp['A'],float)
  if A.shape!=(2,2) or np.linalg.cond(A)>5 or min(norm(A,axis=0))<6:raise ValueError('Template basis')
 elif A is None or min(scores[0]['support'])<.104:return finish('WEAK_2D_CONSENSUS')
 if mode=='U0' and np.std(edges)/np.mean(edges)<.055 and np.std(R)/np.mean(R)<.14:return finish('SMOOTH_PERIODIC_TEXTURE')
 s=spectral_refine(A,spec['peaks']) if spec else None
 if s is not None:
  if mode!='U1':A=s[1]
  diag['selected']=s[3]
  diag['rejected']=[a for a in spec['peaks'] if a[:2] not in s[3]]
  diag['selection_rule']='primitive reciprocal pair, bounded index error and condition number'
 pp=P;field=None
 if s is not None and mode=='U0' and min(h,w)>22*max(norm(A,axis=0)):
  field,quality=displacement(z,A,s[2]);pp=P-interpolate(field,P,shape)
 o,ds=phases(pp,A,cfg,clicks)
 if o is None:return finish('PHASE_AMBIGUITY')
 if mode!='U1':A,o,ds=refine(pp,A,o,ds)
 rows,Q=grid_points(A,o,ds,shape,temp)
 if len(rows)<7:return finish('INSUFFICIENT_GRID')
 if field is not None:
  correction=interpolate(field,Q,shape);trusted=(interpolate(quality,Q,shape)[:,0]>.55)
  Q+=correction
 else:trusted=np.ones(len(Q),bool)
 L=float(min(norm(A,axis=0)));K=rows[:,2]
 sep=cKDTree(Q).query(Q,2)[0][:,1]
 if np.median(sep)<4:return finish('DEGENERATE_OFFSETS')
 D,J=cKDTree(P).query(Q)
 radii=[]
 for k in range(len(ds)):
  good=R[J[(D<sep*.29)&(K==k)]]
  radii.append(float(np.median(good)) if len(good)>=3 else float(np.median(R)))
 r=np.asarray(radii)[K]
 initial=associate(Q,P,r,R,sep)
 if mode=='U0' and power>.72 and len(ds)==1:return finish('AMBIGUOUS_METAL')
 if mode=='U0' and (initial>=0).sum()<max(6,.22*len(Q)):return finish('POOR_COVERAGE')
 stamp('fit')
 windows=localfft(z,A) if cfg['local'] else []
 out['windows']=windows;out['calls']['local']=len(windows)
 stamp('local')
 delta,hits,dispute,summary=supports(Q,K,P,initial,L,cfg['cross'])
 support=(hits>=3).sum(1);valid=(support>0) if cfg["cross"] else (hits[np.arange(len(K)),K]>=3)
 if cfg['cross']:
  out['calls']['cross']=len(summary)
  valid&=(dispute<.16*L)
 if windows:
  q=np.array([w0['quality'] for w0 in windows]);inds=cKDTree([[w0['x'],w0['y']] for w0 in windows]).query(Q)[1];local_ok=q[inds]>.29
  Q+=np.where(local_ok[:,None],delta*np.minimum(1,.078*L/np.maximum(.001,norm(delta,axis=1)))[:,None],0)
 else:local_ok=np.ones(len(Q),bool)
 sep=cKDTree(Q).query(Q,2)[0][:,1]
 assignment=associate(Q,P,r,R,sep);out['crosscheck']=summary
 out['grid']=dict(A=A.tolist(),origin=o.tolist(),offsets=ds.tolist(),pitch_px=norm(A,axis=0).tolist(),angle=float(np.degrees(np.arccos(unit(A[:,0])@unit(A[:,1])))),direction=[angle(v) for v in A.T],relative=mode!='U1',radii=radii)
 if field is not None:out['grid']['phase_field']=np.round(field,4).tolist()
 stamp('assign')
 x,y=np.rint(Q).astype(int).T;x=x.clip(0,w-1);y=y.clip(0,h-1)
 crop=np.minimum.reduce([Q[:,0],Q[:,1],w-1-Q[:,0],h-1-Q[:,1]])<np.maximum(9,r*1.52)
 disabled=set(tuple(p) for p in temp.get('disabled',[]));bounds=temp.get('range')
 skip=np.array([tuple(row) in disabled or bool(bounds and not(bounds[0]<=row[0]<=bounds[1] and bounds[2]<=row[1]<=bounds[3])) for row in rows])
 covered=bad[y,x]|masks['blur'][y,x]
 usable=~(skip|covered|crop)
 center,seen,area,cov,arcs,logv,overlap,calls=verify(g,Q,r,assignment,P,bad,cfg,sep,usable)
 out['calls'].update(calls);stamp('LoG_contours')
 board=str(temp.get('board',cfg['board']));rolelist=(temp.get('roles',[]) if mode=='U1' else ['Jet','Drain'] if mode=='U2' else ['A','B','C','D'])
 points=[];used=set();residual=np.zeros((h,w),'uint8')
 # Local evidence independent of the lattice image.
 bright=cv2.dilate(g,np.ones((7,7),'uint8'))[y,x]-cvmean(g,15)[y,x]
 near_edge=np.minimum.reduce([x,y,w-1-x,h-1-y])<1.23*L
 background=cvmean(g,15)
 sigma0=np.sqrt(np.maximum(0,cvmean((g-background)**2,15)))[y,x]
 flat_context=cvmean((np.abs(g-background)>13).astype('f'),max(15,int(3*L)))[y,x]
 darkline=cv2.dilate(masks['ink'].astype('uint8'),np.ones((7,7),'uint8'))[y,x]
 row_jump=np.zeros(len(rows),bool)
 # Repeated, coherent unpaired shifts in one line are held for re-registration.
 DD,JJ=cKDTree(P).query(Q)
 for j0 in np.unique(rows[:,0]):
  line=rows[:,0]==j0
  shift=line&(DD>.33*sep)&(DD<.66*sep)
  if shift.sum()>=max(4,.55*line.sum()) and norm(np.median(P[JJ[shift]]-Q[shift],axis=0))>.20*L:row_jump[line]=True
 for t,(j,i,k) in enumerate(rows.tolist()):
  role=rolelist[k] if k<len(rolelist) else 'Unknown'
  e=float(norm(center[t]-Q[t])) if seen[t] else None
  recovered=bool(assignment[t]<0 and seen[t]);oid=int(assignment[t]) if assignment[t]>=0 else None
  measured=None
  if skip[t]:st,why='EXCLUDED','DESIGN'
  elif crop[t]:st,why='UNDETERMINED','CROP'
  elif covered[t]:st,why='UNDETERMINED','GLARE_OR_BLUR'
  elif row_jump[t]:st,why='UNDETERMINED','ROW_SHIFT'
  elif not valid[t] or not trusted[t]:st,why='UNDETERMINED','CROSS_OR_SUPPORT'
  elif overlap[t]:st,why='UNDETERMINED','OVERLAP'
  elif not seen[t]:
   if mode=='U0' and near_edge[t] and (np.sum(hits[t])<7 or support[t]<min(2,len(ds)) or abs(logv[t])>2.5):st,why='UNDETERMINED','UNSUPPORTED_EDGE'
   elif mode=='U0' and (sigma0[t]>6.5 or (flat_context[t]<.045 and sigma0[t]<1.1)):st,why='UNDETERMINED','LOW_VISIBILITY'
   elif darkline[t] or logv[t]>5 or bright[t]>16 or cov[t]>.25 or not cfg['log'] or (not local_ok[t] and np.sum(hits[t])<5):st,why='UNDETERMINED','CONFLICT_OR_NO_REVIEW'
   elif len(ds)>1 and cfg['cross'] and support[t]<2:st,why='UNDETERMINED','ONE_SIDED'
   else:st,why='SUSPECTED_MISSING','CLEAR_NO_TRACE'
  elif not np.isfinite(area[t]):st,why='UNDETERMINED','PARTIAL_ARC'
  else:
   measured=float(area[t])
   if e>.20*sep[t] or abs(np.sqrt(measured/np.pi)/r[t]-1)>.29:st,why='ABNORMAL','SHAPE_OR_SHIFT'
   else:st,why='NORMAL','LoG' if recovered else 'OBSERVED'
  if oid is not None and not skip[t]:used.add(oid)
  if e is not None:cv2.circle(residual,(int(x[t]),int(y[t])),max(1,int(r[t])),int(min(255,255*e/(.35*sep[t]))),-1)
  points.append(dict(site_id=f'{board}/{cfg["direction"]}/{j}:{i}:{k}',row=j,col=i,basis_id=k,role=role,theory=Q[t].tolist(),observed=center[t].tolist() if seen[t] and not skip[t] else None,observation_id=oid if not skip[t] else None,contour=arcs[t],area=measured,diameter=float(2*np.sqrt(measured/np.pi)) if measured else None,status=st,reason=why,radius=float(r[t]),error=e,pitch_error=e/L if e is not None else None,recovered=recovered,manual=None,flow=None,coverage=float(cov[t]),support=hits[t].tolist(),disagreement=float(dispute[t]),log_response=float(logv[t]),uncertain=bool(not local_ok[t] or not trusted[t])))
 out['sites']=points;diag['residual']=thumb(residual)
 for k in range(len(ds)):
  part=[p for p in points if p['basis_id']==k and p['status']!='EXCLUDED']
  if part:out['groups'].append(dict(role=part[0]['role'],n=len(part),observed=sum(a['observed'] is not None for a in part),measurable=sum(a['area'] is not None for a in part),counts=dict(Counter(a['status'] for a in part))))
 stamp('summarize')
 return finish('OK',used)
