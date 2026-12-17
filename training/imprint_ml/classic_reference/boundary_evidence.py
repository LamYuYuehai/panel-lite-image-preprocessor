"""Compare actual candidate boundaries on immutable original photograph pixels."""
import math,cv2
import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates
from shapely.geometry import Polygon, Point, LineString
from shapely import make_valid
from shapely.validation import explain_validity
from ownership import radial_distance

SOURCE_TRACE_VERSION='source-trace-topology-private-1.0.0'

AREA_RELATIVE_TOLERANCE=1e-7

TRACE_LENGTH_EPSILON=1e-7

MAX_DISCARDED_FRACTION=.01

DISCARDED_PIECE_AREA_CAP=12.

def source_trace_component(raw,frozen_center,model_area,*,area_relative_tolerance=AREA_RELATIVE_TOLERANCE,
                           trace_length_epsilon=TRACE_LENGTH_EPSILON,
                           max_discarded_fraction=MAX_DISCARDED_FRACTION,
                           discarded_piece_area_cap=DISCARDED_PIECE_AREA_CAP):
    """Return ``(original-trace component or None, diagnostic)`` without mutation.

    Valid paths retain the existing ``covers(center)`` passthrough convention.
    Only invalid paths face the strict planar-decomposition safeguards below.
    The 12 px² cap is an internal topology safeguard, independent of a user's
    minimum-area filter. A component of exactly 12 px² is not discarded.
    """
    diagnostic=dict(version=SOURCE_TRACE_VERSION,accepted=False,applied=False,sourceTraceOnly=True,
        topologyProvesPhysicalBodyOrOuterRim=False,centerMoved=False,
        limits=dict(areaRelativeTolerance=float(area_relative_tolerance),traceLengthEpsilon=float(trace_length_epsilon),
            maxDiscardedFraction=float(max_discarded_fraction),discardedPieceAreaStrictUpperBound=float(discarded_piece_area_cap),
            discardedPieceLimitPolicy='internal source-trace safeguard; independent of user minimumArea'))
    def reject(reason):return None,dict(diagnostic,reason=reason)
    try:
        original=np.asarray(raw);q=np.asarray(raw,np.float64);center=np.asarray(frozen_center,np.float64)
        original_area=float(model_area)
        constants=[area_relative_tolerance,trace_length_epsilon,max_discarded_fraction,discarded_piece_area_cap]
        # Callers may make these guards stricter, never relax the hard policy.
        if (not np.isfinite(constants).all() or not 0<=area_relative_tolerance<=AREA_RELATIVE_TOLERANCE or
            not 0<=trace_length_epsilon<=TRACE_LENGTH_EPSILON or not 0<=max_discarded_fraction<=MAX_DISCARDED_FRACTION or
            not 0<discarded_piece_area_cap<=DISCARDED_PIECE_AREA_CAP):
            return reject('invalid_topology_policy')
        if q.ndim!=2 or q.shape[1]!=2 or len(q)<3 or center.shape!=(2,) or not np.isfinite(q).all() or not np.isfinite(center).all():
            return reject('invalid_raw_trace_or_frozen_center')
        if not math.isfinite(original_area) or original_area<=0:return reject('nonpositive_or_nonfinite_model_area')
        observed=Polygon(q);point=Point(center)
        diagnostic.update(frozenCenter=center.tolist(),rawModelArea=original_area,rawValid=bool(observed.is_valid),
            rawValidityReason=explain_validity(observed),rawShapelyArea=float(observed.area),rawVertexCount=len(q))
        if observed.is_valid:
            # Match fitting_flow._valid, including its existing positive-area
            # numerical floor; this passthrough must not widen the old route.
            if observed.is_empty or observed.area<=1e-6 or not observed.covers(point):return reject('valid_raw_path_does_not_own_frozen_center')
            diagnostic.update(accepted=True,reason='valid_raw_passthrough_unchanged',selectedArea=float(observed.area),applied=False)
            return original.copy(),diagnostic
        diagnostic['applied']=True
        cv_area=abs(float(cv2.contourArea(q.astype(np.float32))))
        diagnostic['rawCv2Area']=cv_area
        if not math.isfinite(cv_area) or cv_area<=0:return reject('nonpositive_or_nonfinite_cv2_area')
        normalized=make_valid(observed);polygons=[];zero=[]
        def collect(geometry):
            if geometry.is_empty:return
            if geometry.geom_type=='Polygon':polygons.append(geometry)
            elif hasattr(geometry,'geoms'):
                for part in geometry.geoms:collect(part)
            else:zero.append(geometry)
        collect(normalized)
        diagnostic.update(makeValidType=normalized.geom_type,polygonComponentCount=len(polygons),
            zeroAreaBranches=[dict(type=g.geom_type,area=float(g.area),length=float(g.length)) for g in zero],
            positiveComponentAreas=[float(g.area) for g in polygons])
        if not polygons or any(not g.is_valid or g.is_empty or not math.isfinite(g.area) or g.area<=0 for g in polygons):
            return reject('no_valid_positive_source_components')
        if any(g.area!=0 for g in zero):return reject('nonpolygon_component_has_positive_area')
        owners=[g for g in polygons if g.contains(point)]
        diagnostic['strictCenterOwnerCount']=len(owners)
        if len(owners)!=1:return reject('frozen_center_requires_exactly_one_strict_owner')
        chosen=owners[0]
        if any(len(g.interiors) for g in polygons):return reject('source_trace_component_has_holes')
        total=float(sum(g.area for g in polygons))
        diagnostic.update(totalPositiveArea=total,selectedArea=float(chosen.area),
            totalVsCv2AreaError=abs(total-cv_area),totalVsModelAreaError=abs(total-original_area))
        close=lambda a,b:abs(a-b)<=area_relative_tolerance*max(abs(a),abs(b))
        if not close(total,cv_area) or not close(total,original_area):return reject('positive_source_area_not_conserved')
        discarded=[g for g in polygons if g is not chosen];discarded_area=float(sum(g.area for g in discarded))
        diagnostic.update(discardedAreas=[float(g.area) for g in discarded],discardedArea=discarded_area,
            discardedAreaFraction=discarded_area/total,keptAreaFraction=float(chosen.area)/total)
        if discarded_area>max_discarded_fraction*total:return reject('discarded_positive_area_fraction_exceeds_limit')
        if any(g.area>=discarded_piece_area_cap for g in discarded):return reject('discarded_piece_reaches_internal_area_cap')
        trace=LineString(np.vstack([q,q[:1]]));coverage=[]
        for component in polygons:
            covered=bool(trace.covers(component.boundary))
            outside=0. if covered else float(component.boundary.difference(trace).length)
            coverage.append(dict(area=float(component.area),originalTraceCoversBoundary=covered,unsupportedBoundaryLength=outside))
            if not math.isfinite(outside) or outside>trace_length_epsilon:
                diagnostic['boundaryCoverage']=coverage
                return reject('normalization_boundary_not_on_original_trace')
        # The boundary remains on the original trace; only ordering is
        # normalized. make_valid may split a source segment at its intersection.
        output=np.asarray(chosen.exterior.coords[:-1],np.float64)
        if not chosen.exterior.is_ccw:output=output[::-1]
        first=int(np.lexsort((output[:,0],output[:,1]))[0]);output=np.roll(output,-first,axis=0).copy()
        diagnostic.update(accepted=True,reason='strict_center_owned_original_trace_component_requires_review',
            boundaryCoverage=coverage,outputVertexCount=len(output),boundaryVertexOrder='CCW; first by y then x',
            selectedBoundaryUnsupportedLength=next(c['unsupportedBoundaryLength'] for c,g in zip(coverage,polygons) if g is chosen))
        return output,diagnostic
    except Exception as exc:
        # GEOS validity decomposition is never replaced by another geometry.
        diagnostic['exceptionType']=type(exc).__name__
        return reject('source_trace_topology_failed_without_replacement')

