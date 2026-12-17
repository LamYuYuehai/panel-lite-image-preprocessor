"""Source-pixel Joint proposals around an explicit manual circle/ellipse hint.

This module never writes annotations, changes an instance ID/role, or confirms
geometry. An unsupported/occluded edge returns no proposal; the caller keeps
the complete manual draft. Search ROI, manual hint and proposed boundary are
separate fields. No neural generation or previous processed image is used.
"""
from __future__ import annotations
import copy,hashlib,math
from pathlib import Path
import numpy as np
from PIL import Image,ImageOps
from .classic_bridge import ClassicBackend


def refine_manual_boundary(image_path,source_pixel_sha256,instance_id,manual_geometry,neighbors=(),classic_source=None):
    if not isinstance(instance_id,str)or not instance_id:raise ValueError('A stable instance ID is required')
    geometry=copy.deepcopy(manual_geometry)
    if not isinstance(geometry,dict)or geometry.get('type')not in('circle','ellipse')or geometry.get('coordinate_space')!='source':
        raise ValueError('Refinement requires an explicit source-coordinate circle or ellipse')
    center=np.asarray(geometry.get('center'),dtype=float)
    radii=np.asarray([geometry.get('radius')]*2 if geometry['type']=='circle'else geometry.get('radii'),dtype=float)
    if center.shape!=(2,)or radii.shape!=(2,)or not np.isfinite(center).all()or not np.isfinite(radii).all()or np.any(radii<2)or np.any(radii>256):
        raise ValueError('Center must be finite; source radii must be 2..256 pixels')
    if not math.isfinite(float(geometry.get('rotation_degrees',0))):raise ValueError('Ellipse rotation must be finite')
    with Image.open(image_path)as source:rgb=np.asarray(ImageOps.exif_transpose(source).convert('RGB')).copy()
    digest=hashlib.sha256(rgb.tobytes()).hexdigest()
    if digest!=source_pixel_sha256:raise ValueError('Manual refinement original RGB SHA mismatch')
    height,width=rgb.shape[:2]
    if not(0<=center[0]<width and 0<=center[1]<height):raise ValueError('Manual hint center is outside original pixels')
    base=dict(ok=True,instance_id=instance_id,source_pixel_sha256=digest,original_preserved=True,proposal=None,reason=None,warnings=[])
    radius=float(np.sqrt(radii.prod()));extent=float(max(radii))*2.1+8
    lo=np.maximum(np.floor(center-extent).astype(int),0);hi=np.minimum(np.ceil(center+extent).astype(int)+1,[width,height])
    if min(hi-lo)<16:return {**base,'reason':'search_roi_too_small'}
    crop=np.ascontiguousarray(rgb[lo[1]:hi[1],lo[0]:hi[0]])
    centres=[center];peers=[]
    for row in neighbors:
        if not isinstance(row,dict)or row.get('instance_id')==instance_id:continue
        raw_center=row.get('center',{})
        point=row.get('center_xy')or(raw_center.get('xy')if isinstance(raw_center,dict)else raw_center)
        if point is None:continue
        q=np.asarray(point,float)
        if q.shape!=(2,)or not np.isfinite(q).all():continue
        distance=float(np.linalg.norm(q-center))
        if distance<1 or distance>4*max(radii):continue
        if any(np.linalg.norm(q-old)<1 for old in centres):continue
        centres.append(q);peers.append(row)
        if len(centres)>=129:
            base['warnings'].append('neighbor_budget_limited');break
    centers=np.asarray(centres)-lo
    backend=ClassicBackend.load(classic_source or Path(__file__).resolve().parent/'classic_reference')
    scale=max(.4,radius/5.);pitch=radius/0.4
    bank=np.linspace(max(1.,min(radii)*.68),max(radii)*1.35,25)
    tracer=backend.Joint(crop,(0,0,crop.shape[1],crop.shape[0]),centers,pitch,
        gap_px=max(.12,scale*.12),radius_bank=bank,sample_scale=scale)
    try:fit=tracer.fit(0,trace=True)
    except (ValueError,np.linalg.LinAlgError,FloatingPointError):
        backend.assert_unchanged();return {**base,'reason':'source_boundary_fit_failed'}
    backend.assert_unchanged()
    polygon=np.asarray(fit['polygon'])+lo
    support=float(fit['angularSupport']);edge=float(fit['medianEdgeScore'])
    if not np.isfinite(polygon).all()or support<.60 or edge<.40 or fit['centerScore']<1:
        return {**base,'reason':'weak_source_boundary_support'}
    # A hint restricts the search, rather than granting permission to jump onto
    # a neighbouring object or to reinterpret a far-away shadow as its rim.
    angle=np.arctan2(polygon[:,1]-center[1],polygon[:,0]-center[0])-math.radians(geometry.get('rotation_degrees',0))
    expected=1/np.sqrt((np.cos(angle)/radii[0])**2+(np.sin(angle)/radii[1])**2)
    actual=np.linalg.norm(polygon-center,axis=1)
    if float(np.median(abs(actual-expected)/expected))>.30 or np.any(actual>max(radii)*1.60):
        return {**base,'reason':'candidate_departed_from_manual_hint'}
    if np.any(polygon<0)or np.any(polygon[:,0]>=width)or np.any(polygon[:,1]>=height):
        return {**base,'reason':'candidate_crosses_source_border'}
    from shapely.geometry import Polygon,Point
    shape=Polygon(polygon)
    if not shape.is_valid or shape.area<=0 or not shape.contains(Point(center)):
        return {**base,'reason':'invalid_source_boundary_candidate'}
    for peer in peers:
        points=peer.get('outer',{}).get('polygon')or peer.get('source_polygon')or peer.get('source_points')
        if not points:continue
        other=Polygon(points)
        if other.is_valid and shape.intersects(other):
            return {**base,'reason':'candidate_conflicts_with_existing_outline'}
    warnings=list(base['warnings'])
    warnings.append('candidate_requires_full_manual_boundary_review')
    if support<.9:warnings.append('part_of_edge_has_weak_photo_support')
    if fit['separatorLimitedFraction']>0:warnings.append('shared_separator_limits_part_of_candidate')
    # There is deliberately no area, label image, accepted flag or confirmed
    # field here. The proposal is only an optional editor operation.
    proposal=dict(coordinate_space='source',polygon=polygon.tolist(),center=center.tolist(),status='candidate_only',
        method='pinned_joint_dark_ring',requires_confirmation=True,
        provenance=dict(source='algorithm_pseudo',actor='pinned-classic-manual-hint-refinement'),
        confidence=dict(role='uncalibrated_edge_support_not_accuracy',angular_support=support,median_edge_score=edge),
        search_roi=dict(coordinate_space='source',bbox=[*lo.tolist(),*hi.tolist()]),manual_hint=geometry,warnings=warnings)
    return {**base,'proposal':proposal,'warnings':warnings}
