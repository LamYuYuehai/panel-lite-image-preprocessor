"""Photo-supported missing-point review and bounded subpixel edge refinement.

Missing markers are annotations, never fabricated contours or repaired pixels.
LoG scale normalization follows Lindeberg's scale-space principle. Edge samples
use bounded gradient maxima and quadratic interpolation (Devernay-inspired,
not a claim to implement the complete published detector).
"""
import math
import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_laplace, maximum_filter, map_coordinates, label, center_of_mass
from scipy.spatial import cKDTree, ConvexHull
from shapely.geometry import Polygon,Point
from shapely.strtree import STRtree

def markup_fraction(rgb):
    q=np.asarray(rgb,dtype=np.int16)
    # An advisory for saturated cyan/green drawing ink in copper-panel sources.
    # Never remove/interpolate this ink: hidden photographic values are unknown.
    ink=(q[:,:,1]>175)&(q[:,:,2]>110)&(q[:,:,0]<110)&(q[:,:,1]-q[:,:,0]>85)
    return float(ink.mean())

def uniform_boundary(poly,step=.65):
    p=np.asarray(poly,np.float64);d=np.linalg.norm(np.roll(p,-1,axis=0)-p,axis=1)
    length=d.sum()
    if len(p)<3 or length<3:return p.copy()
    n=max(24,min(256,int(math.ceil(length/step))))
    s=np.r_[0,np.cumsum(d)];t=np.arange(n)*length/n
    return np.column_stack([np.interp(t,s,np.r_[p[:,k],p[0,k]]) for k in range(2)])

def edge_refine(poly,g,max_shift=.7):
    """Refine only an observed boundary, without closing an unobserved arc.

    Image-border vertices stay fixed. All other moves are <=max_shift pixels;
    invalid, strongly resized or less image-supported candidates are rejected.
    """
    raw=uniform_boundary(poly);h,w=g.shape
    if len(raw)<8:return np.asarray(poly,float),{'accepted':False,'reason':'short_boundary'}
    q=raw-raw.mean(0)
    signed=np.sum(q[:,0]*np.roll(q[:,1],-1)-q[:,1]*np.roll(q[:,0],-1))
    tangent=np.roll(raw,-2,axis=0)-np.roll(raw,2,axis=0)
    normal=np.column_stack([tangent[:,1],-tangent[:,0]])*np.sign(signed)
    normal/=np.maximum(np.linalg.norm(normal,axis=1)[:,None],1e-8)
    offsets=np.linspace(-max_shift,max_shift,15)
    pp=raw[:,None,:]+normal[:,None,:]*offsets[None,:,None]
    valid=(pp[:,:,0]>=0)&(pp[:,:,0]<=w-1)&(pp[:,:,1]>=0)&(pp[:,:,1]<=h-1)
    values=map_coordinates(g,[pp[:,:,1],pp[:,:,0]],order=1,mode='nearest')
    grad=np.gradient(values,offsets,axis=1)
    magnitude=np.abs(grad);magnitude[~valid]=0
    center=len(offsets)//2;old=magnitude[:,center]
    # A weak zero-displacement prior avoids locking onto a neighboring edge.
    scores=magnitude-.12*np.maximum(old[:,None],2)*(offsets[None,:]/max_shift)**2
    idx=scores.argmax(1);shift=offsets[idx].copy()
    interior=(idx>0)&(idx<len(offsets)-1)
    for i in np.flatnonzero(interior):
        k=idx[i];a,b,c=scores[i,k-1:k+2];den=a-2*b+c
        if den< -1e-6:shift[i]+=.5*(a-c)/den*(offsets[1]-offsets[0])
    shift=np.clip(shift,-max_shift,max_shift)
    fixed=(raw[:,0]<.8)|(raw[:,1]<.8)|(raw[:,0]>w-1.8)|(raw[:,1]>h-1.8)
    shift[fixed| (magnitude.max(1)<1.5)]=0
    candidate=raw+normal*shift[:,None]
    # One gentle tangential pass, bounded relative to the actually observed path.
    smooth=.08*np.roll(candidate,1,axis=0)+.84*candidate+.08*np.roll(candidate,-1,axis=0)
    delta=smooth-raw;delta*=np.minimum(1,max_shift/np.maximum(np.linalg.norm(delta,axis=1),1e-9))[:,None]
    candidate=raw+delta;candidate[fixed]=raw[fixed]
    candidate[:,0]=np.clip(candidate[:,0],0,w-1);candidate[:,1]=np.clip(candidate[:,1],0,h-1)
    before=Polygon(raw);after=Polygon(candidate)
    sample=map_coordinates(g,[candidate[:,1,None]+normal[:,1,None]*np.array([-.25,.25]),candidate[:,0,None]+normal[:,0,None]*np.array([-.25,.25])],order=1,mode='nearest')
    new=np.abs(sample[:,1]-sample[:,0])/.5
    accepted=(after.is_valid and after.area>1e-6 and before.area>1e-6 and
        .82<after.area/before.area<1.18 and float(np.median(new))>=.98*float(np.median(old)))
    return (candidate if accepted else np.asarray(poly,float)),dict(accepted=bool(accepted),
        maximumMovePx=float(np.linalg.norm(candidate-raw,axis=1).max()),
        beforeEdge=float(np.median(old)),afterEdge=float(np.median(new)))