def working_scale(radius,pitch):
    """Keep the reference bank in photograph pixels, including macro images.

    The former 4x cap limited every dark-ring radius to 28 pixels regardless
    of an observed 80-100 px body. This expands the search calibration only;
    pixels, frozen centers and the shared coordinate system are never resized.
    """
    return float(np.clip(min(float(radius)/4.,float(pitch)/13.6),.35,32.))

def photo_gray(rgb):
    return gaussian_filter(np.asarray(rgb)[:,:,1:].astype(np.float64).mean(2),.4)

def edge_evidence(poly,center,gray,sample_scale=1.):
    p=np.asarray(poly,np.float64);center=np.asarray(center,float)
    u=p-center;u/=np.maximum(np.linalg.norm(u,axis=1),1e-9)[:,None]
    values=[];valid=[];h,w=gray.shape
    for delta in (-2.35,-.75,.85):
        pp=p+delta*sample_scale*u
        values.append(map_coordinates(gray,[pp[:,1],pp[:,0]],order=1,mode='reflect'))
        valid.append((pp[:,0]>=0)&(pp[:,0]<=w-1)&(pp[:,1]>=0)&(pp[:,1]<=h-1))
    inside,rim,outside=values;drop=rim-outside;rise=outside-rim;curvature=.5*(inside+outside)-rim
    known=np.logical_and.reduce(valid)
    # Sampling convention matches the archived assess_centerlower prototype.
    return dict(dropSupport=float(np.mean(drop>3)),medianDrop=float(np.median(drop)),
        riseSupport=float(np.mean(rise>3)),medianRise=float(np.median(rise)),
        medianRingScore=float(np.median(.55*rise+.85*curvature)),
        visibleFraction=float(known.mean()),sampleScale=float(sample_scale))

def boundary_quality(poly,center,gray,mode,noise=2.,sample_scale=1.):
    evidence=edge_evidence(poly,center,gray,sample_scale)
    if len(poly)<3:return 0.,evidence
    shape=Polygon(poly)
    if not shape.is_valid or shape.area<=0 or not shape.covers(Point(center)):return 0.,evidence
    ring=mode in ('joint_dark_ring','dark_ring')
    support=evidence['riseSupport'] if ring else evidence['dropSupport']
    contrast=evidence['medianRise'] if ring else evidence['medianDrop']
    # A common original-photo scale is used for *all* origins, including pixel
    # fallbacks. Area is not a tie-breaker and angularSupport is not this score.
    normalized=float(np.clip(contrast/max(4.,2*noise),0,1))
    quality=(.65*support+.35*normalized)*min(1.,evidence['visibleFraction']/.75)
    return float(np.clip(quality,0,1)),evidence

def choose_boundary(bright,joint,center,gray,appearance,noise=2.,sample_scale=1.):
    oldq,old=edge_quality(bright,center,gray,noise,sample_scale)
    if joint is None:return bright,oldq,dict(old=old,new=None,reason='no_supported_joint_candidate')
    newq,new=edge_quality(joint,center,gray,noise,sample_scale)
    radius=float(joint.get('ringRadius',0));poly=np.asarray(joint['polygon'])
    collapsed=radius>0 and np.median(np.linalg.norm(poly-center,axis=1))<.5*radius
    # Same evidence logic as the second half of the archived boundary study.
    # Appearance is a prior only: supported outer recovery can override it.
    clear_bright=(appearance=='bright_body' and old['dropSupport']>=.60 and old['medianDrop']>4 and
        new['riseSupport']<.60 and new['medianRise']<max(2.,.1*old['medianDrop']))
    outer_supported=(new['riseSupport']>=.55 and new['medianRise']>max(2.,noise) and
        new['medianRingScore']>max(1.5,.6*noise) and new['visibleFraction']>=.6 and not collapsed)
    if clear_bright:chosen,q,reason=bright,oldq,'clear_bright_boundary_supported_outer_recovery_weak'
    elif outer_supported:chosen,q,reason=joint,newq,'outer_dark_rim_supported_by_actual_boundary_samples'
    else:
        chosen,q,reason=bright,oldq,'outer_boundary_ambiguous_retained_observed_candidate'
        chosen=dict(chosen);chosen['reviewReasons']=list(chosen.get('reviewReasons',[]))+['outer_boundary_requires_review']
    return chosen,q,dict(old=old,new=new,reason=reason,jointCollapsed=bool(collapsed),oldQuality=oldq,newQuality=newq)

def edge_quality(candidate,center,gray,noise,sample_scale):
    return boundary_quality(candidate['polygon'],center,gray,candidate.get('mode','bright_body'),noise,sample_scale)


