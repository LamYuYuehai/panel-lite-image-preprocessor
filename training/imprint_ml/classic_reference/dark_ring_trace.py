from pathlib import Path
import numpy as np
from scipy.ndimage import map_coordinates,gaussian_filter,gaussian_filter1d,maximum_filter
from scipy.signal import fftconvolve
from scipy.spatial import cKDTree

def circle_kernels(radius):
    n=int(np.ceil(radius+3.5));yy,xx=np.mgrid[-n:n+1,-n:n+1];rr=np.hypot(xx,yy)
    body=np.exp(-.5*(rr/max(1.,radius*.49))**4)
    ring=np.exp(-.5*((rr-radius)/.55)**2)
    outside=np.exp(-.5*((rr-(radius+1.65))/.6)**2)
    return [v/v.sum() for v in (body,ring,outside)]

class DarkRingTracer:
    def __init__(self,rgb,box):
        self.rgb=rgb;self.x0,self.y0,self.x1,self.y1=box
        g=(rgb[:,:,1].astype(float)+rgb[:,:,2].astype(float))*.5
        self.g=gaussian_filter(g,.4)
        self.radii=np.arange(2.8,7.01,.35)
        sub=self.g[self.y0:self.y1,self.x0:self.x1]
        responses=[]
        for r in self.radii:
            k1,k2,k3=circle_kernels(r)
            inside=fftconvolve(sub,k1,mode='same');ring=fftconvolve(sub,k2,mode='same');outside=fftconvolve(sub,k3,mode='same')
            # Both the body and immediate exterior should be lighter than the
            # dark ring. Smooth additive illumination largely cancels.
            ci=inside-ring;co=outside-ring
            responses.append(np.minimum(ci,co)+.22*ci)
        self.responses=np.asarray(responses,np.float32)

    def locate(self,xy,pitch,search_fraction=.39):
        x,y=map(float,xy);pitch=float(pitch)
        offsets=np.arange(-search_fraction*pitch,search_fraction*pitch+.001,.4 if search_fraction<.2 else .65)
        yy,xx=np.meshgrid(offsets,offsets,indexing='ij')
        pts=np.stack([x+xx,y+yy],-1).reshape(-1,2)
        vals=np.stack([map_coordinates(q,[(pts[:,1]-self.y0),(pts[:,0]-self.x0)],order=1,mode='nearest') for q in self.responses])
        allowed=(self.radii>=.23*pitch)&(self.radii<=.51*pitch)
        vals[~allowed]=-1e5
        penalty=.45*((pts[:,0]-x)**2+(pts[:,1]-y)**2)/max(.5,pitch*search_fraction)**2
        # The prior resolves ambiguous competing centers without prescribing
        # the final shape or equal radii across marks.
        scores=vals-penalty
        rid,point=np.unravel_index(np.argmax(scores),scores.shape)
        center=pts[point].copy();radius=float(self.radii[rid])
        # Local quadratic interpolation on the ring-response surface.
        q=self.responses[rid]
        for axis in [0,1]:
            pp=np.tile(center,(3,1));pp[:,axis]+=[-.5,0,.5]
            v=map_coordinates(q,[pp[:,1]-self.y0,pp[:,0]-self.x0],order=1,mode='nearest')
            den=v[0]-2*v[1]+v[2]
            if den<-.01:center[axis]+=.5*np.clip(.5*(v[0]-v[2])/den,-.6,.6)
        return center,radius,float(vals[rid,point])

    def fit(self,xy,pitch,site_id=0,search_fraction=.39):
        center,R,score=self.locate(xy,pitch,search_fraction)
        ntheta=72;theta=np.arange(ntheta)*2*np.pi/ntheta
        ct=np.cos(theta);st=np.sin(theta)
        r=np.arange(max(1.3,R-1.8),min(.71*pitch,R+3.1)+.001,.16)
        # A direct outer-ring edge score: dark just inside, light on both
        # its exterior and at an inner reference. The second difference
        # cancels a local linear illumination slope along each ray.
        samples=[]
        for delta in [-2.35,-.75,.85]:
            rr=np.maximum(.3,r+delta)
            sx=center[0]+ct[:,None]*rr;sy=center[1]+st[:,None]*rr
            samples.append(map_coordinates(self.g,[sy,sx],order=1,mode='reflect'))
        inside,ring,outside=samples
        step=outside-ring
        curvature=.5*(inside+outside)-ring
        scale=max(2.,float(np.quantile(np.abs(step),.75)))
        response=(.55*step+.85*curvature)/scale
        # Very weak radial prior around the detected ring, not a fixed radius.
        unary=-response+.06*((r-(R+.7))/1.5)**2
        # Circular smooth contour by repeated-angle dynamic programming.
        # Three revolutions reduce dependence on the arbitrary start angle;
        # the middle revolution is then fitted with a periodic low-order basis.
        tiled=np.tile(unary,(3,1));N=len(r);maxjump=4;lam=.14
        dp=tiled[0].copy();backs=np.zeros((len(tiled),N),np.int16)
        base=np.arange(N)
        for t in range(1,len(tiled)):
            allcost=[]
            for shift in range(-maxjump,maxjump+1):
                ix=base+shift;valid=(ix>=0)&(ix<N)
                v=np.full(N,1e8);v[valid]=dp[ix[valid]]+lam*shift*shift
                allcost.append(v)
            stack=np.stack(allcost);k=stack.argmin(0)
            backs[t]=base+k-maxjump
            dp=tiled[t]+stack[k,base]
        path=np.zeros(len(tiled),np.int16);path[-1]=int(dp.argmin())
        for t in range(len(tiled)-1,0,-1):path[t-1]=backs[t,path[t]]
        rp=r[path[ntheta:2*ntheta]]
        peak=response[np.arange(ntheta),path[ntheta:2*ntheta]]
        phi=np.stack([np.ones(ntheta)]+[f(k*theta) for k in range(1,6) for f in [np.cos,np.sin]],1)
        weights=np.clip(peak,.08,2)
        reg=np.diag([0]+[.12*k*k for k in range(1,6) for _ in range(2)])
        coeff=np.linalg.solve(phi.T@(weights[:,None]*phi)+reg,phi.T@(weights*rp))
        for _ in range(2):
            err=rp-phi@coeff;ww=weights*np.minimum(1,.6/np.maximum(np.abs(err),.001))
            coeff=np.linalg.solve(phi.T@(ww[:,None]*phi)+reg,phi.T@(ww*rp))
        ang=np.arange(96)*2*np.pi/96
        basis=np.stack([np.ones(96)]+[f(k*ang) for k in range(1,6) for f in [np.cos,np.sin]],1)
        rad=basis@coeff
        poly=center+np.stack([np.cos(ang)*rad,np.sin(ang)*rad],1)
        area=.5*np.mean(rad**2)*2*np.pi
        return dict(site_id=int(site_id),center=center,ringRadius=R,centerScore=score,polygon=poly,
            fourier=coeff,area=float(area),angularSupport=float((peak>.35).mean()),
            shift=center-np.asarray(xy),medianEdgeScore=float(np.median(peak)),
            minRadius=float(rad.min()),maxRadius=float(rad.max()))