def _project(points,H):
    q=np.column_stack([points,np.ones(len(points))])@np.asarray(H,float).T
    return q[:,:2]/q[:,2,None]

def _geometry(model,vertices=None):
    centers=[];radii=[];ids=[]
    for c in model['contours']:
        if c.get('kind','external')!='external' or c['circularity']<.55:continue
        if c.get('confidence',1)<.28:continue
        if any(s in c.get('reviewReasons',[]) for s in ['low_profile_contrast','geometry_review']):continue
        if vertices is None:q=np.asarray(c['rectifiedPoints'],float)
        else:q=vertices[c['vertexOffset']:c['vertexOffset']+c['vertexCount']]
        center=q.mean(0)
        area=.5*abs(np.sum(q[:,0]*np.roll(q[:,1],-1)-q[:,1]*np.roll(q[:,0],-1)))
        r=np.sqrt(area/np.pi)
        if r<1.5:continue
        centers.append(center);radii.append(r);ids.append(c['id'])
    return np.asarray(centers,float).reshape(-1,2),np.asarray(radii),ids

def _families(centers,radii):
    if len(radii)<8:return []
    v=np.log(radii);a,b=np.quantile(v,[.25,.75])
    labels=np.zeros(len(v),int)
    for _ in range(12):
        labels=(abs(v-b)<abs(v-a)).astype(int)
        if not np.any(labels==0) or not np.any(labels==1):break
        a,b=[np.median(v[labels==k]) for k in [0,1]]
    groups=[np.arange(len(v))]
    if abs(b-a)>np.log(1.45) and min(np.sum(labels==0),np.sum(labels==1))>=12:
        groups=[np.flatnonzero(labels==k) for k in [0,1]]
    out=[]
    for group in groups:
        xy=centers[group];r=radii[group]
        d=cKDTree(xy).query(xy,k=min(4,len(xy)))[0]
        nn=d[:,1];good=nn[(nn>2*np.median(r)*.85)&(nn<8*np.median(r))]
        pitch=float(np.median(good)) if len(good) else float(3*np.median(r))
        out.append((xy,float(np.median(r)),pitch))
    return out

def _photo_fields(rgb,p):
    g=rgb[:,:,1:].astype(np.float32).mean(2)
    smooth=gaussian_filter(g,.45)
    hp=smooth-gaussian_filter(smooth,p['backgroundRadius'])
    rms=np.sqrt(gaussian_filter(hp*hp,p['rmsRadius']))
    detail=hp/np.maximum(rms,3.)
    if p['polarity']=='dark':detail=-detail;g=255-g;smooth=255-smooth
    return g,smooth,detail,rms

