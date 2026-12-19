import numpy as np,csv,scipy.ndimage as nd
from scipy.spatial import cKDTree
from scipy.optimize import least_squares
from scipy.sparse.csgraph import connected_components
from scipy.sparse import coo_matrix
from PIL import Image,ImageDraw
def poly(q):
 x,y=q.T
 return np.array([1+x*0,x,y,x*x,x*y,y*y]).T
def model(q,P):
 X=poly(q)
 M=np.array([least_squares(lambda b:X@b-t,np.linalg.lstsq(X,t,rcond=None)[0],loss='soft_l1').x for t in P.T]).T
 return lambda a:poly(a)@M
U=np.array([[1,0],[0,1],[-1,1],[-1,0],[0,-1],[1,-1]])
def test(q,P,first,wave,mask):
 xy=model(q,P)
 Q=np.mgrid[-512:513,-512:513].reshape(2,-1).T
 T=xy(Q)
 margin=nd.distance_transform_edt(mask)
 def sample(im,t):return nd.map_coordinates(im,t.T[::-1],order=1,mode='constant')
 valid=sample(margin,T)>16
 Q=Q[valid];T=T[valid]
 # 单一理论位置仅允许一个原候选，在0.35个周期内关联
 dist,i=cKDTree(T).query(first)
 direct=np.zeros(len(Q),bool);direct[i[dist<8.24]]=True
 lookup={tuple(r):k for k,r in enumerate(Q)}
 pair=np.array([(k,lookup[tuple(r+u)]) for k,r in enumerate(Q) if not direct[k] for u in U[:3] if tuple(r+u) in lookup and not direct[lookup[tuple(r+u)]]],int).reshape(-1,2)
 nc,lab=connected_components(coo_matrix((np.ones(len(pair)),(pair[:,0],pair[:,1])),shape=(len(Q),)*2),directed=False)
 size=np.bincount(lab)[lab];trigger=(size>=3)&~direct
 # 仅对连续缺口解除主窗口相位门槛；保留双向重复性与基元错位检验
 near=cKDTree(P).query(T)[0]
 # 3对方向的局部相关系数，在预测平移附近找最大值
 delta=np.stack([xy(Q+u)-T for u in U],1)
 y,x=np.mgrid[-11:12:2,-11:12:2];off=np.c_[x.ravel(),y.ravel()]
 def patch(pts):
  t=pts[:,None,:]+off
  a=sample(wave,t.reshape(-1,2)).reshape(len(pts),-1)
  a=a-a.mean(1,keepdims=True)
  return a/(np.linalg.norm(a,axis=1,keepdims=True)+1e-8)
 score=np.full((len(Q),6),np.nan)
 j=np.where(trigger)[0];A=patch(T[j])
 for k in range(6):
  center=T[j]+delta[j,k]
  val=np.max([np.sum(A*patch(center+[u,v]),1) for u in (-1,0,1) for v in (-1,0,1)],0)
  score[j,k]=np.where(sample(margin,center)>16,val,np.nan)
 # 检查蜂窝排列的两种错误相位：把中心移到左右顶点。
 # 真正的中心周围六处顶点的平均波形应比任一偏移排列更一致。
 V=(delta+np.roll(delta,-1,axis=1))/3
 def symmetry(center):
  loc=center[:,None,:]+V
  y,x=np.mgrid[-5:6:2,-5:6:2];a=np.c_[x.ravel(),y.ravel()]
  z=sample(wave,(loc[:,:,None,:]+a).reshape(-1,2)).reshape(len(Q),6,-1)
  z-=z.mean(2,keepdims=True)
  z/=np.linalg.norm(z,axis=2,keepdims=True)+1e-7
  return ((z.sum(1)**2).sum(1)-6)/30
 s=symmetry(T)
 gap=s-np.maximum(symmetry(T+V[:,0]),symmetry(T+V[:,3]))
 axes=(np.maximum(np.nan_to_num(score[:,:3]),np.nan_to_num(score[:,3:]))>.38).sum(1)
 support=(score>.38).sum(1)
 passed=trigger&(axes>=2)&(support>=3)&(s>.20)&(gap>.08)&(near<23.56*7)
 return Q,T,direct,trigger,passed,score,s,gap,size,near
z=np.load('anchors.npz')
q=z['q'].astype(float);P=z['P'];first=z['first']
wave=np.load('wave.npy');mask=np.load('valid.npy')
Q,T,direct,trigger,passed,score,s,gap,size,near=test(q,P,first,wave,mask)