def normal_boundary_quality(poly,gray,noise=2.,sample_scale=1.):
    """Score the actual final path on its normals, not rays from a round center.

    A bright fall and a two-sided dark-valley recovery are separately reported.
    Mixed visible arcs can legitimately use either kind; a lone rising texture
    edge without a brighter inside is not evidence for an outer dark rim.
    """
    p=np.asarray(poly,np.float64)
    if p.ndim!=2 or p.shape[1]!=2 or len(p)<3 or not np.isfinite(p).all():
        return 0.,dict(reason='invalid_boundary',sampleScale=float(sample_scale))
    shape=Polygon(p)
    if not shape.is_valid or shape.area<=0:return 0.,dict(reason='invalid_polygon',sampleScale=float(sample_scale))
    # Use a uniform arc for scoring. This affects neither the returned polygon
    # nor the shared geometric authority's vertex representation.
    length=shape.length;n=max(32,min(1024,int(np.ceil(length))))
    d=np.linalg.norm(np.roll(p,-1,axis=0)-p,axis=1);s=np.r_[0,np.cumsum(d)]
    t=np.arange(n)*s[-1]/n
    raw=np.column_stack([np.interp(t,s,np.r_[p[:,k],p[0,k]]) for k in range(2)])
    reference=gaussian_filter1d(raw,1.25,axis=0,mode='wrap')
    tangent=np.roll(reference,-2,axis=0)-np.roll(reference,2,axis=0)
    signed=np.sum(raw[:,0]*np.roll(raw[:,1],-1)-raw[:,1]*np.roll(raw[:,0],-1))
    normal=np.column_stack([tangent[:,1],-tangent[:,0]])*np.sign(signed)
    normal/=np.maximum(np.linalg.norm(normal,axis=1)[:,None],1e-9)
    scale=max(.5,float(sample_scale));offsets=np.array([-3.,-1.,1.])*scale
    pp=raw[:,None,:]+normal[:,None,:]*offsets[None,:,None]
    h,w=gray.shape;known=((pp[:,:,0]>=0)&(pp[:,:,0]<=w-1)&(pp[:,:,1]>=0)&(pp[:,:,1]<=h-1)).all(1)
    values=map_coordinates(gray,[pp[:,:,1],pp[:,:,0]],order=1,mode='nearest')
    far,near,outside=values.T;drop=near-outside;ring=np.minimum(far-near,outside-near)
    floor=max(2.,float(noise));count=max(1,int(known.sum()))
    bright=(drop>floor)&known;rim=(ring>floor)&known
    response=np.maximum(drop,ring);support=float(np.count_nonzero(bright|rim)/count)
    contrast=float(np.median(response[known])) if np.any(known) else 0.
    visibility=float(known.mean())
    quality=(.65*support+.35*np.clip(contrast/max(4.,2*noise),0,1))*min(1.,visibility/.75)
    # Diagnostic only for ordinary bright/ring scoring. An independently
    # measured closed silhouette can have opposite edge signs around its
    # perimeter under reflection; callers must prove that geometry before
    # opting into this separate phase score. Existing quality is unchanged.
    phase_support=float(np.count_nonzero((np.abs(drop)>floor)&known)/count)
    phase_contrast=float(np.median(np.abs(drop[known]))) if np.any(known) else 0.
    phase_quality=(.65*phase_support+.35*np.clip(phase_contrast/max(4.,2*noise),0,1))*min(1.,visibility/.75)
    # Contrast may saturate for two different paths lying near the same edge.
    # Independently measure whether each path actually lies ON that edge.
    local_offsets=np.linspace(-3.,3.,25)
    local_pp=raw[:,None,:]+normal[:,None,:]*local_offsets[None,:,None]
    local_known=((local_pp[:,:,0]>=0)&(local_pp[:,:,0]<=w-1)&(local_pp[:,:,1]>=0)&(local_pp[:,:,1]<=h-1)).all(1)
    local_values=map_coordinates(gray,[local_pp[:,:,1],local_pp[:,:,0]],order=1,mode='nearest')
    magnitude=np.abs(np.gradient(local_values,local_offsets,axis=1))
    strongest=magnitude.max(1)
    peak=np.argmax(magnitude-.08*np.maximum(strongest,1)[:,None]*(local_offsets[None,:]/3.)**2,axis=1)
    edge_known=local_known&(strongest>max(1.5,.4*noise))
    peak_distance=float(np.median(abs(local_offsets[peak[edge_known]]))) if np.any(edge_known) else 3.
    return float(np.clip(quality,0,1)),dict(method='actual-final-boundary-normal-sampling',
        brightDropSupport=float(np.count_nonzero(bright)/count),darkRimRecoverySupport=float(np.count_nonzero(rim)/count),
        combinedSupport=support,medianBoundaryContrast=contrast,visibleFraction=visibility,sampleScale=scale,
        polygonUnchanged=True,medianPeakDistancePx=peak_distance,
        edgeLocalizationSupport=float(edge_known.mean()),medianPeakGradient=float(np.median(strongest[edge_known])) if np.any(edge_known) else 0.,
        localizationSearchRadiusPx=3.,phaseEdgeSupport=phase_support,medianAbsoluteBoundaryContrast=phase_contrast,
        phaseContrastQuality=float(np.clip(phase_quality,0,1)),reason='actual_original_photo_normal_evidence')

def phase_boundary_quality(poly,gray,noise=2.,sample_scale=1.):
    """Unsigned final-edge score for independently proven closed geometry.

    This is not a circular response maximum and never constructs a polygon.
    Its caller must additionally check original RGB agreement, source-derived
    closed-body geometry and actual edge localization; it cannot prove an
    object from arbitrary rays or a bright point on its own.
    """
    signed_quality,evidence=normal_boundary_quality(poly,gray,noise,sample_scale)
    quality=evidence.get('phaseContrastQuality',0.)
    return quality,dict(evidence,method='actual-closed-native-boundary-normal-phase',signedAppearanceQuality=signed_quality,
        combinedSupport=evidence.get('phaseEdgeSupport',0.),medianBoundaryContrast=evidence.get('medianAbsoluteBoundaryContrast',0.))


