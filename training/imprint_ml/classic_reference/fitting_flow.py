"""Synchronous frozen-center fitting, actual boundary choice and final authority."""
import copy,hashlib,json
import numpy as np
from scipy.ndimage import gaussian_filter,map_coordinates
from shapely.geometry import Polygon,Point,box
from shapely.strtree import STRtree
from shapely import contains_xy
from adaptive_outer_trace import AdaptiveOuterTracer
from joint_dark_ring import JointDarkRingTracer
from center_candidates import observed_centers,class_standards
from boundary_evidence import photo_gray,boundary_quality,choose_boundary,reconcile_outer_visible_graph,working_scale,adjudicate_observed_silhouette,normal_boundary_quality,observed_silhouette_candidate,phase_boundary_quality,source_trace_component,SOURCE_TRACE_VERSION,localized_outer_photo_candidate,selected_source_body_review_arcs
from geometry_authority import finalize_geometry,rasterize_instances
from instance_identity import assign_instance_ids
from ownership import clip_halfplane
from quality_tools import edge_refine
from photo_body_candidates import _ring_contrast,_native_contrast,_nested_source_falls,original_source_core_consensus


def _clip(q,w,h):
    if q is None:return None
    q=np.asarray(q,float)
    for normal,offset in [(np.array([1.,0.]),w-.5),(np.array([-1.,0.]),.5),
                          (np.array([0.,1.]),h-.5),(np.array([0.,-1.]),.5)]:
        if len(q)<3:return None
        q=clip_halfplane(q,normal,offset)
    return q

def _valid(q,center):
    if q is None or len(q)<3 or not np.isfinite(q).all():return False
    poly=Polygon(q)
    return poly.is_valid and poly.area>1e-6 and poly.covers(Point(center))

def _foreground_growth_evidence(c,polygon,foreground,p):
    """Reject a macro complement cell, not a genuinely observed dark rim.

    This uses the unmodified candidate foreground in its photograph coordinate
    system. It is only evidence about a very large BRIGHT-target expansion;
    thin dark rims and ordinary small-feature recovery never enter this gate.
    """
    if foreground is None or p['polarity']!='bright':return None
    radius=float(c.get('classRadius',4.));scale=working_scale(radius,c.get('localPitch',13.6))
    # Dense arrays can cap working_scale via pitch even for a genuinely large
    # body. Gate by observed body radius, not that sampling calibration.
    if radius<16. or polygon is None or len(polygon)<3:return None
    shape=Polygon(polygon);raw_area=float(c.get('modelArea',0.))
    if not shape.is_valid or shape.is_empty:return None
    growth=float(shape.area/max(raw_area,1e-12))
    if raw_area>0 and growth<=5.:return None
    h,w=foreground.shape;x0,y0,x1,y1=shape.bounds
    x0=max(0,int(np.ceil(x0)));y0=max(0,int(np.ceil(y0)))
    x1=min(w,int(np.floor(x1))+1);y1=min(h,int(np.floor(y1))+1)
    inside_count=supported=0
    # Bounded row batches avoid an extra full-frame coordinate allocation.
    for ya in range(y0,y1,128):
        yy,xx=np.mgrid[ya:min(ya+128,y1),x0:x1]
        inside=contains_xy(shape,xx,yy)
        inside_count+=int(inside.sum())
        supported+=int(np.count_nonzero(inside&(foreground[ya:min(ya+128,y1),x0:x1]>0)))
    support=float(supported/max(inside_count,1))
    return dict(center=np.asarray(c['seed'],float).tolist(),workingScale=scale,observedBodyRadius=radius,
        rawModelArea=raw_area,candidateArea=float(shape.area),areaGrowthRatio=growth if raw_area>0 else None,
        noObservedRaw=bool(raw_area<=0),sampledInteriorPixels=inside_count,
        foregroundSupportedPixels=supported,foregroundSupport=support,
        rejected=bool(support<.2),reason='macro_bright_expansion_without_observed_foreground' if support<.2 else 'observed_foreground_supports_macro_expansion')

def _retain_observed_scale(c,evidence):
    """Retain a real measured shape for review; never replace it by a circle."""
    q=c.get('observedBoundaryPolygon')
    if c.get('modelArea',0)<=0:return None
    if not _valid(q,c['seed']):
        if q is not None:c.setdefault('originalObservedBoundaryPolygon',np.asarray(q).copy())
        retained,diagnostic=source_trace_component(q,c['seed'],c['modelArea'])
        c['sourceTraceTopology']=diagnostic
        if retained is None or not _valid(retained,c['seed']):
            c['reviewReasons'].append('invalid_observed_trace_has_no_safe_center_owned_component')
            return None
        q=np.asarray(retained).copy()
        c['observedBoundaryPolygon']=q.copy()
        c['reviewReasons'].append('source_trace_topology_component_retained_requires_review')
    radius=float(np.sqrt(Polygon(q).area/np.pi));span=float(np.ptp(q,axis=0).max())
    c.setdefault('priorVisualClass',c.get('visualClass','unresolved'))
    c.update(classRadius=radius,localPitch=max(3.4*radius,1.1*span,5.),visualClass='unresolved',
             physicalRole='unknown',appearanceMode='unresolved',macroScaleReview=True)
    c['reviewReasons'].append('macro_growth_rejected_retained_observed_shape_at_own_scale')
    return dict(polygon=np.asarray(q).copy(),mode='observed_boundary',reviewReasons=[])

def _macro_radial_shape_proof(c,fit,gray,noise):
    """A class radius cannot replace a smaller measured shape without an edge.

    This tests the actual proposed path before it can constrain a neighbour.
    Foreground coverage and broad radial contrast do not establish that a
    3--5x expanded circle lies on the original photographed structure.
    """
    if c.get('classRadius',0)<16. or c.get('modelArea',0)<=0 or fit.get('mode') not in ('bright_body','dark_ring','joint_dark_ring'):
        return None
    raw=c.get('observedBoundaryPolygon');q=fit.get('polygon')
    if q is None:return None
    proposed=Polygon(q)
    if not proposed.is_valid or proposed.area<=0:return None
    observed=Polygon(raw) if raw is not None else None
    valid_observed=bool(observed is not None and observed.is_valid and observed.area>0)
    # Self-touching threshold paths are not a license to skip final-path
    # evidence. Avoid invalid GEOS set operations and never invent a repair.
    raw_area=float(observed.area) if observed is not None and np.isfinite(observed.area) and observed.area>0 else float(c['modelArea'])
    growth=float(proposed.area/max(raw_area,1e-9))
    disagreement=float(proposed.symmetric_difference(observed).area/max(proposed.union(observed).area,1e-9)) if valid_observed else None
    if valid_observed and 2/3<=growth<=1.5 and disagreement<=.35:return None
    scale=max(1.,min(3.,np.sqrt(proposed.area/np.pi)/12.))
    metric=phase_boundary_quality if fit['mode'] in ('dark_ring','joint_dark_ring') else normal_boundary_quality
    quality,evidence=metric(q,gray,noise,scale)
    contrast=float(evidence.get('medianBoundaryContrast',0.))
    passed=bool(quality>=.60 and evidence.get('medianPeakDistancePx',3.)<=1. and
        evidence.get('edgeLocalizationSupport',0.)>=.75 and contrast>=max(4.,float(noise)))
    return dict(rejected=not passed,method='macro-radial-change-actual-native-edge-check',
        rawObservedArea=raw_area,rawObservedValid=valid_observed,candidateArea=float(proposed.area),areaGrowthRatio=growth,
        shapeDisagreement=disagreement,rawObservedRadius=float(np.sqrt(raw_area/np.pi)),
        claimedClassRadius=float(c['classRadius']),rawOwnsFrozenCenter=bool(observed.covers(Point(c['seed']))) if valid_observed else None,
        quality=quality,actualFinalPathEvidence=evidence,
        reason='macro_radial_geometry_changed_without_localized_photo_boundary' if not passed else 'macro_radial_change_supported_by_actual_photo_boundary')

def _macro_shape_fallback(c,gray,noise):
    """Roll back a failed Joint proposal before considering a raw fallback.

    The pre-graph candidate has already passed the same original-photo gate.
    Keep that measured/supported geometry if it still owns the frozen center;
    a later bad proposal must not discard a good object or shrink it to an
    incomplete threshold fragment. Neither branch constructs a substitute.
    """
    previous=c.get('adaptiveCandidate')
    if previous is not None and _valid(previous.get('polygon'),c['seed']):
        proof=_macro_radial_shape_proof(c,previous,gray,noise)
        if proof is None or not proof['rejected']:
            c['reviewReasons'].append('unlocalized_joint_change_rolled_back_to_pregraph_boundary')
            return copy.deepcopy(previous),'unlocalized_joint_change_retained_supported_pregraph_boundary'
    fallback=_retain_observed_scale(c,None)
    return fallback,'unlocalized_macro_radial_change_retained_actual_observed_scale'

def _provisional_macro_scale(c):
    """An unresolved small class cannot borrow a >2x body radius.

    A separately measured native body is reconciled before this fitting stage.
    Without that evidence, retain the actual observation at its own scale.
    The decision is generic and precedes every shared-neighbor constraint.
    """
    claimed=float(c.get('classRadius',0.));area=float(c.get('modelArea',0.))
    if not c.get('provisionalVisualClass') or claimed<16. or area<=0:return None
    own=float(np.sqrt(area/np.pi))
    if own>=.5*claimed:return None
    return dict(method='unresolved-observed-class-own-scale',observedRadius=own,
        claimedClassRadius=claimed,radiusRatio=own/claimed,
        provisionalVisualClass=c['provisionalVisualClass'],
        reason='unresolved_small_observation_requires_independent_native_body_before_macro_expansion')

def _adjudicate_silhouette(c,current,gray,noise):
    """Keep a measured path only when its actual edge is localized.

    Backtracking an invalid offset is not evidence of a recovered dark rim.
    Full and partial displacements both face the same final-path check. A
    failed rim proposal retains the actual observed shape for review.
    """
    candidate,evidence=adjudicate_observed_silhouette(c,current,gray,noise)
    if candidate is None:return None,evidence
    radius=np.sqrt(Polygon(candidate['polygon']).area/np.pi)
    scale=max(1.,min(3.,radius/12.))
    quality,actual=normal_boundary_quality(candidate['polygon'],gray,noise,scale)
    localized=bool(actual.get('medianPeakDistancePx',float('inf'))<=1. and actual.get('edgeLocalizationSupport',0.)>=.75)
    evidence=dict(evidence,quality=quality,finalNormalEvidence=actual,localizedBoundaryAccepted=localized,
        displacementFraction=evidence.get('normalProfile',{}).get('displacementFraction'))
    if not localized:
        previous_quality,previous_actual=normal_boundary_quality(current['polygon'],gray,noise,scale)
        if (previous_quality>=.60 and previous_actual.get('medianPeakDistancePx',3.)<=1. and
            previous_actual.get('edgeLocalizationSupport',0.)>=.75):
            return None,dict(evidence,accepted=False,retainedCurrentQuality=previous_quality,
                retainedCurrentEvidence=previous_actual,reason='unlocalized_silhouette_proposal_retained_localized_current_path')
        raw=c.get('observedBoundaryPolygon')
        if raw is None or not _valid(raw,c['seed']):return None,dict(evidence,accepted=False,reason='unlocalized_rim_without_valid_observed_fallback')
        raw=np.asarray(raw).copy();raw_scale=max(1.,min(3.,np.sqrt(Polygon(raw).area/np.pi)/12.))
        quality,raw_actual=normal_boundary_quality(raw,gray,noise,raw_scale)
        evidence.update(accepted=False,quality=quality,observedFallbackRetained=True,
            rejectedRimNormalEvidence=actual,finalNormalEvidence=raw_actual,
            reason='unlocalized_outer_rim_retained_original_observed_polygon')
        c['reviewReasons'].append('outer_rim_unlocalized_retained_original_observed_shape')
        c['silhouetteRecoveryStatus']='unresolved_outer_rim'
        return dict(polygon=raw,mode='observed_silhouette_review',reviewReasons=[]),evidence
    if actual.get('darkRimRecoverySupport',0.)<.75:
        c['reviewReasons'].append('outer_dark_rim_only_partially_supported_requires_review')
        c['silhouetteRecoveryStatus']='partial_or_bright_boundary_only'
    else:c['silhouetteRecoveryStatus']='localized_outer_dark_rim'
    return candidate,evidence

