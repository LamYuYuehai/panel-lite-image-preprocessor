"""A-site outer contour candidates, recomputed from original RGB pixels.

Two appearances are tested per site: bright body on a dark background and a
dark annular rim with an outward recovery. This is a measurement candidate
generator, not a classifier of manufacturing defects.
"""
import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates


class AdaptiveOuterTracer:
    def __init__(self, rgb):
        self.rgb = np.asarray(rgb)
        # GB avoids the red-channel compression/saturation in the copper image.
        self.g = gaussian_filter(self.rgb[:, :, 1:].astype(np.float32).mean(2), .36)
        self.theta = np.arange(72) * (2*np.pi/72)
        self.ct, self.st = np.cos(self.theta), np.sin(self.theta)
        self.phi = np.stack([np.ones(72)]+[f(k*self.theta)
            for k in range(1,6) for f in (np.cos,np.sin)], 1)
        self.angles = np.arange(96)*(2*np.pi/96)
        self.basis = np.stack([np.ones(96)]+[f(k*self.angles)
            for k in range(1,6) for f in (np.cos,np.sin)], 1)
        self.reg = np.diag([0]+[.10*k*k for k in range(1,6) for _ in range(2)])
        self.dp_cache = {}

    def _sample(self, center, radii, theta=None):
        ct,st=(self.ct,self.st) if theta is None else (np.cos(theta),np.sin(theta))
        rr=np.asarray(radii)
        return map_coordinates(self.g,
            [center[1]+st[:,None]*rr,center[0]+ct[:,None]*rr],
            order=1,mode='reflect')

    def _appearance(self, center, pitch):
        r=np.arange(.12*pitch,.66*pitch+.01,.18)
        v=self._sample(center,r)
        med=gaussian_filter1d(np.median(v,axis=0),1.0)
        deriv=np.gradient(med,r)
        # A common radial profile distinguishes a recovery after the dark rim
        # from the isolated neighbor edges at a few angles.
        admiss=(r>=.23*pitch)&(r<=.50*pitch)
        neg_i=np.flatnonzero(admiss)[np.argmin(deriv[admiss])]
        after=(r>=r[neg_i]+.9)&(r<=.62*pitch)
        pos_i=np.flatnonzero(after)[np.argmax(deriv[after])] if after.any() else neg_i
        neg=max(0.,float(-deriv[neg_i]));pos=max(0.,float(deriv[pos_i]))
        step=self._sample(center,np.array([.17*pitch,r[pos_i]-.70,r[pos_i]+.70]))
        ci=step[:,0]-step[:,1]
        rec=step[:,2]-step[:,1]
        support=float(np.mean(rec>max(1.5,.16*neg)))
        dual_support=float(np.mean((rec>2.)&(ci>2.)))
        # Recovery must have both appreciable magnitude and angular support.
        ratio=pos/max(neg,2.)
        # A tiny recovery at a few directions is usually a neighboring bright
        # mark, not this object's dark rim. Require an early inner decline and
        # a substantial recovery, or exceptionally strong recovery, together
        # with inner/body and exterior support at the same angles.
        early_drop=bool(r[neg_i]<.36*pitch)
        ring=(pos>2.2 and dual_support>.64 and
              ((ratio>.55 and early_drop) or ratio>.85))
        return ('dark_ring' if ring else 'bright_body'),dict(
            recoveryRatio=float(ratio),recoverySupport=support,
            jointRingSupport=dual_support,earlyProfileDrop=early_drop,
            profileDrop=neg,profileRecovery=pos,
            profileDropRadius=float(r[neg_i]),profileRecoveryRadius=float(r[pos_i]))

    def _locate(self, xy, pitch, mode, fraction):
        xy=np.asarray(xy,float)
        if fraction<=0:return xy.copy(),0.,float(.40*pitch)
        s=min(float(fraction)*pitch,2.2)
        offsets=np.array([(dx,dy) for dy in (-s,0,s) for dx in (-s,0,s)])
        pts=xy+offsets
        theta=np.arange(24)*2*np.pi/24
        rr=np.arange(.29*pitch,.50*pitch+.001,.42)
        # Body/rim/exterior samples are evaluated from pixels for every new
        # initialization. The grid only bounds which object owns the search.
        vals=[]
        for pt in pts:
            body=np.mean(self._sample(pt,np.array([.10*pitch,.19*pitch,.26*pitch]),theta),axis=1)
            rim=self._sample(pt,rr,theta)
            outside=self._sample(pt,rr+1.55,theta)
            if mode=='dark_ring':
                ci=body[:,None]-rim;co=outside-rim
                response=np.minimum(ci,co)+.20*ci
            else:
                # Broad support, not a maximum of a single bright pixel.
                response=.5*(body[:,None]+rim)-outside
            vals.append(np.quantile(response,.40,axis=0))
        vals=np.asarray(vals)
        amplitude=max(3.,float(np.max(vals)-np.median(vals)))
        score=vals-.10*amplitude*(offsets**2).sum(1)[:,None]/max(s*s,1.)
        i,j=np.unravel_index(np.argmax(score),score.shape)
        return pts[i],float(vals[i,j]),float(rr[j])

    def _dp(self, unary):
        ntheta,n=unary.shape
        if n not in self.dp_cache:
            ix=np.arange(n)[:,None]+np.arange(-4,5)[None,:]
            invalid=(ix<0)|(ix>=n)
            penalty=np.broadcast_to(.115*np.arange(-4,5,dtype=float)**2,ix.shape).copy()
            penalty[invalid]=1e6
            self.dp_cache[n]=(np.clip(ix,0,n-1),penalty)
        ix,penalty=self.dp_cache[n]
        tiled=np.tile(unary,(3,1));dp=tiled[0].copy()
        backs=np.zeros(tiled.shape,np.int16);base=np.arange(n)
        for t in range(1,len(tiled)):
            costs=dp[ix]+penalty
            k=costs.argmin(1)
            backs[t]=ix[base,k]
            dp=tiled[t]+costs[base,k]
        path=np.zeros(len(tiled),np.int16);path[-1]=int(dp.argmin())
        for t in range(len(tiled)-1,0,-1):path[t-1]=backs[t,path[t]]
        return path[ntheta:2*ntheta]

    def fit(self, xy, pitch, old_fourier=None, site_id=0, search_fraction=.10):
        pitch=float(pitch);xy=np.asarray(xy,float)
        mode,diag=self._appearance(xy,pitch)
        initial_mode=mode
        center,center_score,ring_r=self._locate(xy,pitch,mode,search_fraction)
        mode2,diag2=self._appearance(center,pitch)
        # One conservative re-evaluation after localization. A mode change is
        # reported rather than silently regarded as confirmation.
        mode=mode2;diag.update(diag2)
        mode_changed=mode!=initial_mode
        if mode_changed:
            center,center_score,ring_r=self._locate(xy,pitch,mode,search_fraction)
            _,diag=self._appearance(center,pitch)
        r=np.arange(max(1.6,.20*pitch),.64*pitch+.001,.16)
        samples=[self._sample(center,np.maximum(.25,r+d)) for d in (-2.25,-.72,.78)]
        inside,rim,outside=samples
        # Along each radial line, a fitted additive plane reduces the first
        # derivative's lighting slope. Second differences already cancel it.
        far=self._sample(center,np.array([.62*pitch,.69*pitch]))
        outer_values=far.mean(1)
        plane_design=np.stack([np.ones(72),self.ct*.655*pitch,self.st*.655*pitch],1)
        beta=np.linalg.lstsq(plane_design,outer_values,rcond=None)[0]
        for _ in range(2):
            e=outer_values-plane_design@beta
            w=np.minimum(1.,max(2.,np.median(np.abs(e))*1.6)/np.maximum(np.abs(e),.01))
            beta=np.linalg.lstsq(plane_design*w[:,None],outer_values*w,rcond=None)[0]
        slope=self.ct*beta[1]+self.st*beta[2]
        rise=(outside-rim)-1.5*slope[:,None]
        drop=-rise
        curvature=.5*(inside+outside)-rim
        if mode=='bright_body':
            # The edge is the outward decline, not the internal bright rim.
            raw=drop+.12*(inside-outside+3.03*slope[:,None])
            allowed=(r>=.23*pitch)&(r<=.56*pitch)
            profile=np.median(raw,axis=0)
            ri=np.flatnonzero(allowed)[np.argmax(profile[allowed])]
            prior=float(r[ri])
            if old_fourier is not None:
                old_r=float(np.asarray(old_fourier).ravel()[0])
                if .25*pitch<old_r<.54*pitch:prior=.8*prior+.2*old_r
            scale=max(3.,float(np.quantile(np.maximum(raw[:,allowed],0),.80)))
            response=raw/scale
            unary=-response+.07*((r-prior)/1.6)**2
            unary[:,~allowed]+=2.5
        else:
            # Outward recovery after a dark annulus. The interior and exterior
            # support both have to be present; an inner bright-core edge has
            # the opposite sign and is not the selected edge.
            raw=.55*rise+.85*curvature
            allowed=(r>=.29*pitch)&(r<=.64*pitch)
            profile=np.median(raw,axis=0)
            ri=np.flatnonzero(allowed)[np.argmax(profile[allowed])]
            prior=float(r[ri])
            scale=max(3.,float(np.quantile(np.maximum(raw[:,allowed],0),.80)))
            response=raw/scale
            unary=-response+.045*((r-prior)/1.6)**2
            unary[:,~allowed]+=2.5
        path=self._dp(unary)
        rp=r[path];peak=response[np.arange(72),path]
        weights=np.clip(peak,.08,2.)
        coeff=np.linalg.solve(self.phi.T@(weights[:,None]*self.phi)+self.reg,
            self.phi.T@(weights*rp))
        for _ in range(2):
            err=rp-self.phi@coeff
            ww=weights*np.minimum(1.,.65/np.maximum(np.abs(err),.001))
            coeff=np.linalg.solve(self.phi.T@(ww[:,None]*self.phi)+self.reg,
                self.phi.T@(ww*rp))
        rad=self.basis@coeff
        poly=center+np.stack([np.cos(self.angles)*rad,np.sin(self.angles)*rad],1)
        area=float(np.pi*np.mean(rad**2))
        support=float((peak>.30).mean())
        reasons=[]
        if mode_changed:reasons.append('appearance_changed_after_localization')
        if mode=='bright_body' and diag['recoveryRatio']>.3:
            reasons.append('competing_rim_recovery_requires_review')
        if support<.65:reasons.append('weak_angular_edge_support')
        if np.mean((rp<=r[1])|(rp>=r[-2]))>.15:reasons.append('radial_search_limit')
        if np.linalg.norm(center-xy)>.12*pitch:reasons.append('center_search_limit')
        if rad.min()<=.10*pitch or rad.max()>.70*pitch:reasons.append('geometry_review')
        if diag['profileDrop']<2.5 and diag['profileRecovery']<2.5:reasons.append('low_profile_contrast')
        return dict(site_id=int(site_id),center=center,polygon=poly,fourier=coeff,
            area=area,mode=mode,angularSupport=support,shift=center-xy,
            centerScore=center_score,medianEdgeScore=float(np.median(peak)),
            minRadius=float(rad.min()),maxRadius=float(rad.max()),
            edgeScore=float(np.median(peak)),ringRadius=ring_r,
            reviewReasons=reasons,profileDiagnostics=diag,
            boundaryDefinition='outer_visible_transition_candidate',
            missingStatus='not_decided',areaValidity='unvalidated')