def observed_silhouette_candidate(poly,center,gray,noise=2.,outward_fraction=.25):
    """Follow an observed closed body, never a radial circle or a new center.

    The immutable photograph is sampled along the original path's outward
    normals. Only a nearby bright fall, optionally followed by a measured
    dark-rim recovery, can move that path. Original corners are retained in
    the sampling grid; unsuccessful moves fall back to the actual silhouette.
    This optional macro branch does not alter either reference radial kernel.
    """
    p=np.asarray(poly,np.float64);center=np.asarray(center,np.float64)
    diagnostic=dict(method='bounded-original-silhouette-normal-profile',accepted=False)
    if p.ndim!=2 or p.shape[1]!=2 or len(p)<3 or not np.isfinite(p).all():
        return None,dict(diagnostic,reason='invalid_observed_path')
    shape=Polygon(p)
    if not shape.is_valid or shape.area<=0 or not shape.covers(Point(center)):
        return None,dict(diagnostic,reason='invalid_observed_polygon_or_center')
    # Subdivide edges while keeping EVERY observed corner. Resampling to a
    # fixed vertex count could cut across a narrow concavity before fitting.
    radius=float(np.sqrt(shape.area/np.pi));step=max(.75,min(1.5,radius/30.))
    raw=[]
    for a,b in zip(p,np.roll(p,-1,axis=0)):
        length=float(np.linalg.norm(b-a))
        if length<1e-9:continue
        n=max(1,int(np.ceil(length/step)))
        raw.extend(a+(b-a)*t/n for t in range(n))
    if len(raw)<12 or len(raw)>4096:
        return None,dict(diagnostic,reason='observed_path_sampling_budget',sampleCount=len(raw))
    raw=np.asarray(raw,np.float64)
    signed=float(np.sum(raw[:,0]*np.roll(raw[:,1],-1)-raw[:,1]*np.roll(raw[:,0],-1)))
    # Estimate a normal on a small arc rather than on individual pixel stairs.
    # The sampled path itself remains unchanged; only its measuring direction
    # is stabilized, so a staircase cannot create a long false normal spike.
    normal_reference=gaussian_filter1d(raw,1.25,axis=0,mode='wrap')
    tangent=np.roll(normal_reference,-2,axis=0)-np.roll(normal_reference,2,axis=0)
    normal=np.column_stack([tangent[:,1],-tangent[:,0]])*np.sign(signed)
    normal/=np.maximum(np.linalg.norm(normal,axis=1)[:,None],1e-9)
    inward=max(2.,min(5.,.08*radius));outward=max(3.,min(12.,float(outward_fraction)*radius))
    offsets=np.arange(-inward,outward+.125,.25)
    pp=raw[:,None,:]+normal[:,None,:]*offsets[None,:,None]
    h,w=gray.shape
    visible=(pp[:,:,0]>=0)&(pp[:,:,0]<=w-1)&(pp[:,:,1]>=0)&(pp[:,:,1]<=h-1)
    values=map_coordinates(gray,[pp[:,:,1],pp[:,:,0]],order=1,mode='nearest')
    gradient=np.gradient(values,offsets,axis=1)
    floor=max(1.5,.4*float(noise));near=(offsets>=-min(inward,2.))&(offsets<=min(2.,outward))
    near_indices=np.flatnonzero(near);shifts=np.zeros(len(raw));supported=np.zeros(len(raw),bool)
    rim=np.zeros(len(raw),bool);strength=np.zeros(len(raw))
    for i in range(len(raw)):
        candidates=near_indices[visible[i,near_indices]]
        if not len(candidates):continue
        fall=int(candidates[np.argmin(gradient[i,candidates]+.08*abs(offsets[candidates]))])
        drop=float(-gradient[i,fall]);shift=float(offsets[fall])
        if drop<=floor:continue
        supported[i]=True;strength[i]=drop
        after=np.flatnonzero((offsets>=shift+max(.75,.025*radius))&visible[i])
        if len(after):
            recovery=int(after[np.argmax(gradient[i,after]-.06*abs(offsets[after]))])
            valley=float(values[i,fall:recovery+1].min())
            # Both sides of the same measured valley must support a dark rim;
            # an isolated positive edge from a neighboring mark is insufficient.
            if (gradient[i,recovery]>max(floor,.2*drop) and
                values[i,recovery]-valley>floor and values[i,max(0,fall-3)]-valley>max(3.,noise)):
                shift=float(offsets[recovery]);rim[i]=True
        shifts[i]=shift
    support=float(supported.mean())
    diagnostic.update(supportedFraction=support,outerRimFraction=float(rim.mean()),
        outerRimRecoverySupported=bool(rim.mean()>=.55),
        medianNormalEdge=float(np.median(strength)),observedArea=float(shape.area),
        radius=radius,sampleCount=len(raw),inwardBoundPx=inward,outwardBoundPx=outward,
        centerUnchanged=True,referenceKernelsUnchanged=True)
    if support<.75:return None,dict(diagnostic,reason='insufficient_original_normal_profile_support')
    # Smooth displacement only: a zero response stays on the observed path.
    # Never smooth coordinates, round concave bodies, or move the fixed center.
    smooth=gaussian_filter1d(shifts,1.25,mode='wrap')
    smooth[~supported]=0.
    chosen=raw.copy();fraction=0.
    # Reject self-crossing moves rather than repairing them with buffer(0), a
    # hull or an invented bridge. A valid smaller measured move is permissible.
    for factor in (1.,.5,.25,.125):
        trial=raw+normal*(smooth*factor)[:,None]
        q=Polygon(trial)
        if (np.isfinite(trial).all() and q.is_valid and q.area>0 and q.covers(Point(center)) and
            np.all(trial[:,0]>=0) and np.all(trial[:,0]<=w-1) and
            np.all(trial[:,1]>=0) and np.all(trial[:,1]<=h-1)):
            chosen=trial;fraction=factor;break
    result=Polygon(chosen)
    if not result.is_valid or not result.covers(Point(center)):
        return None,dict(diagnostic,reason='invalid_original_silhouette')
    actual_quality,actual_evidence=normal_boundary_quality(chosen,gray,noise,max(1.,min(3.,radius/12.)))
    diagnostic.update(accepted=True,reason='photo_supported_bounded_silhouette' if fraction else 'invalid_rim_move_retained_observed_silhouette',
        displacementFraction=fraction,maximumShiftPx=float(np.max(np.linalg.norm(chosen-raw,axis=1))),
        resultArea=float(result.area),areaRatio=float(result.area/shape.area),valid=True,
        quality=actual_quality,finalNormalEvidence=actual_evidence,
        rawProfileQuality=float(np.clip(.65*support+.35*np.clip(np.median(strength)/max(4.,2*noise),0,1),0,1)))
    review=[] if fraction else ['rim_move_invalid_retained_actual_observed_shape']
    if rim.mean()<.55:review.append('observed_silhouette_outer_dark_rim_incomplete_requires_review')
    return dict(polygon=chosen,mode='observed_silhouette_rim',reviewReasons=review),diagnostic


