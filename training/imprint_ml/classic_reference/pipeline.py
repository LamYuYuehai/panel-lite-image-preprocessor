"""Image Preprocessor V2: one reference implementation for CPython and Pyodide.

No fixture coordinates, accepted contour arrays, grid predictions or physical
classes are used in detection. Grid windows require fresh photo evidence.
Float64 geometry uses zero-based pixel centers.
The radial tracer and ownership mathematics are supplied research code; the
generic seed discovery, input validation and orchestration below are new.
"""
from __future__ import annotations
import hashlib, json, math, time
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter, maximum_filter, distance_transform_edt, label, find_objects
from scipy.spatial import cKDTree
from shapely.geometry import Polygon
from shapely.strtree import STRtree
from adaptive_outer_trace import AdaptiveOuterTracer
from ownership import area, clip_halfplane, separator
from quality_tools import edge_refine,markup_fraction

VERSION = 'image-preprocessor-v2-python-1.4.5'
DEFAULTS = dict(tileSize=192, overlap=.75, backgroundRadius=14., rmsRadius=18.,
    contrast=47., noiseRemoval=.36, thresholdMode='otsu', threshold=127.,
    localBlockSize=65, adaptiveOffset=5., polarity='bright', invert=False,
    morphology='none', morphologySize=3, minimumArea=12., maximumArea=10000.,
    minimumWidth=2., maximumWidth=256., minimumHeight=2., maximumHeight=256.,
    overlapSuppression=True, overlapIoU=.65, borderExclusion=True, borderMargin=0.,
    includeInternal=False, fitOuter=True, featurePitch=0., separationGap=.8,
    reflectionSuppression=.85, outputWidth=0, outputHeight=0,splitMerged=True,edgeRefinement=True,
    boundaryTarget='outer-visible-including-dark-rim',jointFit=True,recoverVisible=True,
    maxRefinementRounds=1,jointSearchGap=.12,analysisRasterScale=2,diagnostics=False,autoScale=True)

def parameters(values):
    p = {**DEFAULTS, **{k:v for k,v in values.items() if k in DEFAULTS}}
    enums = {'thresholdMode':('otsu','manual','adaptive'), 'polarity':('bright','dark'),
             'morphology':('none','open','close','open_close'),
             'boundaryTarget':('outer-visible-including-dark-rim','appearance-default')}
    for k, choices in enums.items():
        if p[k] not in choices: raise ValueError(f'Invalid {k}')
    for k in DEFAULTS:
        if k in enums: continue
        if isinstance(DEFAULTS[k], bool):
            if not isinstance(p[k], bool): raise ValueError(f'{k} must be boolean')
        else:
            p[k] = float(p[k])
            if not np.isfinite(p[k]): raise ValueError(f'{k} must be finite')
    bounds = {'tileSize':(64,1024), 'overlap':(.10,.875), 'backgroundRadius':(1,512),
        'rmsRadius':(1,256), 'contrast':(1,127), 'noiseRemoval':(0,3),
        'threshold':(0,255), 'localBlockSize':(3,511), 'adaptiveOffset':(-64,64),
        'morphologySize':(1,15), 'overlapIoU':(.1,1), 'separationGap':(0,8),
        'reflectionSuppression':(0,1), 'featurePitch':(0,512),
        'outputWidth':(0,8192), 'outputHeight':(0,8192), 'borderMargin':(0,4096),
        'maxRefinementRounds':(1,5),'jointSearchGap':(0,8),'analysisRasterScale':(1,4)}
    for k,(lo,hi) in bounds.items():
        if not lo <= p[k] <= hi: raise ValueError(f'{k} must be in [{lo}, {hi}]')
    for low,high in [('minimumArea','maximumArea'),('minimumWidth','maximumWidth'),('minimumHeight','maximumHeight')]:
        if p[low] < 0 or p[high] < p[low]: raise ValueError(f'Invalid {low}/{high}')
    for k in ['tileSize','localBlockSize','morphologySize','outputWidth','outputHeight','maxRefinementRounds','analysisRasterScale']:
        p[k] = int(p[k])
    p['localBlockSize'] |= 1
    p['morphologySize'] |= 1
    if (p['outputWidth']==0) != (p['outputHeight']==0):
        raise ValueError('Set both output dimensions, or leave both automatic')
    return p

def project(points, matrix):
    q = np.column_stack([np.asarray(points, np.float64),np.ones(len(points))]) @ np.asarray(matrix).T
    if np.any(np.abs(q[:,2])<1e-12): raise ValueError('Invalid perspective transform')
    return q[:,:2]/q[:,2,None]

