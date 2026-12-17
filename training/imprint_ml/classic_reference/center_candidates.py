"""Observed photo peaks, class-specific scales and bounded one-to-one centers.

Grid positions only open search windows. They never supply a contour or an
unobserved instance. No fixture IDs, centers or accepted polygons are read.
"""
import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_laplace, maximum_filter, label, center_of_mass, map_coordinates
from scipy.signal import fftconvolve
from scipy.spatial import cKDTree
from scipy.optimize import linear_sum_assignment
from scipy.special import logsumexp
from shapely.geometry import Polygon,Point
from shapely import contains_xy
from shapely.strtree import STRtree
from dark_ring_trace import circle_kernels
from joint_dark_ring import _base as photo_ring_bank
from boundary_evidence import boundary_quality,working_scale,normal_boundary_quality,phase_boundary_quality
from quality_tools import _evidence,_grid_gaps
from adaptive_outer_trace import AdaptiveOuterTracer

def class_standards(candidates,manual_pitch=0.):
    reliable=[]
    for i,c in enumerate(candidates):
        q=np.asarray(c['polygon']);wh=np.ptp(q,axis=0);area=abs(np.sum(q[:,0]*np.roll(q[:,1],-1)-q[:,1]*np.roll(q[:,0],-1)))*.5
        perimeter=np.linalg.norm(np.roll(q,-1,axis=0)-q,axis=1).sum();circ=4*np.pi*area/max(perimeter*perimeter,1e-9)
        c['observedRadius']=float(np.sqrt(area/np.pi));c['seedCircularity']=float(circ)
        c['mergedReview']=bool(max(wh)/max(1.,min(wh))>1.85 or circ<.42)
        if not c['mergedReview'] and circ>.65 and c['observedRadius']>=2.0 and c.get('kind')!='internal':reliable.append(i)
    if not reliable:return []
    values=np.log([candidates[i]['observedRadius'] for i in reliable]);groups=[np.arange(len(values))]
    # Split only clearly separated observed size populations. Weak fragments
    # never define the population, scale, or nearest-neighbor period.
    for _ in range(2):
        best=None
        for k,g in enumerate(groups):
            if len(g)<24:continue
            a,b=np.quantile(values[g],[.25,.75])
            for j in range(12):
                lab=abs(values[g]-b)<abs(values[g]-a)
                if min(np.sum(lab),np.sum(~lab))<10:break
                a,b=np.median(values[g][~lab]),np.median(values[g][lab])
            if min(np.sum(lab),np.sum(~lab))<10 or abs(b-a)<np.log(1.32):continue
            # A global MAD is dominated by the majority type and can discard a
            # genuine smaller population. Compare actual mixture likelihoods
            # (including weights/variance), not a pooled-median reduction.
            v=values[g];means=np.array([a,b]);variances=np.array([max(np.var(v[~lab]),.025**2),max(np.var(v[lab]),.025**2)]);weights=np.array([np.mean(~lab),np.mean(lab)])
            for iteration in range(40):
                terms=np.log(weights)[None,:]-.5*np.log(2*np.pi*variances)[None,:]-.5*(v[:,None]-means)**2/variances
                norm=logsumexp(terms,axis=1);responsibility=np.exp(terms-norm[:,None]);counts=responsibility.sum(0)
                weights=counts/len(v);means=(responsibility*v[:,None]).sum(0)/counts
                variances=np.maximum((responsibility*(v[:,None]-means)**2).sum(0)/counts,.025**2)
            variance=max(float(np.var(v)),.025**2);one=-.5*np.sum(np.log(2*np.pi*variance)+(v-np.mean(v))**2/variance)
            terms=np.log(weights)[None,:]-.5*np.log(2*np.pi*variances)[None,:]-.5*(v[:,None]-means)**2/variances
            two=float(logsumexp(terms,axis=1).sum());bic_gain=(2*two-5*np.log(len(v)))-(2*one-2*np.log(len(v)))
            lab=np.argmax(terms,axis=1).astype(bool)
            if min(np.sum(lab),np.sum(~lab))<10:continue
            if bic_gain>10 and abs(means[1]-means[0])>np.log(1.32) and (best is None or bic_gain>best[0]):best=(bic_gain,k,g[~lab],g[lab])
        if best is None:break
        _,k,g0,g1=best;groups.pop(k);groups.extend([g0,g1])
    groups.sort(key=lambda g:float(np.median(values[g])));standards=[]
    for k,g in enumerate(groups):
        indices=np.array(reliable)[g];xy=np.array([candidates[i]['seed'] for i in indices]);r=float(np.median(np.exp(values[g])))
        if len(xy)>2:
            nn=cKDTree(xy).query(xy,k=2)[0][:,1];good=nn[nn>2*r*.85]
            pitch=float(np.median(good)) if len(good) else 3.4*r
            regularity=float(np.median(abs(nn-np.median(nn)))/max(np.median(nn),1))
        else:pitch=3.4*r;regularity=1.;good=np.empty(0)
        standards.append(dict(visualClass=chr(65+k),radius=r,pitch=max(5.,pitch),arrayPitch=max(5.,pitch),fitPitch=max(5.,min(3.4*r,pitch)),arrayRegularity=regularity,topologyReliable=bool(regularity<.16 and len(xy)>=12 and len(good)>=.7*len(xy)),reliableCount=len(indices),anchorIndices=indices.tolist()))
    if manual_pitch>0:
        for s in standards:
            s['measuredArrayPitch']=s['arrayPitch'];s['pitchSource']='manual_parameter'
            s['pitch']=s['arrayPitch']=float(manual_pitch)
            s['fitPitch']=max(5.,min(3.4*s['radius'],float(manual_pitch)))
    reliable_scales=[i for i,s in enumerate(standards) if s['topologyReliable']]
    for s in standards:
        # A smaller binary core caused by glare is not a new physical owner.
        # When a reliable array exists, scattered size populations remain
        # provisional until the original photograph supplies an array-scale
        # center. Independent reliable classes retain their own standards.
        s['ownershipEligible']=not reliable_scales or s['topologyReliable']
    med=np.array([s['radius'] for s in standards])
    for c in candidates:
        ix=int(np.argmin(abs(np.log(np.maximum(c['observedRadius'],.5)/med))));s=standards[ix]
        if not s['ownershipEligible']:
            c['provisionalVisualClass']=s['visualClass']
            ix=min(reliable_scales,key=lambda i:abs(np.log(max(c['observedRadius'],.5)/standards[i]['radius'])))
            s=standards[ix]
        c['visualClass']=s['visualClass'] if not c['mergedReview'] and 'provisionalVisualClass' not in c else 'unresolved'
        c['classIndex']=ix;c['localPitch']=s['fitPitch'];c['arrayPitch']=s['arrayPitch'];c['classRadius']=s['radius']
    return standards

def _center_evidence(gray,xy,radius,rms,direction):
    if not len(xy):return np.empty(0),np.empty(0)
    angles=np.arange(40)*2*np.pi/40;u=np.column_stack([np.cos(angles),np.sin(angles)])
    noise=np.maximum(2.,map_coordinates(rms,[xy[:,1],xy[:,0]],order=1,mode='nearest')*.16)
    best=np.zeros(len(xy));best_support=np.zeros(len(xy));h,w=gray.shape
    for ratio in [.85,1.15,1.45,1.75]:
        pp=xy[:,None,None,:]+u[None,:,None,:]*(radius*ratio*np.array([.30,.90,1.35])[None,None,:,None])
        known=((pp[:,:,:,0]>=0)&(pp[:,:,:,0]<=w-1)&(pp[:,:,:,1]>=0)&(pp[:,:,:,1]<=h-1)).all(2)
        values=map_coordinates(gray,[pp[:,:,:,1],pp[:,:,:,0]],order=1,mode='nearest')
        inside,rim,outside=values[:,:,0],values[:,:,1],values[:,:,2]
        # One coherent appearance per object. A maximum at EACH angle can
        # incorrectly assemble unrelated neighbor/stripe edges into a circle.
        for response in [direction*(inside-outside),np.minimum(inside-rim,outside-rim)]:
            support=np.sum((response>noise[:,None])&known,axis=1)/np.maximum(known.sum(1),1)
            strength=np.median(np.maximum(response,0),axis=1)
            score=support*np.clip(strength/(noise*3),0,1)*np.clip(known.mean(1)/.85,0,1)
            update=score>best;best[update]=score[update];best_support[update]=support[update]
    return best,best_support