def _native_body_fit(c,gray,noise,outer_target=True):
    """Fit a measured closed photograph boundary in its own appearance.

    These vertices come from the native image, not a coarse survey, a grid,
    a previous result or a radial shape model. A bounded normal proposal must
    improve the actual path's evidence; otherwise the measured path stays.
    """
    raw=c.get('observedBoundaryPolygon',c.get('polygon'))
    if not _valid(raw,c['seed']):return None
    raw=np.asarray(raw,float).copy();radius=float(np.sqrt(Polygon(raw).area/np.pi))
    scale=max(1.,min(3.,radius/12.))
    quality,evidence=normal_boundary_quality(raw,gray,noise,scale)
    chosen=dict(polygon=raw,mode='native_photo_silhouette',reviewReasons=[])
    diagnostic=dict(method='native-photograph-silhouette-comparison',rawQuality=quality,
        rawNormalEvidence=evidence,sourcePolarity=c.get('photoBodyEvidence',{}).get('sourcePolarity'),
        refined=False,geometrySource='original-pixel-closed-boundary')
    proposal,detail=observed_silhouette_candidate(raw,c['seed'],gray,noise)
    diagnostic['normalProposal']=detail
    if proposal is not None:
        proposed_quality,actual=normal_boundary_quality(proposal['polygon'],gray,noise,scale)
        localized=actual.get('medianPeakDistancePx',3.)<=1. and actual.get('edgeLocalizationSupport',0.)>=.75
        outer_evidence=bool(outer_target and actual.get('darkRimRecoverySupport',0.)>=.75 and
            actual.get('darkRimRecoverySupport',0.)>=evidence.get('darkRimRecoverySupport',0.)+.20 and proposed_quality>=quality-.02)
        diagnostic['outerRimEvidenceImproved']=outer_evidence
        if localized and (proposed_quality>quality+.025 or outer_evidence):
            chosen=dict(polygon=np.asarray(proposal['polygon']).copy(),mode='native_photo_silhouette',reviewReasons=list(proposal.get('reviewReasons',[])))
            quality,evidence=proposed_quality,actual;diagnostic['refined']=True
    diagnostic.update(finalQuality=quality,finalNormalEvidence=evidence)
    if evidence.get('medianPeakDistancePx',3.)>1. or evidence.get('edgeLocalizationSupport',0.)<.75:
        chosen['reviewReasons'].append('native_photo_boundary_localization_requires_review')
    if not outer_target:
        c['reviewReasons']=[r for r in c['reviewReasons'] if r!='native_photo_body_outer_dark_rim_not_yet_adjudicated']
        c['silhouetteRecoveryStatus']='observed_native_appearance_boundary'
    elif (diagnostic['refined'] or c.get('appearancePrior')=='dark_ring') and evidence.get('darkRimRecoverySupport',0.)>=.75 and evidence.get('medianPeakDistancePx',3.)<=1. and evidence.get('edgeLocalizationSupport',0.)>=.75:
        c['reviewReasons']=[r for r in c['reviewReasons'] if r!='native_photo_body_outer_dark_rim_not_yet_adjudicated']
        c['silhouetteRecoveryStatus']='localized_outer_dark_rim'
    else:c['silhouetteRecoveryStatus']='observed_native_body_outer_rim_requires_review'
    c['nativePhotoBoundaryChoice']=diagnostic
    c['reviewReasons']+=chosen['reviewReasons']
    return chosen

def _native_outer_evidence(c,current,joint,gray,photograph,p,scale):
    """Compare two actual paths by their boundary role, never their area.

    This separate native bank does not recalibrate legacy Joint groups. The
    measured source path and its normal score remain the fallback. An outer
    proposal must independently establish a localized, RGB-supported dark
    valley; a high score on the different bright-core edge is not a veto.
    """
    evidence=dict(method='native-competing-joint-actual-dark-rim',accepted=False,
        nativeSourcePolarity=c.get('photoBodyEvidence',{}).get('sourcePolarity'),
        bankPolarity=p['polarity'],bankSampleScale=float(scale),centerUnchanged=True)
    if joint is None:return evidence
    evidence['jointDiagnostics']={k:joint[k] for k in ('angularSupport','medianEdgeScore','collisionArcFraction','separatorLimitedFraction','maximumOwnershipViolationPx','ringRadius','centerScore') if k in joint}
    evidence['jointDiagnosticsStage']='constrained_dp_before_final_requested_gap'
    candidate=copy.deepcopy(joint);q=np.asarray(candidate['polygon'],float).copy()
    if not _valid(q,c['seed']):return dict(evidence,reason='invalid_or_center_unowned_joint_proposal')
    # The DP uses its fixed reference search gap. Evaluate the actual path
    # under the requested final gap before adjudication, on the same planes.
    for normal,offset in c.get('_nativeJointFinalPlanes',[]):
        q=clip_halfplane(q,normal,offset)
    if not _valid(q,c['seed']):return dict(evidence,reason='final_shared_gap_invalidates_outer_proposal')
    candidate['polygon']=q
    chosen,_,choice=choose_boundary(current,candidate,c['seed'],gray,c.get('appearanceMode'),c['noiseEstimate'],scale)
    shape=Polygon(q);normal_scale=max(1.,min(3.,np.sqrt(shape.area/np.pi)/12.))
    signed_quality,signed_normal=normal_boundary_quality(q,gray,c['noiseEstimate'],normal_scale)
    quality,phase=phase_boundary_quality(q,gray,c['noiseEstimate'],normal_scale)
    rgb_rim=_ring_contrast(q,photograph)
    shape_proof=_macro_radial_shape_proof(c,candidate,gray,c['noiseEstimate'])
    accepted=bool(chosen.get('mode')=='joint_dark_ring' and quality>=.65 and
        phase.get('medianPeakDistancePx',3.)<=1. and phase.get('edgeLocalizationSupport',0.)>=.75 and
        rgb_rim.get('support',0.)>=.75 and rgb_rim.get('medianContrast',0.)>=6. and
        rgb_rim.get('rgbAgreement',0)>=2 and (shape_proof is None or not shape_proof['rejected']))
    evidence.update(accepted=accepted,reason='localized_original_RGB_outer_dark_rim' if accepted else 'outer_role_not_independently_proven_retained_native',
        choice=choice,normalQuality=signed_quality,normal=signed_normal,phaseQuality=quality,phase=phase,RGBDarkRim=rgb_rim,macroShapeEvidence=shape_proof,
        actualFinalGapPrechecked=True,finalCandidateArea=float(shape.area))
    if accepted:evidence['_candidate']=candidate
    return evidence


def _outer_source_review(c,core,core_evidence,outer_evidence):
    """Canonical SAME-ID source presence, without a final exterior polygon."""
    source=np.asarray(core,float).copy();shape=Polygon(source);suffix=c['instanceId'].rsplit('-',1)[-1]
    reasons=sorted(set(c.get('reviewReasons',[])+['outer_boundary_not_closed_by_current_source_evidence']))
    return dict(instanceId=c['instanceId'],id=int(suffix)if suffix.isdigit()else c['instanceId'],
        associatedInstanceId=c['instanceId'],kind='outer_unresolved',status='review',physicalRole='unknown',
        visualClass=c.get('visualClass','unresolved'),classIndex=c.get('classIndex'),classRadius=c.get('classRadius'),
        appearanceMode=c.get('appearancePrior',c.get('appearanceMode','unresolved')),
        annotationOnly=True,filledInstance=False,outerBoundaryComplete=False,
        outerTargetStatus='partial_outer_unresolved',measurementRole='visible_source_footprint_not_final_outer',
        finalOuterPolygon=None,finalArea=None,area=None,perimeter=None,rectifiedArea=None,rasterArea=None,rasterLabel=None,
        sourceReviewPolygon=source,sourceReviewRectifiedPoints=source.tolist(),rectifiedReviewCenter=np.asarray(c['seed']).tolist(),
        observedRectifiedSourceArea=float(shape.area),observedSourceArea=None,
        partialOuterArcs=copy.deepcopy(outer_evidence.get('partialArcs',[])),
        confidence=float(np.clip(min(c.get('confidence',1.),core_evidence.get('quality',0.)),0,1)),
        confidenceRole='visible_source_presence',reviewReasons=reasons,
        sourceCoreEvidence=copy.deepcopy(core_evidence),sourceProofRole=core_evidence.get('proofRole','cross_channel_measured_first_fall'),
        outerSearchEvidence={k:copy.deepcopy(v)for k,v in outer_evidence.items()if k!='partialArcs'},
        sourcePresenceIsNotPhysicalRoleConfirmation=True,algorithmUnresolvedIsNotPhotographUnrecoverable=True,
        sourceIndex=c.get('sourceIndex'),seedSource=c.get('seedSource'),fittedCenter=np.asarray(c['seed']).tolist())


def _has_trusted_outer_review(c):
    search=c.get('_outerReviewCandidate',{});core_evidence=c.get('_outerCoreEvidence',{})
    return bool(c.get('seedSource')=='native_photo_body' and c.get('_outerMeasuredCore') is not None and
        core_evidence.get('accepted')and (len(core_evidence.get('consensusFields',[]))>=3 or
            core_evidence.get('proofRole')=='current_native_visible_first_fall_only')and
        not c.get('nativeOuterJointEvidence',{}).get('accepted')and
        not c.get('_outerExistingSourceQualified',False)and
        sum(len(a['points'])for a in search.get('partialArcs',[]))>=.55*search.get('sampleCount',float('inf')))


def _existing_source_outer_role(c,path,gray,photograph,core=None):
    """Protect an already measured exterior by its ACTUAL current role.

    A failed alternative is not evidence against a reliable old exterior.
    The two existing source roles are evaluated independently, never by area
    or by adding supports from different rays or different candidate paths.
    """
    shape=Polygon(path);scale=max(1.,min(3.,np.sqrt(shape.area/np.pi)/12.))
    quality,phase=phase_boundary_quality(path,gray,c['noiseEstimate'],scale)
    localized=bool(quality>=.65 and phase.get('medianPeakDistancePx',3.)<=1. and phase.get('edgeLocalizationSupport',0.)>=.75)
    rim=_ring_contrast(path,photograph)
    different_first_fall=None
    if core is not None:
        measured=Polygon(core);origin=np.array([measured.centroid.x,measured.centroid.y])
        theta=np.arange(96)*2*np.pi/96;unit=np.column_stack([np.cos(theta),np.sin(theta)])
        def exits(points):
            a=np.asarray(points)-origin;e=np.roll(a,-1,axis=0)-a
            den=unit[:,0,None]*e[None,:,1]-unit[:,1,None]*e[None,:,0];good=abs(den)>1e-12;safe=np.where(good,den,1.)
            t=(a[:,0]*e[:,1]-a[:,1]*e[:,0])[None,:]/safe
            f=(a[None,:,0]*unit[:,1,None]-a[None,:,1]*unit[:,0,None])/safe
            return np.min(np.where(good&(t>0)&(f>=-1e-9)&(f<=1+1e-9),t,np.inf),axis=1)
        inner,outer=exits(core),exits(path);valid=np.isfinite(inner)&np.isfinite(outer)
        separated=valid&(outer-inner>=.75)
        different_first_fall=dict(method='two_actual_measured_path_exits_not_area_ranking',
            samplingOrigin=origin.tolist(),samplingOriginDoesNotMoveFrozenCenter=True,
            separatedFraction=float(separated.mean()),medianSeparationPx=float(np.median(outer[valid]-inner[valid]))if valid.any()else None,
            passed=bool(valid.all()and separated.mean()>=.75))
    valley=bool(localized and rim.get('support',0.)>=.75 and rim.get('medianContrast',0.)>=6. and rim.get('rgbAgreement',0)>=2 and
        (different_first_fall is None or different_first_fall['passed']))
    nested=None;body=None;dual=False
    if localized and not valley and core is not None:
        nested=_nested_source_falls(core,path,gray,photograph,c['classRadius'])
        body=_native_contrast(path,photograph,'bright',narrow=True)
        dual=bool(nested.get('confirmedDistinctOuterBoundary') and body.get('support',0.)>=.70 and
            body.get('medianContrast',0.)>=6. and body.get('rgbAgreement',0)>=2)
    return dict(qualified=bool(valley or dual),role='dark_valley'if valley else 'distinct_source_body_falls'if dual else None,
        phaseQuality=quality,phase=phase,RGBDarkRim=rim,measuredFirstFallSeparation=different_first_fall,sourceFalls=nested,RGBBody=body,
        currentMeasuredPath=True,alternativeFailureDoesNotInvalidateExistingSource=True)


def _current_source_outer_search(c,core,gray,photograph,planes,p):
    candidate,search=localized_outer_photo_candidate(core,c['seed'],gray,photograph,c['noiseEstimate'],planes,
        source_core=True,class_radius=c['classRadius'],trace=p['diagnostics'],state_cache=True)
    state=search.pop('_currentSourceState',None)
    # Only OPEN evidence is added here. There is deliberately no second-fall
    # whole-polygon generator or finite-cost bridge across an unproved gap.
    if candidate is None and not c.get('_outerExistingSourceQualified',False) and state is not None:
        selected=sum(len(a['points'])for a in search.get('partialArcs',[]))
        if selected<.55*search.get('sampleCount',float('inf')):
            mixed=selected_source_body_review_arcs(state)
            search['partialArcs']=mixed.pop('partialArcs');search['openRoleEvidence']=mixed
    return candidate,search