def adjudicate_observed_silhouette(c,current,gray,noise=2.,outward_fraction=.25):
    """Optional macro adjudication only when a radial fit loses observed shape.

    A closed, class-consistent raw body is mandatory. This is not a general
    fallback for fragments, merged bodies, uncertain classes or free circles.
    The caller must still apply the shared ownership/geometry authority.
    """
    diagnostic=dict(accepted=False,method='bounded-original-silhouette-adjudication')
    raw=c.get('observedBoundaryPolygon',c.get('polygon'))
    if (raw is None or c.get('mergedReview') or c.get('provisionalVisualClass') or
        c.get('kind','external')!='external' or c.get('border') or c.get('seedCircularity',0)<.50):
        return None,dict(diagnostic,reason='not_independent_closed_observed_body')
    scale=working_scale(c.get('classRadius',4.),c.get('localPitch',13.6))
    observed=Polygon(raw);center=np.asarray(c['seed'],float)
    if not observed.is_valid or observed.area<=0 or not observed.covers(Point(center)):
        return None,dict(diagnostic,reason='observed_body_invalid_or_center_outside')
    radius=float(np.sqrt(observed.area/np.pi));class_radius=max(.1,float(c.get('classRadius',4.)))
    if min(radius,class_radius)<16. or not .65*class_radius<=radius<=1.6*class_radius:
        return None,dict(diagnostic,reason='not_class_consistent_macro_body',workingScale=scale,radius=radius)
    fitted=Polygon(current['polygon'])
    if not fitted.is_valid or fitted.area<=0:return None,dict(diagnostic,reason='invalid_current_boundary')
    bound=max(3.,min(12.,.25*radius))
    # No offset polygon is needed for this secondary NOMINATION. If more than
    # .05 of F lies outside buffer(O), at least that much lies outside O, and
    # Jaccard(F,O) mismatch is necessarily >.05. This conservatively includes
    # every legacy nomination; final original-photo acceptance gates stay below.
    disagreement=float(fitted.symmetric_difference(observed).area/max(fitted.union(observed).area,1e-9))
    diagnostic.update(workingScale=scale,observedRadius=radius,
        shapeDisagreement=disagreement,secondaryNominationThreshold=.05,
        secondaryNominationMethod='conservative-jaccard-without-constructive-buffer',
        constructiveBufferUsed=False,bufferedAreaMeasured=False,
        outsideObservedBufferFraction=None,legacyNominalBufferPx=bound)
    if disagreement<=.05:
        return None,dict(diagnostic,reason='radial_boundary_consistent_with_observed_silhouette')
    candidate,evidence=observed_silhouette_candidate(raw,center,gray,noise,outward_fraction=outward_fraction)
    diagnostic['normalProfile']=evidence
    if candidate is None:return None,dict(diagnostic,reason='observed_silhouette_photo_evidence_insufficient')
    # Semi-heart imprints need not have circularity >.65. This secondary
    # eligibility is justified by stricter *measured* boundary support, not by
    # a globally relaxed class threshold or an assumption that they are round.
    if c.get('seedCircularity',0)<=.65:
        spans=np.ptp(np.asarray(raw),axis=0)
        if (not .65*class_radius<=radius<=1.5*class_radius or
            max(spans)/max(min(spans),1e-9)>2.2 or evidence['supportedFraction']<.85):
            return None,dict(diagnostic,reason='noncircular_body_requires_stronger_original_boundary_evidence')
        diagnostic['noncircularBodyOriginalSupportGate']=True
    old_quality,old_evidence=normal_boundary_quality(current['polygon'],gray,noise,max(1.,min(3.,radius/12.)))
    diagnostic.update(previousNormalQuality=old_quality,previousNormalEvidence=old_evidence,
        proposedNormalQuality=evidence['quality'],proposedNormalEvidence=evidence['finalNormalEvidence'])
    # Shape disagreement nominates a comparison; it does not overrule actual
    # photograph evidence. In particular an eroded threshold silhouette must
    # not replace an already supported outer ring just because it is smaller.
    new_evidence=evidence['finalNormalEvidence']
    localization_improved=(evidence['quality']>=old_quality-.02 and
        new_evidence['edgeLocalizationSupport']>=old_evidence['edgeLocalizationSupport']-.05 and
        new_evidence['medianPeakDistancePx']<=old_evidence['medianPeakDistancePx']-.50)
    diagnostic['edgeLocalizationImproved']=bool(localization_improved)
    if evidence['quality']<=old_quality+.025 and not localization_improved:
        return None,dict(diagnostic,reason='existing_actual_boundary_evidence_not_improved')
    if (old_evidence['darkRimRecoverySupport']>=.5 and old_quality>=.75 and old_evidence['medianPeakDistancePx']<=1. and
        evidence['finalNormalEvidence']['darkRimRecoverySupport']<old_evidence['darkRimRecoverySupport']-.10):
        return None,dict(diagnostic,reason='existing_outer_dark_rim_evidence_stronger_than_inner_silhouette')
    return candidate,dict(diagnostic,accepted=True,reason='radial_shape_disagrees_with_supported_observed_body',quality=evidence['quality'])