def _macro_body_proof(q,s,tracer,gray,rms,foreground):
    """An actual bright body may prove itself without a surrounding lattice."""
    scale=working_scale(s['radius'],s['fitPitch'])
    if foreground is None or s['radius']<16. or q['evidence']<.9 or q.get('support',0)<.9:return None
    center=np.asarray(q['point'],float)
    try:fit=tracer.fit(center,s['fitPitch'],search_fraction=0.)
    except (ValueError,np.linalg.LinAlgError):return None
    shape=Polygon(fit['polygon']);expected_area=float(np.pi*s['radius']**2)
    valid=bool(shape.is_valid and not shape.is_empty and shape.contains(Point(center)))
    ratio=float(shape.area/max(expected_area,1e-9))
    if not valid or fit['mode']!='bright_body' or not .30<=ratio<=3.:return None
    noise=max(2.,float(map_coordinates(rms,[[center[1]],[center[0]]],order=1,mode='nearest')[0])*.16)
    quality,boundary=boundary_quality(fit['polygon'],center,gray,'bright_body',noise,max(1.,scale))
    x0,y0,x1,y1=shape.bounds;h,w=foreground.shape
    x0=max(0,int(np.ceil(x0)));y0=max(0,int(np.ceil(y0)));x1=min(w,int(np.floor(x1))+1);y1=min(h,int(np.floor(y1))+1)
    inside_count=supported=0
    for ya in range(y0,y1,128):
        yy,xx=np.mgrid[ya:min(ya+128,y1),x0:x1];inside=contains_xy(shape,xx,yy)
        inside_count+=int(inside.sum());supported+=int(np.count_nonzero(inside&(foreground[ya:min(ya+128,y1),x0:x1]>0)))
    support=float(supported/max(inside_count,1))
    return dict(passed=bool(quality>=.65 and support>=.45),quality=quality,foregroundSupport=support,
        sampledInteriorPixels=inside_count,area=float(shape.area),classAreaRatio=ratio,workingScale=scale,observedBodyRadius=float(s['radius']),
        boundaryMode=fit['mode'],boundaryEvidence=boundary,center=center.tolist(),
        reason='accepted_by_photo_body_not_grid' if quality>=.65 and support>=.45 else 'macro_photo_body_proof_insufficient')