def _current_native_source_presence(c,path,gray,photograph,centers,p):
    """Re-measure source presence, without claiming a three-field core.

    This narrowly scoped fallback can only nominate an existing native body's
    actual first-fall trace. It cannot certify its exterior or create an owner.
    Demotion still needs separately SELECTED competing outside photo arcs;
    a plain clear bright body with no such evidence keeps its old branch.
    """
    evidence=dict(method='current-original-native-source-first-fall-presence',accepted=False,
        proofRole='current_native_visible_first_fall_only',sourcePresenceOnly=True,
        crossChannelCoreConsensusClaimed=False,createsOwner=False,sourcePixelsUnchanged=True)
    if c.get('photoBodyEvidence',{}).get('sourcePolarity',p['polarity'])!=p['polarity']:
        return None,dict(evidence,reason='opposite_phase_is_not_a_bright_first_fall_guide')
    if not _valid(path,c['seed']):return None,dict(evidence,reason='source_path_invalid_or_center_unowned')
    shape=Polygon(path);scale=max(1.,min(3.,np.sqrt(shape.area/np.pi)/12.))
    quality,normal=normal_boundary_quality(path,gray,c['noiseEstimate'],scale)
    rgb_body=_native_contrast(path,photograph,'bright',narrow=True)
    accepted=bool(quality>=.65 and normal.get('brightDropSupport',0.)>=.75 and
        normal.get('medianPeakDistancePx',3.)<=1. and normal.get('edgeLocalizationSupport',0.)>=.75 and
        rgb_body.get('support',0.)>=.75 and rgb_body.get('medianContrast',0.)>=6. and rgb_body.get('rgbAgreement',0)>=2)
    if accepted:
        center=np.asarray(c['seed']);others=np.asarray(centers)
        nearby=others[(np.linalg.norm(others-center,axis=1)>1e-8)&(np.linalg.norm(others-center,axis=1)<3.3*c['classRadius'])]
        if any(shape.covers(Point(point))for point in nearby):accepted=False
    evidence.update(accepted=accepted,quality=float(quality),normal=normal,RGBBody=rgb_body,
        reason='localized_current_source_first_fall_not_final_outer'if accepted else 'current_source_presence_not_independently_proven')
    return (np.asarray(path,float).copy()if accepted else None),evidence


def _finalize_with_source_reviews(candidates,source_reviews,rgb,p,notify,shared_planes):
    """Keep known source sites exclusive without giving them filled labels.

    Reuse the SAME frozen pair plane. No new separator, centre movement,
    geometric buffer, mask overwrite, or repeated erosion is introduced.
    """
    if not source_reviews:return finalize_geometry(candidates,rgb,p,notify,shared_planes=shared_planes)
    from geometry_authority import _validated_shared_planes
    carriers=[dict(instanceId=r['instanceId'],seed=np.asarray(r['rectifiedReviewCenter']),polygon=np.asarray(r['sourceReviewPolygon']))for r in source_reviews]
    frozen=_validated_shared_planes(shared_planes,list(candidates)+carriers)
    cores=[Polygon(c['polygon'])for c in carriers];tree=STRtree(cores);gap=max(float(p['separationGap']),1e-6)
    prepared=[];excluded=[];checks=[]
    for candidate in candidates:
        c=copy.copy(candidate);c['reviewReasons']=list(candidate.get('reviewReasons',[]));q=np.asarray(c['polygon'],float).copy();poly=Polygon(q)
        if not poly.is_valid:prepared.append(c);continue
        lo=np.asarray(poly.bounds[:2])-gap;hi=np.asarray(poly.bounds[2:])+gap
        nearby=sorted(int(k)for k in tree.query(box(lo[0],lo[1],hi[0],hi[1])))
        failed=None
        for k in nearby:
            core=cores[k];site=carriers[k]
            if not poly.intersects(core)and poly.distance(core)>=gap-1e-8:continue
            plane=frozen.get(tuple(sorted((c['instanceId'],site['instanceId']))))
            if plane is None:failed=dict(reason='trusted_source_core_requires_frozen_pair_plane',peerInstanceId=site['instanceId']);break
            forward=plane['a']==c['instanceId'];normal=plane['normal']if forward else -plane['normal'];offset=plane['offset']if forward else -plane['offset']
            q=clip_halfplane(q,normal,offset-gap/2.)
            if not _valid(q,np.asarray(c['seed'])):failed=dict(reason='trusted_source_core_plane_invalidates_outer_candidate',peerInstanceId=site['instanceId']);break
            poly=Polygon(q)
            if poly.intersects(core)or poly.distance(core)<gap-1e-8:
                failed=dict(reason='trusted_source_core_not_protected_by_frozen_plane',peerInstanceId=site['instanceId']);break
            checks.append(dict(instanceId=c['instanceId'],sourceReviewInstanceId=site['instanceId'],distance=float(poly.distance(core)),planeSource='same_frozen_DP_plane'))
        if failed is not None:
            excluded.append(dict(instanceId=c['instanceId'],center=np.asarray(c['seed']).tolist(),classRadius=float(c.get('classRadius',1.)),stage='source_exclusion',
                sourceWindowRetainedForReview=True,physicalIdentityEstablished=False,**failed));continue
        c['polygon']=q;prepared.append(c)
    accepted,audit,rejections=finalize_geometry(prepared,rgb,p,notify,shared_planes=shared_planes)
    # Clipping may only reduce these polygons, nevertheless verify the exact
    # committed vectors once more rather than assuming exclusion survived.
    for c in accepted:
        if c.get('annotationOnly'):continue
        poly=Polygon(c['polygon']);x0,y0,x1,y1=poly.bounds
        for k in tree.query(box(x0-gap,y0-gap,x1+gap,y1+gap)):
            core=cores[int(k)]
            if poly.intersects(core)or poly.distance(core)<gap-1e-8:raise ValueError('Final outer polygon covers a trusted source review core')
    audit['sourceExclusionAudit']=dict(passed=True,trustedSiteCount=len(carriers),sites=[c['instanceId']for c in carriers],
        owningLabelsCreatedForSourceSites=False,checks=checks,rejectedOuterCandidates=excluded)
    return accepted,audit,rejections+excluded