def reconcile_outer_visible_graph(graph,candidates):
    """One opposing-edge plane per pair, before any constrained DP.

    A minimum of raw brightness can lie *inside* a supported dark rim. For
    outer-visible fitting, bound the separator by the opposing measured
    edges instead. The reference Joint constructor remains unchanged.
    """
    neighbors=[[] for _ in candidates];pairs=[];planes={}
    def edge(i,n):
        c=candidates[i];center=graph.centers[i]
        refinement=c.get('photoCenterRefinement',{})
        if refinement.get('annulusSupport',0)<.55:
            return radial_distance(c['polygon'],center,n),dict(kind='observed_adaptive_boundary')
        scale=working_scale(c.get('classRadius',4.),c.get('localPitch',13.6))
        radius=float(refinement['ringRadius']);prior=radius+.7*scale
        r=np.linspace(max(.2*graph.pitch[i],prior-1.25*scale),min(.69*graph.pitch[i],prior+1.25*scale),33)
        tangent=np.array([-n[1],n[0]]);values=[]
        for delta in [-2.35,-.75,.85]:
            pp=center+(r[:,None]+delta*scale)*n
            samples=pp[:,None,:]+np.array([-.6,0.,.6])[None,:,None]*tangent*scale
            values.append(map_coordinates(graph.g,[samples[:,:,1],samples[:,:,0]],order=1,mode='reflect').mean(1))
        inside,rim,outside=values;rise=outside-rim;curvature=.5*(inside+outside)-rim
        response=.55*rise+.85*curvature
        score=response-.08*((r-prior)/max(scale,1e-6))**2
        k=int(np.argmax(score));supported=bool(rise[k]>2. and curvature[k]>1.5)
        measured=float(r[k]) if supported else prior
        return measured,dict(kind='measured_outer_rim_edge' if supported else 'supported_annulus_radius_prior_requires_review',
            radius=measured,rise=float(rise[k]),curvature=float(curvature[k]),annulusSupport=refinement['annulusSupport'])
    for old in graph.pairs:
        i,j=old['index_i'],old['index_j'];ci,cj=graph.centers[i],graph.centers[j]
        d=float(np.linalg.norm(cj-ci));n=(cj-ci)/d;n.setflags(write=False)
        supported=any(candidates[k].get('photoCenterRefinement',{}).get('annulusSupport',0)>=.55 for k in [i,j])
        radii=[max(.5,float(candidates[k].get('classRadius',4.))) for k in [i,j]]
        different_scales=(candidates[i].get('visualClass')!=candidates[j].get('visualClass') and max(radii)/min(radii)>=1.8)
        native_measured=any(candidates[k].get('seedSource')=='native_photo_body' and candidates[k].get('photoBodyEvidence') for k in [i,j])
        frac=float(old['fraction']);evidence=dict(kind=old['status'],fraction=frac,photo_contrast=float(old['contrast']))
        pair=dict(old)
        if supported or different_scales or native_measured:
            ri,ei=edge(i,n);rj,ej=edge(j,-n)
            # Both objects get opposite sides of this same plane. Overlapping
            # independent proposals share the deficit; no per-object cap
            # expansion or iterative erosion occurs.
            # A large measured body beside a small mark need not share a
            # midpoint boundary. Keep the legacy same-scale limits, but allow
            # heterogeneous observed edges to place their ONE shared plane
            # nearer the small body while both frozen centers retain a margin.
            margin=max(.01,min(.49,graph.gap/(2*d)+1e-6)) if different_scales else .20
            frac=float(np.clip((d+ri-rj)/(2*d),margin,1-margin))
            evidence=dict(kind='opposing_original_outer_edge_separator',fraction=frac,originalDarkValleyFraction=float(old['fraction']),
                edgeA=ei,edgeB=ej,proposedEdgeGap=float(d-ri-rj),requiresJointResolution=bool(ri+rj+graph.gap>d),differentObservedScales=bool(different_scales),nativeMeasuredBoundary=bool(native_measured))
            pair.update(fraction=frac,status=evidence['kind'],outerEdgeEvidence=evidence)
        dist=frac*d;opposite=-n;opposite.setflags(write=False)
        neighbors[i].append((j,n,dist));neighbors[j].append((i,opposite,d-dist));pairs.append(pair)
        a,b=candidates[i]['instanceId'],candidates[j]['instanceId']
        planes[tuple(sorted((a,b)))]=dict(a=a,b=b,centerA=ci,centerB=cj,normal=n,offset=float(ci@n+dist),evidence=evidence)
    graph.neighbors=neighbors;graph.pairs=pairs
    return planes


NATIVE_OUTER_PHOTO_VERSION='native-outer-original-photo-private-0.1'


def _outer_uniform_arc(poly,count):
    p=np.asarray(poly,float);length=np.linalg.norm(np.roll(p,-1,axis=0)-p,axis=1)
    s=np.r_[0.,np.cumsum(length)];t=np.arange(count)*s[-1]/count
    return np.column_stack([np.interp(t,s,np.r_[p[:,k],p[0,k]])for k in range(2)])


def _outer_closed_offset_path(unary,offsets,smoothness=.18,max_change=.75):
    """Exact closure, with no finite transition through an absent photo state."""
    count,states=unary.shape;step=float(offsets[1]-offsets[0]);span=int(np.floor(max_change/step))
    indices=np.arange(states);jumps=np.arange(-span,span+1)
    previous=indices[:,None]+jumps[None,:];valid=(previous>=0)&(previous<states);clipped=np.clip(previous,0,states-1)
    transition=smoothness*(jumps*step)**2;best=None
    for first in np.flatnonzero(np.isfinite(unary[0])):
        score=np.full(states,np.inf);score[first]=unary[0,first];back=np.zeros((count,states),np.int16)
        for i in range(1,count):
            trial=np.where(valid,score[clipped]+transition,np.inf);which=np.argmin(trial,axis=1)
            score=unary[i]+trial[indices,which];back[i]=clipped[indices,which]
        closing=abs(offsets-offsets[first]);final=np.where(closing<=max_change+1e-12,score+smoothness*closing**2,np.inf)
        last=int(np.argmin(final));cost=float(final[last])
        if not np.isfinite(cost)or(best is not None and cost>=best[0]):continue
        path=np.empty(count,np.int16);path[-1]=last
        for i in range(count-1,0,-1):path[i-1]=back[i,path[i]]
        best=(cost,path)
    return None if best is None else best[1]


def _outer_selected_open_arcs(raw,normal,offsets,eligible,cost,max_change=.75,role_states=None):
    """Select independent OPEN paths; never join a missing-evidence gap."""
    states=len(offsets);indices=np.arange(states);span=int(np.floor(max_change/(offsets[1]-offsets[0])))
    jumps=np.arange(-span,span+1);previous=indices[:,None]+jumps;valid=(previous>=0)&(previous<states)
    clipped=np.clip(previous,0,states-1);transition=.18*(jumps*(offsets[1]-offsets[0]))**2
    arcs=[];nodes=[];backs=[];score=None
    def finish():
        if score is None or len(nodes)<3:return
        last=int(np.argmin(score));path=np.empty(len(nodes),np.int16);path[-1]=last
        for k in range(len(nodes)-1,0,-1):path[k-1]=backs[k][path[k]]
        selected=np.asarray(nodes,int)
        if not eligible[selected,path].all():raise ValueError('Open source arc contains an unsupported state')
        points=raw[selected]+normal[selected]*offsets[path,None]
        # Source pixels support these open arcs, not a physical-body identity
        # or a complete exterior. They have no area and no label ownership.
        selected_roles=np.ones(len(path),np.uint8)if role_states is None else role_states[selected,path]
        name='dark_valley_photo_proposal'if np.all(selected_roles==1)else 'source_second_fall_photo_proposal'if np.all(selected_roles==2)else 'mixed_source_outer_photo_proposal'
        arcs.append(dict(points=points.tolist(),role=name,selectedRoles=selected_roles.tolist(),confidence=.5,
            confidenceScope='uncalibrated_open_photo_hypothesis_not_outer_correctness',selectedPhotoSupport=True,sourceSupported=True,
            owning=False,geometryConfirmed=False,closed=False))
    for i in range(len(raw)):
        row=np.where(eligible[i],cost[i],np.inf)
        if not np.isfinite(row).any():
            finish();nodes=[];backs=[];score=None;continue
        if score is None:nodes=[i];backs=[np.zeros(states,np.int16)];score=row.copy();continue
        trial=np.where(valid,score[clipped]+transition,np.inf);which=np.argmin(trial,axis=1)
        updated=row+trial[indices,which]
        if not np.isfinite(updated).any():
            finish();nodes=[i];backs=[np.zeros(states,np.int16)];score=row.copy()
        else:nodes.append(i);backs.append(clipped[indices,which]);score=updated
    finish()
    return arcs