if len(Q)<35 or abs(Q).max()>=512 or direct.sum()<30:raise ValueError('ROI / lattice extent')
x0,y0,x1,y1=np.load('box.npy')
roi=(T[:,0]>=x0)&(T[:,0]<x1)&(T[:,1]>=y0)&(T[:,1]<y1)
with open('SecondPass.csv','w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['u','v','x','y','state','cluster_size','reference_distance','sixfold','margin','SE','NE','N','NW','SW','S','reason'])
 for i in np.where(~direct)[0]:
  reason=[]
  if not trigger[i]:reason.append('isolated')
  else:
   handles=score[i]>.38
   if handles.sum()<3 or (handles[:3]|handles[3:]).sum()<2:reason.append('period')
   if s[i]<=.20:reason.append('symmetry')
   if gap[i]<=.08:reason.append('phase_ambiguous')
   if near[i]>=23.56*7:reason.append('too_far')
  assert bool(reason)!=bool(passed[i])
  w.writerow([*Q[i],*T[i].round(2),'supported' if passed[i] else 'review',size[i],round(near[i],2),round(s[i],3),round(gap[i],3),*score[i].round(3),'|'.join(reason)])
lookup={tuple(v):i for i,v in enumerate(Q)}
N=np.array([[lookup.get(tuple(v+d),len(Q)) for d in U] for v in Q])
def audit(w,hidden=None):
 xy=model(q,P)
 V=(U+np.roll(U,-1,axis=0))/3
 # shared vertex canonical position from fractional axial coordinates
 pts=xy((Q[:,None,:]+V).reshape(-1,2)).reshape(-1,6,2)
 y,x=np.mgrid[-6:7,-6:7]
 def patches(p):
  t=p[...,None,:]+np.c_[x.ravel(),y.ravel()]
  a=nd.map_coordinates(w,np.moveaxis(t[...,::-1],-1,0),order=1)
  a-=a.mean(-1,keepdims=True)
  return a/(np.linalg.norm(a,axis=-1,keepdims=True)+1e-7)
 J=patches(pts);D=patches(T)
 def neighbor(a):return np.concatenate([a,np.zeros_like(a[:1])])[N]
 # compare each shared vertex with the same vertex direction one period away
 def dot(a,b):return (a*b).sum(-1)
 k=np.arange(6)
 v1=dot(J,neighbor(J)[np.arange(len(T))[:,None],k,k])
 v2=dot(J[:,k-1],neighbor(J)[np.arange(len(T))[:,None],k,k-1])
 dc=dot(D[:,None],neighbor(D))
 # mismatch if swapping center and same two vertices looks equally good
 cross=(dot(D[:,None],neighbor(J)[np.arange(len(T))[:,None],k,k])+dot(J,neighbor(D))+dot(D[:,None],neighbor(J)[np.arange(len(T))[:,None],k,k-1])+dot(J[:,k-1],neighbor(D)))/4
 adv=(dc+(v1+v2)/2)/2-cross
 allowed=trigger&~passed&(gap<=.08)&(s>.20)&((score>.38).sum(1)>=3)&(near<23.56*7)
 edge=(v1>.32)&(v2>.32)&(dc>.35)&(adv>.10)&(score>.38 if hidden is None else True)
 level=np.where(direct|passed,0,-1)
 if hidden is not None:
  level[hidden]=-1
  allowed=hidden.copy()
 for step in range(1,7):
  links=edge&neighbor(level>=0)
  ok=allowed&(level<0)&(links.sum(1)>=2)&((links|np.roll(links,-1,axis=1)).sum(1)>=3)
  if not ok.any():break
  level[ok]=step
 return level,edge,adv,v1,v2,dc
level,edge,adv,v1,v2,dc=audit(wave)
with open('ThirdPass.csv','w',encoding='utf-8-sig',newline='') as f:
 wr=csv.writer(f);wr.writerow(['u','v','x','y','white_box','second','third','layer','support_uv','min_edge_advantage'])
 for i in range(len(T)):
  nl=np.r_[level,-1][N[i]]
  links=edge[i]&(nl>=0)&((nl<level[i]) if level[i]>0 else True)
  wr.writerow([*Q[i],*T[i].round(2),int(roi[i]),'direct' if direct[i] else 'supported' if passed[i] else 'review','added' if level[i]>0 else 'review' if level[i]<0 else 'unchanged',level[i],';'.join('%d,%d'%tuple(Q[n]) for n in N[i,links]) if level[i]!=0 else '',float(adv[i,links].min()) if links.any() and level[i]!=0 else ''])