def _evidence(g,xy,radii,rms):
    if not len(xy):return np.empty(0),np.empty(0)
    n=len(xy);theta=np.arange(32)*2*np.pi/32;u=np.column_stack([np.cos(theta),np.sin(theta)])
    r=np.broadcast_to(np.asarray(radii,float),(n,));h,w=g.shape
    pp=xy[:,None,None,:]+u[None,:,None,:]*(r[:,None,None,None]*np.array([.35,.88,1.24])[None,None,:,None])
    valid=(pp[:,:,:,0]>=0)&(pp[:,:,:,0]<=w-1)&(pp[:,:,:,1]>=0)&(pp[:,:,:,1]<=h-1)
    values=map_coordinates(g,[pp[:,:,:,1],pp[:,:,:,0]],order=1,mode='nearest')
    inside,rim,outside=values[:,:,0],values[:,:,1],values[:,:,2]
    bright=inside-outside
    ring=np.minimum(inside-rim,outside-rim)
    bright_ring=np.minimum(rim-inside,rim-outside)
    response=np.maximum(np.maximum(bright,1.35*ring),1.35*bright_ring)
    known=valid.all(2);nknown=np.maximum(known.sum(1),1)
    noise=np.maximum(2.,map_coordinates(rms,[xy[:,1],xy[:,0]],order=1,mode='nearest')*.16)
    support=np.sum((response>noise[:,None])&known,axis=1)/nknown
    strength=np.sum(np.maximum(response,0)*known,axis=1)/nknown
    visibility=known.mean(1)
    score=np.clip(support,0,1)*np.clip(strength/(noise*3),0,1)*np.clip(visibility/.65,0,1)
    return score,support

def _grid_gaps(xy,pitch,all_tree,shape):
    if len(xy)<12 or np.linalg.matrix_rank(xy-xy.mean(0))<2:return []
    tree=cKDTree(xy);pairs=np.array(sorted(tree.query_pairs(2.17*pitch)),dtype=int).reshape(-1,2)
    if not len(pairs):return []
    delta=xy[pairs[:,1]]-xy[pairs[:,0]];dist=np.linalg.norm(delta,axis=1)
    ok=(dist>1.82*pitch)&(dist<2.17*pitch)
    mid=(xy[pairs[ok,0]]+xy[pairs[ok,1]])*.5;directions=delta[ok]
    if not len(mid):return []
    h,w=shape
    ok=(mid[:,0]>pitch*.7)&(mid[:,0]<w-1-pitch*.7)&(mid[:,1]>pitch*.7)&(mid[:,1]<h-1-pitch*.7)
    ok&=all_tree.query(mid)[0]>.40*pitch
    mid=mid[ok];directions=directions[ok]
    if len(mid)<2:return []
    if len(mid)>100000:mid=mid[:100000];directions=directions[:100000]
    parent=np.arange(len(mid))
    def root(i):
        while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
        return i
    for a,b in sorted(cKDTree(mid).query_pairs(.16*pitch)):
        a=root(a);b=root(b)
        if a!=b:parent[b]=a
    clusters={}
    for i in range(len(mid)):clusters.setdefault(root(i),[]).append(i)
    hull=ConvexHull(xy);out=[]
    for members in clusters.values():
        if len(members)<2:continue
        dirs=directions[members];dirs=dirs/np.linalg.norm(dirs,axis=1)[:,None]
        separation=1-np.abs(dirs@dirs.T)
        if separation.max()<.35:continue # need independent opposing directions
        point=np.median(mid[members],axis=0)
        if np.max(hull.equations[:,:2]@point+hull.equations[:,2])>-.2*pitch:continue
        nearby=xy[tree.query_ball_point(point,1.3*pitch)]-point
        if len(nearby)<4:continue
        angle=np.sort(np.arctan2(nearby[:,1],nearby[:,0]));gap=np.diff(np.r_[angle,angle[0]+2*np.pi]).max()
        if gap>np.pi*1.08:continue
        spread=float(np.sqrt(np.mean(np.sum((mid[members]-point)**2,axis=1)))/pitch)
        support=float(np.clip((len(members)-1)/3,0,1)*np.clip(1-spread/.16,0,1))
        out.append((point,support,len(members)))
    return out