def localized_outer_photo_candidate(poly,center,gray,rgb,noise=2.,planes=(),*,source_core=False,class_radius=None,trace=False,state_cache=False):
    """Nominate a boundary from actual RGB edges; never certify an object.

    A short re-localization retains the unchanged reference Joint computation.
    A source-core search requires every selected state to have actual same-rim
    evidence. Neither branch may repair a self-intersection or move a centre.
    Final phase/RGB/ownership gates remain the caller's responsibility.
    """
    p=np.asarray(poly,float);center=np.asarray(center,float)
    diagnostic=dict(version=NATIVE_OUTER_PHOTO_VERSION,accepted=False,sourceCore=bool(source_core),
        sourcePixelsUnchanged=True,centerUnchanged=True,referenceKernelsUnchanged=True)
    shape=Polygon(p)if p.ndim==2 and p.shape[1:]==(2,)and len(p)>=3 else None
    if shape is None or not shape.is_valid or shape.area<=0 or not shape.contains(Point(center)):
        return None,dict(diagnostic,reason='invalid_or_center_unowned_source_path')
    radius=float(np.sqrt(shape.area/np.pi));guide=_outer_uniform_arc(p,96)if source_core else p
    raw=[]
    for a,b in zip(guide,np.roll(guide,-1,axis=0)):
        count=max(1,int(np.ceil(np.linalg.norm(b-a))))
        raw.extend(a+(b-a)*j/count for j in range(count))
    raw=np.asarray(raw,float)
    if not 12<=len(raw)<=4096:return None,dict(diagnostic,reason='bounded_source_arc_budget')
    normal_guide=gaussian_filter1d(raw,1.25,axis=0,mode='wrap')
    tangent=np.roll(normal_guide,-2,axis=0)-np.roll(normal_guide,2,axis=0)
    sign=np.sign(np.sum(raw[:,0]*np.roll(raw[:,1],-1)-raw[:,1]*np.roll(raw[:,0],-1)))
    normal=np.column_stack([tangent[:,1],-tangent[:,0]])*sign
    normal/=np.maximum(np.linalg.norm(normal,axis=1)[:,None],1e-9)
    if source_core:
        normal=gaussian_filter1d(normal,2.,axis=0,mode='wrap')
        normal/=np.maximum(np.linalg.norm(normal,axis=1)[:,None],1e-9)
        upper=max(3.,min(12.,.45*radius,.55*float(class_radius or radius)))
        offsets=np.arange(-1.,upper+.125,.25)
    else:offsets=np.arange(-3.,3.+.0625,.125)
    points=raw[:,None,:]+normal[:,None,:]*offsets[None,:,None];h,w=gray.shape
    known=(points[:,:,0]>=0)&(points[:,:,0]<w-1)&(points[:,:,1]>=0)&(points[:,:,1]<h-1)
    values=map_coordinates(gray,[points[:,:,1],points[:,:,0]],order=1,mode='nearest')
    gradient=np.gradient(values,offsets,axis=1)
    near=max(1.,.06*radius);far=max(4.,.45*radius)
    # Only the bounded original-pixel crop is converted for interpolation.
    # Never allocate three full photograph float copies for each instance.
    padding=max(abs(offsets[0]),abs(offsets[-1]))+far+3.
    lo=np.maximum(0,np.floor(raw.min(0)-padding).astype(int));hi=np.minimum([w,h],np.ceil(raw.max(0)+padding+1).astype(int))
    crop=np.asarray(rgb)[lo[1]:hi[1],lo[0]:hi[0]].astype(float)
    channels=[]
    for delta in [-far,-near,near]:
        q=points+normal[:,None,:]*delta
        channels.append(np.stack([map_coordinates(crop[:,:,k],[q[:,:,1]-lo[1],q[:,:,0]-lo[0]],order=1,mode='nearest')for k in range(3)],axis=-1))
    inside,rim,outside=channels;valley=np.minimum(inside-rim,outside-rim);gb=valley[:,:,1:].mean(2)
    agreement=np.sum(valley>4.,axis=2);floor=max(1.5,.4*float(noise));edge=np.maximum(gradient,0.)
    eligible=(edge>floor)&(gb>4.)&(agreement>=2)&known
    if source_core:
        first=(offsets>=-1.)&(offsets<=2.);first_strength=-gradient[:,first].min(1)
        eligible&=(first_strength[:,None]>floor)&(offsets[None,:]>=.75)
    response=np.clip(edge/max(2.,noise),0,6.)+.35*np.clip(gb/max(2.,noise),0,6.)
    unary=np.where(eligible,-response+(.015 if source_core else .05)*offsets[None,:]**2,np.inf)
    zero=int(np.argmin(abs(offsets)))
    if not source_core:
        # An unmodified old guide is not a newly asserted outside edge. Its
        # uncertainty is separately recorded and the final photo gates decide.
        unary[:,zero]=np.minimum(unary[:,zero],.3);unary[~eligible.any(1),zero]=0.
    for n,offset in planes:
        valid=points@np.asarray(n)<=float(offset)+1e-9;unary=np.where(valid,unary,np.inf);eligible&=valid
    potential=eligible.any(1)
    # Potential support is diagnostic only. Every emitted open point comes
    # from an actually selected finite-cost photo state, with no gap closure.
    arcs=_outer_selected_open_arcs(raw,normal,offsets,eligible,unary)
    diagnostic.update(potentialPhotoSupport=float(potential.mean()),partialArcs=arcs,sampleCount=len(raw),searchBand=[float(offsets[0]),float(offsets[-1])])
    if state_cache:
        # Private invocation-local data, popped by the caller before any model
        # serialization. No dictionary/JS history flag can supply this cache.
        diagnostic['_currentSourceState']=dict(raw=raw,normal=normal,offsets=offsets,eligible=eligible,unary=unary,
            gradient=gradient,crop=crop,cropOrigin=lo,noise=float(noise),classRadius=float(class_radius or radius),planes=planes)
    if not potential.any():return None,dict(diagnostic,reason='no_original_RGB_outer_state')
    path=_outer_closed_offset_path(unary,offsets)if source_core else np.argmin(unary,axis=1)
    if path is None or not np.isfinite(unary[np.arange(len(raw)),path]).all():
        return None,dict(diagnostic,reason='source_supported_outer_path_not_closed_no_forced_states')
    selected=eligible[np.arange(len(raw)),path];shifts=offsets[path]
    diagnostic.update(selectedPhotoSupport=float(selected.mean()),selectedUnprovedCount=int((~selected).sum()),maximumShiftPx=float(abs(shifts).max()))
    if source_core and not selected.all():return None,dict(diagnostic,reason='unproved_source_core_outer_state_rejected')
    q=raw+normal*shifts[:,None]
    if not source_core:
        q=gaussian_filter1d(_outer_uniform_arc(q,96),.5,axis=0,mode='wrap')
        from ownership import clip_halfplane
        for n,offset in planes:q=clip_halfplane(q,np.asarray(n),float(offset))
    result=Polygon(q)if len(q)>=3 else None
    if result is None or not result.is_valid or result.area<=0 or not result.contains(Point(center)):
        return None,dict(diagnostic,reason='actual_photo_path_invalid_without_repair')
    diagnostic.update(accepted=True,reason='actual_photo_candidate_requires_final_role_validation',candidateArea=float(result.area),
        finalGeometrySource='actual_original_RGB_edge_states',role='dark_valley')
    if trace:
        cost=unary.astype(object);cost[~np.isfinite(unary)]=None
        diagnostic.update(offsets=offsets.tolist(),selectedOffsets=shifts.tolist(),selectedPhotoStates=selected.tolist(),
            eligible=eligible.tolist(),unary=cost.tolist(),forbiddenCostValue=None)
    return dict(polygon=q,mode='joint_dark_ring',reviewReasons=['original_photo_outer_path_relocalized_requires_review']),diagnostic