def _merge_native_photo_bodies(bodies,legacy,standards,records,p,image_shape,source_candidates=None,notify=None):
    """One measured photograph silhouette owns its actual interior once.

    An old threshold fragment or free radial child inside that independently
    supported shape is not a second physical owner. Association uses actual
    polygons, never a fixture center, an ideal circle or a missing-grid slot.
    """
    if not bodies:return legacy
    h,w=image_shape;valid=[];anchor_sources=source_candidates if source_candidates is not None else legacy;shape_cache={}
    def polygon_index(rows):
        polygons={};positions=[];shapes=[]
        for k,c in enumerate(rows):
            if notify and k%256==0:notify('centers',40,k+1,len(rows))
            q=c.get('polygon')
            if q is None or c.get('kind')=='internal' or len(q)<3:continue
            key=id(q)
            if key not in shape_cache:
                shape=Polygon(q);shape_cache[key]=shape if shape.is_valid else None
            shape=shape_cache[key]
            if shape is None:continue
            if not shape.is_valid:continue
            polygons[k]=shape;positions.append(k);shapes.append(shape)
        return polygons,positions,STRtree(shapes)
    legacy_polygons,legacy_positions,legacy_tree=polygon_index(legacy)
    if anchor_sources is legacy:source_polygons,source_positions,source_tree=legacy_polygons,legacy_positions,legacy_tree
    else:source_polygons,source_positions,source_tree=polygon_index(anchor_sources)
    def nearby(shape,tree,positions):
        # Original row order preserves the former first-eligible/tie policy.
        return sorted(positions[int(j)] for j in tree.query(shape,predicate='intersects'))
    for body_no,b in enumerate(bodies):
        if notify and body_no%128==0:notify('centers',40,body_no+1,len(bodies))
        q=np.asarray(b.get('polygon'),float);center=np.asarray(b.get('point'),float)
        if q.ndim!=2 or q.shape[1]!=2 or len(q)<3 or center.shape!=(2,) or not np.isfinite(q).all() or not np.isfinite(center).all():
            records.append(dict(stage='native_photo_body',reason='invalid_native_geometry'));continue
        shape=Polygon(q);evidence=b.get('evidence');support=b.get('support')
        if (not shape.is_valid or shape.area<=0 or not shape.contains(Point(center)) or
            evidence is None or support is None or not np.isfinite([evidence,support]).all() or
            not 0<=evidence<=1 or not 0<=support<=1):
            records.append(dict(stage='native_photo_body',reason='native_geometry_or_assessed_evidence_invalid',center=center.tolist()));continue
        if float(evidence)<.65 or float(support)<.70:
            records.append(dict(stage='native_photo_body',reason='native_evidence_below_admission_threshold',center=center.tolist(),evidence=float(evidence),support=float(support)));continue
        radius=float(np.sqrt(shape.area/np.pi))
        if radius<16.:continue
        polarity=b.get('sourcePolarity')
        if polarity not in ('bright','dark'):
            records.append(dict(stage='native_photo_body',reason='native_source_polarity_invalid',center=center.tolist()));continue
        if not p.get('recoverVisible',True):
            anchored=False
            for k in nearby(shape,source_tree,source_positions):
                c=anchor_sources[k];raw=source_polygons[k]
                if c.get('modelArea',0)<.25*shape.area:continue
                if raw.is_valid and shape.covers(raw.centroid) and raw.intersection(shape).area/max(raw.area,1e-9)>=.65:anchored=True;break
            if not anchored:
                records.append(dict(stage='native_photo_body',reason='native_new_recovery_disabled',center=center.tolist()));continue
        # A closed connected foreground contour can still enclose TWO real
        # touching bodies. It may not replace independently photo-supported,
        # separated observed bodies merely because its outer perimeter closes.
        supported=[]
        for k in nearby(shape,legacy_tree,legacy_positions):
            c=legacy[k];raw=legacy_polygons[k]
            proof=max(c.get('photoCenterEvidence',0.),c.get('unmatchedBoundaryProof',{}).get('quality',0.))
            if c.get('mergedReview') or c.get('provisionalVisualClass') or c.get('modelArea',0)<.20*shape.area or proof<.75:continue
            observed_radius=float(np.sqrt(raw.area/np.pi))
            if observed_radius<.75*max(float(c.get('classRadius',observed_radius)),1e-9):continue
            seed=np.asarray(c['seed'],float)
            if raw.is_valid and raw.contains(Point(seed)) and shape.covers(Point(seed)) and raw.intersection(shape).area/max(raw.area,1e-9)>=.8:
                supported.append((raw,seed,float(np.sqrt(raw.area/np.pi))))
        multiple=False
        for k,(a,ac,ar) in enumerate(supported):
            for bb,bc,br in supported[k+1:]:
                overlap=a.intersection(bb).area/max(min(a.area,bb.area),1e-9)
                if overlap<=.05 and np.linalg.norm(ac-bc)>=.9*(ar+br):multiple=True;break
            if multiple:break
        if multiple:
            records.append(dict(stage='native_photo_body',reason='native_closed_region_contains_multiple_supported_bodies',center=center.tolist(),existingCenters=[x[1].tolist() for x in supported]));continue
        ci=int(b.get('classIndex',-1))
        if not 0<=ci<len(standards):
            records.append(dict(stage='native_photo_body',reason='native_class_unresolved',center=center.tolist()));continue
        border=bool(q[:,0].min()<=p['borderMargin'] or q[:,1].min()<=p['borderMargin'] or q[:,0].max()>=w-1-p['borderMargin'] or q[:,1].max()>=h-1-p['borderMargin'])
        if border and p['borderExclusion']:
            records.append(dict(stage='native_photo_body',reason='native_border_exclusion',center=center.tolist()));continue
        valid.append((b,shape,center,ci,radius,border))
    if not valid:return legacy
    # Native extractor evidence, then deterministic source position. Neither
    # area nor old angularSupport is a surrogate for photo boundary quality.
    valid.sort(key=lambda x:(-bool(x[0].get('nativeBoundaryEvidence',{}).get('confirmedBoundaryLocalization',False)),
        -round(float(x[0].get('confidence',x[0]['evidence'])),10),-round(float(x[0]['support']),10),round(float(x[2][1]),5),round(float(x[2][0]),5)))
    selected=[];selected_boxes=[]
    for row in valid:
        b,shape,center,ci,radius,border=row;duplicate=None;box=shape.bounds
        for other,ob in zip(selected,selected_boxes):
            if box[2]<ob[0] or ob[2]<box[0] or box[3]<ob[1] or ob[3]<box[1]:continue
            os=other[1]
            if not shape.intersects(os):continue
            overlap=shape.intersection(os).area
            if overlap/max(shape.area+os.area-overlap,1e-9)>.55 or (shape.contains(Point(other[2])) and os.contains(Point(center))):duplicate=other;break
        if duplicate is None:selected.append(row);selected_boxes.append(box)
        else:records.append(dict(stage='native_photo_body',reason='duplicate_native_photo_boundary',center=center.tolist(),retainedCenter=duplicate[2].tolist()))
    shapes=[x[1] for x in selected];tree=STRtree(shapes);removed=set();associations={i:[] for i in range(len(selected))}
    for k,c in enumerate(legacy):
        if notify and k%256==0:notify('centers',40,k+1,len(legacy))
        if c.get('kind')=='internal':continue
        center=np.asarray(c['seed'],float);poly=c.get('polygon');raw=legacy_polygons.get(k)
        found=set(int(i) for i in tree.query(Point(center),predicate='covered_by'))
        if raw is not None and raw.is_valid:
            for i in tree.query(raw,predicate='intersects'):
                if shapes[i].covers(raw.centroid) and raw.intersection(shapes[i]).area/max(raw.area,1e-9)>=.65:found.add(int(i))
        if not found:continue
        ranks=[]
        for i in found:
            shape=shapes[i];intersection=raw.intersection(shape).area if raw is not None and raw.is_valid else 0.
            contained_fraction=intersection/max(raw.area,1e-9) if raw is not None and raw.is_valid else 0.
            if raw is not None and raw.is_valid and contained_fraction<.5:
                removed.add(k)
                records.append(dict(stage='association',reason='legacy_peak_inside_other_native_body_requires_review',sourceIndex=c.get('sourceIndex'),center=center.tolist(),nativeCenter=selected[i][2].tolist(),observedPolygon=np.asarray(poly).tolist()))
                continue
            iou=intersection/max(raw.area+shape.area-intersection,1e-9) if raw is not None and raw.is_valid else 0.
            ranks.append((iou,-float(np.linalg.norm(center-selected[i][2]))/max(selected[i][4],1),i))
        if not ranks:continue
        _,_,i=max(ranks);removed.add(k);associations[i].append(k)
        records.append(dict(stage='association',reason='actual_native_silhouette_replaces_legacy_owner',sourceIndex=c.get('sourceIndex'),seedSource=c.get('seedSource'),center=center.tolist(),nativeCenter=selected[i][2].tolist(),mergeGroup=c.get('mergeGroup')))
    result=[c for k,c in enumerate(legacy) if k not in removed]
    used_sources=set()
    for i,(b,shape,center,ci,radius,border) in enumerate(selected):
        if notify and i%128==0:notify('centers',40,i+1,len(selected))
        s=standards[ci];peers=[]
        for k in associations[i]:
            c=legacy[k];poly=c.get('polygon')
            if poly is None or c.get('sourceIndex') is None or c.get('sourceIndex') in used_sources:continue
            raw=legacy_polygons.get(k)
            if raw is None:continue
            if not raw.is_valid:continue
            intersection=raw.intersection(shape).area;score=intersection/max(raw.area+shape.area-intersection,1e-9)
            peers.append((score,-bool(c.get('mergedReview')),k))
        peer=legacy[max(peers)[2]] if peers else None
        if peer is None:
            candidates=[]
            for k in nearby(shape,source_tree,source_positions):
                c=anchor_sources[k];raw=source_polygons[k]
                if c.get('sourceIndex') is None or c.get('sourceIndex') in used_sources:continue
                if not raw.is_valid or not shape.covers(raw.centroid):continue
                intersection=raw.intersection(shape).area
                if intersection/max(raw.area,1e-9)<.65:continue
                candidates.append((intersection/max(raw.area+shape.area-intersection,1e-9),c))
            if candidates:peer=max(candidates,key=lambda x:x[0])[1]
        source=peer.get('sourceIndex') if peer else None
        if source is not None:used_sources.add(source)
        q=np.asarray(b['polygon'],float).copy();perimeter=shape.length
        body_evidence=dict(sourcePolarity=b.get('sourcePolarity'),appearance=b.get('appearance','unresolved'),nativeBoundaryEvidence=b.get('nativeBoundaryEvidence'),provenance=b.get('provenance'),radius=radius,
            evidence=float(b['evidence']),support=float(b['support']),confidence=float(b.get('confidence',b['evidence'])))
        result.append(dict(seed=center.copy(),polygon=q,observedBoundaryPolygon=q.copy(),kind='external',sourceIndex=source,parentIndex=peer.get('parentIndex') if peer else None,
            status='review' if b.get('reviewReasons') else 'valid',reviewReasons=list(b.get('reviewReasons',[])),border=border,quality=None,boundaryMode='unassessed_native_photo_body',
            modelArea=float(shape.area),observedRadius=radius,seedCircularity=float(4*np.pi*shape.area/max(perimeter*perimeter,1e-9)),mergedReview=False,
            visualClass=s['visualClass'],classIndex=ci,classRadius=s['radius'],localPitch=s['fitPitch'],arrayPitch=s['arrayPitch'],
            expectedCenter=center.tolist(),observedCenter=center.tolist(),seedSource='native_photo_body',physicalRole='unknown',
            photoCenterEvidence=float(b['evidence']),appearancePrior=b.get('appearance','unresolved'),appearanceMode=b.get('appearance','unresolved'),
            nativePhotoBody=True,photoBodyEvidence=body_evidence,
            photoObservationKey=f"native:{ci}:{center[0]:.5f}:{center[1]:.5f}",candidateId=f"native:{ci}:{center[0]:.5f}:{center[1]:.5f}"))
        records.append(dict(stage='native_photo_body',reason='native_original_photo_silhouette_admitted',center=center.tolist(),sourceIndex=source,visualClass=s['visualClass'],area=float(shape.area),photoBodyEvidence=body_evidence))
    return result

def _raw_center_move_guard(candidate,old,proposed):
    """Do not lose an already owned measured source shape during late locate.

    This veto does not admit a candidate, infer a new class, or certify a
    threshold fragment as a body. Original photo, fitting and geometry gates
    still decide whether this existing source observation survives.
    """
    raw=candidate.get('polygon')
    if raw is None or candidate.get('modelArea',0)<=0:return None
    old=np.asarray(old,float);proposed=np.asarray(proposed,float)
    if old.shape!=(2,) or proposed.shape!=(2,) or not np.isfinite(old).all() or not np.isfinite(proposed).all():return None
    raw=np.asarray(raw,float)
    if raw.ndim!=2 or raw.shape[1]!=2 or len(raw)<3 or not np.isfinite(raw).all():return None
    shape=Polygon(raw)
    if not shape.is_valid or shape.area<=0:return None
    if not shape.contains(Point(old)) or shape.contains(Point(proposed)):return None
    return dict(method='late-photo-center-move-preserves-existing-source-owner',
        reason='photo_center_refinement_left_observed_shape_retained_owned_center',
        retainedCenter=np.asarray(old,float).tolist(),proposedCenter=np.asarray(proposed,float).tolist(),
        rawArea=float(shape.area),oldCenterStrictlyInside=True,proposedCenterStrictlyInside=False,
        proposedCenterCovered=bool(shape.covers(Point(proposed))),
        proposedDistanceToRaw=float(shape.distance(Point(proposed))),candidateAdmittedByThisGuard=False,
        rawPolygonUnchanged=True,physicalIdentityEstablished=False)


