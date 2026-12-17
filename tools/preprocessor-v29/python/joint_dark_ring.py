"""Photo-evidence dark-ring proposals with shared pairwise ownership planes.

Each neighbor pair has ONE separator. Both objects obey opposite sides of
that separator. This prevents independent contours claiming the same area;
it does not turn the separator into a measured manufacturing boundary.
"""
import numpy as np
from scipy.ndimage import map_coordinates,gaussian_filter1d,gaussian_filter
from scipy.spatial import cKDTree
from scipy.signal import fftconvolve

from dark_ring_trace import DarkRingTracer,circle_kernels

VERSION='joint-dark-ring-production-1.0.0'

def _base(rgb,box,radius_bank,sample_scale):
    if sample_scale==1. and radius_bank is None:
        return DarkRingTracer(rgb,box) # Exact unchanged reference photometry.
    base=DarkRingTracer.__new__(DarkRingTracer)
    base.rgb=np.asarray(rgb);base.x0,base.y0,base.x1,base.y1=box
    g=(base.rgb[:,:,1].astype(float)+base.rgb[:,:,2].astype(float))*.5
    base.g=gaussian_filter(g,.4*sample_scale)
    base.radii=(np.arange(2.8,7.01,.35)*sample_scale if radius_bank is None else np.asarray(radius_bank,float).copy())
    if (base.radii.ndim!=1 or not len(base.radii) or not np.isfinite(base.radii).all()
        or np.any(base.radii<=0) or np.any(np.diff(base.radii)<=0)):
        raise ValueError('radius_bank must be finite, positive and strictly increasing in working pixels')
    sub=base.g[base.y0:base.y1,base.x0:base.x1]
    if not sub.size:raise ValueError('Empty photo response box')
    responses=np.empty((len(base.radii),*sub.shape),np.float32)
    for index,radius in enumerate(base.radii):
        if sample_scale==1.:kernels=circle_kernels(radius)
        else:
            n=int(np.ceil(radius+3.5*sample_scale));yy,xx=np.mgrid[-n:n+1,-n:n+1];rr=np.hypot(xx,yy)
            body=np.exp(-.5*(rr/max(sample_scale,radius*.49))**4)
            ring=np.exp(-.5*((rr-radius)/(.55*sample_scale))**2)
            outside=np.exp(-.5*((rr-(radius+1.65*sample_scale))/(.6*sample_scale))**2)
            kernels=[v/v.sum() for v in (body,ring,outside)]
        inside,ring,outside=[fftconvolve(sub,k,mode='same') for k in kernels]
        ci=inside-ring;co=outside-ring
        responses[index]=np.minimum(ci,co)+.22*ci
        del inside,ring,outside,ci,co,kernels
    base.responses=responses
    return base