def _source_recovery_anchors(raw,foreground,windows,rgb,p,previous_model=None,source_inverse=None):
    """Bind explicit recovery windows to measured source foreground shapes.

    A recovery window is not another owner of a valid observed shape. An
    invalid watershed child may instead retain its complete, single-owned
    measured component, with an explicit partial/unknown review state. This
    path never runs during ordinary Process and never closes an occlusion.
    """
    if not windows or foreground is None:return raw,windows,[]
    import cv2
    fg=np.asarray(foreground)>0
    count,labels,stats,_=cv2.connectedComponentsWithStats(np.uint8(fg),8)
    raw=list(raw);remaining=[];records=[];used_components=set();gray=None;noise_field=None
    inverse=np.eye(3) if source_inverse is None else np.asarray(source_inverse,float)
    prior=(list(previous_model.get('contours',[]))+list(previous_model.get('outerBoundaryReviews',[])))if isinstance(previous_model,dict)else []
    standards=previous_model.get('diagnostics',{}).get('standards',[]) if isinstance(previous_model,dict) else []
    reliable_radii=[float(s['radius']) for s in standards if s.get('ownershipEligible',s.get('topologyReliable',False))]
    for window in windows:
        point=np.array([window['rectifiedX'],window['rectifiedY']],float)
        x,y=np.rint(point).astype(int);h,w=fg.shape
        diag=dict(stage='source_recovery',windowId=window.get('id'),requestedPoint=point.tolist(),
            method='explicit-window-single-observed-component',sourcePixelsUnchanged=True,
            completePhysicalOuterRimConfirmed=False)
        if not (0<=x<w and 0<=y<h):remaining.append(window);records.append(dict(diag,reason='window_outside_image'));continue
        # A pixel-contour alias may sit immediately outside the traced centre
        # line. The same bounded original-photo association tolerance is used;
        # multiple competing nearby components are never resolved by guessing.
        ids=set(int(k) for k in labels[max(0,y-2):min(h,y+3),max(0,x-2):min(w,x+3)].ravel() if k)
        if labels[y,x]:ids={int(labels[y,x])}
        possible=[]
        for k in sorted(ids):
            ax,ay,bw,bh,area=map(int,stats[k])
            if area<4 or ax==0 or ay==0 or ax+bw==w or ay+bh==h:continue
            local=np.uint8(labels[ay:ay+bh,ax:ax+bw]==k)*255
            contours,hierarchy=cv2.findContours(local,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
            external=[i for i,hr in enumerate(hierarchy[0]) if hr[3]<0] if hierarchy is not None else []
            if len(external)!=1:continue
            outer=external[0]
            # Internal threshold texture remains unchanged in the original
            # image and candidate raster. This is the actual EXTERNAL source
            # footprint, like the existing external-instance contract; the
            # open pen concavity remains on its measured outer path.
            q=contours[outer][:,0,:].astype(float)+[ax,ay]
            interior_traces=[(v[:,0,:].astype(float)+[ax,ay]).tolist() for i,v in enumerate(contours) if i!=outer]
            if len(q)<3:continue
            shape=Polygon(q)
            if not shape.is_valid or shape.area<=0 or shape.distance(Point(point))>1.5:continue
            op=np.column_stack([q,np.ones(len(q))])@inverse.T
            if not np.isfinite(op).all() or np.any(abs(op[:,2])<1e-12):continue
            op=op[:,:2]/op[:,2,None];source_shape=Polygon(op);span=np.ptp(op,axis=0)
            if (not source_shape.is_valid or not p['minimumArea']<=source_shape.area<=p['maximumArea'] or
                not p['minimumWidth']<=span[0]<=p['maximumWidth'] or not p['minimumHeight']<=span[1]<=p['maximumHeight']):continue
            group=[]
            for i,c in enumerate(raw):
                q0=np.asarray(c['polygon']);xx=np.clip(np.rint(q0[:,0]).astype(int),0,w-1);yy=np.clip(np.rint(q0[:,1]).astype(int),0,h-1)
                if np.all(labels[yy,xx]==k):group.append(i)
            if not group:continue
            owned=[i for i in group if Polygon(raw[i]['polygon']).is_valid and Polygon(raw[i]['polygon']).contains(Point(raw[i]['seed']))]
            complete=[i for i in owned if Polygon(raw[i]['polygon']).equals(shape)]
            # Existing source-complete observations need no new boundary or
            # class. Consume only the redundant search window, not the owner.
            if complete:
                possible.append((k,q,shape,group,complete[0],'alias'));continue
            # A repair requires the request itself inside the measured source,
            # not merely near a neighbouring real body.
            if not shape.contains(Point(point)):continue
            radius=float(np.sqrt(shape.area/np.pi))
            # Reuse the measured Native-body scale-compatibility contract.
            # A lone recovered threshold component cannot establish a new
            # physical scale or borrow a much smaller/larger class's identity.
            if not any(.60<=radius/ref<=1.65 for ref in reliable_radii):
                diag.setdefault('rejectedSourceComponents',[]).append(dict(
                    componentArea=float(shape.area),radius=radius,reliableClassRadii=list(reliable_radii),
                    reason='new_partial_scale_not_supported_by_existing_reliable_classes'))
                continue
            source_indices={raw[i].get('sourceIndex') for i in group}
            other=[c for c in prior if c.get('sourceIndex') not in source_indices and
                (not c.get('annotationOnly')or c.get('kind')=='outer_unresolved')and shape.covers(Point(c['fittedCenter']))]
            if other:continue
            independent=[]
            for i in owned:
                c=raw[i];s=Polygon(c['polygon']);r=np.sqrt(s.area/np.pi)
                if reliable_radii and r>=.75*min(reliable_radii) and 4*np.pi*s.area/max(s.length*s.length,1e-9)>=.5:
                    independent.append(i)
            if len(independent)>=2:continue
            representative=max(group,key=lambda i:(raw[i]['modelArea'],-int(raw[i].get('sourceIndex',i))))
            # The component must explain the invalid/fragmented child. A
            # well-observed full body is left to its existing bright branch.
            if len(group)==1 and Polygon(raw[representative]['polygon']).is_valid and raw[representative]['modelArea']>=.90*shape.area:continue
            if gray is None:
                gray=photo_gray(rgb if p['polarity']=='bright' else 255-rgb)
                residual=gray-gaussian_filter(gray,p['backgroundRadius'])
                noise_field=np.maximum(2.,np.sqrt(gaussian_filter(residual*residual,p['rmsRadius']))*.16)
            radius=np.sqrt(shape.area/np.pi);scale=max(1.,min(3.,radius/12.))
            measured_center=np.array([shape.centroid.x,shape.centroid.y])
            if not shape.contains(Point(measured_center)):measured_center=point
            noise=float(map_coordinates(noise_field,[[measured_center[1]],[measured_center[0]]],order=1,mode='nearest')[0])
            quality,evidence=normal_boundary_quality(q,gray,noise,scale)
            if quality<.65 or evidence.get('medianPeakDistancePx',3.)>2. or evidence.get('edgeLocalizationSupport',0.)<.75:continue
            possible.append((k,q,shape,group,representative,'partial',quality,evidence,noise,interior_traces))
        if len(possible)!=1:
            remaining.append(window);records.append(dict(diag,reason='no_unique_supported_source_component',componentCount=len(possible)));continue
        chosen=possible[0];k,q,shape,group,representative,kind=chosen[:6]
        if kind=='alias':
            records.append(dict(diag,reason='search_window_alias_of_existing_complete_source_trace',
                sourceIndices=[raw[i].get('sourceIndex') for i in group],componentArea=float(shape.area),
                independentWindowOwnerCreated=False));continue
        if k in used_components:continue
        used_components.add(k);c=copy.deepcopy(raw[representative]);old=[raw[i] for i in group]
        center=np.array([shape.centroid.x,shape.centroid.y])
        if not shape.contains(Point(center)):center=point.copy()
        if not shape.contains(Point(center)):
            remaining.append(window);records.append(dict(diag,reason='source_component_has_no_supported_strict_center'));continue
        evidence=dict(diag,reason='retained_actual_visible_component_not_radial_closure',
            sourceIndices=[v.get('sourceIndex') for v in old],originalObservedAreas=[v['modelArea'] for v in old],
            componentArea=float(shape.area),componentPixelArea=int(stats[k,cv2.CC_STAT_AREA]),
            normalQuality=chosen[6],normalEvidence=chosen[7],noiseEstimate=chosen[8],sourceMeasuredCenter=center.tolist(),
            internalThresholdTraces=chosen[9],originalCandidatePixelsChanged=False,
            scaleCompatibility=dict(equivalentRadius=float(np.sqrt(shape.area/np.pi)),
                reliableClassRadii=list(reliable_radii),range=[.60,1.65],newPhysicalClassInferred=False),
            requestedPointStrictlyInside=True,otherReliableOwnerCentersInside=0)
        c.update(seed=center,polygon=q.copy(),observedBoundaryPolygon=q.copy(),modelArea=float(shape.area),
            recoverySourceComponent=evidence,mergedReview=False,macroScaleReview=True)
        c['reviewReasons']=list(c.get('reviewReasons',[]))+['explicit_recovery_visible_source_partial_outer_extent_unknown']
        raw=[v for i,v in enumerate(raw) if i not in set(group)]+[c]
        records.append(evidence)
        # labels are unchanged; later windows rediscover their source indices
        # against this updated list, with no geometry or score-based NMS bonus.
    return raw,remaining,records


def _fit_round_once(base,rgb,confidence,p,notify,round_no,reference_count=None,observed_foreground=None):
    # A hole is a child boundary annotation, never another physical owner.
    # Split before Adaptive site indices or any shared graph are constructed,
    # so enabling internal display cannot change the external numerical path.
    annotations=[copy.deepcopy(c) for c in base if c.get('kind')=='internal']
    if annotations:base=[c for c in base if c.get('kind')!='internal']
    original_source_anchors={c['instanceId']:c for c in base}
    photograph=rgb if p['polarity']=='bright' else 255-rgb
    # Candidate fitting and boundary scoring must use the same polarity. A
    # dark body otherwise acquires a valid boundary but a false zero score.
    h,w=rgb.shape[:2];gray=photo_gray(photograph);residual=gray-gaussian_filter(gray,p['backgroundRadius'])
    # In a reflective photograph one closed body can be darker than its local
    # surround while other bodies are bright. Cache the opposite plane once;
    # never invert the whole photograph per instance or change coordinates.
    opposite_gray=255.-gray if any(c.get('photoBodyEvidence',{}).get('sourcePolarity',p['polarity'])!=p['polarity'] for c in base) else None
    def instance_gray(c):
        return opposite_gray if c.get('photoBodyEvidence',{}).get('sourcePolarity',p['polarity'])!=p['polarity'] else gray
    noise_field=np.maximum(2.,np.sqrt(gaussian_filter(residual*residual,p['rmsRadius']))*.16)
    adaptive=AdaptiveOuterTracer(photograph) if p['fitOuter'] else None
    proposals=[];joint_indices=[];native_joint_indices=[];native_core_indices=[];rejections=[];shared_planes=None;growth_rejections=[]
    graph_source_snapshot=None;native_graph_rebuilt=False
    for i,old in enumerate(base):
        c=copy.deepcopy(old);center=np.asarray(c['seed'],float);pitch=max(5.,float(c.get('localPitch',16)))
        for name in ('_outerReviewCandidate','_outerMeasuredCore','_outerCoreEvidence','nativeOuterProposalDiagnostics',
                     'outerTargetStatus','outerBoundaryComplete','measurementRole','_outerExistingSourceQualified','_outerRoleFailedCurrent',
                     'sourceProofRole','sourceCoreEvidence','outerSearchEvidence','partialOuterArcs'):
            c.pop(name,None)
        c.pop('nativeOuterFallback',None)
        c.pop('nativeOuterJointTrace',None)
        c['boundaryMode']='observed_boundary';c['stageReached']='boundary_fit';c['fittedCenter']=center.tolist()
        x,y=np.rint(center).astype(int);x=int(np.clip(x,0,w-1));y=int(np.clip(y,0,h-1))
        c['confidence']=float(confidence[y,x]);c['noiseEstimate']=float(noise_field[y,x])
        poly=c.get('polygon');wh=np.ptp(poly,axis=0) if poly is not None else np.array([2.,2.])
        if poly is not None and c.get('classRadius',4.)>=16. and 'observedBoundaryPolygon' not in c:c['observedBoundaryPolygon']=np.asarray(poly).copy()
        source_partial=bool(c.get('recoverySourceComponent'))
        compact=c.get('kind')!='internal' and not c.get('mergedReview',False) and not c.get('macroScaleReview',False) and not source_partial and min(center[0],center[1],w-1-center[0],h-1-center[1])>.60*pitch
        native_body=c.get('seedSource')=='native_photo_body' and bool(c.get('photoBodyEvidence'))
        if native_body:
            # New exterior/source-review proofs are invocation-local. History
            # and client fields can never attest the current photograph.
            for name in ('_outerReviewCandidate','_outerMeasuredCore','_outerCoreEvidence','nativeOuterProposalDiagnostics',
                         'outerTargetStatus','outerBoundaryComplete','measurementRole'):
                c.pop(name,None)
            # Every round recomputes this competing role from source pixels;
            # previous accepted/rejected diagnostics are never current truth.
            added_joint_reasons=c.pop('nativeOuterJointAddedReviewReasons',[])
            prior_native_reasons=c.pop('nativeOuterJointPriorReviewReasons',[])
            c['reviewReasons']=[r for r in c['reviewReasons'] if r not in added_joint_reasons]
            for reason in prior_native_reasons:
                if reason not in c['reviewReasons']:c['reviewReasons'].append(reason)
            c.pop('nativeOuterJointEvidence',None)
            c.pop('jointDiagnostics',None)
        fit=_native_body_fit(c,instance_gray(c),c['noiseEstimate'],outer_target=p['boundaryTarget']=='outer-visible-including-dark-rim') if native_body else None
        if source_partial and not native_body:
            fit=_retain_observed_scale(c,c['recoverySourceComponent'])
            if fit is not None:fit['mode']='observed_silhouette_review'
        provisional_scale=None if native_body else _provisional_macro_scale(c)
        if provisional_scale is not None:
            c['provisionalScaleEvidence']=provisional_scale
            fit=_retain_observed_scale(c,provisional_scale);compact=False
            if fit is None:
                rejections.append(dict(instanceId=c['instanceId'],center=center.tolist(),stage='provisional_scale',
                    reason='unresolved_macro_observation_without_valid_center_owned_shape',evidence=provisional_scale));continue
            c['reviewReasons'].append('unresolved_small_class_retained_measured_geometry_at_own_scale')
        if adaptive is not None and compact and not native_body:
            try:
                fit=adaptive.fit(center,pitch,site_id=i,search_fraction=0.)
                if not _valid(fit['polygon'],center):fit=None;c['reviewReasons'].append('invalid_radial_candidate_retained_observed_contour')
            except (ValueError,np.linalg.LinAlgError) as exc:c['reviewReasons'].append('adaptive_boundary_failed')
        if fit is None:
            if not _valid(poly,center):rejections.append(dict(instanceId=c['instanceId'],stage='boundary_fit',reason='no_valid_observed_boundary'));continue
            fit=dict(polygon=np.asarray(poly).copy(),mode='observed_boundary',reviewReasons=[])
            c['appearanceMode']='unresolved'
        else:
            c['appearanceMode']=c.get('photoBodyEvidence',{}).get('appearance',c.get('appearancePrior','unresolved')) if native_body else fit['mode']
            c['reviewReasons']+=list(fit['reviewReasons'])
        silhouette,silhouette_evidence=(None,{}) if native_body or source_partial else _adjudicate_silhouette(c,fit,gray,c['noiseEstimate'])
        if silhouette is not None:
            fit=silhouette;c['silhouetteAdjudication']=silhouette_evidence
            c['reviewReasons'].append('supported_observed_silhouette_retained_over_radial_shape')
        shape_proof=None if native_body else _macro_radial_shape_proof(c,fit,gray,c['noiseEstimate'])
        if shape_proof is not None:
            c['macroShapeEvidence']=shape_proof
            if shape_proof['rejected']:
                growth_rejections.append(dict(instanceId=c['instanceId'],stage='pregraph_macro_shape',seedSource=c.get('seedSource'),**shape_proof))
                fit=_retain_observed_scale(c,shape_proof);compact=False
                c['reviewReasons'].append('macro_radial_path_unlocalized_retained_actual_observed_scale')
                if fit is None:
                    rejections.append(dict(instanceId=c['instanceId'],center=center.tolist(),stage='pregraph_macro_shape',reason=shape_proof['reason'],evidence=shape_proof));continue
        growth=_foreground_growth_evidence(c,fit['polygon'],observed_foreground,p)
        if growth is not None:
            c['foregroundGrowthEvidence']=growth
            if growth['rejected']:
                growth_rejections.append(dict(instanceId=c['instanceId'],stage='adaptive_growth',seedSource=c.get('seedSource'),**growth))
                fit=_retain_observed_scale(c,growth);compact=False
                if fit is None:
                    rejections.append(dict(instanceId=c['instanceId'],center=center.tolist(),stage='photo_foreground',reason=growth['reason'],evidence=growth));continue
        c['adaptiveCandidate']=fit;c['polygon']=np.asarray(fit['polygon']).copy();c['boundaryMode']=fit['mode']
        c['competingModes']=[fit['mode']];c['quality']=None
        competing='competing_rim_recovery_requires_review' in c['reviewReasons']
        if (p['jointFit'] and p['fitOuter'] and p['boundaryTarget']=='outer-visible-including-dark-rim' and compact and not native_body and
            (competing or fit['mode']=='dark_ring' or c.get('appearancePrior')=='dark_ring' or c['seedSource'] in ('continuous_photo','grid_window','visible_untraced','merged_split_photo'))):
            joint_indices.append(len(proposals))
        # Opposite-phase real bodies keep their own measured source branch;
        # they are never sent into this global-polarity response bank.
        if (native_body and compact and c.get('classRadius',0)>=16. and p['jointFit'] and p['fitOuter'] and
            p['boundaryTarget']=='outer-visible-including-dark-rim' and
            c.get('photoBodyEvidence',{}).get('sourcePolarity')==p['polarity']):
            native_joint_indices.append(len(proposals))
        if (native_body and c.get('classRadius',0)>=16. and p['jointFit'] and p['fitOuter'] and
            p['boundaryTarget']=='outer-visible-including-dark-rim'):
            native_core_indices.append(len(proposals))
        proposals.append(c)
        if i%100==0:notify('contours',42+int(20*(i+1)/max(len(base),1)),i+1,len(base))
    # All centers are frozen before any shared separator is constructed. Banks
    # may differ by observed class scale; ownership stays the same global graph.
    if joint_indices or native_joint_indices or native_core_indices:
        centers=np.array([c['seed'] for c in proposals]);pitches=np.array([c.get('localPitch',16.) for c in proposals]);ids=np.arange(len(proposals))
        # Save the actual pre-DP observations used to define ONE shared graph,
        # independently of any later adopted or rejected outer proposal.
        graph_source_snapshot=[]
        for c in proposals:
            observation={k:copy.deepcopy(c[k]) for k in ('seed','polygon','classRadius','localPitch','visualClass','seedSource','instanceId','photoCenterRefinement') if k in c}
            if c.get('photoBodyEvidence'):observation['photoBodyEvidence']={'sourcePolarity':c['photoBodyEvidence'].get('sourcePolarity')}
            graph_source_snapshot.append(observation)
        graph=JointDarkRingTracer(photograph,(0,0,min(w,24),min(h,24)),centers,pitches,ids,gap_px=p['jointSearchGap'])
        shared_planes=reconcile_outer_visible_graph(graph,proposals)
        classes=sorted({proposals[i].get('classIndex',0) for i in joint_indices})
        for ci in classes:
            active=[i for i in joint_indices if proposals[i].get('classIndex',0)==ci]
            # Calibrate the reference kernel by both observed size and the
            # reliable array's available spacing, never by a glare-shrunken
            # binary-core radius alone. 13.6 = reference radius 4 * 3.4.
            scale=working_scale(np.median([proposals[i].get('classRadius',4.) for i in active]),np.median([proposals[i].get('localPitch',13.6) for i in active]))
            points=centers[active];halo=int(np.ceil(12*scale+4));lo=np.floor(points.min(0)-halo).astype(int);hi=np.ceil(points.max(0)+halo+1).astype(int)
            box=(max(0,int(lo[0])),max(0,int(lo[1])),min(w,int(hi[0])),min(h,int(hi[1])))
            bank=JointDarkRingTracer(photograph,box,centers,pitches,ids,gap_px=p['jointSearchGap'],sample_scale=scale,
                shared_neighbors=graph.neighbors,shared_pairs=graph.pairs,shared_center_snapshot=graph.centers,shared_pitch_snapshot=graph.pitch)
            for j,i in enumerate(active):
                c=proposals[i];joint=None
                try:
                    candidate=bank.fit(i,trace=True)
                    if _valid(candidate['polygon'],c['seed']):joint=candidate
                except (ValueError,np.linalg.LinAlgError):c['reviewReasons'].append('joint_boundary_failed_requires_review')
                chosen,q,evidence=choose_boundary(c['adaptiveCandidate'],joint,c['seed'],gray,c.get('appearanceMode'),c['noiseEstimate'],scale)
                silhouette,silhouette_evidence=_adjudicate_silhouette(c,chosen,gray,c['noiseEstimate'])
                if silhouette is not None:
                    chosen=silhouette;c['silhouetteAdjudication']=silhouette_evidence
                    q=silhouette_evidence['quality'];evidence=dict(old=evidence.get('old'),new=evidence.get('new'),reason=silhouette_evidence['reason'],silhouette=silhouette_evidence)
                    c['reviewReasons'].append('supported_observed_silhouette_retained_over_radial_shape')
                shape_proof=_macro_radial_shape_proof(c,chosen,gray,c['noiseEstimate'])
                if shape_proof is not None:
                    c['macroShapeEvidence']=shape_proof
                    if shape_proof['rejected']:
                        growth_rejections.append(dict(instanceId=c['instanceId'],stage='joint_macro_shape',seedSource=c.get('seedSource'),**shape_proof))
                        fallback,fallback_reason=_macro_shape_fallback(c,gray,c['noiseEstimate'])
                        if fallback is None:
                            c['_macroShapeRejected']=shape_proof
                        else:
                            chosen=fallback
                            q,ev=boundary_quality(chosen['polygon'],c['seed'],gray,chosen['mode'],c['noiseEstimate'],max(1.,working_scale(c['classRadius'],c['localPitch'])))
                            evidence=dict(old=ev,new=evidence.get('new'),reason=fallback_reason)
                            if chosen['mode']=='observed_boundary':
                                c['reviewReasons'].append('macro_radial_path_unlocalized_retained_actual_observed_scale')
                growth=_foreground_growth_evidence(c,chosen['polygon'],observed_foreground,p)
                if growth is not None:
                    c['foregroundGrowthEvidence']=growth
                    if growth['rejected']:
                        growth_rejections.append(dict(instanceId=c['instanceId'],stage='joint_growth',seedSource=c.get('seedSource'),**growth))
                        fallback=_retain_observed_scale(c,growth)
                        if fallback is not None:
                            chosen=fallback
                            q,ev=boundary_quality(chosen['polygon'],c['seed'],gray,'observed_boundary',c['noiseEstimate'],max(1.,working_scale(c['classRadius'],c['localPitch'])))
                            evidence=dict(old=ev,new=evidence.get('new'),reason='macro_growth_rejected_retained_actual_observed_boundary')
                        else:c['_macroGrowthRejected']=growth
                c['polygon']=chosen['polygon'];c['quality']=q;c['boundaryMode']=chosen['mode'];c['appearanceMode']=chosen['mode']
                c['boundaryChoice']=evidence;c['branchReason']=evidence['reason'];c['competingModes'].append('joint_dark_ring')
                c['oldBoundaryEvidence']=evidence['old'];c['newBoundaryEvidence']=evidence['new']
                c['reviewReasons']+=list(chosen.get('reviewReasons',[]))
                c['neighborIds']=[proposals[n[0]]['instanceId'] for n in bank.neighbors[i]]
                if chosen['mode']=='joint_dark_ring':
                    c['ownershipCaps']=chosen['ownership_caps96'].tolist();c['DPpathRadial']=chosen['unconstrained_radial72'].tolist()
                    c['DPpath']=bank.last_trace['DPpath'].tolist();r=bank.last_trace['radial_grid'];c['radialRange']=[float(r[0]),float(r[-1]),float(r[1]-r[0])]
                    if p['diagnostics']:
                        before=np.asarray(c['seed'])+bank.u96*bank.last_trace['smooth_before_caps96'][:,None]
                        c['polygonBeforeConstraints']=before.tolist();c['polygonAfterConstraints']=np.asarray(chosen['polygon']).tolist()
                    c['jointDiagnostics']={k:chosen[k] for k in ['angularSupport','medianEdgeScore','collisionArcFraction','separatorLimitedFraction','maximumOwnershipViolationPx','ringRadius']}
                if j%100==0:notify('jointBoundary',64+int(18*(j+1)/max(len(active),1)),j+1,len(active))
            del bank
        # Legacy class banks above use exactly the previous active membership
        # and scale. Native proposals get independent class/phase/scale banks
        # while reusing these exact frozen centers and ONE shared graph.
        native_groups={}
        for i in native_joint_indices:
            c=proposals[i];scale=working_scale(c.get('classRadius',4.),c.get('localPitch',13.6))
            native_groups.setdefault((c.get('classIndex',0),c['photoBodyEvidence']['sourcePolarity'],scale),[]).append(i)
        for (ci,polarity,scale),active in sorted(native_groups.items()):
            points=centers[active];halo=int(np.ceil(12*scale+4));lo=np.floor(points.min(0)-halo).astype(int);hi=np.ceil(points.max(0)+halo+1).astype(int)
            box=(max(0,int(lo[0])),max(0,int(lo[1])),min(w,int(hi[0])),min(h,int(hi[1])))
            bank=JointDarkRingTracer(photograph,box,centers,pitches,ids,gap_px=p['jointSearchGap'],sample_scale=scale,
                shared_neighbors=graph.neighbors,shared_pairs=graph.pairs,shared_center_snapshot=graph.centers,shared_pitch_snapshot=graph.pitch)
            for j,i in enumerate(active):
                c=proposals[i];current=c['adaptiveCandidate'];joint=None
                try:
                    candidate=bank.fit(i,trace=True)
                    if _valid(candidate['polygon'],c['seed']):joint=candidate
                except (ValueError,np.linalg.LinAlgError):pass
                final_gap=max(float(p['separationGap']),1e-6)
                c['_nativeJointFinalPlanes']=[(n,float(centers[i]@n+d-final_gap/2)) for _,n,d in bank.neighbors[i]]
                evidence=_native_outer_evidence(c,current,joint,instance_gray(c),photograph,p,scale)
                if not evidence.get('accepted') and joint is not None:
                    actual=np.asarray(joint['polygon']).copy()
                    for normal,offset in c['_nativeJointFinalPlanes']:actual=clip_halfplane(actual,normal,offset)
                    localized,localization=localized_outer_photo_candidate(actual,c['seed'],instance_gray(c),photograph,
                        c['noiseEstimate'],c['_nativeJointFinalPlanes'],trace=p['diagnostics'])
                    if localized is not None:
                        localized={**copy.deepcopy(joint),**localized,
                            'reviewReasons':list(joint.get('reviewReasons',[]))+localized.get('reviewReasons',[])}
                        localized_evidence=_native_outer_evidence(c,current,localized,instance_gray(c),photograph,p,scale)
                        if localized_evidence.get('accepted'):
                            localized_evidence['originalUnlocalizedEvidence']={k:evidence.get(k)for k in ('reason','phaseQuality','phase','RGBDarkRim')}
                            evidence=localized_evidence
                    evidence['normalRelocalization']={k:v for k,v in localization.items()if k!='partialArcs'}
                c.pop('_nativeJointFinalPlanes',None)
                chosen=evidence.pop('_candidate',None);c['nativeOuterJointEvidence']=evidence
                c['competingModes'].append('joint_dark_ring')
                if chosen is not None:
                    growth=_foreground_growth_evidence(c,chosen['polygon'],observed_foreground,p)
                    if growth is not None and growth['rejected']:
                        evidence.update(accepted=False,reason='native_outer_rejected_by_original_foreground',foregroundEvidence=growth)
                    else:
                        c['nativeOuterFallback']=dict(copy.deepcopy(current),
                            priorReviewReasons=list(c['reviewReasons']),priorSilhouetteRecoveryStatus=c.get('silhouetteRecoveryStatus'),
                            priorAppearanceMode=c.get('appearanceMode'))
                        c['polygon']=np.asarray(chosen['polygon']).copy();c['boundaryMode']='joint_dark_ring'
                        c['quality']=evidence['phaseQuality'];c['boundaryChoice']=evidence['choice']
                        c['oldBoundaryEvidence']=evidence['choice']['old'];c['newBoundaryEvidence']=evidence['choice']['new']
                        c['nativeOuterJointPriorReviewReasons']=list(c['reviewReasons'])
                        c['nativeOuterJointAddedReviewReasons']=[r for r in chosen.get('reviewReasons',[]) if r not in c['reviewReasons']]
                        c['silhouetteRecoveryStatus']='localized_outer_dark_rim';c['reviewReasons']=[r for r in c['reviewReasons'] if r!='native_photo_body_outer_dark_rim_not_yet_adjudicated']
                        c['reviewReasons']+=list(chosen.get('reviewReasons',[]))
                        c['jointDiagnostics']=copy.deepcopy(evidence['jointDiagnostics'])
                        if p['diagnostics']:
                            c['nativeOuterJointTrace']={k:bank.last_trace[k].tolist() for k in ['DPpath','radial_grid','ownership_caps72','caps96']}
                            c['nativeOuterJointTrace']['acceptedBeforeFinalGeometry']=True
                if j%100==0:notify('jointBoundary',64+int(18*(j+1)/max(len(active),1)),j+1,len(active))
            del bank
        # A measured body can be dark relative to a reflective surround while
        # enclosing a real bright appearance core. Such a core only opens a
        # source-native search for THIS frozen owner; no opposite-phase ring
        # bank, new class, centre, ideal circle, or independent owner is added.
        for core_number,i in enumerate(native_core_indices):
            if core_number%8==0:notify('jointBoundary',82,core_number+1,len(native_core_indices))
            c=proposals[i]
            if c.get('nativeOuterJointEvidence',{}).get('accepted'):continue
            current=c['adaptiveCandidate']
            existing=_existing_source_outer_role(c,current['polygon'],gray,photograph)
            c['_outerExistingSourceQualified']=existing['qualified']
            core,core_evidence=original_source_core_consensus(c,photograph,gray,centers)
            c['nativeOuterProposalDiagnostics']=dict(existingSourceRole=existing,sourceCore=core_evidence)
            if core is None and not existing['qualified']:
                core,presence=_current_native_source_presence(c,current['polygon'],gray,photograph,centers,p)
                c['nativeOuterProposalDiagnostics']['sourcePresenceFallback']=presence
                if core is not None:core_evidence=presence
            if core is None:continue
            c['_outerMeasuredCore']=core;c['_outerCoreEvidence']=core_evidence
            existing=_existing_source_outer_role(c,current['polygon'],gray,photograph,core)
            c['_outerExistingSourceQualified']=existing['qualified']
            c['nativeOuterProposalDiagnostics']['existingSourceRole']=existing
            final_gap=max(float(p['separationGap']),1e-6)
            source_planes=[(n,float(centers[i]@n+d-final_gap/2))for _,n,d in graph.neighbors[i]]
            candidate,search=_current_source_outer_search(c,core,gray,photograph,source_planes,p)
            c['nativeOuterProposalDiagnostics']['sourceOuterSearch']={k:v for k,v in search.items()if k!='partialArcs'}
            c['_outerReviewCandidate']=search
            if candidate is None:continue
            c['_nativeJointFinalPlanes']=source_planes
            evidence=_native_outer_evidence(c,current,candidate,gray,photograph,p,working_scale(c['classRadius'],c['localPitch']))
            c.pop('_nativeJointFinalPlanes',None)
            evidence.update(candidateOrigin='current-original-source-core-normal-path',boundaryRole='dark_valley',
                sourceCoreEvidence=core_evidence,sourceSearch={k:v for k,v in search.items()if k!='partialArcs'})
            chosen=evidence.pop('_candidate',None)
            if chosen is None:
                c['nativeOuterProposalDiagnostics']['sourceCandidateRejected']=evidence
                continue
            growth=_foreground_growth_evidence(c,chosen['polygon'],observed_foreground,p)
            if growth is not None and growth['rejected']:
                c['nativeOuterProposalDiagnostics']['sourceCandidateRejected']=dict(evidence,accepted=False,reason='original_foreground_growth_rejected',foregroundEvidence=growth)
                continue
            c['nativeOuterFallback']=dict(copy.deepcopy(current),priorReviewReasons=list(c['reviewReasons']),
                priorSilhouetteRecoveryStatus=c.get('silhouetteRecoveryStatus'),priorAppearanceMode=c.get('appearanceMode'))
            c['polygon']=np.asarray(chosen['polygon']).copy();c['boundaryMode']='joint_dark_ring'
            c['nativeOuterJointEvidence']=evidence;c['quality']=evidence['phaseQuality'];c['boundaryChoice']=evidence['choice']
            c['oldBoundaryEvidence']=evidence['choice']['old'];c['newBoundaryEvidence']=evidence['choice']['new']
            c['nativeOuterJointPriorReviewReasons']=list(c['reviewReasons'])
            c['nativeOuterJointAddedReviewReasons']=[r for r in chosen.get('reviewReasons',[])if r not in c['reviewReasons']]
            c['reviewReasons']=[r for r in c['reviewReasons']if r!='native_photo_body_outer_dark_rim_not_yet_adjudicated']
            c['reviewReasons']+=list(chosen.get('reviewReasons',[]));c['silhouetteRecoveryStatus']='localized_outer_dark_rim'
            c['jointDiagnostics']=dict(candidateOrigin='current-source-core-normal-states',referenceKernelNotCalledForThisCandidate=True)
        pair_count=len(graph.pairs);del graph
        # When no legacy Joint graph existed, failed native nominations may
        # not change unrelated native-only final separators. Only pairs of an
        # actually adopted outer proposal need these newly introduced planes.
        if not joint_indices:
            native_outer_ids={c['instanceId'] for c in proposals if c.get('nativeOuterJointEvidence',{}).get('accepted')or _has_trusted_outer_review(c)}
            shared_planes={key:plane for key,plane in shared_planes.items() if any(identity in native_outer_ids for identity in key)} or None
    else:pair_count=0
    ready=[];ready_rejection_start=len(rejections)
    for c in proposals:
        c.pop('adaptiveCandidate',None)
        if c.pop('_macroShapeRejected',None) is not None:
            proof=c['macroShapeEvidence'];rejections.append(dict(instanceId=c['instanceId'],center=np.asarray(c['seed']).tolist(),stage='macro_shape',reason=proof['reason'],evidence=proof));continue
        if c.pop('_macroGrowthRejected',None) is not None:
            growth=c['foregroundGrowthEvidence'];rejections.append(dict(instanceId=c['instanceId'],center=np.asarray(c['seed']).tolist(),stage='photo_foreground',reason=growth['reason'],evidence=growth));continue
        if c['quality'] is None:
            # Same photo score for threshold fallbacks and fitted candidates.
            sample_scale=max(1.,working_scale(c.get('classRadius',4.),c.get('localPitch',13.6)))
            if c['boundaryMode'] in ('observed_silhouette_rim','observed_silhouette_review','native_photo_silhouette'):
                normal_scale=max(1.,min(3.,np.sqrt(Polygon(c['polygon']).area/np.pi)/12.))
                q,e=normal_boundary_quality(c['polygon'],instance_gray(c),c['noiseEstimate'],normal_scale)
            else:q,e=boundary_quality(c['polygon'],c['seed'],gray,c['boundaryMode'],c['noiseEstimate'],sample_scale)
            if c['boundaryMode']=='observed_boundary':
                rq,re=boundary_quality(c['polygon'],c['seed'],gray,'dark_ring',c['noiseEstimate'],sample_scale)
                if rq>q:q,e=rq,re
            c['quality']=q;c['boundaryChoice']=dict(old=e,new=None,reason='original_photo_evidence_for_observed_boundary');c['oldBoundaryEvidence']=e;c['newBoundaryEvidence']=None
        # A high response on surrounding print arcs does not establish an
        # independent bright body in their intervening reflective gap. A new
        # macro BRIGHT owner needs a separately measured native silhouette.
        # Preserve the reference annular branches and every actual observed
        # input shape. Unsupported windows remain in diagnostics for review;
        # they must not own pixels or constrain a surviving neighbor.
        if (c.get('nativePhotoSurveyEvaluated',False) and c.get('modelArea',0)==0 and c.get('classRadius',0)>=16. and
            c['boundaryMode'] not in ('dark_ring','joint_dark_ring','native_photo_silhouette')):
            rejections.append(dict(instanceId=c['instanceId'],center=np.asarray(c['seed']).tolist(),
                stage='photo_boundary',reason='macro_bright_window_without_independently_measured_source_silhouette',
                evidence=dict(sourceOnly=True,originalPixelsUsed=True,noObservedRaw=True,
                    proposedBoundaryMode=c['boundaryMode'],sourceWindowRetainedForReview=True,
                    qualityDoesNotEstablishPhysicalIdentity=True)))
            continue
        # A wide radial sample can straddle a real edge even when a new circle
        # sits well inside an off-center large body. With no measured input
        # boundary, require the actual final path's narrow normal evidence too.
        if c.get('modelArea',0)==0 and c.get('classRadius',0)>=16.:
            normal_scale=max(1.,min(3.,np.sqrt(Polygon(c['polygon']).area/np.pi)/12.))
            normal_q,normal_e=normal_boundary_quality(c['polygon'],instance_gray(c),c['noiseEstimate'],normal_scale)
            c['macroFinalPathEvidence']=dict(quality=normal_q,**normal_e)
            c['quality']=min(c['quality'],normal_q)
            c['reviewReasons'].append('macro_boundary_without_independently_measured_closed_silhouette')
            if normal_e.get('medianPeakDistancePx',3.)>2. or normal_e.get('edgeLocalizationSupport',0.)<.75:
                rejections.append(dict(instanceId=c['instanceId'],stage='photo_boundary',
                    reason='new_macro_peak_without_localized_actual_boundary',evidence=c['macroFinalPathEvidence']));continue
            if normal_e.get('medianPeakDistancePx',3.)>1. or normal_q<.65:
                c['reviewReasons'].append('new_macro_boundary_is_approximate_requires_closed_photo_verification')
        # Bounded pixel refinement is for an observed fallback arc only. It is
        # never used to split merged objects or move a Joint path beyond caps.
        if p['edgeRefinement'] and c['boundaryMode']=='observed_boundary' and not c.get('mergedReview') and c.get('kind')!='internal':
            q,diagnostic=edge_refine(c['polygon'],gray)
            if diagnostic['accepted']:c['polygon']=q;c['boundaryMode']='observed_boundary_subpixel'
        c['polygon']=_clip(c['polygon'],w,h)
        if not _valid(c['polygon'],c['seed']):rejections.append(dict(instanceId=c['instanceId'],stage='frame_clip',reason='invalid_or_center_outside'));continue
        # New peaks with no supported actual boundary remain rejected windows,
        # not ideal circles or accepted missing-point markers.
        if c.get('modelArea',0)==0 and c['quality']<.40:
            rejections.append(dict(instanceId=c['instanceId'],stage='photo_boundary',reason='new_peak_boundary_evidence_insufficient'));continue
        if c['boundaryMode']=='native_photo_silhouette' and c['quality']<.40:
            rejections.append(dict(instanceId=c['instanceId'],stage='photo_boundary',reason='native_silhouette_final_path_evidence_insufficient'));continue
        if c['confidence']<.45:c['reviewReasons'].append('low_photo_confidence')
        if c.get('border'):c['reviewReasons'].append('roi_border_partial')
        c['reviewReasons']=sorted(set(c['reviewReasons']));c['status']='review' if c['reviewReasons'] else 'valid';ready.append(c)
    # These owners were already members of the frozen Joint snapshot. A
    # rejected photo path cannot silently leave its DP caps on its neighbors.
    # Pre-graph rejections and intentional merge alternatives are not in this
    # list; their separate topology/fallback policies remain unchanged.
    post_graph_photo_rejected=sorted({r['instanceId'] for r in rejections[ready_rejection_start:]
        if r.get('stage') in ('macro_shape','photo_foreground','frame_clip','photo_boundary')})
    groups={}
    for c in ready:
        if c.get('mergeGroup'):groups.setdefault(c['mergeGroup'],[]).append(c)
    withheld=set();split_groups={}
    for key,alternatives in groups.items():
        children=[c for c in alternatives if c.get('mergeAlternative')=='child' and c['quality']>=.40]
        parent=[c for c in alternatives if c.get('mergeAlternative')=='parent']
        if len(children)>=2:
            withheld.update(c['instanceId'] for c in parent);split_groups[key]=(parent,children)
            for c in parent:rejections.append(dict(instanceId=c['instanceId'],stage='topology',reason='two_photo_centers_and_boundaries_replace_merged_candidate'))
        else:withheld.update(c['instanceId'] for c in alternatives if c.get('mergeAlternative')=='child')
    selected=[c for c in ready if c['instanceId'] not in withheld]
    outer_reviews=[]
    def commit_geometry(current):
        nonlocal outer_reviews
        reviews=[];owning=[]
        for c in current:
            search=c.get('_outerReviewCandidate',{});core=c.get('_outerMeasuredCore');core_evidence=c.get('_outerCoreEvidence',{})
            selected_open=sum(len(a['points'])for a in search.get('partialArcs',[]))
            # A single remote stripe is not a competing whole-body exterior.
            # Ordinary review statuses, source-partial U contours, and small
            # measured classes are deliberately not part of this demotion.
            unresolved=_has_trusted_outer_review(c)
            if unresolved:reviews.append(_outer_source_review(c,core,core_evidence,search))
            else:owning.append(c)
        outer_reviews=reviews
        return _finalize_with_source_reviews(owning,reviews,rgb,p,notify,shared_planes)
    notify('ownership',85,len(selected),len(selected));accepted,audit,rejected=commit_geometry(selected)
    accepted_ids={c['instanceId'] for c in accepted};failed_groups=[key for key,(parents,children) in split_groups.items() if sum(c['instanceId'] in accepted_ids for c in children)<2]
    if failed_groups:
        restore={c['instanceId'] for key in failed_groups for c in split_groups[key][0]}
        discard={c['instanceId'] for key in failed_groups for c in split_groups[key][1]}
        selected=[c for c in ready if (c['instanceId'] not in withheld or c['instanceId'] in restore) and c['instanceId'] not in discard]
        for c in selected:
            if c['instanceId'] in restore:c['reviewReasons'].append('merged_split_geometry_unresolved_parent_retained');c['status']='review'
        accepted,audit,rejected=commit_geometry(selected)
    # Final clipping is not an excuse to keep an unsupported new outer path.
    # Roll back to the same measured native owner and refinalize originals on
    # the same frozen planes. No center is dropped and no old cap survives a
    # removed owner; the source silhouette normal score remains authoritative.
    # Rollbacks only remove a proposed boundary role, never a real native
    # owner. A final authority rejection is also a failed proposal, not a lost
    # body. Each pass restores at least one outer to its measured fallback;
    # the bound therefore follows the finite number of adopted outer roles.
    native_outer_bound=sum(c.get('nativeOuterJointEvidence',{}).get('accepted',False) for c in selected)
    for native_pass in range(native_outer_bound+1):
        actual={c['instanceId']:c for c in accepted};native_rollbacks={}
        for source in selected:
            evidence=source.get('nativeOuterJointEvidence',{})
            if not evidence.get('accepted'):continue
            c=actual.get(source['instanceId'])
            if c is None:
                evidence=copy.deepcopy(evidence)
                evidence['afterGlobalGeometry']=dict(accepted=False,reason='outer_proposal_rejected_by_final_authority',
                    rejections=[copy.deepcopy(r) for r in rejected if r.get('instanceId')==source['instanceId']])
                native_rollbacks[source['instanceId']]=evidence
                continue
            shape=Polygon(c['polygon']);normal_scale=max(1.,min(3.,np.sqrt(shape.area/np.pi)/12.))
            nq,ne=phase_boundary_quality(c['polygon'],instance_gray(c),c['noiseEstimate'],normal_scale)
            signed_q,signed_e=normal_boundary_quality(c['polygon'],instance_gray(c),c['noiseEstimate'],normal_scale)
            rgb_rim=_ring_contrast(c['polygon'],photograph)
            valid=bool(nq>=.65 and ne.get('medianPeakDistancePx',3.)<=1. and ne.get('edgeLocalizationSupport',0.)>=.75 and rgb_rim.get('support',0.)>=.75 and rgb_rim.get('medianContrast',0.)>=6. and rgb_rim.get('rgbAgreement',0)>=2)
            evidence['afterGlobalGeometry']=dict(accepted=valid,phaseQuality=nq,phase=ne,normalQuality=signed_q,normal=signed_e,RGBDarkRim=rgb_rim)
            c['nativeOuterJointEvidence']=copy.deepcopy(evidence)
            if not valid:native_rollbacks[source['instanceId']]=copy.deepcopy(evidence)
        if not native_rollbacks:break
        for c in selected:
            if c['instanceId'] not in native_rollbacks:continue
            fallback=c.pop('nativeOuterFallback');c['polygon']=np.asarray(fallback['polygon']).copy();c['boundaryMode']=fallback['mode']
            c['nativeOuterJointEvidence']=native_rollbacks[c['instanceId']];c['nativeOuterJointEvidence'].update(accepted=False,reason='final_authority_lost_localized_outer_role_retained_native')
            shape=Polygon(c['polygon']);c['quality'],normal=normal_boundary_quality(c['polygon'],instance_gray(c),c['noiseEstimate'],max(1.,min(3.,np.sqrt(shape.area/np.pi)/12.)))
            c['boundaryChoice']=dict(old=normal,new=None,reason='failed_outer_proposal_retained_measured_native_boundary')
            c['oldBoundaryEvidence']=normal;c['newBoundaryEvidence']=None
            c.pop('jointDiagnostics',None)
            c.pop('nativeOuterJointAddedReviewReasons',None)
            c.pop('nativeOuterJointPriorReviewReasons',None)
            c['reviewReasons']=list(fallback['priorReviewReasons'])
            c['silhouetteRecoveryStatus']=fallback['priorSilhouetteRecoveryStatus'];c['appearanceMode']=fallback['priorAppearanceMode']
            c['status']='review' if c['reviewReasons'] else 'valid'
            if c.get('_outerMeasuredCore') is None and c.get('classRadius',0)>=16.:
                core,core_evidence=original_source_core_consensus(c,photograph,gray,centers)
                if core is None:
                    original_role=_existing_source_outer_role(c,c['polygon'],gray,photograph)
                    if not original_role['qualified']:
                        core,presence=_current_native_source_presence(c,c['polygon'],gray,photograph,centers,p)
                        if core is not None:core_evidence=presence
                if core is not None:
                    c['_outerMeasuredCore']=core;c['_outerCoreEvidence']=core_evidence
                    source_planes=[]
                    for plane in (shared_planes or {}).values():
                        if c['instanceId']==plane['a']:source_planes.append((plane['normal'],plane['offset']-float(p['separationGap'])/2))
                        elif c['instanceId']==plane['b']:source_planes.append((-np.asarray(plane['normal']),-plane['offset']-float(p['separationGap'])/2))
                    _,c['_outerReviewCandidate']=_current_source_outer_search(c,core,gray,photograph,source_planes,p)
            restored_role=_existing_source_outer_role(c,c['polygon'],gray,photograph,c.get('_outerMeasuredCore'))
            c['_outerExistingSourceQualified']=restored_role['qualified']
            c['nativeOuterJointEvidence']['restoredNativeSourceRole']=restored_role
        # Rebuild from the unchanged frozen source observations, never from a
        # clipped outer result. Reconstructing this identical graph is explicit
        # so a failed proposal cannot leave an untracked constraint snapshot.
        snapshot_centers=np.array([c['seed'] for c in graph_source_snapshot]);snapshot_pitches=np.array([c.get('localPitch',16.) for c in graph_source_snapshot])
        rebuilt=JointDarkRingTracer(photograph,(0,0,min(w,24),min(h,24)),snapshot_centers,snapshot_pitches,np.arange(len(graph_source_snapshot)),gap_px=p['jointSearchGap'])
        shared_planes=reconcile_outer_visible_graph(rebuilt,graph_source_snapshot);del rebuilt
        native_graph_rebuilt=True
        if not joint_indices:
            native_outer_ids={c['instanceId'] for c in selected if c.get('nativeOuterJointEvidence',{}).get('accepted')or _has_trusted_outer_review(c)}
            shared_planes={key:plane for key,plane in shared_planes.items() if any(identity in native_outer_ids for identity in key)} or None
        accepted,audit,rejected=commit_geometry(selected)
    else:raise ValueError('Native outer-role rollback did not stabilize')
    for c in accepted:
        c.pop('nativeOuterFallback',None)
        for name in ('_outerMeasuredCore','_outerCoreEvidence','_outerReviewCandidate','_outerExistingSourceQualified','_outerRoleFailedCurrent'):c.pop(name,None)
        if 'nativeOuterJointTrace' in c:
            c['nativeOuterJointTrace']['acceptedAfterFinalGeometry']=bool(c.get('nativeOuterJointEvidence',{}).get('accepted'))
            c['nativeOuterJointTrace']['actualFinalMode']=c['boundaryMode']
    rejections+=rejected
    # Attach measured internal polygons only after the independent external
    # geometry is final. They cannot supply a center, cap, plane or filled label.
    parent_lookup={c['instanceId']:c for c in accepted}
    for r in outer_reviews:
        parent_lookup[r['instanceId']]=dict(instanceId=r['instanceId'],polygon=r['sourceReviewPolygon'],outerBoundaryComplete=False)
    for c in annotations:
        q=_clip(c.get('polygon'),w,h)
        polygon=Polygon(q) if q is not None and len(q)>=3 else None
        if polygon is None or not polygon.is_valid or polygon.is_empty or polygon.area<=1e-6:
            rejections.append(dict(instanceId=c['instanceId'],stage='internal_annotation',reason='invalid_internal_annotation'));continue
        parent=parent_lookup.get(c.get('parentInstanceId'))
        if parent is None:
            # Center association can replace a merged binary parent with a
            # newly observed body. Require actual full containment to recover
            # the child link; never turn an orphan into an independent owner.
            containers=[v for v in parent_lookup.values() if Polygon(v['polygon']).covers(polygon)]
            parent=min(containers,key=lambda v:Polygon(v['polygon']).area) if containers else None
        if parent is None or not Polygon(parent['polygon']).covers(polygon):
            rejections.append(dict(instanceId=c['instanceId'],stage='internal_annotation',reason='internal_annotation_without_accepted_containing_parent'));continue
        c.update(polygon=np.asarray(q).copy(),parentInstanceId=parent['instanceId'],
                 annotationOnly=True,filledInstance=False,physicalRole='annotation',appearanceMode='annotation',
                 boundaryMode='internal_annotation',quality=None,stageReached='finalized',rejectedAt=None,rejectedReason=None,
                 finalGeometryChecks=dict(valid=True,independent=False,parentInstanceId=parent['instanceId']))
        accepted.append(c)
    audit['childAnnotationCount']=sum(c.get('annotationOnly',False) for c in accepted)
    for c in accepted:
        if c.get('annotationOnly'):continue
        if c.get('boundaryMode') in ('observed_silhouette_rim','observed_silhouette_review','native_photo_silhouette'):
            normal_scale=max(1.,min(3.,np.sqrt(Polygon(c['polygon']).area/np.pi)/12.))
            quality,evidence=normal_boundary_quality(c['polygon'],instance_gray(c),c.get('noiseEstimate',2.),normal_scale)
            c['finalSilhouetteEvidence']=evidence
            if evidence.get('medianPeakDistancePx',float('inf'))>1. or evidence.get('edgeLocalizationSupport',0.)<.75:
                c['reviewReasons']=sorted(set(c['reviewReasons']+['final_ownership_limited_silhouette_requires_review']))
                c['status']='review';c['silhouetteRecoveryStatus']='partial_after_shared_ownership'
        elif c.get('nativeOuterJointEvidence',{}).get('accepted'):
            normal_scale=max(1.,min(3.,np.sqrt(Polygon(c['polygon']).area/np.pi)/12.))
            quality,evidence=phase_boundary_quality(c['polygon'],instance_gray(c),c.get('noiseEstimate',2.),normal_scale)
        else:quality,evidence=boundary_quality(c['polygon'],c['seed'],gray,c.get('boundaryMode','observed_boundary'),c.get('noiseEstimate',2.),max(1.,working_scale(c.get('classRadius',4.),c.get('localPitch',13.6))))
        if c.get('modelArea',0)==0 and c.get('classRadius',0)>=16.:
            normal_scale=max(1.,min(3.,np.sqrt(Polygon(c['polygon']).area/np.pi)/12.))
            normal_q,normal_e=normal_boundary_quality(c['polygon'],instance_gray(c),c.get('noiseEstimate',2.),normal_scale)
            quality=min(quality,normal_q);c['macroFinalPathEvidence']=dict(quality=normal_q,**normal_e)
        c['quality']=quality;c['finalBoundaryEvidence']=evidence;c['stageReached']='finalized'
        c['rejectedAt']=None;c['rejectedReason']=None
    external=[c for c in accepted if not c.get('annotationOnly')]
    count=reference_count if reference_count is not None else sum(c.get('kind')!='internal' for c in base)
    score=float(sum(c['quality'] for c in external))/max(count,1)-.5*(count-len(external))/max(count,1)
    exclusion_rejections=[r for r in rejections if r.get('stage')=='source_exclusion']
    post_graph_photo_rejected=sorted(set(post_graph_photo_rejected)|{r['instanceId']for r in exclusion_rejections})
    return accepted,dict(geometry=audit,rejections=rejections,boundaryCandidateRejections=growth_rejections,
        postGraphPhotoRejectedIds=post_graph_photo_rejected,score=score,sharedPairs=pair_count,round=round_no,
        nativeOuterGraphRebuiltAfterFallback=native_graph_rebuilt,outerBoundaryReviews=outer_reviews,
        _sourceReviewAnchors=[copy.deepcopy(original_source_anchors[r['instanceId']])for r in outer_reviews])

def _fit_round(base,rgb,confidence,p,notify,round_no,reference_count=None,observed_foreground=None):
    """Prune an unsupported FINAL path and rebuild its neighbor constraints.

    Ownership clipping can expose an unlocalized segment that did not exist
    on the pre-graph proposal. Merely deleting that object would retain its
    obsolete caps on neighboring bodies. Each retry refits the surviving
    frozen centers from the same original pixels, with a fresh shared graph.
    The single-pass scope releases its large arrays before every retry.
    """
    current=list(base);history=[];prior_rejections=[];prior_growth=[]
    count=reference_count if reference_count is not None else sum(c.get('kind')!='internal' for c in base)
    for attempt in range(8):
        accepted,meta=_fit_round_once(current,rgb,confidence,p,notify,round_no,count,observed_foreground)
        removed_after_graph=set(meta.get('postGraphPhotoRejectedIds',[]))
        bad=[dict(instanceId=r['instanceId'],stage='post_graph_photo_boundary',
            reason='post_graph_photo_owner_removed_before_neighbor_refit',
            originalRejection=copy.deepcopy(r)) for r in meta['rejections'] if r.get('instanceId') in removed_after_graph]
        accepted_ids={c['instanceId'] for c in accepted}
        for source in current:
            if source.get('recoverySourceComponent') and source['instanceId'] not in accepted_ids:
                bad.append(dict(instanceId=source['instanceId'],stage='source_partial_final_geometry',
                    reason='measured_source_partial_not_committed_requires_neighbor_refit'))
        for c in accepted:
            if c.get('recoverySourceComponent'):
                original=np.asarray(c.get('observedBoundaryPolygon',[]),float);actual=np.asarray(c['polygon'],float)
                preserved=bool(original.shape==actual.shape and np.max(np.abs(original-actual),initial=0.)<=1e-8)
                evidence=c.get('finalSilhouetteEvidence',{})
                if (not preserved or c.get('quality',0.)<.65 or evidence.get('medianPeakDistancePx',3.)>2. or
                    evidence.get('edgeLocalizationSupport',0.)<.75):
                    bad.append(dict(instanceId=c['instanceId'],center=np.asarray(c['seed']).tolist(),
                        stage='source_partial_final_photo_boundary',reason='measured_source_partial_clipped_or_photo_evidence_insufficient',
                        evidence=dict(sourcePathPreserved=preserved,quality=c.get('quality'),actual=copy.deepcopy(evidence))))
                continue
            if c.get('annotationOnly') or c.get('modelArea',0)!=0 or c.get('classRadius',0)<16.:continue
            evidence=c.get('macroFinalPathEvidence',{})
            if (evidence.get('medianPeakDistancePx',3.)>2. or evidence.get('edgeLocalizationSupport',0.)<.75 or
                c.get('quality',0.)<.40):
                bad.append(dict(instanceId=c['instanceId'],center=np.asarray(c['seed']).tolist(),stage='final_photo_boundary',
                    reason='final_actual_macro_boundary_unlocalized',evidence=copy.deepcopy(evidence)))
        if not bad:
            meta['rejections']=prior_rejections+meta['rejections']
            meta['boundaryCandidateRejections']=prior_growth+meta['boundaryCandidateRejections']
            meta['finalPathPruningHistory']=history
            return accepted,meta
        rejected={c['instanceId'] for c in bad}
        survivors=[c for c in current if c['instanceId'] not in rejected]
        if len(survivors)==len(current):raise ValueError('Final-path recheck did not remove an unsupported owner')
        history.append(dict(passNumber=attempt+1,rejectedInstanceIds=sorted(rejected),
            previousCenterCount=len(current),nextCenterCount=len(survivors),sharedNeighborsRebuilt=True))
        prior_rejections+=meta['rejections']+bad;prior_growth+=meta['boundaryCandidateRejections']
        current=survivors
    raise ValueError('Final original-photo boundary recheck did not stabilize within eight graph rebuilds')

def run_fitting(raw,rgb,confidence,p,notify,frame_key,previous_model=None,extra=None,observed_foreground=None,source_inverse=None):
    # Only this invocation's source measurement may create a trusted partial.
    # A previous/replayed/raw dictionary or parameters cannot attest it.
    raw=[{**{k:v for k,v in c.items() if not (isinstance(k,str) and
          (k.startswith(('recoverySource','outerBoundary','sourceReview','sourcePartialOuter','_outer','_sourceReview'))or
           k in ('outerTargetStatus','measurementRole','nativeOuterProposalDiagnostics','observedSourceArea','observedRectifiedSourceArea','finalOuterPolygon','finalArea',
                 'sourceProofRole','sourceCoreEvidence','outerSearchEvidence','partialOuterArcs')))},
          'reviewReasons':list(c.get('reviewReasons',[]))} for c in raw]
    if observed_foreground is not None:
        observed_foreground=np.asarray(observed_foreground)
        if observed_foreground.shape!=rgb.shape[:2]:raise ValueError('Observed foreground must use the original rectified image coordinates')
    raw_annotations=[copy.deepcopy(c) for c in raw if c.get('kind')=='internal']
    if raw_annotations:raw=[c for c in raw if c.get('kind')!='internal']
    requested=list(extra or []);windows=[];seen=set()
    if isinstance(previous_model,dict) and previous_model.get('frameKey')==frame_key:
        windows=list(previous_model.get('manualRecoveryWindows',[]))
    manual=[]
    for c in windows+requested:
        if c.get('kind')!='visible_untraced':continue
        x,y,r=float(c['rectifiedX']),float(c['rectifiedY']),float(c.get('radius',1.))
        key=(round(x,6),round(y,6),round(r,6))
        if key in seen:continue
        seen.add(key);manual.append(dict(id=c.get('id','manual-window'),kind='visible_untraced',rectifiedX=x,rectifiedY=y,radius=r))
    # Persist only explicit original-photo recovery windows. Automatically
    # detected/fitted centers are outputs, never the next Process input.
    # Reusing the original requested window also makes repeated manual recovery
    # deterministic instead of feeding back a refined/rounded fitted center.
    extra=manual
    recovery_records=[]
    if p['fitOuter'] and manual:
        raw,extra,recovery_records=_source_recovery_anchors(raw,observed_foreground,manual,rgb,p,previous_model,source_inverse)
    # The bounded, source-measured partial is not another large-class response
    # hypothesis. Re-running array/round-model centre association on this
    # verified shape would discard its concavity or move outside it again.
    source_partials=[copy.deepcopy(c) for c in raw if c.get('recoverySourceComponent')]
    if source_partials:raw=[c for c in raw if not c.get('recoverySourceComponent')]
    if p['fitOuter']:
        if observed_foreground is None:base,standards,records=observed_centers(rgb,raw,p,extra,notify)
        else:base,standards,records=observed_centers(rgb,raw,p,extra,notify,observed_foreground=observed_foreground)
        records+=recovery_records
    else:
        base=copy.deepcopy(raw);standards=class_standards(base,p.get('featurePitch',0.));records=[]
        for c in base:c.update(expectedCenter=np.asarray(c['seed']).tolist(),observedCenter=np.asarray(c['seed']).tolist(),seedSource='candidate_binary',physicalRole='unknown')
    for c in source_partials:
        shape=Polygon(c['polygon']);radius=float(np.sqrt(shape.area/np.pi));span=float(np.ptp(c['polygon'],axis=0).max())
        c.update(classRadius=radius,localPitch=max(3.4*radius,1.1*span,5.),
            visualClass='unresolved',classIndex=-1,physicalRole='unknown',appearanceMode='unresolved',
            observedRadius=radius,expectedCenter=np.asarray(c['seed']).tolist(),observedCenter=np.asarray(c['seed']).tolist(),
            seedSource='recovery_source_component',macroScaleReview=True,mergedReview=False)
        base.append(c)
    if isinstance(previous_model,dict) and previous_model.get('frameKey')==frame_key and standards:
        from scipy.optimize import linear_sum_assignment
        old_standards=previous_model.get('diagnostics',{}).get('standards',[]);names={};used=set()
        if old_standards:
            cost=np.abs(np.log(np.asarray([s['radius'] for s in standards])[:,None]/np.asarray([s['radius'] for s in old_standards])[None,:]));aa,bb=linear_sum_assignment(cost)
            for a,b in zip(aa,bb):
                if cost[a,b]<.30:names[standards[a]['visualClass']]=old_standards[b]['visualClass'];used.add(old_standards[b]['visualClass'])
        occupied={s['visualClass'] for s in old_standards}|used
        for s in standards:
            if s['visualClass'] not in names:
                free=next((chr(k) for k in range(65,91) if chr(k) not in occupied),f"class-{len(occupied)+1}");names[s['visualClass']]=free;occupied.add(free)
        for c in base:c['visualClass']=names.get(c.get('visualClass'),c.get('visualClass','unresolved'))
        for s in standards:s['visualClass']=names[s['visualClass']]
    # Initial identity allocation follows image coordinates, never tiny
    # platform-dependent differences between otherwise equal photo scores.
    # Prior-state association still preserves IDs across later insertions.
    base.sort(key=lambda c:(round(float(c['seed'][1]),4),round(float(c['seed'][0]),4),str(c.get('kind','external')),str(c.get('candidateId',''))))
    for i,c in enumerate(base):
        c.setdefault('seedSource','candidate_binary');c.setdefault('physicalRole','unknown');c.setdefault('visualClass','unresolved');c.setdefault('classIndex',0)
        c.setdefault('localPitch',p.get('featurePitch') or 16.);c.setdefault('classRadius',max(2.,np.sqrt(max(c.get('modelArea',12),1)/np.pi)))
        c.setdefault('expectedCenter',np.asarray(c['seed']).tolist());c.setdefault('observedCenter',np.asarray(c['seed']).tolist())
        c.setdefault('candidateId',f"{c['seedSource']}:{float(c['seed'][0]):.5f}:{float(c['seed'][1]):.5f}");c.setdefault('slotId',None)
        if c.get('kind')=='internal':c['_annotationVisualClass']=c['visualClass'];c['visualClass']='annotation/'+c['visualClass']
    if len(base)>60000:raise ValueError('More than 60000 center hypotheses; narrow the ROI before fitting (no candidates were silently dropped)')
    prior=previous_model.get('identityState') if isinstance(previous_model,dict) else None
    base,identity_meta=assign_instance_ids(base,prior,frame_key)
    source_instances={c.get('sourceIndex'):c['instanceId'] for c in base if c.get('kind')!='internal' and c.get('sourceIndex') is not None}
    for c in base:
        if '_annotationVisualClass' in c:c['visualClass']=c.pop('_annotationVisualClass');c['parentInstanceId']=source_instances.get(c.get('parentIndex'))
    if raw_annotations:
        annotation_frame=frame_key+'/internal-annotations'
        annotation_prior=prior.get('annotationState') if isinstance(prior,dict) else None
        for c in raw_annotations:
            c.update(parentInstanceId=source_instances.get(c.get('parentIndex')),annotationOnly=True,filledInstance=False,
                     physicalRole='annotation',appearanceMode='annotation',boundaryMode='internal_annotation',quality=None)
            c.setdefault('visualClass','annotation');c.setdefault('localPitch',p.get('featurePitch') or 16.)
            c.setdefault('observedCenter',np.asarray(c['seed']).tolist());c.setdefault('expectedCenter',np.asarray(c['seed']).tolist())
            c.setdefault('candidateId',f"internal:{c.get('sourceIndex')}:{c.get('parentIndex')}")
        raw_annotations,annotation_state=assign_instance_ids(raw_annotations,annotation_prior,annotation_frame)
        identity_meta['annotationState']=annotation_state
        base.extend(raw_annotations)
    best=None;best_meta=None;history=[];stable=0;reference_count=sum(c.get('kind')!='internal' for c in base)
    for round_no in range(1,p['maxRefinementRounds']+1):
        trial=copy.deepcopy(base if best is None else best+best_meta.get('_sourceReviewAnchors',[]))
        if best is not None:
            # Proposed updates are synchronous and bounded relative to observed
            # centers. New planes are reconstructed from this entire snapshot.
            for c in trial:
                if c.get('kind')=='internal' or c.get('mergedReview') or c.get('seedSource')=='native_photo_body' or c.get('recoverySourceComponent'):continue
                center=np.asarray(c['seed']);delta=.2*(np.asarray(c['polygon']).mean(0)-center)
                delta*=min(1,.15/max(np.linalg.norm(delta),1e-9));observed=np.asarray(c['observedCenter'])
                proposed=center+delta;bound=.08*c.get('localPitch',16)
                if np.linalg.norm(proposed-observed)<=bound:c['seed']=proposed
        try:
            current,meta=_fit_round(trial,rgb,confidence,p,notify,round_no,reference_count,observed_foreground=observed_foreground)
            if not meta['geometry'].get('passed',True):raise ValueError('Global polygon audit failed')
        except (ValueError,np.linalg.LinAlgError) as exc:
            if best is None:raise
            history.append(dict(round=round_no,accepted=False,reason=str(exc),rolledBack=True));break
        improved=best_meta is None or meta['score']>best_meta['score']+1e-6
        history.append(dict(round=round_no,accepted=improved,score=meta['score'],instances=len(current),rolledBack=not improved,
            finalPathPruningPasses=1+len(meta.get('finalPathPruningHistory',[]))))
        if improved:
            old=best;best=current;best_meta=meta
            if old is not None:
                lookup={c['instanceId']:c for c in old};movement=max((float(np.linalg.norm(c['seed']-lookup[c['instanceId']]['seed'])) for c in best if c['instanceId'] in lookup),default=0.)
                boundary_change=max((float(Polygon(c['polygon']).hausdorff_distance(Polygon(lookup[c['instanceId']]['polygon']))) for c in best if c['instanceId'] in lookup),default=0.)
                same_modes=all(c.get('boundaryMode')==lookup[c['instanceId']].get('boundaryMode') for c in best if c['instanceId'] in lookup)
                stable=stable+1 if movement<.05 and boundary_change<.08 and same_modes and len(best)==len(old) else 0
        else:stable+=1
        if stable>=2:history[-1]['stopReason']='two_stable_rounds';break
    h,w=rgb.shape[:2];scale=int(p['analysisRasterScale'])
    mask,labels,mapping,raster=rasterize_instances(best,w,h,analysis_scale=scale)
    # This is preliminary: pipeline.detect still applies SOURCE-image size
    # limits to the fitted polygons. The final filtered set is rasterized and
    # fail-closed there. A subpixel fragment that the user's size filter removes
    # must not abort the entire image before that filter has run.
    raster['commitStage']='before_source_size_filters'
    meta=dict(standards=[{k:v for k,v in s.items() if k!='anchorIndices'} for s in standards],centerDiagnostics=records,manualRecoveryWindows=manual,
        geometryAudit=best_meta['geometry'],rasterAudit=raster,identity=identity_meta,rounds=history,
        rejections=best_meta['rejections'],boundaryCandidateRejections=best_meta.get('boundaryCandidateRejections',[]),
        finalPathPruningHistory=best_meta.get('finalPathPruningHistory',[]),fixedPhotoScore=best_meta['score'],fixedScoreReferenceCount=reference_count,frameKey=frame_key,
        outerBoundaryReviews=best_meta.get('outerBoundaryReviews',[]))
    return best,mask,labels,mapping,meta
