"""Verbatim mathematical functions from the supplied enforce_disjoint.py.
Historical paths, IDs and orchestration are deliberately excluded.
"""
import numpy as np
from scipy.ndimage import map_coordinates, gaussian_filter1d

def area(p):
    q=np.asarray(p,float)
    if len(q)<3:return 0.
    q=q-q.mean(0)
    return .5*abs(np.sum(q[:,0]*np.roll(q[:,1],-1)-q[:,1]*np.roll(q[:,0],-1)))

def clip_halfplane(poly,normal,offset):
    p=np.asarray(poly,float);out=[]
    a=p[-1];da=float(a@normal-offset)
    for b in p:
        db=float(b@normal-offset);ina=da<=1e-10;inb=db<=1e-10
        if ina!=inb:
            frac=da/(da-db);out.append(a+frac*(b-a))
        if inb:out.append(b)
        a=b;da=db
    q=np.asarray(out,float)
    if len(q)>1:
        keep=np.linalg.norm(q-np.roll(q,1,axis=0),axis=1)>1e-9
        q=q[keep]
    return q

def radial_distance(p,c,n):
    a=p-c;b=np.roll(p,-1,axis=0)-p
    cross=lambda u,v:u[...,0]*v[...,1]-u[...,1]*v[...,0]
    den=cross(n,b);ok=np.abs(den)>1e-10
    t=np.full(len(p),np.inf);s=t.copy()
    t[ok]=cross(a[ok],b[ok])/den[ok];s[ok]=cross(a[ok],n)/den[ok]
    good=(t>=0)&(s>=-1e-8)&(s<=1+1e-8)
    return float(t[good].min()) if good.any() else float(np.sqrt(area(p)/np.pi))

def separator(ci,cj,pi,pj,g,override=None):
    dvec=cj-ci;d=float(np.linalg.norm(dvec));n=dvec/d
    if override is not None:
        frac=float(override['fraction']);kind='joint_photo_separator';contrast=float(override['contrast'])
    else:
        ri=radial_distance(pi,ci,n);rj=radial_distance(pj,cj,-n)
        t0=float(np.clip((d+ri-rj)/(2*d),.25,.75))
        t=np.linspace(max(.25,t0-.1),min(.75,t0+.1),41)
        tang=np.array([-n[1],n[0]])
        points=ci+t[:,None]*dvec
        pp=points[:,None,:]+np.array([-.8,0.,.8])[None,:,None]*tang
        val=map_coordinates(g,[pp[:,:,1],pp[:,:,0]],order=1,mode='reflect').mean(1)
        val=gaussian_filter1d(val,1.)
        # Remove a gentle illumination slope; prefer the existing opposing
        # boundaries when the image has no distinct shared dark transition.
        trend=val[0]+(val[-1]-val[0])*(t-t[0])/max(1e-8,t[-1]-t[0])
        residual=val-trend;contrast=float(np.quantile(residual,.8)-residual.min())
        if contrast>3.:
            score=residual/max(4.,contrast)+.8*((t-t0)/.1)**2
            frac=float(t[score.argmin()]);kind='photo_valley_with_shape_prior'
        else:frac=t0;kind='opposing_shape_midpoint_weak_photo'
    frac=float(np.clip(frac,.20,.80))
    return n,float(ci@n+frac*d),dict(distance=d,fraction=frac,kind=kind,photo_contrast=contrast)