def photographic_scale_plan(rgb,p,inverse_homography=None):
    """Estimate parameters from measured closed bodies, never detector geometry.

    Only this auxiliary scale survey is reduced. The imported image, processing
    canvas, contours and output coordinates keep their full original resolution.
    A macro preset requires many independently observed compact silhouettes;
    single glare blobs, ink strokes or a lattice prediction cannot enable it.
    """
    plan=dict(active=False,method='closed_photo_silhouette_scale_survey',overrides={},
              parameterSurveyOnly=True,sourcePixelsResized=False)
    if not p.get('autoScale',True):plan['reason']='manual_parameters';return plan
    h,w=rgb.shape[:2];factor=min(1.,1024./max(h,w))
    gray=np.asarray(rgb)[:,:,1:].astype(np.float32).mean(2)
    if factor<1:gray=cv2.resize(gray,None,fx=factor,fy=factor,interpolation=cv2.INTER_AREA)
    gray=gaussian_filter(gray,.7);hp=gray-gaussian_filter(gray,24.)
    rms=np.maximum(np.sqrt(gaussian_filter(hp*hp,16.)),3.)
    score=u8(127.+47.*hp/rms*(1 if p['polarity']=='bright' else -1))
    _,fg=cv2.threshold(score,0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
    fg=cv2.morphologyEx(fg,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(3,3)))
    contours,_=cv2.findContours(fg,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    radii=[];weights=[];positions=[];hh,ww=gray.shape
    for q in contours:
        a=cv2.contourArea(q);per=cv2.arcLength(q,True)
        if a<32 or a>.035*gray.size or per<=0 or 4*np.pi*a/(per*per)<.60:continue
        x,y,bw,bh=cv2.boundingRect(q)
        if min(x,y)<1 or x+bw>=ww-1 or y+bh>=hh-1 or max(bw,bh)>2.1*max(1,min(bw,bh)):continue
        radii.append(float(np.sqrt(a/np.pi)/factor));weights.append(float(a))
        m=cv2.moments(q)
        positions.append([(m['m10']/m['m00']+.5)/factor-.5,(m['m01']/m['m00']+.5)/factor-.5])
    plan.update(anchorCount=len(radii),surveyScale=factor)
    if len(radii)<12:plan['reason']='insufficient_closed_photo_anchors';return plan
    order=np.argsort(radii);r=np.asarray(radii)[order];weight=np.asarray(weights)[order]
    radius=float(r[np.searchsorted(np.cumsum(weight),weight.sum()*.5)])
    # Confirm a population rather than a large minority reflection component.
    family=(np.asarray(radii)>.65*radius)&(np.asarray(radii)<1.55*radius)
    plan.update(observedRadius=radius,consistentAnchorCount=int(family.sum()))
    if radius<48 or family.sum()<12:plan['reason']='existing_pixel_scale_sufficient';return plan
    # Background/noise scales belong to this rectified plane. Size filters,
    # however, are SOURCE pixel units. Transport a conservative local envelope
    # around photo-supported bodies; never infer source units from ROI size.
    area_scale=width_scale=height_scale=1.
    try:matrix=np.eye(3) if inverse_homography is None else np.asarray(inverse_homography,np.float64)
    except (TypeError,ValueError,OverflowError):matrix=np.empty((0,0))
    if matrix.shape!=(3,3) or not np.all(np.isfinite(matrix)) or np.max(np.abs(matrix[2]))==0:
        plan.update(reason='invalid_source_homography_no_automatic_overrides',sourceMapping=dict(valid=False));return plan
    with np.errstate(over='ignore',invalid='ignore',divide='ignore'):matrix=matrix/np.max(np.abs(matrix[2]))
    if not np.all(np.isfinite(matrix)):
        plan.update(reason='nonfinite_source_homography_no_automatic_overrides',sourceMapping=dict(valid=False));return plan
    identity=np.array_equal(matrix,np.eye(3)) or np.array_equal(matrix,-np.eye(3))
    if not identity:
        # A 2R half-width encloses the original 4R size-limit envelope. A
        # linear projective denominator reaches its extrema at these corners.
        centers=np.asarray(positions,np.float64)[family]
        corners=centers[:,None,:]+2.*radius*np.array([[-1.,-1.],[1.,-1.],[1.,1.],[-1.,1.]])[None,:,:]
        x,y=corners[:,:,0],corners[:,:,1]
        with np.errstate(over='ignore',invalid='ignore',divide='ignore'):
            den=matrix[2,0]*x+matrix[2,1]*y+matrix[2,2]
            minimum=np.min(np.abs(den),axis=1);maximum=np.max(np.abs(den),axis=1)
            safe=((den>0).all(1)|(den<0).all(1))&(minimum>1e-8*np.maximum(1.,maximum))
        if not np.all(safe):
            plan.update(reason='unsafe_source_perspective_denominator_no_automatic_overrides',sourceMapping=dict(valid=False));return plan
        with np.errstate(over='ignore',invalid='ignore',divide='ignore'):
            u=matrix[0,0]*x+matrix[0,1]*y+matrix[0,2]
            v=matrix[1,0]*x+matrix[1,1]*y+matrix[1,2]
            # Each derivative numerator is linear on the square. Bounding it
            # at all corners and dividing by the minimum denominator squared
            # bounds the Jacobian throughout the envelope, not just at center.
            j00=np.max(np.abs((matrix[0,0]*matrix[2,1]-matrix[0,1]*matrix[2,0])*y+matrix[0,0]*matrix[2,2]-matrix[0,2]*matrix[2,0]),axis=1)/minimum**2
            j01=np.max(np.abs((matrix[0,1]*matrix[2,0]-matrix[0,0]*matrix[2,1])*x+matrix[0,1]*matrix[2,2]-matrix[0,2]*matrix[2,1]),axis=1)/minimum**2
            j10=np.max(np.abs((matrix[1,0]*matrix[2,1]-matrix[1,1]*matrix[2,0])*y+matrix[1,0]*matrix[2,2]-matrix[1,2]*matrix[2,0]),axis=1)/minimum**2
            j11=np.max(np.abs((matrix[1,1]*matrix[2,0]-matrix[1,0]*matrix[2,1])*x+matrix[1,1]*matrix[2,2]-matrix[1,2]*matrix[2,1]),axis=1)/minimum**2
            determinant=(matrix[0,0]*(matrix[1,1]*matrix[2,2]-matrix[1,2]*matrix[2,1])
                -matrix[0,1]*(matrix[1,0]*matrix[2,2]-matrix[1,2]*matrix[2,0])
                +matrix[0,2]*(matrix[1,0]*matrix[2,1]-matrix[1,1]*matrix[2,0]))
            area_scale=float(np.max(abs(determinant)/minimum**3))
            width_scale=float(np.max(j00+j01));height_scale=float(np.max(j10+j11))
            finite=np.all(np.isfinite(u/den)) and np.all(np.isfinite(v/den)) and np.all(np.isfinite([area_scale,width_scale,height_scale]))
        if not finite or min(area_scale,width_scale,height_scale)<=0:
            plan.update(reason='degenerate_source_projection_no_automatic_overrides',sourceMapping=dict(valid=False));return plan
    plan['sourceMapping']=dict(valid=True,method='identity_exact' if identity else 'photo_supported_local_jacobian_envelope',
        areaScaleMaximum=area_scale,widthScaleMaximum=width_scale,heightScaleMaximum=height_scale,
        backgroundUnits='rectified_px',noiseUnits='rectified_px',maximumAreaUnits='source_px2',maximumLengthUnits='source_px')
    # A photometric neighborhood extends beyond the measured body radius.
    # This policy does not enlarge source-unit geometry/size-limit envelopes.
    photometric_radius=1.25*radius
    overrides=dict(backgroundRadius=max(p['backgroundRadius'],min(512.,photometric_radius)),
        rmsRadius=max(p['rmsRadius'],min(256.,photometric_radius)),noiseRemoval=max(p['noiseRemoval'],min(1.2,photometric_radius*.01)),
        maximumArea=max(p['maximumArea'],float(np.pi*(1.8*radius)**2)*area_scale),
        maximumWidth=max(p['maximumWidth'],4.*radius*width_scale),maximumHeight=max(p['maximumHeight'],4.*radius*height_scale))
    if not all(np.isfinite(value) for value in overrides.values()):
        plan['sourceMapping']['valid']=False
        plan['reason']='nonfinite_source_size_limits_no_automatic_overrides';return plan
    plan.update(active=True,reason='macro_bodies_measured_in_original_photograph',overrides=overrides)
    return plan

def output_dimensions(corners,p):
    """Plan the perspective plane without allocating pixels or resizing input."""
    src=np.asarray(corners,np.float64)
    if src.shape!=(4,2) or not np.all(np.isfinite(src)):raise ValueError('Four finite ROI corners required')
    ow=p['outputWidth'];oh=p['outputHeight']
    if (ow==0)!=(oh==0):raise ValueError('Set both output dimensions, or leave both automatic')
    ow=ow or int(round(max(np.linalg.norm(src[1]-src[0]),np.linalg.norm(src[2]-src[3]))))+1
    oh=oh or int(round(max(np.linalg.norm(src[3]-src[0]),np.linalg.norm(src[2]-src[1]))))+1
    if min(ow,oh)<16:raise ValueError(f'Rectified size {ow} x {oh}: each side must be at least 16 pixels')
    if max(ow,oh)>8192:raise ValueError(f'Rectified size {ow} x {oh}: each side must be at most 8192 pixels')
    if ow*oh>16_000_000:raise ValueError(f'Rectified size {ow} x {oh} ({ow*oh} pixels) exceeds the 16000000-pixel browser limit; explicitly choose smaller output dimensions')
    scale=int(p.get('analysisRasterScale',DEFAULTS['analysisRasterScale']))
    if not 1<=scale<=4:raise ValueError('analysisRasterScale must be in [1, 4]')
    if ow*oh*scale*scale>64_000_000:
        maximum=min(4,math.isqrt(64_000_000//(ow*oh)))
        raise ValueError(f'Analysis labels {ow*scale} x {oh*scale} ({ow*oh*scale*scale} pixels) at {scale}x exceed the 64000000-pixel memory limit; explicitly lower analysisRasterScale to at most {maximum} or choose smaller output dimensions; no image or scale was changed')
    return int(ow),int(oh)

def rectification(rgb, corners, p):
    h,w = rgb.shape[:2]
    src = np.asarray(corners, np.float64)
    if src.shape != (4,2) or not np.all(np.isfinite(src)): raise ValueError('Four finite ROI corners required')
    if np.any(src < -.5) or np.any(src[:,0]>w-.5) or np.any(src[:,1]>h-.5): raise ValueError('ROI outside source image')
    edges = np.roll(src,-1,axis=0)-src
    cross = edges[:,0]*np.roll(edges,-1,axis=0)[:,1]-edges[:,1]*np.roll(edges,-1,axis=0)[:,0]
    if not (np.all(cross>1e-5) or np.all(cross< -1e-5)): raise ValueError('ROI must be a non-crossing convex quadrilateral')
    ow,oh=output_dimensions(src,p)
    dst = np.array([[0.,0.],[ow-1.,0.],[ow-1.,oh-1.],[0.,oh-1.]])
    # Solve in float64, unlike getPerspectiveTransform's default float32 input.
    A=[]; b=[]
    for (x,y),(u,v) in zip(src,dst):
        A.extend([[x,y,1,0,0,0,-u*x,-u*y],[0,0,0,x,y,1,-v*x,-v*y]])
        b.extend([u,v])
    H=np.r_[np.linalg.solve(np.asarray(A),np.asarray(b)),1.].reshape(3,3)
    inv=np.linalg.inv(H); inv/=inv[2,2]
    rect=cv2.warpPerspective(rgb,H,(ow,oh),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
    return rect,H,inv

def origins(length,size,step):
    if length<=size: return [0]
    return sorted(set(list(range(0,length-size+1,step))+[length-size]))

def u8(x): return np.clip(np.rint(x),0,255).astype(np.uint8)

def preprocess(rgb,p,notify):
    # Same copper-imprint channel selection as AdaptiveOuterTracer. Red-channel
    # saturation is not treated as complete loss of G/B image evidence.
    g=rgb[:,:,1:].astype(np.float32).mean(2)
    smooth=gaussian_filter(g,p['noiseRemoval']) if p['noiseRemoval'] else g.copy()
    sigma=p['backgroundRadius']; h,w=g.shape
    anchor_bg=gaussian_filter(smooth,sigma)
    hp=smooth-anchor_bg
    raw_rms=np.sqrt(gaussian_filter(hp*hp,p['rmsRadius']))
    anchor_rms=np.maximum(raw_rms,3.)
    anchor=hp/anchor_rms
    rgbf=rgb.astype(np.float32)
    maxc=rgbf.max(2); minc=rgbf.min(2)
    clipped=(minc>=250).astype(np.float32)
    white=np.clip((minc-210)/38,0,1)*np.clip(1-(maxc-minc)/40,0,1)
    texture=np.clip((raw_rms-1.)/4,0,1)
    confidence=np.clip((.15+.85*texture)*(1-p['reflectionSuppression']*np.maximum(clipped,white)),.02,1)
    confidence[clipped>0]=.02
    size=p['tileSize'];step=max(1,round(size*(1-p['overlap'])))
    xs=origins(w,size,step);ys=origins(h,size,step)
    # Gaussian/rms kernels have finite support. The global cached fields use
    # exactly the same original-pixel neighborhoods as each former halo tile
    # (halo >= 4*(sigma+rmsRadius)+2). Reuse those estimates, not resized pixels;
    # local gain/offset, confidence and overlap accumulation remain per tile.
    window=np.maximum(np.hanning(size),.025).astype(np.float32)
    win=window[:,None]*window[None,:]
    sums=[np.zeros((h,w),np.float32) for _ in range(4)]
    weight=np.zeros((h,w),np.float32)
    total=len(xs)*len(ys);done=0
    for y in ys:
        for x in xs:
            x1=min(x+size,w);y1=min(y+size,h)
            detail=anchor[y:y1,x:x1]
            target=anchor[y:y1,x:x1]
            # Shared canvas anchor fixes gain/offset gauge. Every overlap is
            # aligned to the same robust reference; no per-tile min/max or CLAHE.
            med=float(np.median(detail));tm=float(np.median(target))
            span=float(np.quantile(detail,.90)-np.quantile(detail,.10))
            ts=float(np.quantile(target,.90)-np.quantile(target,.10))
            gain=float(np.clip(ts/max(span,1e-6),.85,1.15))
            aligned=(detail-med)*gain+tm
            ww=win[:y1-y,:x1-x]*np.maximum(confidence[y:y1,x:x1],.05)
            dest=np.s_[y:y1,x:x1]
            for acc,v in zip(sums,[anchor_bg[dest],aligned,confidence[dest],aligned*aligned]): acc[dest]+=v*ww
            weight[dest]+=ww
            done+=1
        notify('background',10+int(27*done/total),done,total)
    bg,detail,conf,second=[s/np.maximum(weight,1e-12) for s in sums]
    conflict=np.sqrt(np.maximum(second-detail*detail,0))
    conf*=np.clip(1-conflict/.8,.05,1)
    # One shared continuous gray scale; no tile hard binarization.
    direction=1 if p['polarity']=='bright' else -1
    score=127.+p['contrast']*detail*direction
    uncertain=conf<.18
    score[uncertain]=127.
    gray=u8(255-score) # black target, white background for UI
    return gray,score,conf,bg,detail,uncertain

def binarize(score,uncertain,p):
    work=u8(score)
    if np.all(uncertain):
        return np.zeros(work.shape,np.uint8),np.full(work.shape,128,np.uint8),None
    if p['thresholdMode']=='adaptive':
        fg=cv2.adaptiveThreshold(work,255,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,p['localBlockSize'],-p['adaptiveOffset'])
        actual=None
    elif p['thresholdMode']=='otsu':
        actual,_=cv2.threshold(work[~uncertain].reshape(-1,1),0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
        fg=(work>actual).astype(np.uint8)*255
    else:
        actual=p['threshold'];fg=(work>actual).astype(np.uint8)*255
    if p['invert']: fg=255-fg
    fg[uncertain]=0
    kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(p['morphologySize'],p['morphologySize']))
    for mode in {'none':[], 'open':[cv2.MORPH_OPEN], 'close':[cv2.MORPH_CLOSE],
                 'open_close':[cv2.MORPH_OPEN,cv2.MORPH_CLOSE]}[p['morphology']]:
        fg=cv2.morphologyEx(fg,mode,kernel,borderType=cv2.BORDER_REFLECT_101)
    fg[uncertain]=0
    display=255-fg;display[uncertain]=128
    return fg,display,actual

def metrics(poly):
    p=np.asarray(poly,np.float64)
    if len(p)<3:return None
    origin=p.mean(0);q=p-origin
    cross=q[:,0]*np.roll(q[:,1],-1)-np.roll(q[:,0],-1)*q[:,1]
    signed=.5*cross.sum();a=abs(signed)
    if a<1e-6:return None
    center=np.sum((q+np.roll(q,-1,axis=0))*cross[:,None],axis=0)/(6*signed)+origin
    lo=p.min(0);hi=p.max(0);per=float(np.linalg.norm(p-np.roll(p,1,axis=0),axis=1).sum())
    return dict(x=float(lo[0]),y=float(lo[1]),width=float(hi[0]-lo[0]),height=float(hi[1]-lo[1]),
        area=float(a),perimeter=per,centroidX=float(center[0]),centroidY=float(center[1]),
        circularity=float(4*np.pi*a/max(per*per,1e-12)),boundingBox=[*lo.tolist(),*(hi-lo).tolist()])

def split_foreground(fg,ring_objects=False):
    """Marker watershed of observed foreground, without a prescribed grid.

    Touching bright bodies otherwise become one large contour. Markers come from
    observed foreground support or a bounded interior of a closed visible ring. No marker
    is added at an expected-but-unobserved site. Radius is inferred from isolated
    foreground components, not the supplied sample's pitch or accepted centers.
    """
    # Thin annuli have multiple distance maxima along the rim. For watershed
    # SEEDS ONLY, fill compact observed holes so one visible ring gets a central
    # marker rather than many rim fragments. Exported foreground pixels and
    # internal-contour masks remain the original, unfilled binary data.
    support=fg.copy();cc,hh=cv2.findContours(fg,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
    holes=[]
    for k,c in enumerate(cc):
        parent=int(hh[0,k,3]) if hh is not None else -1
        if parent<0:continue
        depth=0;ancestor=parent
        while ancestor>=0:depth+=1;ancestor=int(hh[0,ancestor,3])
        if not depth%2:continue
        a=cv2.contourArea(c);per=cv2.arcLength(c,True)
        if a<4 or per<=0 or 4*np.pi*a/(per*per)<.50:continue
        x,y,w,h=cv2.boundingRect(c)
        if max(w,h)/max(1,min(w,h))>2.2:continue
        pc=cc[parent];pa=cv2.contourArea(pc);pl=cv2.arcLength(pc,True)
        parent_compact=pl>0 and 4*np.pi*pa/(pl*pl)>.50
        if not parent_compact and not ring_objects:continue
        if pa>fg.size*.12 and not parent_compact:continue
        holes.append((k,a))
    if holes:
        median=float(np.median([a for _,a in holes]))
        for k,a in holes:
            if max(4,.12*median)<=a<=min(fg.size*.02,8*median):cv2.drawContours(support,cc,k,255,cv2.FILLED)
    distance=distance_transform_edt(support>0)
    count,labels,stats,_=cv2.connectedComponentsWithStats(support,8)
    if count<2:return fg,None
    peaks=np.zeros(count,np.float64)
    np.maximum.at(peaks,labels.ravel(),distance.ravel())
    compact=(stats[:,cv2.CC_STAT_AREA]>12)&(stats[:,cv2.CC_STAT_AREA]<2000)
    compact&=(np.maximum(stats[:,2],stats[:,3])/np.maximum(1,np.minimum(stats[:,2],stats[:,3]))<1.8)
    compact[0]=False
    radii=peaks[compact&(peaks>=2)]
    radius=float(np.median(radii)) if len(radii) else 3.
    size=max(3,int(round(radius*1.3))|1)
    maxima=(distance==maximum_filter(distance,size=size))&(distance>=max(1.2,.65*radius))
    # A texture-sized global marker radius must not cut a macro body into
    # hundreds of wedges. Consolidate only demonstrably large components;
    # small-component behavior stays exactly on the reference path. Marker
    # positions are observed distance maxima, never a prescribed grid.
    large=(peaks>12.)&(stats[:,cv2.CC_STAT_AREA]>2000);large[0]=False
    if np.any(large):
        region=large[labels]
        selected=maxima&region&(distance>=.45*peaks[labels])
        sy,sx=np.nonzero(selected);component=labels[sy,sx]
        maxima[region]=False
        order=np.argsort(component,kind='stable');sorted_components=component[order]
        starts=np.r_[0,np.flatnonzero(np.diff(sorted_components))+1,len(order)]
        for a,b in zip(starts[:-1],starts[1:]):
            members=order[a:b]
            if not len(members):continue
            xy=np.column_stack([sx[members],sy[members]])
            heights=distance[sy[members],sx[members]];tree=cKDTree(xy)
            ranked=np.lexsort((xy[:,0],xy[:,1],-heights));suppressed=np.zeros(len(members),bool)
            for k in ranked:
                if suppressed[k]:continue
                maxima[xy[k,1],xy[k,0]]=True
                suppressed[tree.query_ball_point(xy[k],max(size*.5,.9*heights[k]))]=True
    peak_labels,n=label(maxima)
    if not n:return fg,None
    markers=np.ones(fg.shape,np.int32);markers[support>0]=0
    markers[maxima]=peak_labels[maxima]+1
    cost=u8(255-255*np.clip(distance/max(radius,1.),0,1))
    cv2.watershed(np.repeat(cost[:,:,None],3,axis=2),markers)
    # OpenCV uses gradient differences, not scalar altitude. A cone-shaped
    # distance image can let the background flood every annular rim while
    # leaving a one-pixel center seed. Single-seed components need no split;
    # failed multi-seed components use nearest observed-marker ownership,
    # restricted to that connected support component. No foreground is painted.
    seed_component=np.zeros(n+1,np.int32)
    seed_component[peak_labels[maxima]]=labels[maxima]
    seeds_per_component=np.bincount(seed_component[1:],minlength=count)
    foreground_per_component=np.bincount(labels[fg>0],minlength=count)
    assigned_per_component=np.bincount(labels[(fg>0)&(markers>1)],minlength=count)
    failed=(assigned_per_component<.60*np.maximum(foreground_per_component,1))|(seeds_per_component==1)
    failed[0]=False
    target=failed[labels]&(support>0)
    if np.any(target):
        first=np.zeros(count,np.int32)
        np.maximum.at(first,labels[maxima],peak_labels[maxima])
        single=target&(seeds_per_component[labels]<=1)
        components=labels[single]
        markers[single]=np.where(first[components]>0,first[components],n+components)+1
        target&=seeds_per_component[labels]>1
    if np.any(target):
        yy,xx=np.nonzero(target)
        component=labels[yy,xx];chosen=np.zeros(len(yy),np.int32)
        sy_all,sx_all=np.nonzero(maxima);seed_groups={}
        for sy,sx in zip(sy_all,sx_all):seed_groups.setdefault(int(labels[sy,sx]),[]).append((int(sx),int(sy)))
        order=np.argsort(component,kind='stable');sorted_components=component[order]
        starts=np.r_[0,np.flatnonzero(np.diff(sorted_components))+1,len(order)]
        for a,b in zip(starts[:-1],starts[1:]):
            members=order[a:b];comp=int(sorted_components[a]);seeds=np.asarray(seed_groups[comp])
            tree=cKDTree(seeds);points=np.column_stack([xx[members],yy[members]])
            distances,indices=tree.query(points,k=2)
            owners=peak_labels[seeds[indices[:,0],1],seeds[indices[:,0],0]]
            # SciPy EDT's equidistant-owner tie policy changed between versions.
            # Use exact integer-pixel distances and lowest observed marker ID
            # for ties so CPython and pinned Pyodide assign identical ownership.
            ties=np.flatnonzero(abs(distances[:,0]-distances[:,1])<1e-9)
            for j in ties:
                candidates=tree.query_ball_point(points[j],float(distances[j,0])+1e-9)
                coords=seeds[candidates];owners[j]=np.min(peak_labels[coords[:,1],coords[:,0]])
            chosen[members]=owners
        markers[yy,xx]=chosen+1
    out=fg.copy();out[markers<=1]=0
    return out,markers

def in_limits(m,p):
    return (p['minimumArea']<=m['area']<=p['maximumArea'] and
            p['minimumWidth']<=m['width']<=p['maximumWidth'] and
            p['minimumHeight']<=m['height']<=p['maximumHeight'])

def detect(fg,gray,rgb,confidence,inv,p,notify,segments=None,previous_model=None,extra=None,frame_key=""):
    from fitting_flow import run_fitting
    # RETR_EXTERNAL would silently lose foreground islands enclosed by a dark
    # annulus inside a connected bright background. Traverse the full tree and
    # keep even-depth foreground bodies; optional odd-depth holes are internal.
    if segments is None:
        contours,hierarchy=cv2.findContours(fg,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
        hierarchy=hierarchy[0] if hierarchy is not None else []
    else:
        # Trace each watershed ownership label separately. A binary raster's
        # diagonal 8-connectivity must not silently merge two different markers.
        contours=[];hierarchy=[]
        for k,sl in enumerate(find_objects(np.maximum(segments,0))):
            if k==0 or sl is None:continue
            mask=((segments[sl]==k+1)&(fg[sl]>0)).astype(np.uint8)*255
            cc,hh=cv2.findContours(mask,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
            offset=len(contours)
            for c,hr in zip(cc,hh[0] if hh is not None else []):
                c=c.copy();c[:,:,0]+=sl[1].start;c[:,:,1]+=sl[0].start
                contours.append(c);hierarchy.append(np.where(hr<0,-1,hr+offset))
    candidates=[];early=[];h,w=fg.shape
    for k,c in enumerate(contours):
        parent=int(hierarchy[k][3]); depth=0;par=parent
        while par>=0: depth+=1;par=int(hierarchy[par][3])
        if depth%2 and not p['includeInternal']:
            early.append(dict(sourceIndex=k,stage='hierarchy',reason='internal_annotation_disabled'));continue
        poly=c[:,0,:].astype(np.float64)
        m=metrics(poly)
        if m is None or m['area']<4:
            early.append(dict(sourceIndex=k,stage='pre_filter',reason='degenerate_or_subpixel_fragment'));continue
        original_poly=project(poly,inv);om=metrics(original_poly)
        if om is None:
            early.append(dict(sourceIndex=k,stage='pre_filter',reason='invalid_source_projection'));continue
        # Filtering parameters are explicitly SOURCE image pixels / pixels².
        # The detector may operate in the ROI plane, but export/filter units do not.
        border=(poly[:,0].min()<=p['borderMargin'] or poly[:,1].min()<=p['borderMargin'] or
            poly[:,0].max()>=w-1-p['borderMargin'] or poly[:,1].max()>=h-1-p['borderMargin'])
        if p['borderExclusion'] and border:
            early.append(dict(sourceIndex=k,stage='pre_filter',reason='border_exclusion'));continue
        candidates.append(dict(seed=np.array([m['centroidX'],m['centroidY']]),polygon=poly,
            kind='internal' if depth%2 else 'external',sourceIndex=k,parentIndex=parent,
            status='valid',reviewReasons=[],border=bool(border),quality=None,boundaryMode='unassessed_observed_boundary',modelArea=m['area']))
    if len(candidates)>60000:
        raise ValueError('More than 60,000 raw boundary candidates before final size filtering. Enable Auto photographic scale, increase background/noise suppression, or select a smaller ROI. Final Minimum Area does not remove these search seeds.')
    accepted,mask,labels,mapping,meta=run_fitting(candidates,rgb,confidence,p,notify,frame_key,previous_model,extra,observed_foreground=fg,source_inverse=inv)
    reviews=[]
    for original in meta.pop('outerBoundaryReviews',[]):
        review=dict(original);q=np.asarray(review.pop('sourceReviewPolygon'),float);source=project(q,inv);observed=metrics(source)
        if observed is None:raise ValueError('Trusted source review failed original-coordinate projection')
        center=project(np.asarray(review['rectifiedReviewCenter'],float)[None,:],inv)[0]
        lo=source.min(0);hi=source.max(0)
        review.update(sourceReviewPoints=source.tolist(),sourceReviewRectifiedPoints=q.tolist(),
            sourceReviewCenter=center.tolist(),sourceFittedCenter=center.tolist(),
            sourceReviewBounds=[float(lo[0]),float(lo[1]),float(hi[0]-lo[0]),float(hi[1]-lo[1])],
            observedSourceArea=float(observed['area']),sourcePartialOuterArcs=[{**arc,'points':project(np.asarray(arc['points'],float),inv).tolist()}
                for arc in review.get('partialOuterArcs',[])],
            coordinateSystem='source-image-zero-based-pixel-centers',
            sourceAreaDefinition='measured_visible_source_footprint_only_not_final_outer_area')
        reviews.append(review)
    meta['rejections']=early+meta['rejections']
    if not candidates:meta['centerDiagnostics'].append(dict(stage='candidate_binary',reason='no_binary_seeds'))
    result=[]
    for c in accepted:
        q=c['polygon'];op=project(q,inv);m=metrics(op)
        if m is None:continue
        # Post-fit filters use original-source units. Rejections remain traced.
        if not in_limits(m,p):
            meta['rejections'].append(dict(instanceId=c['instanceId'],stage='final_filter',reason='source_size_limits'))
            continue
        details={k:v for k,v in c.items() if k not in ['polygon','seed','adaptiveCandidate','originalPolygon']}
        details['id']=int(c['instanceId'].rsplit('-',1)[-1])
        result.append({**details,**m,'contourPoints':op.tolist(),'rectifiedPoints':q.tolist(),
            'fittedCenter':np.asarray(c['seed']).tolist(),'rectifiedArea':float(Polygon(q).area),
            'sourceFittedCenter':project(np.asarray(c['seed'])[None,:],inv)[0].tolist(),
            'areaDefinitions':{'area':'source_vector_px2','rectifiedArea':'rectified_vector_px2'}})
    if any(c.get('annotationOnly') for c in result):
        final_parents={c['instanceId'] for c in result if not c.get('annotationOnly') and c.get('kind')!='internal'}|{c['instanceId']for c in reviews}
        orphaned=[c for c in result if c.get('annotationOnly') and c.get('parentInstanceId') not in final_parents]
        for c in orphaned:
            meta['rejections'].append(dict(instanceId=c['instanceId'],stage='final_filter',reason='internal_annotation_parent_source_filtered',parentInstanceId=c.get('parentInstanceId')))
        if orphaned:
            orphan_ids={c['instanceId'] for c in orphaned};result=[c for c in result if c['instanceId'] not in orphan_ids]
    # Filters may remove an accepted polygon. Rasterize the exact committed set,
    # never leave labels/masks for objects missing from display or export.
    ids={c['instanceId'] for c in result};kept=[c for c in accepted if c['instanceId'] in ids]
    if len(kept)!=len(accepted):
        from geometry_authority import rasterize_instances,_audit
        mask,labels,mapping,raster=rasterize_instances(kept,rgb.shape[1],rgb.shape[0],analysis_scale=p['analysisRasterScale'])
        meta['rasterAudit']=raster
        audit=_audit(kept,{i:Polygon(c['polygon']) for i,c in enumerate(kept) if not c.get('annotationOnly')},max(1e-5,p['separationGap']))
        meta['geometryAudit']={**meta['geometryAudit'],**audit}
    meta['rasterAudit']['commitStage']='final_source_filtered'
    if not meta['rasterAudit']['passed']:raise ValueError('Committed instance labels failed raster validation')
    sampling={w['instanceId']:w for w in meta['rasterAudit'].get('topologyWarnings',[])}
    for c in result:
        if c['instanceId'] in sampling:
            c['reviewReasons']=sorted(set(c['reviewReasons']+['raster_sampling_fragmented']))
            c['status']='review';c['rasterSamplingWarning']=sampling[c['instanceId']]
    result.sort(key=lambda c:(round(c['centroidY'],5),round(c['centroidX'],5)))
    final_ids={c['instanceId']for c in result};review_ids={c['instanceId']for c in reviews}
    if final_ids&review_ids or len(review_ids)!=len(reviews):raise ValueError('Canonical final/review instance IDs must be disjoint and unique')
    if set(mapping.values())&review_ids:raise ValueError('Unresolved outer source site received a final raster label')
    meta['_outerBoundaryReviews']=reviews
    return result,mask,labels,mapping,meta

def disjoint(candidates,rgb,p):
    from geometry_authority import finalize_geometry
    prepared=[]
    for i,c in enumerate(candidates):
        c=dict(c);c.setdefault('instanceId',f'legacy-{i:08d}');c.setdefault('quality',None);prepared.append(c)
    return finalize_geometry(prepared,rgb,p)[0]

def _finish_rectified(rect,H,inv,roi,p,source_meta,progress=None,previous_model=None,extra=None):
    def notify(stage,percent,current=0,total=0):
        if progress:progress(stage,int(percent),int(current),int(total))
    requested=dict(p);scale_plan=photographic_scale_plan(rect,p,inv)
    p={**p,**scale_plan['overrides']}
    gray,score,conf,bg,detail,uncertain=preprocess(rect,p,notify)
    notify('binary',38);fg,binary,actual=binarize(score,uncertain,p);segments=None
    # Distance peaks on a macro photograph's surface texture can manufacture
    # thousands of wedge fragments and an artificial tiny-feature "array".
    # Macro auto mode instead leaves the observed foreground intact for the
    # subsequent original-photo multi-center/topology fitting. Small-feature
    # and explicitly manual preprocessing retain the existing watershed path.
    distance_presplit=p['splitMerged'] and not scale_plan.get('active',False)
    scale_plan['segmentationStrategy']=('distance_watershed_then_photo_topology' if distance_presplit else
        'original_photo_center_topology' if p['splitMerged'] else 'without_distance_presplit')
    if distance_presplit:
        fg,segments=split_foreground(fg,ring_objects=p['polarity']=='dark')
        binary=255-fg;binary[uncertain]=128
    frame_data=[source_meta['sourcePixelSHA256'],np.asarray(roi).tolist(),np.asarray(H).tolist(),list(rect.shape[:2])]
    frame_key=hashlib.sha256(json.dumps(frame_data,sort_keys=True).encode()).hexdigest()
    prior=previous_model if previous_model and previous_model.get('frameKey')==frame_key else None
    items,mask,labels,mapping,meta=detect(fg,gray,rect,conf,inv,p,notify,segments,prior,extra,frame_key)
    outer_reviews=meta.pop('_outerBoundaryReviews',[])
    warnings=[]
    if np.any(uncertain):warnings.append('uncertain_photo_regions')
    if any(c['status']=='review' for c in items):warnings.append('review_contours')
    if outer_reviews:warnings.append('outer_boundary_unresolved')
    if meta['rasterAudit'].get('topologyWarnings'):warnings.append('raster_sampling_fragmented')
    if source_meta.get('annotatedSource'):warnings.append('annotated_source_warning')
    out=dict(ok=True,version=VERSION,width=int(rect.shape[1]),height=int(rect.shape[0]),
        coordinateSystem='source-image-zero-based-pixel-centers',
        measurementUnits={'length':'source_px','area':'source_vector_px2','rectifiedArea':'rectified_vector_px2','rasterArea':'analysis_px2'},
        roiCorners=np.asarray(roi).tolist(),homography=np.asarray(H).tolist(),inverseHomography=np.asarray(inv).tolist(),parameters=p,
        thresholdUsed=actual,contours=items,outerBoundaryReviews=outer_reviews,warnings=warnings,requestedParameters=requested,scalePlan=scale_plan,**source_meta,
        rectifiedPixelSHA256=hashlib.sha256(rect.tobytes()).hexdigest(),frameKey=frame_key,
        identityState=meta['identity'],diagnostics=meta,manualRecoveryWindows=meta.get('manualRecoveryWindows',[]),analysisRasterScale=p['analysisRasterScale'],label_to_instance=mapping)
    # A label is an independent accepted instance; internal outlines are child
    # annotations. Both vector and raster area conventions are explicit.
    pixel_areas={str(q['instanceId']):q for q in meta['rasterAudit'].get('objects',[])}
    label_index={v:int(k) for k,v in mapping.items()}
    for c in items:
        c['rasterLabel']=label_index.get(c['instanceId'])
        c['analysisRasterScale']=p['analysisRasterScale']
        c['rasterArea']=pixel_areas.get(c['instanceId'],{}).get('pixelArea')
    stages={'rectified':rect,'grayscale':gray,'binary':binary,'candidate_binary':binary.copy(),
            'background':u8(bg),'detail':u8(127+32*detail),'confidence':u8(conf*255),
            'accepted_contour_mask':mask,'instance_labels':labels}
    if p['diagnostics']:
        from boundary_evidence import photo_gray
        stages.update(float_gray_joint=photo_gray(rect),float_detail=detail,float_confidence=conf)
    notify('complete',100,len(items),len(items));return out,stages

def process_rgb(rgb,roi,p=None,progress=None,previous_model=None):
    started=time.perf_counter();p=parameters(p or {});rgb=np.asarray(rgb,dtype=np.uint8)
    if rgb.ndim!=3 or rgb.shape[2]!=3:raise ValueError('RGB input required')
    if rgb.shape[0]*rgb.shape[1]>36_000_000:raise ValueError('Source image exceeds 36 MP')
    if progress:progress('rectify',5,0,0)
    rect,H,inv=rectification(rgb,roi,p)
    source=dict(sourceWidth=int(rgb.shape[1]),sourceHeight=int(rgb.shape[0]),sourcePixelSHA256=hashlib.sha256(rgb.tobytes()).hexdigest(),annotatedSource=markup_fraction(rgb)>.0005)
    out,stages=_finish_rectified(rect,H,inv,roi,p,source,progress,previous_model)
    out['elapsedSeconds']=time.perf_counter()-started;return out,stages

def recover_visible_candidates(previous_model,stages,candidates,progress=None):
    started=time.perf_counter()
    if previous_model is None or 'rectified' not in stages:raise ValueError('Process an original image first')
    eligible=[c for c in candidates if c.get('kind')=='visible_untraced']
    if not eligible:raise ValueError('Only photograph-supported visible_untraced candidates can be fitted')
    source={k:previous_model[k] for k in ['sourceWidth','sourceHeight','sourcePixelSHA256','annotatedSource']}
    if 'sourceFileSHA256' in previous_model:source['sourceFileSHA256']=previous_model['sourceFileSHA256']
    original_request=previous_model.get('requestedParameters')
    has_original_request=isinstance(original_request,dict)
    p=parameters(original_request if has_original_request else previous_model['parameters'])
    out,new_stages=_finish_rectified(stages['rectified'],np.asarray(previous_model['homography']),np.asarray(previous_model['inverseHomography']),previous_model['roiCorners'],p,source,progress,previous_model,eligible)
    out['elapsedSeconds']=time.perf_counter()-started;out['recoveryRequestedCandidates']=[c['id'] for c in eligible]
    out['recoveryParameterSource']=dict(
        mode='original_requested_parameters' if has_original_request else 'legacy_effective_parameters_fallback',
        originalRequestedParametersAvailable=has_original_request,
        autoScaleRecomputedFromOriginalPixels=True)
    return out,new_stages

def encode_png(image):
    image=np.asarray(image)
    if image.ndim==3:image=cv2.cvtColor(image,cv2.COLOR_RGB2BGR)
    ok,data=cv2.imencode('.png',image)
    if not ok:raise ValueError('PNG encoding failed')
    return data.tobytes()

def process_bytes(data,roi,p=None,progress=None,previous_model=None):
    # Native and browser both decode original encoded bytes here. Neither reads
    # processed preview pixels nor browser color-managed Canvas as compute input.
    image=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
    if image is None:raise ValueError('OpenCV could not decode this image; use PNG, JPEG, BMP or WebP')
    rgb=cv2.cvtColor(image,cv2.COLOR_BGR2RGB)
    result,stages=process_rgb(rgb,roi,p,progress,previous_model)
    result["sourceFileSHA256"]=hashlib.sha256(data).hexdigest()
    return result,stages

if __name__=='__main__':
    import argparse
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image');parser.add_argument('--params');parser.add_argument('--roi');parser.add_argument('--out',required=True)
    args=parser.parse_args();data=Path(args.image).read_bytes()
    image=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
    h,w=image.shape[:2]
    roi=json.loads(Path(args.roi).read_text('utf-8')) if args.roi else [[0,0],[w-1,0],[w-1,h-1],[0,h-1]]
    params=json.loads(Path(args.params).read_text('utf-8')) if args.params else {}
    result,stages=process_bytes(data,roi,params,lambda s,n,c,t:print(f'{n:3}% {s} {c}/{t}',flush=True) if s!='contours' or c%1000==1 else None)
    dest=Path(args.out);dest.mkdir(parents=True,exist_ok=True)
    (dest/'contours.json').write_text(json.dumps(result,allow_nan=False),encoding='utf-8')
    for name,image in stages.items():
        if image.dtype==np.uint8:(dest/f'{name}.png').write_bytes(encode_png(image))
        else:np.save(dest/f'{name}.npy',image)
    print(f"Done: {len(result['contours'])} contours, {result['elapsedSeconds']:.2f}s")