def _center_ownership_arbitration(candidate,old,proposed,standard,tracer,gray,rms,foreground,direction=1,signed_gray=None):
    """Require actual photo boundaries for a whole body or an owned source.

    A threshold fragment is not an independently closed body. Called only
    when a macro late proposal leaves a valid raw path owning its old point.
    With neither proof the source remains a review window, not a shared owner.
    """
    old=np.asarray(old,float);proposed=np.asarray(proposed,float);raw=np.asarray(candidate['polygon'],float)
    shape=Polygon(raw);signed=signed_gray if signed_gray is not None else gray if direction==1 else -gray
    def noise_at(point):
        return max(2.,float(map_coordinates(rms,[[point[1]],[point[0]]],order=1,mode='nearest')[0])*.16)
    def actual_path(q,noise,allow_ring=False):
        a=Polygon(q);scale=max(1.,min(3.,np.sqrt(a.area/np.pi)/12.))
        quality,evidence=normal_boundary_quality(q,signed,noise,scale)
        passed=bool(quality>=.65 and evidence.get('medianPeakDistancePx',3.)<=1. and
            evidence.get('edgeLocalizationSupport',0.)>=.75 and evidence.get('medianBoundaryContrast',0.)>=max(4.,noise))
        result=dict(passed=passed,quality=quality,normal=evidence,noiseEstimate=noise,area=float(a.area))
        if allow_ring:
            from photo_body_candidates import _ring_contrast
            phase_quality,phase=phase_boundary_quality(q,signed,noise,scale);rgb=_ring_contrast(q,tracer.rgb)
            ring=bool(phase_quality>=.65 and phase.get('medianPeakDistancePx',3.)<=1. and
                phase.get('edgeLocalizationSupport',0.)>=.75 and rgb.get('support',0.)>=.75 and
                rgb.get('medianContrast',0.)>=6. and rgb.get('rgbAgreement',0)>=2)
            result.update(passed=passed or ring,phaseQuality=phase_quality,phase=phase,RGBDarkRim=rgb,annularEvidencePassed=ring)
        return result
    own=actual_path(raw,noise_at(old),candidate.get('appearancePrior') in ('dark_ring','joint_dark_ring'))
    if own['passed']:
        # A validated source already determines the decision. Do not fit an
        # unrelated larger template on a potentially flat background solely
        # for diagnostics: reference-DP ties there have no physical meaning.
        return dict(method='actual-original-photo-whole-versus-owned-source',decision='retained_owned_source',
            inputCenter=old.tolist(),proposedCenter=proposed.tolist(),originalRawArea=float(shape.area),
            proposedContinuousEvidence=None,proposedContinuousSupport=None,
            ownedSourceBoundary=own,proposedWholeBoundary=None,proposedWholeRawCoverage=None,
            macroBodyProof=None,wholeProposalNotEvaluatedReason='reliable_owned_source_has_priority',
            originalPixelsUnchanged=True,physicalClassInferred=False,centerForcedToGrid=False,unobservedBoundaryInvented=False)
    ev,su=_center_evidence(gray,proposed[None,:],standard['radius'],rms,direction)
    observed=dict(point=proposed.copy(),evidence=float(ev[0]),support=float(su[0]))
    # Keep the actual path returned by the existing proof for a second,
    # independent narrow-edge test. No reference or prior accepted path is used.
    class RecordedTracer:
        fit_result=None
        def fit(self,*args,**kwargs):
            self.fit_result=tracer.fit(*args,**kwargs)
            return self.fit_result
    recorded=RecordedTracer();macro=_macro_body_proof(observed,standard,recorded,signed,rms,foreground)
    fit=recorded.fit_result
    # The existing proof has already rejected weak evidence, absent context,
    # or a non-macro class before fitting. A forced fallback fit could never
    # make that proposal admissible and creates irrelevant flat-field DP ties.
    whole=None;coverage=None
    if fit is not None:
        q=np.asarray(fit.get('polygon'),float);body=Polygon(q)
        if body.is_valid and body.area>0 and body.contains(Point(proposed)):
            whole=actual_path(q,noise_at(proposed),fit.get('mode') in ('dark_ring','joint_dark_ring'))
            coverage=float(body.intersection(shape).area/max(shape.area,1e-9))
            if fit.get('mode') in ('dark_ring','joint_dark_ring'):
                quality,evidence=boundary_quality(q,proposed,signed,'dark_ring',noise_at(proposed),max(1.,working_scale(standard['radius'],standard['fitPitch'])))
                area_ratio=float(body.area/max(np.pi*standard['radius']**2,1e-9))
                if foreground is not None:
                    h,w=foreground.shape;xx=np.clip(np.rint(raw[:,0]).astype(int),0,w-1);yy=np.clip(np.rint(raw[:,1]).astype(int),0,h-1)
                    anchor_support=float(np.mean(foreground[yy,xx]>0))
                else:anchor_support=0.
                annular_pass=bool(observed['evidence']>=.9 and observed['support']>=.9 and
                    .30<=area_ratio<=3. and quality>=.65 and anchor_support>=.9 and whole.get('annularEvidencePassed',False))
                macro=dict(passed=annular_pass,method='same-class-annular-original-photo-proof',quality=quality,
                    boundaryEvidence=evidence,classAreaRatio=area_ratio,observedAnchorForegroundSupport=anchor_support)
    moved=bool(macro is not None and macro.get('passed') and whole is not None and whole['passed'] and coverage>=.90)
    # A real small source wins a competing larger reference-class template.
    # Both paths being real is not permission to absorb an independent type.
    decision='retained_owned_source' if own['passed'] else 'moved_to_photographic_whole' if moved else 'review_only_ownership_unproven'
    return dict(method='actual-original-photo-whole-versus-owned-source',decision=decision,
        inputCenter=old.tolist(),proposedCenter=proposed.tolist(),originalRawArea=float(shape.area),
        proposedContinuousEvidence=observed['evidence'],proposedContinuousSupport=observed['support'],
        ownedSourceBoundary=own,proposedWholeBoundary=whole,proposedWholeRawCoverage=coverage,
        macroBodyProof=macro,originalPixelsUnchanged=True,physicalClassInferred=False,
        centerForcedToGrid=False,unobservedBoundaryInvented=False)