def selected_source_body_review_arcs(state):
    """Additional selected body-step evidence, NEVER a filled new polygon.

    A genuine source first fall and a distinct second RGB fall must bracket a
    material band, with darker sustained outside background. These normal-arc
    observations remain hypotheses, not whole-boundary or identity proofs.
    """
    raw=state['raw'];normal=state['normal'];offsets=state['offsets'];noise=state['noise'];radius=state['classRadius']
    crop=state['crop'];origin=state['cropOrigin'];gradient=state['gradient'];planes=state['planes']
    profile=np.arange(-3.,float(offsets[-1])+max(8.,.25*radius)+.125,.25)
    points=raw[:,None,:]+normal[:,None,:]*profile[None,:,None]
    colour=np.stack([map_coordinates(crop[:,:,k],[points[:,:,1]-origin[1],points[:,:,0]-origin[0]],order=1,mode='nearest')for k in range(3)],axis=-1)
    # A source first-fall reference stays tied to its measured original path.
    gb=colour[:,:,1:].mean(2);g=np.gradient(gb,.25,axis=1);first=np.flatnonzero(abs(profile)<=2.)
    fi=first[np.argmin(g[:,first],axis=1)];before=np.maximum(0,fi-8);after=np.minimum(len(profile)-1,fi+8)
    first_drop=colour[np.arange(len(raw)),before]-colour[np.arange(len(raw)),after]
    floor=max(1.5,.4*noise);first_ok=(-g[np.arange(len(raw)),fi]>floor)&((first_drop>4.).sum(1)>=2)
    eligible=state['eligible'].copy();roles=np.where(eligible,1,0).astype(np.uint8);cost=state['unary'].copy()
    for j,shift in enumerate(offsets):
        if shift<max(4.,.05*radius):continue
        k=int(np.argmin(abs(profile-shift)));lo=int(np.searchsorted(profile,shift+2.));hi=int(np.searchsorted(profile,shift+max(6.,.25*radius),side='right'))
        if hi<=lo:continue
        outer_before=max(0,k-8);outer_after=min(len(profile)-1,k+8)
        outer_drop=colour[:,outer_before]-colour[:,outer_after]
        bg=np.median(colour[:,lo:hi],axis=1);band=np.zeros((len(raw),3));fraction=np.zeros(len(raw));distinct=np.zeros(len(raw),bool)
        for start in np.unique(fi):
            rows=np.flatnonzero(fi==start);aa=int(start+6);bb=int(np.searchsorted(profile,shift-1.5))
            if bb<=aa:continue
            material=colour[rows,aa:bb];band[rows]=np.median(material,axis=1)
            material_gb=material[:,:,1:].mean(2);core_gb=colour[rows,before[rows],1:].mean(1);outside_gb=bg[rows,1:].mean(1)
            fraction[rows]=np.mean((material_gb>outside_gb[:,None]+4.)&(material_gb<core_gb[:,None]-4.),axis=1)
            distinct[rows]=g[rows,aa:bb].max(1)>-.25*np.minimum(-g[rows,start],-g[rows,k])
        body_rgb=colour[np.arange(len(raw)),before]
        body=(first_ok&(-g[:,k]>floor)&distinct&((outer_drop>4.).sum(1)>=2)&((band-bg>4.).sum(1)>=2)&
            ((body_rgb-band>4.).sum(1)>=2)&(band[:,1:].mean(1)-bg[:,1:].mean(1)>=6.)&
            (body_rgb[:,1:].mean(1)-band[:,1:].mean(1)>=6.)&(fraction>=.70))
        q=raw+normal*shift
        for n,limit in planes:body&=(q@np.asarray(n)<=float(limit)+1e-9)
        roles[body,j]|=2;eligible[body,j]=True
        # Nomination costs are not a probability or a claim that the selected
        # exit is the first physical body exit. No closed boundary is emitted.
        body_cost=.12*shift-.1*np.minimum(3.,(-g[:,k])/max(2.,noise))
        cost[body,j]=np.minimum(cost[body,j],body_cost[body])
    arcs=_outer_selected_open_arcs(raw,normal,offsets,eligible,cost,role_states=roles)
    return dict(method='selected-open-original-source-valley-and-second-fall-review-arcs',partialArcs=arcs,sampleCount=len(raw),
        emittedPointsAreSelectedPhotoStates=True,noFilledPolygonGenerated=True,roleDoesNotEstablishPhysicalIdentity=True)