def find_missing(model,stages,vertices=None,progress=None):
    """Return localized review markers only; never modify contours or images."""
    def notify(s,n,c=0,t=0):
        if progress:progress(s,n,c,t)
    rgb=stages['rectified'];h,w=rgb.shape[:2];p=model['parameters']
    outer_reviews=model.get('outerBoundaryReviews',[])
    review_markers=[dict(id='OR-'+str(c['id']),kind='outer_unresolved',status='review',
        associatedInstanceId=c['instanceId'],x=float(c['sourceReviewCenter'][0]),y=float(c['sourceReviewCenter'][1]),
        rectifiedX=float(c['rectifiedReviewCenter'][0]),rectifiedY=float(c['rectifiedReviewCenter'][1]),
        confidence=float(c.get('confidence',0.)),confidenceRole='visible_source_presence',
        radius=float(c.get('classRadius',1.)),reason='known_source_site_outer_boundary_not_closed',
        newPhysicalObject=False,canRecoverVisible=False)for c in outer_reviews]
    # Source-exclusion failures remain locatable hypotheses, never filled
    # objects or a claim that the photographed site is absent/unrecoverable.
    # Read only actual current fitting diagnostics, not user-supplied windows.
    located=set();final_ids={c['instanceId']for c in model['contours']}|{c['instanceId']for c in outer_reviews}
    for rejection in model.get('diagnostics',{}).get('rejections',[]):
        identity=rejection.get('instanceId');point=rejection.get('center')
        if (rejection.get('stage')!='source_exclusion' or not rejection.get('sourceWindowRetainedForReview')or
            identity is None or identity in located or identity in final_ids or point is None):continue
        point=np.asarray(point,float)
        if point.shape!=(2,)or not np.isfinite(point).all():continue
        original=_project(point[None,:],model['inverseHomography'])[0];located.add(identity)
        review_markers.append(dict(id='SR-'+str(identity),kind='source_position_review',status='review',
            associatedInstanceId=identity,x=float(original[0]),y=float(original[1]),rectifiedX=float(point[0]),rectifiedY=float(point[1]),
            confidence=.5,confidenceRole='unresolved_source_position_not_physical_identity',radius=float(rejection.get('classRadius',1.)),
            reason=rejection['reason'],newPhysicalObject=False,canRecoverVisible=False,physicalRole='unknown',filledInstance=False))
    # Every marker is consumed in original-image display coordinates, also
    # on the insufficient-pattern early return. Transport both radius axes
    # with the same inverse homography used by ordinary missing candidates.
    inverse=np.asarray(model['inverseHomography'])
    for marker in review_markers:
        point=np.array([marker['rectifiedX'],marker['rectifiedY']],float);radius=float(marker['radius'])
        points=_project(np.array([point,point+[radius,0.],point+[0.,radius]]),inverse)
        source_radius=float(np.mean(np.linalg.norm(points[1:]-points[0],axis=1)))
        if not np.isfinite(source_radius)or source_radius<=0:raise ValueError('Review marker radius failed original-coordinate projection')
        marker['sourceRadius']=source_radius
    centers,radii,ids=_geometry(model,vertices)
    if len(centers)<8:return dict(candidates=review_markers,warnings=['missing_insufficient_pattern']+(['outer_boundary_unresolved']if review_markers else []),
        method='photo-log-and-local-opposing-pairs',coordinateSystem=model['coordinateSystem'],annotatedSource=bool(model.get('annotatedSource',False)))
    families=_families(centers,radii);all_centers=_project(np.array([[c['centroidX'],c['centroidY']] for c in model['contours']]+[c['sourceReviewCenter']for c in outer_reviews]),model['homography'])
    all_tree=cKDTree(all_centers)
    covered=[]
    for c in model['contours']:
        if c['circularity']<.45 or max(c['width'],c['height'])/max(1,min(c['width'],c['height']))>3:continue
        q=np.asarray(c['rectifiedPoints'],float) if vertices is None else vertices[c['vertexOffset']:c['vertexOffset']+c['vertexCount']]
        poly=Polygon(q)
        if poly.is_valid:covered.append(poly)
    coverage=STRtree(covered) if covered else None
    g,smooth,detail,rms=_photo_fields(rgb,p);conf=stages['confidence'].astype(np.float32)/255
    notify('missingPhoto',8)
    proposals=[]
    for family_no,(xy,radius,pitch) in enumerate(families):
        best=np.full((h,w),-np.inf,np.float32);scale=np.zeros((h,w),np.float32)
        for ratio in [.75,1.,1.30]:
            sigma=max(.8,radius*ratio/np.sqrt(2))
            response=-sigma*sigma*gaussian_laplace(detail,sigma)
            update=response>best;best[update]=response[update];scale[update]=radius*ratio
        observed=map_coordinates(best,[xy[:,1],xy[:,0]],order=1,mode='nearest')
        floor=max(.13,float(np.quantile(observed,.35))*.28)
        peaks=(best==maximum_filter(best,size=max(3,int(pitch*.55)|1)))&(best>floor)
        peak_labels,n=label(peaks)
        support_points=[]
        if n:
            coords=np.array(center_of_mass(peaks,peak_labels,np.arange(1,n+1)))[:,::-1]
            distance=all_tree.query(coords)[0]
            coords=coords[distance>max(1.5,.38*pitch)]
            if len(coords)>12000:coords=coords[:12000]
            rr=map_coordinates(scale,[coords[:,1],coords[:,0]],order=0,mode='nearest')
            evidence,support=_evidence(smooth,coords,rr,rms)
            for point,r,ev,su in zip(coords,rr,evidence,support):
                photoconf=float(map_coordinates(conf,[[point[1]],[point[0]]],order=1,mode='nearest')[0])
                if ev<.30 or su<.50 or photoconf<.28:continue
                proposals.append(dict(point=point,radius=float(r),confidence=float(np.clip(.35+.65*ev,0,1)*photoconf),
                    kind='visible_untraced',photoEvidence=float(ev),gridSupport=None,reason='visible_structure_not_in_current_contours'))
                if ev>.6 and photoconf>.5:support_points.append(point)
        notify('missingGrid',35+int(40*(family_no+1)/max(len(families),1)))
        grid_xy=xy
        grid_tree=all_tree
        if support_points:
            grid_xy=np.vstack([xy,np.asarray(support_points)])
            grid_tree=cKDTree(np.vstack([all_centers,np.asarray(support_points)]))
            nearest=cKDTree(grid_xy).query(grid_xy,k=2)[0][:,1]
            measured=float(np.median(nearest[nearest>2*radius*.8])) if np.any(nearest>2*radius*.8) else pitch
            if .6*pitch<measured<1.5*pitch:pitch=measured
        nearest=cKDTree(grid_xy).query(grid_xy,k=2)[0][:,1]
        regularity=float(np.median(abs(nearest-np.median(nearest)))/max(pitch,1))
        grid_candidates=_grid_gaps(grid_xy,pitch,grid_tree,(h,w)) if regularity<.22 else []
        for point,grid_support,votes in grid_candidates:
            # A grid hypothesis is tested against photo evidence. It is never
            # promoted to an object without a visible local response.
            reach=max(1,int(round(pitch*.2)));x,y=np.rint(point).astype(int)
            ax=max(0,x-reach);ay=max(0,y-reach);bx=min(w,x+reach+1);by=min(h,y+reach+1)
            local=best[ay:by,ax:bx];iy,ix=np.unravel_index(local.argmax(),local.shape)
            observed_point=np.array([ax+ix,ay+iy],float)
            # A dark/bright annulus may have a LoG maximum on its rim rather
            # than its center. Test the independently predicted center too;
            # never move that center to a rim peak merely to increase LoG.
            test_points=np.vstack([point,observed_point])
            ev,su=_evidence(smooth,test_points,radius,rms)
            chosen=int(np.argmax(ev));evidence_point=test_points[chosen]
            photoconf=float(map_coordinates(conf,[[point[1]],[point[0]]],order=1,mode='nearest')[0])
            visible=bool(ev[chosen]>.32 and su[chosen]>=.5 and photoconf>.28)
            proposals.append(dict(point=evidence_point if visible else point,radius=radius,
                confidence=float(np.clip((.55+.35*grid_support)*photoconf,0,1) if visible else np.clip((.35+.45*grid_support)*photoconf,.05,.85)),
                kind='visible_untraced' if visible else 'pattern_gap',photoEvidence=float(ev[chosen]),gridSupport=float(grid_support),
                reason='photo_and_neighbor_consensus' if visible else 'expected_position_not_confirmed_missing',supportVotes=int(votes)))
    # Cross-scale/group suppression keeps the strongest hypothesis per position.
    proposals.sort(key=lambda q:(q['kind']=='visible_untraced',q['confidence']),reverse=True)
    accepted=[];occupied={};cell=max(2.,float(np.median(radii)))
    for q in proposals:
        point=q['point'];key=tuple(np.floor(point/cell).astype(int));duplicate=False
        # Missing-site evidence needs the entire inside/rim/outside footprint.
        # A clipped ROI edge (e.g. a glove or specular frame edge) cannot supply
        # evidence of an unseen circle. Existing partial contours are retained
        # by the separate boundary pipeline, never extrapolated here.
        margin=1.25*q['radius']
        if min(point[0],point[1],w-1-point[0],h-1-point[1])<margin:continue
        if coverage is not None and len(coverage.query(Point(point),predicate='dwithin',distance=.65)):continue
        for dx in [-1,0,1]:
            for dy in [-1,0,1]:
                for old in occupied.get((key[0]+dx,key[1]+dy),[]):
                    if np.linalg.norm(point-old['point'])<max(2.,.65*min(q['radius'],old['radius'])):duplicate=True
        if duplicate:continue
        if all_tree.query(point)[0]<max(1.5,.75*q['radius']):continue
        occupied.setdefault(key,[]).append(q);accepted.append(q)
    accepted.sort(key=lambda q:(round(float(q['point'][1]),5),round(float(q['point'][0]),5)))
    if len(accepted)>12000:accepted=accepted[:12000]
    inv=np.asarray(model['inverseHomography']);out=[]
    for i,q in enumerate(accepted):
        point=q.pop('point');source=_project(point[None,:],inv)[0]
        # Bounding markers use transported radius axes, never a filled polygon.
        axis=_project(np.array([point+[q['radius'],0],point+[0,q['radius']]]),inv)
        rsource=float(np.mean(np.linalg.norm(axis-source,axis=1)))
        out.append(dict(id='M'+str(i+1),x=float(source[0]),y=float(source[1]),
            rectifiedX=float(point[0]),rectifiedY=float(point[1]),sourceRadius=rsource,
            status='review',**q))
    warnings=['missing_review_only']
    marked=markup_fraction(rgb)>.0005
    if marked:
        warnings.append('annotated_source_warning')
        for c in out:c['confidence']*=.45
    if review_markers:
        warnings.append('outer_boundary_unresolved')
        out.extend(review_markers)
    notify('missingComplete',100,len(out),len(out))
    return dict(candidates=out,warnings=warnings,method='multi-scale-normalized-LoG-photo-support-and-local-opposing-pair-consensus',
        coordinateSystem=model['coordinateSystem'],annotatedSource=bool(marked))