class JointDarkRingTracer:
    def __init__(self,rgb,box,centers,pitch,site_ids=None,gap_px=.12,*,
                 radius_bank=None,sample_scale=1.,shared_neighbors=None,shared_pairs=None,
                 shared_center_snapshot=None,shared_pitch_snapshot=None):
        self.sample_scale=float(sample_scale)
        if not np.isfinite(self.sample_scale) or self.sample_scale<=0:raise ValueError('sample_scale must be positive')
        self.base=_base(rgb,box,radius_bank,self.sample_scale)
        self.g=self.base.g
        self.centers=np.array(centers,float,copy=True)
        if self.centers.ndim!=2 or self.centers.shape[1]!=2 or not len(self.centers) or not np.isfinite(self.centers).all():raise ValueError('Finite frozen centers required')
        self.pitch=np.broadcast_to(np.asarray(pitch,float),(len(centers),)).copy()
        if not np.isfinite(self.pitch).all() or np.any(self.pitch<=0):raise ValueError('Positive local pitch required')
        self.ids=np.arange(len(centers)) if site_ids is None else np.asarray(site_ids).copy()
        if self.ids.shape!=(len(centers),):raise ValueError('One site ID per center required')
        for array in (self.centers,self.pitch,self.ids):array.setflags(write=False)
        self.gap=float(gap_px)
        if not np.isfinite(self.gap) or self.gap<0:raise ValueError('gap_px must be finite nonnegative working pixels')
        self.theta=np.arange(72)*2*np.pi/72
        self.u=np.stack([np.cos(self.theta),np.sin(self.theta)],1)
        self.phi=np.stack([np.ones(72)]+[f(k*self.theta) for k in range(1,6) for f in (np.cos,np.sin)],1)
        self.ang=np.arange(96)*2*np.pi/96
        self.u96=np.stack([np.cos(self.ang),np.sin(self.ang)],1)
        self.basis=np.stack([np.ones(96)]+[f(k*self.ang) for k in range(1,6) for f in (np.cos,np.sin)],1)
        self.reg=np.diag([0]+[.12*k*k for k in range(1,6) for _ in (0,1)])
        self.neighbors=[[] for _ in centers]
        self.pairs=[]
        if (shared_neighbors is None)!=(shared_pairs is None):raise ValueError('Provide both shared_neighbors and shared_pairs')
        if shared_neighbors is not None:
            if (shared_center_snapshot is None or shared_pitch_snapshot is None
                or not np.array_equal(np.asarray(shared_center_snapshot),self.centers)
                or not np.array_equal(np.asarray(shared_pitch_snapshot),self.pitch)):
                raise ValueError('Shared graph needs exact frozen center/pitch snapshots; rebuild after changes')
            self._reuse_shared(shared_neighbors,shared_pairs)
            self.dp_cache={}
            return
        tree=cKDTree(self.centers)
        for i,j in sorted(tree.query_pairs(float(self.pitch.max()*1.65))):
            delta=self.centers[j]-self.centers[i];d=float(np.linalg.norm(delta))
            if d>1.65*max(self.pitch[i],self.pitch[j]) or d<1e-4:continue
            n=delta/d
            t=np.linspace(.34,.66,49)
            perpendicular=np.array([-n[1],n[0]])
            pts=self.centers[i]+t[:,None]*delta
            pp=pts[:,None,:]+np.array([-1.,0.,1.])[None,:,None]*perpendicular*self.sample_scale
            vals=map_coordinates(self.g,[pp[:,:,1],pp[:,:,0]],order=1,mode='reflect').mean(1)
            vals=gaussian_filter1d(vals,1.)
            contrast=float(np.quantile(vals,.8)-np.min(vals))
            # A weak midpoint penalty resolves broad/flat troughs. Both cells
            # use this same photo-derived separator; no independent shrinking.
            scale=max(4.,contrast)
            score=vals/scale+1.6*(t-.5)**2
            k=int(score.argmin())
            if contrast<2.5:
                frac=.5;status='midpoint_weak_photo_separator'
            else:
                frac=float(t[k]);status='photo_dark_saddle_separator'
            dist=frac*d
            n.setflags(write=False)
            opposite=-n;opposite.setflags(write=False)
            self.neighbors[i].append((j,n,dist))
            self.neighbors[j].append((i,opposite,d-dist))
            self.pairs.append(dict(index_i=int(i),index_j=int(j),site_i=int(self.ids[i]),site_j=int(self.ids[j]),
                distance=d,fraction=frac,contrast=contrast,status=status))
        self.dp_cache={}

    def _reuse_shared(self,neighbors,pairs):
        if len(neighbors)!=len(self.centers):raise ValueError('Shared ownership graph must use the same center indexing')
        seen={}
        for i,row in enumerate(neighbors):
            for j,normal,dist in row:
                j=int(j);n=np.array(normal,float,copy=True);dist=float(dist)
                if (j<0 or j>=len(neighbors) or j==i or n.shape!=(2,) or not np.isfinite(n).all()
                    or abs(np.linalg.norm(n)-1)>1e-7 or not np.isfinite(dist)):
                    raise ValueError('Invalid shared ownership plane')
                if (i,j) in seen:raise ValueError('Duplicate shared neighbor')
                n.setflags(write=False);seen[i,j]=(n,dist);self.neighbors[i].append((j,n,dist))
        for (i,j),(n,dist) in seen.items():
            opposite=seen.get((j,i))
            if opposite is None or np.linalg.norm(n+opposite[0])>1e-7 or abs(dist+opposite[1]-(self.centers[j]-self.centers[i])@n)>1e-7:
                raise ValueError('Shared planes do not match the current frozen centers; rebuild ownership')
        self.pairs=[dict(p) for p in pairs]

    def caps(self,i,u):
        maxr=np.full(len(u),.71*self.pitch[i])
        for j,n,dist in self.neighbors[i]:
            proj=u@n
            bound=np.where(proj>1e-8,(dist-self.gap/2)/np.maximum(proj,1e-8),1e6)
            maxr=np.minimum(maxr,bound)
        return maxr

    def _dp(self,unary):
        nt,n=unary.shape
        if n not in self.dp_cache:
            ix=np.arange(n)[:,None]+np.arange(-4,5)[None,:]
            penalty=np.broadcast_to(.14*np.arange(-4,5,dtype=float)**2,ix.shape).copy()
            penalty[(ix<0)|(ix>=n)]=1e8
            self.dp_cache[n]=(np.clip(ix,0,n-1),penalty)
        ix,penalty=self.dp_cache[n];base=np.arange(n)
        tile=np.tile(unary,(3,1));dp=tile[0].copy();backs=np.zeros(tile.shape,np.int16)
        for k in range(1,len(tile)):
            c=dp[ix]+penalty;j=c.argmin(1)
            backs[k]=ix[base,j];dp=tile[k]+c[base,j]
        path=np.zeros(len(tile),np.int16);path[-1]=dp.argmin()
        for k in range(len(tile)-1,0,-1):path[k-1]=backs[k,path[k]]
        return path[nt:2*nt]

    def fit(self,i,trace=False):
        center=self.centers[i];pitch=float(self.pitch[i]);sid=int(self.ids[i])
        sample_scale=self.sample_scale
        # Centers are frozen jointly before constructing the ownership planes.
        # Independent center movement after this stage would break the contract.
        vals=np.array([map_coordinates(q,[[center[1]-self.base.y0],[center[0]-self.base.x0]],order=1,mode='nearest')[0] for q in self.base.responses])
        ok=(self.base.radii>=.23*pitch)&(self.base.radii<=.51*pitch)
        if not ok.any():raise ValueError('No radius_bank support for this local pitch/class; rescale the bank')
        vals[~ok]=-1e6;ri=int(vals.argmax());R=float(self.base.radii[ri])
        r=np.arange(1.25*sample_scale,min(.71*pitch,R+3.1*sample_scale)+.001*sample_scale,.14*sample_scale)
        def sample(delta):
            rr=np.maximum(.25*sample_scale,r+delta)
            pp=center+self.u[:,None,:]*rr[None,:,None]
            return map_coordinates(self.g,[pp[:,:,1],pp[:,:,0]],order=1,mode='reflect')
        inside=sample(-2.35*sample_scale);rim=sample(-.75*sample_scale);outside=sample(.85*sample_scale)
        step=outside-rim;curv=.5*(inside+outside)-rim
        scale=max(2.,float(np.quantile(np.abs(step),.75)))
        response=(.55*step+.85*curv)/scale
        unary=-response+.06*((r-(R+.7*sample_scale))/(1.5*sample_scale))**2
        un=self._dp(unary)
        caps=self.caps(i,self.u)
        collision=r[un]>caps-.10*sample_scale
        # If the separately fitted outer edge would cross a shared ownership
        # plane, admit the observed dark-ring trough as a local separator cue.
        # It can explain a contact arc without selecting a neighboring mark's
        # far-side recovery. This arc remains a partition-constrained candidate.
        vm=sample(-1.0*sample_scale);v0=sample(0);vp=sample(1.0*sample_scale)
        valley=(.5*(vm+vp)-v0)/scale
        constraint_response=response.copy()
        constraint_response[collision]=.55*response[collision]+.75*valley[collision]
        constrained=-constraint_response+.045*((r-(R+.55*sample_scale))/(1.6*sample_scale))**2
        forbidden=r[None,:]>caps[:,None]-.03*sample_scale
        constrained[forbidden]+=1e6
        path=self._dp(constrained)
        rp=np.minimum(r[path],caps-.03*sample_scale)
        peaks=constraint_response[np.arange(72),path]
        weights=np.clip(peaks,.08,2.)
        coeff=np.linalg.solve(self.phi.T@(weights[:,None]*self.phi)+self.reg,self.phi.T@(weights*rp))
        for _ in range(2):
            err=rp-self.phi@coeff;ww=weights*np.minimum(1.,.6*sample_scale/np.maximum(np.abs(err),.001*sample_scale))
            coeff=np.linalg.solve(self.phi.T@(ww[:,None]*self.phi)+self.reg,self.phi.T@(ww*rp))
        smooth=self.basis@coeff;caps96=self.caps(i,self.u96)
        radial=np.clip(smooth,.5*sample_scale,None)
        clipped=radial>caps96-.03*sample_scale
        radial=np.minimum(radial,caps96-.03*sample_scale)
        poly=center+self.u96*radial[:,None]
        area=.5*abs(np.dot(poly[:,0],np.roll(poly[:,1],-1))-np.dot(poly[:,1],np.roll(poly[:,0],-1)))
        violation=0.
        for j,n,d in self.neighbors[i]:
            violation=max(violation,float(((poly-center)@n-(d-self.gap/2)).max()))
        reasons=['unvalidated_outer_candidate']
        if collision.any():reasons.append('neighbor_competing_outer_arc_refit')
        if clipped.any():reasons.append('shared_separator_limited_arc')
        if np.mean(peaks>.35)<.6:reasons.append('weak_photo_boundary_support')
        if trace:
            self.last_trace=dict(radial_grid=r.copy(),inside=inside.copy(),rim=rim.copy(),outside=outside.copy(),
                response=response.copy(),unary=unary.copy(),unconstrained_path=un.copy(),
                constrained_cost=constrained.copy(),DPpath=path.copy(),ownership_caps72=caps.copy(),
                smooth_before_caps96=smooth.copy(),caps96=caps96.copy(),polygon=poly.copy())
        return dict(site_id=sid,center=center.copy(),polygon=poly,radial=radial,
            unconstrained_radial72=r[un],ownership_caps96=caps96,
            fourier_diagnostic=coeff,area=float(area),mode='joint_dark_ring',
            angularSupport=float((peaks>.35).mean()),medianEdgeScore=float(np.median(peaks)),
            collisionArcFraction=float(collision.mean()),separatorLimitedFraction=float(clipped.mean()),
            maximumOwnershipViolationPx=float(violation),ringRadius=R,centerScore=float(vals[ri]),
            reviewReasons=reasons,areaValidity='unvalidated',missingStatus='not_decided',
            geometryAuthority='polygon_not_fourier')