def observed_centers(rgb,candidates,p,extra=None,notify=None,observed_foreground=None):
    # Completion provenance belongs to this invocation, never a supplied or
    # replayed candidate. Do not mutate a caller's candidate dictionaries.
    candidates=[{k:(list(v) if k=='reviewReasons' else v) for k,v in c.items()
        if not (isinstance(k,str) and (k.startswith('nativePhotoSurvey') or k=='photoCenterOwnershipArbitration'))} for c in candidates]
    if notify:notify('centers',38,0,len(candidates))
    standards=class_standards(candidates,p.get('featurePitch',0.));records=[]
    if notify:notify('centers',38,len(candidates),len(candidates))
    if not standards:return candidates,standards,records
    native_bodies=[];native_survey_proof=None
    def survey_result(items):
        # Only a completed source survey establishes that the native channel
        # actually had an opportunity to measure an independent silhouette.
        # Direct fixed-kernel inputs do not acquire this production provenance.
        if native_survey_proof is not None:
            for item in items:
                covered=any(int(s['classIndex'])==int(item.get('classIndex',-1)) and
                    abs(float(s['radius'])-float(item.get('classRadius',0.)))<=1e-9
                    for s in native_survey_proof['coveredClasses'])
                if covered:
                    item['nativePhotoSurveyEvaluated']=True
                    item['nativePhotoSurveyVersion']=native_survey_proof['version']
                    item['nativePhotoSurveySourceSHA256']=native_survey_proof['sourcePixelSHA256']
        return items
    if any(s['radius']>=16. for s in standards):
        from photo_body_candidates import native_photo_bodies
        if notify:notify('centers',40,0,len(candidates))
        if observed_foreground is None:
            native_bodies,native_diagnostics=native_photo_bodies(rgb,standards,p,notify=notify)
        else:
            native_bodies,native_diagnostics=native_photo_bodies(rgb,standards,p,notify=notify,observed_foreground=observed_foreground)
        if native_diagnostics.get('actuallyCompleted') is True:
            import hashlib
            source_sha=hashlib.sha256(np.asarray(rgb).tobytes()).hexdigest()
            if (native_diagnostics.get('sourcePixelSHA256')!=source_sha or
                native_diagnostics.get('sourceShape')!=list(np.shape(rgb))):
                raise ValueError('Native source survey does not attest the current rectified photograph')
            if native_diagnostics.get('contextEvidenceAvailable') is not (observed_foreground is not None):
                raise ValueError('Native source survey context evidence does not match this invocation')
            covered=native_diagnostics.get('coveredClasses')
            version=native_diagnostics.get('version')
            if not isinstance(version,str) or not version or not isinstance(covered,list):
                raise ValueError('Native source survey completion metadata is incomplete')
            seen_classes=set()
            for entry in covered:
                ci=entry.get('classIndex') if isinstance(entry,dict) else None
                radius=entry.get('radius') if isinstance(entry,dict) else None
                if (type(ci) is not int or ci in seen_classes or not 0<=ci<len(standards) or
                    not isinstance(radius,(int,float)) or isinstance(radius,bool) or not np.isfinite(radius) or
                    standards[ci]['radius']<16. or abs(float(radius)-float(standards[ci]['radius']))>1e-9 or
                    entry.get('visualClass')!=standards[ci]['visualClass']):
                    raise ValueError('Native source survey class coverage is invalid')
                seen_classes.add(ci)
            if observed_foreground is not None:
                native_survey_proof={k:native_diagnostics[k] for k in
                    ('version','sourcePixelSHA256','sourceShape','coveredClasses','actuallyCompleted')}
        records.append(dict(stage='native_photo_body_scan',diagnostics=native_diagnostics))
        if notify:notify('centers',40,len(native_bodies),len(native_bodies))
    gray=gaussian_filter(np.asarray(rgb)[:,:,1:].astype(np.float64).mean(2),.4);h,w=gray.shape
    hp=gray-gaussian_filter(gray,p['backgroundRadius']);rms=np.sqrt(gaussian_filter(hp*hp,max(2.,p['rmsRadius'])))
    noise=np.maximum(2.,rms*.16);direction=1 if p['polarity']=='bright' else -1
    # Reuse immutable signed photograph fields. Multiplying a full macro
    # photograph once per unmatched contour is numerically redundant and
    # otherwise copies many terabytes while checking a large candidate set.
    signed_gray=gray if direction==1 else -gray
    signed_hp=hp if direction==1 else -hp
    if observed_foreground is not None and np.shape(observed_foreground)!=gray.shape:
        raise ValueError('Observed foreground must use rectified photograph coordinates')
    observations=[];maps=[]
    for ci,s in enumerate(standards):
        if not s['ownershipEligible']:
            maps.append((None,float('inf')))
            continue
        radius=s['radius'];pitch=s['pitch'];best=np.full(gray.shape,-np.inf,dtype=np.float32);mode=np.zeros(gray.shape,np.uint8)
        # Both raw-photograph bright-body and annulus responses are continuous.
        for ratio in [.75,1.,1.35,1.65]:
            rr=max(1.5,radius*ratio);sigma=max(.7,rr/np.sqrt(2))
            bright=(-sigma*sigma*gaussian_laplace(signed_hp,sigma)/np.maximum(rms,3.)).astype(np.float32)
            kernels=circle_kernels(rr);inside,rim,outside=[fftconvolve(gray,k,mode='same') for k in kernels]
            ring=(np.minimum(inside-rim,outside-rim)+.22*(inside-rim))/noise
            ring=np.maximum(ring,0).astype(np.float32);b=bright>best;best[b]=bright[b];mode[b]=0
            b=ring>best;best[b]=ring[b];mode[b]=1
        anchors=np.array([candidates[i]['seed'] for i in s['anchorIndices']]);measured=map_coordinates(best,[anchors[:,1],anchors[:,0]],order=1,mode='nearest')
        floor=max(.25,float(np.quantile(measured,.35))*.30)
        peaks=(best==maximum_filter(best,size=max(3,int(.42*pitch)|1)))&(best>floor)
        lab,n=label(peaks);xy=np.array(center_of_mass(peaks,lab,np.arange(1,n+1)))[:,::-1] if n else np.empty((0,2))
        score,support=_center_evidence(gray,xy,radius,rms,direction)
        for point,ev,su in zip(xy,score,support):
            x,y=np.rint(point).astype(int)
            if min(x,y,w-1-x,h-1-y)<1.3*radius:continue
            if ev<.40 or su<.65:continue
            # Parabolic interpolation of the *observed response*, not a move to
            # an ideal lattice position. Clamp to half a sample per axis.
            pos=point.copy()
            for axis in [0,1]:
                a,b=(best[y,x-1],best[y,x+1]) if axis==0 else (best[y-1,x],best[y+1,x]);v=best[y,x];den=a-2*v+b
                if den< -1e-8:pos[axis]+=.5*np.clip((a-b)/den,-1,1)
            observations.append(dict(point=pos,classIndex=ci,evidence=float(ev),support=float(su),response=float(best[y,x]),appearance='dark_ring' if mode[y,x] else 'bright_body'))
        maps.append((best,floor))
        if notify:notify('centers',38+int(2*(ci+1)/len(standards)),ci+1,len(standards))
    # Explicit visible review candidates open their own windows even if a very
    # faint real peak is below a board-wide response floor. They still need
    # independent raw-photo angular evidence and a subsequently fitted edge.
    for c in extra or []:
        if c.get('kind')!='visible_untraced':continue
        original=np.array([c['rectifiedX'],c['rectifiedY']],float)
        ci=min((i for i,s in enumerate(standards) if s['ownershipEligible']),key=lambda i:abs(np.log(max(c.get('radius',1),.5)/standards[i]['radius'])));s=standards[ci]
        reach=max(1,int(.2*s['pitch']));x,y=np.rint(original).astype(int)
        ax=max(0,x-reach);ay=max(0,y-reach);bx=min(w,x+reach+1);by=min(h,y+reach+1)
        if bx<=ax or by<=ay:continue
        field=maps[ci][0][ay:by,ax:bx];iy,ix=np.unravel_index(field.argmax(),field.shape)
        positions=np.vstack([original,[ax+ix,ay+iy]])
        ev,su=_evidence(signed_gray,positions,max(c.get('radius',s['radius']),1.5),rms);chosen=int(np.argmax(ev))
        if ev[chosen]<.30 or su[chosen]<.5:continue
        point=positions[chosen];xx,yy=np.rint(point).astype(int)
        observations.append(dict(point=point,classIndex=ci,evidence=float(ev[chosen]),support=float(su[chosen]),response=float(maps[ci][0][yy,xx]),appearance='unresolved'))
    # Cross-class peak NMS; ambiguous size keeps its observed class evidence.
    observations.sort(key=lambda q:(round(q['evidence'],10),round(q['response'],7),-round(float(q['point'][1]),5),-round(float(q['point'][0]),5)),reverse=True);kept=[];cells={};cell=max(2.,min(s['radius'] for s in standards))
    for q in observations:
        key=tuple(np.floor(q['point']/cell).astype(int));close=False
        for dx in range(-2,3):
            for dy in range(-2,3):
                for other in cells.get((key[0]+dx,key[1]+dy),[]):
                    r=min(standards[q['classIndex']]['radius'],standards[other['classIndex']]['radius'])
                    if np.linalg.norm(q['point']-other['point'])<max(1.5,.8*r):close=True
        if not close:kept.append(q);cells.setdefault(key,[]).append(q)
    observations=kept
    if not observations:return survey_result(_merge_native_photo_bodies(native_bodies,candidates,standards,records,p,rgb.shape[:2],source_candidates=candidates,notify=notify)),standards,records
    points=np.array([q['point'] for q in observations]);tree=cKDTree(points)
    # Expected grid windows are separate hypotheses. Only a photo peak is ever
    # returned as an observed center. No grid radius becomes a measured circle.
    expected=[]
    for ci,s in enumerate(standards):
        xy=np.array([candidates[i]['seed'] for i in s['anchorIndices']]);nn=cKDTree(xy).query(xy,k=2)[0][:,1] if len(xy)>1 else np.array([s['pitch']])
        regular=float(np.median(abs(nn-np.median(nn)))/max(s['pitch'],1))<.16
        if regular and len(xy)>=12:
            for point,support,votes in _grid_gaps(xy,s['pitch'],cKDTree(xy),(h,w)):
                expected.append((point,ci,'grid_window'))
    for c in extra or []:
        if c.get('kind')!='visible_untraced':continue
        point=np.array([c['rectifiedX'],c['rectifiedY']]);ci=int(np.argmin([abs(np.log(max(c.get('radius',1),.5)/s['radius'])) for s in standards]));expected.append((point,ci,'visible_untraced'))
    # Associate binary anchors to observed peaks one-to-one in small connected
    # ambiguity groups. Hungarian matching never allocates an N-by-N board.
    anchors=[(np.asarray(c['seed']),c['classIndex'],'binary') for c in candidates if c.get('kind')!='internal']
    source_indices=[i for i,c in enumerate(candidates) if c.get('kind')!='internal'];rows=anchors+expected
    phase_prediction={}
    for ci,s in enumerate(standards):
        anchor_xy=np.array([point for point,cls,origin in anchors if cls==ci]);observed_ci=[j for j,q in enumerate(observations) if q['classIndex']==ci and q['evidence']>=.6]
        if len(anchor_xy)<6 or len(observed_ci)<6:continue
        obs_tree=cKDTree(points[observed_ci]);dist,ix=obs_tree.query(anchor_xy);good=dist<.18*s['arrayPitch']
        ax=anchor_xy[good];delta=points[np.asarray(observed_ci)[ix[good]]]-ax
        if len(ax)<6:continue
        anchor_tree=cKDTree(ax);window=max(96.,6*s['arrayPitch'])
        # Overlapping local affine phase windows are a search prior only. Each
        # final observedCenter still comes from an independent photo response.
        for i,(point,cls,origin) in enumerate(rows):
            if notify and i%256==0:notify('centers',40,i+1,len(rows))
            if cls!=ci:continue
            local=anchor_tree.query_ball_point(point,window)
            if len(local)<6:continue
            if len(local)>64:local=anchor_tree.query(point,k=64)[1]
            coordinates=(ax[local]-point)/window;design=np.column_stack([np.ones(len(local)),coordinates]);values=delta[local]
            coeff=np.linalg.lstsq(design,values,rcond=None)[0]
            for _ in range(2):
                error=np.linalg.norm(values-design@coeff,axis=1);weights=np.minimum(1.,max(.25,np.median(error)*1.5)/np.maximum(error,1e-8))
                coeff=np.linalg.lstsq(design*weights[:,None],values*weights[:,None],rcond=None)[0]
            shift=coeff[0];shift*=min(1.,.18*s['arrayPitch']/max(np.linalg.norm(shift),1e-9));phase_prediction[i]=point+shift
        records.append(dict(stage='local_phase',visualClass=s['visualClass'],anchorCount=len(ax),windowRadius=window,method='overlapping_robust_local_affine_response_phase',observationsForcedToGrid=False))
    edges={};parent=np.arange(len(rows))
    def root(i):
        while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
        return i
    used_by={}
    anchor_shapes=[];anchor_tolerances=[]
    for source in source_indices:
        c=candidates[source];shape=Polygon(c['polygon'])
        # Preserve the observed geometry. A constructive GEOS buffer can
        # abort WASM on otherwise valid pixel contours; point distance needs
        # no new topology and uses the same bounded Euclidean tolerance.
        anchor_shapes.append(shape if shape.is_valid else None)
        anchor_tolerances.append(min(1.5,.1*c['classRadius']))
    for i,(point,ci,origin) in enumerate(rows):
        if notify and i%256==0:notify('centers',40,i+1,len(rows))
        distance=.27*standards[ci]['pitch'];search_center=phase_prediction.get(i,point);found=tree.query_ball_point(search_center,distance)
        found=[j for j in found if observations[j]['classIndex']==ci or np.linalg.norm(points[j]-point)<.65*standards[ci]['radius']]
        if i<len(source_indices):
            allowed=[];shape=anchor_shapes[i];tolerance=anchor_tolerances[i]
            for j in found:
                query_point=Point(points[j])
                if shape is not None and (shape.covers(query_point) or shape.distance(query_point)<=tolerance):allowed.append(j)
                else:records.append(dict(stage='association',reason='photo_center_outside_observed_anchor_shape',sourceIndex=candidates[source_indices[i]].get('sourceIndex'),center=points[j].tolist(),anchorCenter=point.tolist()))
            found=allowed
        edges[i]=found
        for j in found:
            if j in used_by:parent[root(i)]=root(used_by[j])
            else:used_by[j]=i
    groups={}
    for i in range(len(rows)):groups.setdefault(root(i),[]).append(i)
    assigned={};used=set()
    for group_no,members in enumerate(groups.values()):
        if notify and group_no%256==0:notify('centers',40,group_no+1,len(groups))
        if len(members)>128:
            records.append(dict(stage='association',reason='large_ambiguous_group_review',count=len(members)));continue
        cols=sorted({j for i in members for j in edges[i]});cost=np.full((len(members),len(cols)+len(members)),3.)
        lookup={j:k for k,j in enumerate(cols)}
        for k,i in enumerate(members):
            point,ci,origin=rows[i]
            priority=-.05 if origin=='visible_untraced' else .05 if origin=='grid_window' else 0.
            # A merged strip is a search hypothesis, not stronger ownership
            # evidence than a compact measured body competing for one peak.
            # It may still open an otherwise unused window, but cannot steal
            # the only response and then discard it as an unproven fragment.
            if i<len(source_indices):
                raw=candidates[source_indices[i]]
                if raw.get('mergedReview') or raw.get('provisionalVisualClass'):priority+=1.
            for j in edges[i]:cost[k,lookup[j]]=np.linalg.norm(points[j]-phase_prediction.get(i,point))/standards[ci]['pitch']-.08*observations[j]['evidence']+priority
        rr,cc=linear_sum_assignment(cost)
        for a,b in zip(rr,cc):
            if b<len(cols) and cost[a,b]<1:assigned[members[a]]=cols[b];used.add(cols[b])
    result=[]
    for i,c in enumerate(candidates):
        c=dict(c);c['expectedCenter']=np.asarray(c['seed']).tolist();c['seedSource']='candidate_binary';c['physicalRole']='unknown'
        if c.get('kind')=='internal':result.append(c);continue
        c['_sourceIndex']=i;result.append(c)
    index_to_row={source:k for k,source in enumerate(source_indices)}
    for item_no,c in enumerate(result):
        if notify and item_no%256==0:notify('centers',40,item_no+1,len(result))
        if '_sourceIndex' not in c:continue
        i=c.pop('_sourceIndex');row=index_to_row[i]
        c['phasePredictedCenter']=phase_prediction.get(row,np.asarray(c['seed'])).tolist()
        if row in assigned:
            q=observations[assigned[row]];observed=q['point'].copy();old=np.asarray(c['seed']).copy()
            # A broad/competing response can peak off-center inside a large
            # clear body. Do not displace a good binary center unless the new
            # center also improves opposing-ray symmetry on the fixed photo.
            if not c['mergedReview'] and not c.get('provisionalVisualClass') and c.get('seedCircularity',0)>.65:
                angles=np.arange(32)*2*np.pi/32;directions=np.column_stack([np.cos(angles),np.sin(angles)])
                radii=c['classRadius']*np.array([.55,.8,1.,1.2])
                costs=[]
                for center in [old,observed]:
                    pp=center+directions[:,None,:]*radii[None,:,None]
                    v=map_coordinates(hp,[pp[:,:,1],pp[:,:,0]],order=1,mode='reflect')
                    costs.append(float(np.median(abs(v-np.roll(v,16,axis=0)))))
                if costs[1]>=.9*costs[0]-.05:observed=old
                c['centerAssociationEvidence']={'oldOpposingRayError':costs[0],'newOpposingRayError':costs[1],'responsePeak':q['point'].tolist(),'originalObservedAnchorRetained':bool(np.array_equal(observed,old))}
            c['seed']=observed;c['observedCenter']=observed.tolist();c['photoCenterEvidence']=q['evidence'];c['seedSource']='binary_plus_continuous_photo';c['appearancePrior']=q['appearance'];c['photoObservationKey']=_observation_key(q)
            s=standards[q['classIndex']]
            c.update(visualClass=s['visualClass'],classIndex=q['classIndex'],classRadius=s['radius'],localPitch=s['fitPitch'],arrayPitch=s['arrayPitch'])
        else:
            c['observedCenter']=np.asarray(c['seed']).tolist();c['photoCenterEvidence']=0.;c['reviewReasons'].append('center_response_unmatched_requires_review')
            # Even a non-merged fragment can have an almost square box and a
            # plausible radius. It cannot become a second owner inside a
            # photo-supported instance merely because its binary contour is
            # compact. An isolated generic contour may instead prove a full
            # boundary directly on the photograph.
            nearby=tree.query_ball_point(np.asarray(c['seed']),.45*c['arrayPitch'])
            duplicate=any(j in used and observations[j]['classIndex']==c['classIndex'] for j in nearby)
            noise=max(2.,float(map_coordinates(rms,[[c['seed'][1]],[c['seed'][0]]],order=1,mode='nearest')[0])*.16)
            scale=max(1.,working_scale(c['classRadius'],c['localPitch']))
            qualities=[boundary_quality(c['polygon'],c['seed'],signed_gray,mode,noise,scale)[0] for mode in ['bright_body','dark_ring']]
            c['unmatchedBoundaryProof']=dict(quality=max(qualities),nearExistingPhotoOwner=duplicate,sampleScale=scale)
            c['_ownershipUnproven']=bool(c.get('mergedReview') or c.get('provisionalVisualClass') or duplicate or max(qualities)<.95)
        if c['mergedReview']:c['reviewReasons'].append('merged_or_elongated_candidate')
    for i,(point,ci,origin) in enumerate(expected,len(anchors)):
        if i not in assigned:records.append(dict(stage='center_window',reason='no_photo_supported_center',seedSource=origin,expectedCenter=point.tolist()));continue
        j=assigned[i];q=observations[j];s=standards[ci]
        result.append(_new_observation(q,s,ci,origin,point))
    # A merged foreground region is a topology question. Retain its observed
    # fallback until at least two independently photo-supported centers have
    # also acquired valid boundaries. No edge nudge is used as a split.
    observation_owner={j:result[source_indices[row]] for row,j in assigned.items() if row<len(anchors)}
    split_children=[]
    for c in list(result):
        if not c.get('mergedReview') or c.get('polygon') is None:continue
        shape=Polygon(c['polygon']);point=np.asarray(c['seed']);reach=float(np.linalg.norm(np.ptp(c['polygon'],axis=0))*.6)
        inside=[j for j in tree.query_ball_point(point,reach) if observations[j]['evidence']>=.65 and observations[j].get('support',0)>=.7 and shape.covers(Point(points[j]))]
        if len(inside)<2:
            if len(inside)==1:
                owner=observation_owner.get(inside[0])
                if owner is not None and owner is not c and not owner.get('mergedReview'):
                    c['_ownershipUnproven']=True
                    records.append(dict(stage='topology',reason='merged_fragment_response_already_owned_by_compact_body',center=point.tolist(),sourceIndex=c.get('sourceIndex'),ownerSourceIndex=owner.get('sourceIndex')))
                    continue
                q=observations[inside[0]];s=standards[q['classIndex']]
                c.update(seed=q['point'].copy(),observedCenter=q['point'].tolist(),visualClass=s['visualClass'],classIndex=q['classIndex'],classRadius=s['radius'],localPitch=s['fitPitch'],arrayPitch=s['arrayPitch'],
                    mergedReview=False,seedSource='binary_plus_continuous_photo',photoCenterEvidence=q['evidence'],photoObservationKey=_observation_key(q),appearancePrior=q['appearance'])
                c.pop('_ownershipUnproven',None)
                c['reviewReasons'].append('elongated_seed_single_photo_center_requires_actual_refit')
                used.add(inside[0])
            else:
                # A weak response attached to an elongated binary fragment
                # is not proof of one independent physical center. Preserve
                # it as a review window, never as a shared ownership plane.
                c['_ownershipUnproven']=True
            records.append(dict(stage='topology',reason='merged_or_elongated_candidate_unresolved',center=point.tolist()));continue
        group=f'merge:{point[0]:.5f}:{point[1]:.5f}';c['mergeGroup']=group;c['mergeAlternative']='parent'
        for j in inside:
            q=observations[j];ci=q['classIndex'];s=standards[ci]
            if j in observation_owner and observation_owner[j] is not c and not observation_owner[j].get('mergedReview'):
                child=observation_owner[j]
            else:child=_new_observation(q,s,ci,'merged_split_photo',q['point']);split_children.append(child)
            child['mergeGroup']=group;child['mergeAlternative']='child';used.add(j)
        records.append(dict(stage='topology',reason='multiple_photo_centers_pending_boundary_proof',group=group,centers=[points[j].tolist() for j in inside]))
    result.extend(split_children)
    # Free peaks need strong angular evidence plus nearby observed layout, not
    # just high brightness in a reflection. Each gets a real fitted boundary.
    actual_owners=[c for c in result if c.get('kind')!='internal' and not c.get('_ownershipUnproven') and c.get('mergeAlternative')!='parent']
    reliable_tree=cKDTree(np.asarray([c['seed'] for c in actual_owners]).reshape(-1,2))
    covered=[Polygon(c['polygon']).buffer(.5) for c in actual_owners if c.get('polygon') is not None and not c.get('mergedReview') and c.get('seedCircularity',0)>.65 and Polygon(c['polygon']).is_valid]
    coverage=STRtree(covered) if covered else None
    # A failed ownership hypothesis must not permanently consume a measured
    # photo response. Valid one-to-one owners retain it; unused/rejected rows
    # return it to the same source-photo recovery stage.
    owner_keys={c.get('photoObservationKey') for c in result if not c.get('_ownershipUnproven') and c.get('mergeAlternative')!='parent'}
    released=[j for j in used if _observation_key(observations[j]) not in owner_keys]
    for j in released:
        used.remove(j);records.append(dict(stage='association',reason='unproven_binary_owner_released_photo_response',center=observations[j]['point'].tolist(),photoEvidence=observations[j]['evidence']))
    body_tracer=None
    if p.get('recoverVisible',True):
        class_trees={i:cKDTree(np.array([candidates[k]['seed'] for k in s['anchorIndices']])) for i,s in enumerate(standards)}
        for j,q in enumerate(observations):
            if j in used or q['evidence']<.75 or q.get('support',0)<.75:continue
            if coverage is not None and len(coverage.query(Point(q['point']),predicate='intersects')):continue
            s=standards[q['classIndex']]
            d=reliable_tree.query(q['point'])[0]
            if d<max(1.5,.9*s['radius']) or d>1.6*s['pitch']:continue
            anchors=class_trees[q['classIndex']];near=anchors.query_ball_point(q['point'],1.35*s['arrayPitch'])
            nearest=float(anchors.query(q['point'])[0]);deltas=anchors.data[near]-q['point']
            if len(deltas)>=3:
                angle=np.sort(np.arctan2(deltas[:,1],deltas[:,0]));gap=np.diff(np.r_[angle,angle[0]+2*np.pi]).max()
            else:gap=2*np.pi
            # Off-array peaks stay review hypotheses for explicit recovery.
            # This prevents small interstitial/fragment responses from being
            # promoted merely because several appearance banks found them.
            if not s['topologyReliable'] or nearest<.75*s['arrayPitch'] or gap>1.1*np.pi:
                proof=None
                if direction==1 and observed_foreground is not None and s['radius']>=16. and q['evidence']>=.9 and q.get('support',0)>=.9:
                    if body_tracer is None:body_tracer=AdaptiveOuterTracer(rgb)
                    proof=_macro_body_proof(q,s,body_tracer,signed_gray,rms,observed_foreground)
                if proof is None or not proof['passed']:
                    records.append(dict(stage='photo_proposal',reason='photo_peak_requires_explicit_class_or_topology_review',center=q['point'].tolist(),visualClass=s['visualClass'],photoEvidence=q['evidence'],macroBodyProof=proof));continue
                records.append(dict(stage='photo_proposal',reason='accepted_by_photo_body_not_grid',center=q['point'].tolist(),visualClass=s['visualClass'],photoEvidence=q['evidence'],macroBodyProof=proof))
                c=_new_observation(q,s,q['classIndex'],'continuous_photo',q['point']);c['macroPhotoBodyProof']=proof;result.append(c)
            else:result.append(_new_observation(q,s,q['classIndex'],'continuous_photo',q['point']))
    # Merged parents are alternative review hypotheses, not a second physical
    # owner at a child's center. Preserve them in diagnostics, never fit an
    # ambiguous parent and its proposed children as simultaneous instances.
    single=[]
    for c in result:
        if c.pop('_ownershipUnproven',False):
            records.append(dict(stage='center_window',reason='binary_entity_without_independent_photo_center',observedCenter=np.asarray(c['seed']).tolist(),provisionalVisualClass=c.get('provisionalVisualClass'),sourceIndex=c.get('sourceIndex')))
        elif c.get('mergeAlternative')=='parent':
            q=np.asarray(c['polygon']);records.append(dict(stage='topology',reason='merged_parent_retained_as_review_hypothesis',group=c['mergeGroup'],observedCenter=np.asarray(c['seed']).tolist(),polygon=q.tolist(),sourceIndex=c.get('sourceIndex')))
        else:single.append(c)
    order={'candidate_binary':0,'binary_plus_continuous_photo':0,'visible_untraced':1,'continuous_photo':2,'grid_window':3,'merged_split_photo':4}
    single.sort(key=lambda c:(order.get(c['seedSource'],5),-c.get('photoCenterEvidence',0)))
    unique=[];keys={}
    for c in single:
        key=c.get('photoObservationKey')
        if key is not None and key in keys:
            records.append(dict(stage='association',reason='duplicate_photo_observation_hypothesis',duplicateSource=c['seedSource'],retainedSource=keys[key]['seedSource'],center=np.asarray(c['seed']).tolist()));continue
        if key is not None:keys[key]=c
        unique.append(c)
    unique=_merge_native_photo_bodies(native_bodies,unique,standards,records,p,rgb.shape[:2],source_candidates=candidates,notify=notify)
    # Locate on the continuous original ring response BEFORE freezing centers.
    # This is not a move to a lattice or a polygon-center feedback step. It
    # uses the same measured annulus bank as the reference tracer, then performs
    # a second one-to-one entity reconciliation if two seeds converge.
    photograph=rgb if p['polarity']=='bright' else 255-rgb
    late_body_tracer=body_tracer if direction==1 else None;unproven_late_owners=set()
    for ci,s in enumerate(standards):
        active=[c for c in unique if c.get('classIndex')==ci and c.get('photoCenterEvidence',0)>=.4 and c.get('kind')!='internal' and c.get('seedSource')!='native_photo_body']
        if not active:continue
        scale=working_scale(s['radius'],s['fitPitch'])
        if notify:notify('centers',40,0,len(active))
        bank=photo_ring_bank(photograph,(0,0,w,h),None,scale)
        if notify:notify('centers',40,0,len(active))
        for item_no,c in enumerate(active):
            if notify and item_no%256==0:notify('centers',40,item_no+1,len(active))
            old=np.asarray(c['seed']).copy()
            try:center,radius,score=bank.locate(old,c['localPitch'],search_fraction=.15)
            except (ValueError,IndexError):continue
            angles=np.arange(48)*2*np.pi/48;u=np.column_stack([np.cos(angles),np.sin(angles)])
            values=[]
            for rr in [max(scale,radius*.49),radius,radius+1.65*scale]:
                pp=center+rr*u;values.append(map_coordinates(bank.g,[pp[:,1],pp[:,0]],order=1,mode='reflect'))
            inside,rim,outside=values;support=float(np.mean((inside-rim>3)&(outside-rim>3)))
            # A bright solid disk can give a positive annulus-bank score from
            # the +.22*inside term alone. It must not be moved unless both
            # sides of an actual dark rim are visible around the candidate.
            if score>2. and support>=.55 and np.median(outside-rim)>3 and np.median(inside-rim)>3 and np.linalg.norm(center-old)<=.19*c['localPitch']:
                guard=_raw_center_move_guard(c,old,center)
                if guard is not None and s['radius']>=16. and observed_foreground is not None:
                    if late_body_tracer is None:late_body_tracer=AdaptiveOuterTracer(photograph)
                    arbitration=_center_ownership_arbitration(c,old,center,s,late_body_tracer,gray,rms,observed_foreground,direction,signed_gray=signed_gray)
                    c['photoCenterOwnershipArbitration']=arbitration
                    records.append(dict(stage='center_ownership_arbitration',sourceIndex=c.get('sourceIndex'),**arbitration))
                    if arbitration['decision']=='moved_to_photographic_whole':guard=None
                    elif arbitration['decision']=='review_only_ownership_unproven':
                        unproven_late_owners.add(id(c))
                        c['_ownershipUnproven']=True
                if guard is not None:
                    guard.update(score=float(score),ringRadius=float(radius),annulusSupport=support)
                    c['photoCenterRefinementRejected']=guard
                    c['reviewReasons'].append(guard['reason'])
                    records.append(dict(stage='center_refinement',sourceIndex=c.get('sourceIndex'),**guard))
                    continue
                c.update(seed=center,observedCenter=center.tolist(),photoCenterRefinement=dict(method='original_ring_response_before_freeze',inputCenter=old.tolist(),score=float(score),ringRadius=float(radius),annulusSupport=support))
        del bank
        if notify:notify('centers',40,len(active),len(active))
    # These candidates never entered the shared frozen graph. Preserve their
    # measured location and reason in diagnostics instead of leaving bad caps.
    if unproven_late_owners:
        for c in unique:
            if id(c) in unproven_late_owners:
                records.append(dict(stage='center_window',reason='late_source_and_whole_photo_boundary_unproven',
                    sourceIndex=c.get('sourceIndex'),observedCenter=np.asarray(c['seed']).tolist(),
                    radius=float(c.get('observedRadius',np.sqrt(max(c.get('modelArea',1),1)/np.pi))),
                    proposedCenter=c['photoCenterOwnershipArbitration']['proposedCenter'],
                    independentOwnerCreated=False,sourceWindowRetainedForReview=True))
        unique=[c for c in unique if id(c) not in unproven_late_owners]
    def owner_score(c):
        if c.get('seedSource')=='native_photo_body':return 3.+c.get('photoCenterEvidence',0.)
        annulus=c.get('photoCenterRefinement',{}).get('annulusSupport',0.)
        return c.get('photoCenterEvidence',0.)+2*max(0.,annulus-.5)+.25*c.get('seedCircularity',0.)
    unique.sort(key=lambda c:(-round(owner_score(c),10),order.get(c['seedSource'],5),round(float(c['seed'][1]),5),round(float(c['seed'][0]),5)))
    reconciled=[];cells={};cell=max(2.,max(min(.72*s['arrayPitch'],1.85*s['radius']) if s['topologyReliable'] else .4*s['radius'] for s in standards))
    for c in unique:
        if c.get('kind')=='internal':reconciled.append(c);continue
        key=tuple(np.floor(c['seed']/cell).astype(int));peer=None
        for dx in range(-2,3):
            for dy in range(-2,3):
                for q in cells.get((key[0]+dx,key[1]+dy),[]):
                    standard=standards[c['classIndex']]
                    distance_limit=max(1.,.4*min(c['classRadius'],q['classRadius']))
                    if standard['topologyReliable']:
                        # Same-class centers closer than two measured body
                        # radii cannot independently own complete bodies in
                        # this reliable array. Cap by array spacing; preserve
                        # independent small/large classes and wider gaps.
                        distance_limit=max(distance_limit,min(.72*standard['arrayPitch'],1.85*standard['radius']))
                    if c['classIndex']==q['classIndex'] and np.linalg.norm(c['seed']-q['seed'])<distance_limit:
                        if c.get('nativePhotoBody') or q.get('nativePhotoBody'):
                            a,b=c.get('polygon'),q.get('polygon')
                            if a is not None and b is not None:
                                aa,bb=Polygon(a),Polygon(b)
                                if aa.is_valid and bb.is_valid and aa.intersection(bb).area<1e-6:continue
                        peer=q
        if peer is not None:
            records.append(dict(stage='association',reason='competing_same_class_photo_owners_before_freeze',center=np.asarray(c['seed']).tolist(),retainedCenter=np.asarray(peer['seed']).tolist(),duplicateSource=c['seedSource'],ownerPhotoScore=owner_score(c),retainedPhotoScore=owner_score(peer)))
            continue
        reconciled.append(c);cells.setdefault(key,[]).append(c)
    return survey_result(reconciled),standards,records

def _observation_key(q):
    return f"photo:{q['classIndex']}:{float(q['point'][0]):.5f}:{float(q['point'][1]):.5f}"

def _new_observation(q,s,ci,origin,expected):
    # Polygon intentionally absent: only a successfully fitted photo boundary
    # can turn this observed center into an accepted instance.
    return dict(seed=q['point'].copy(),polygon=None,kind='external',sourceIndex=None,parentIndex=None,
        status='review',reviewReasons=['new_photo_supported_center_requires_boundary_validation'],border=False,quality=None,
        modelArea=0.,visualClass=s['visualClass'],classIndex=ci,classRadius=s['radius'],localPitch=s['fitPitch'],arrayPitch=s['arrayPitch'],
        expectedCenter=np.asarray(expected).tolist(),observedCenter=q['point'].tolist(),photoCenterEvidence=q['evidence'],
        seedSource=origin,physicalRole='unknown',mergedReview=False,appearancePrior=q['appearance'],photoObservationKey=_observation_key(q))
