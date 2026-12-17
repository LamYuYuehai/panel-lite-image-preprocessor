"""Original-pixel closed-body observations, independent of binary fragments.

The reduced RGB/Lab ensemble supplies windows and smooth illumination fields
ONLY. Every returned boundary is newly extracted from native photograph pixels;
its center is that actual polygon's centroid. No survey polygon, ideal circle,
array position, fixture identifier or previous fitted polygon can be returned.
"""
import math
import hashlib
import numpy as np
import cv2
from scipy.ndimage import gaussian_filter,gaussian_laplace,maximum_filter,map_coordinates
from scipy.spatial import cKDTree
from shapely.geometry import Polygon,Point
from shapely.strtree import STRtree
from boundary_evidence import normal_boundary_quality,observed_silhouette_candidate,source_trace_component
from quality_tools import edge_refine

VERSION='native-photo-bodies-1.4.3'


def _shape_metrics(q):
    p=np.asarray(q,np.float64)
    if len(p)<3:return None
    shape=Polygon(p)
    if not shape.is_valid or shape.area<=1e-6:return None
    perimeter=shape.length;bounds=np.ptp(p,axis=0)
    center=np.array([shape.centroid.x,shape.centroid.y],np.float64)
    if not shape.contains(Point(center)):return None
    hull=shape.convex_hull
    return dict(shape=shape,point=center,area=float(shape.area),radius=float(np.sqrt(shape.area/np.pi)),
        circularity=float(4*np.pi*shape.area/max(perimeter*perimeter,1e-9)),
        solidity=float(shape.area/max(hull.area,1e-9)),aspect=float(max(bounds)/max(min(bounds),1e-9)))


def _field_values(small):
    return [small[:,:,1:].astype(np.float32).mean(2),
        cv2.cvtColor(small,cv2.COLOR_RGB2LAB)[:,:,0].astype(np.float32),
        small[:,:,0].astype(np.float32)]


def _survey(rgb,classes):
    h,w=rgb.shape[:2];factor=min(1.,1536./max(h,w))
    small=cv2.resize(rgb,None,fx=factor,fy=factor,interpolation=cv2.INTER_AREA) if factor<1 else rgb
    fields=[];windows=[];names=['GB_mean','Lab_L','R'];sources=_field_values(small)
    radii=np.array([s['radius'] for _,s in classes],float)
    background_sigma=max(24.,2.5*float(np.median(radii))*factor)
    rms_sigma=max(16.,1.5*float(np.median(radii))*factor)
    for name,source in zip(names,sources):
        smooth=gaussian_filter(source,.7);background=gaussian_filter(smooth,background_sigma)
        hp=smooth-background;rms=np.maximum(np.sqrt(gaussian_filter(hp*hp,rms_sigma)),3.)
        detail=hp/rms;thresholds={}
        for polarity,direction in [('bright',1),('dark',-1)]:
            score=np.clip(np.rint(127.+47.*detail*direction),0,255).astype(np.uint8)
            otsu,fg=cv2.threshold(score,0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
            level=max(.25,float((otsu-127.)/47.));thresholds[polarity]=level
            fg[detail*direction<level]=0
            fg=cv2.morphologyEx(fg,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(3,3)))
            contours,hierarchy=cv2.findContours(fg,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
            for number,contour in enumerate(contours):
                parent=int(hierarchy[0,number,3]) if hierarchy is not None else -1
                # A dark ring connected to a larger dark network may have no
                # isolated outer component. Its closed interior supplies only
                # a window; an original-pixel watershed must prove the body.
                enclosed=parent>=0
                if enclosed and polarity!='dark':continue
                local=contour[:,0,:].astype(np.float64);m=_shape_metrics(local)
                if m is None or m['area']<24. or m['area']>.035*small.shape[0]*small.shape[1]:continue
                radius=m['radius']/factor
                if radius<max(8.,.35*float(np.min(radii))) or m['circularity']<.50 or m['aspect']>2.3 or m['solidity']<.78:continue
                ratio=radius/radii
                if not np.any((ratio>=.35)&(ratio<=1.65)):continue
                if enclosed:
                    theta=np.linspace(0,2*np.pi,32,endpoint=False);u=np.column_stack([np.cos(theta),np.sin(theta)])
                    samples=m['point'][None,None,:]+u[:,None,:]*(m['radius']*np.array([.30,1.60]))[None,:,None]
                    values=map_coordinates(sources[0],[samples[:,:,1],samples[:,:,0]],order=1,mode='nearest')
                    response=values[:,1]-values[:,0]
                    if np.median(response)<4. or np.mean(response>4.)<.65:continue
                x,y,bw,bh=cv2.boundingRect(contour)
                if min(x,y)<1 or x+bw>=small.shape[1]-1 or y+bh>=small.shape[0]-1:continue
                mask=np.zeros((bh,bw),np.uint8)
                cv2.drawContours(mask,[contour-np.array([[[x,y]]])],0,255,cv2.FILLED)
                component=(fg[y:y+bh,x:x+bw]==0) if enclosed else (fg[y:y+bh,x:x+bw]>0)
                solid=float(np.count_nonzero((mask>0)&component)/max(np.count_nonzero(mask),1))
                if solid<.75:continue
                point=(m['point']+.5)/factor-.5
                nearest=int(np.argmin(abs(np.log(np.maximum(ratio,1e-9)))))
                windows.append(dict(point=point,radius=radius,classSearchRadius=float(radii[nearest]),area=m['area']/factor**2,field=name,
                    polarity=polarity,solidFraction=solid,solidity=m['solidity'],enclosedNetworkWindow=enclosed,
                    # Only a search rectangle, never a production boundary.
                    searchBounds=[(x+.5)/factor-.5,(y+.5)/factor-.5,
                                  (x+bw-.5)/factor-.5,(y+bh-.5)/factor-.5]))
        fields.append(dict(name=name,background=background.astype(np.float32),rms=rms.astype(np.float32),thresholds=thresholds,
            backgroundSigmaSurveyPx=float(background_sigma),rmsSigmaSurveyPx=float(rms_sigma)))
    # Contrast reversal can leave a dark body connected to a dark background
    # network at every global iso-level. Continuous dark-core scale extrema
    # may open additional windows, but NEVER become a center/polygon directly.
    gb=sources[0];detail=(gaussian_filter(gb,.7)-fields[0]['background'])/np.maximum(fields[0]['rms'],3.)
    angles=np.linspace(0,2*np.pi,32,endpoint=False);unit=np.column_stack([np.cos(angles),np.sin(angles)])
    for radius in radii:
        for ratio in (.65,.85,1.,1.3,1.6):
            observed_radius=float(radius*ratio);rr=float(observed_radius*factor);sigma=max(.7,rr/np.sqrt(2.))
            laplace=(sigma*sigma*gaussian_laplace(detail,sigma)).astype(np.float32)
            for polarity,direction in [('bright',1),('dark',-1)]:
                response=np.round(-direction*laplace,6)
                floor=max(.08,float(np.quantile(response,.95))*.4)
                maxima=(response==maximum_filter(response,size=max(3,int(.85*rr)|1)))&(response>floor)
                count,labels,stats,centers=cv2.connectedComponentsWithStats(maxima.astype(np.uint8),8)
                for point in centers[1:]:
                    if min(point[0],point[1],small.shape[1]-1-point[0],small.shape[0]-1-point[1])<1.05*rr:continue
                    samples=point[None,None,:]+unit[:,None,:]*(rr*np.array([.30,1.40]))[None,:,None]
                    votes=[]
                    for name,source in zip(names,sources):
                        values=map_coordinates(source,[samples[:,:,1],samples[:,:,0]],order=1,mode='nearest')
                        contrast=direction*(values[:,0]-values[:,1])
                        if np.median(contrast)>4. and np.mean(contrast>4.)>=.60:votes.append(name)
                    if 'GB_mean' not in votes or len(votes)<2:continue
                    native=(point+.5)/factor-.5
                    windows.append(dict(point=native,radius=observed_radius,classSearchRadius=float(radius),
                        area=float(np.pi*observed_radius**2),field='GB_mean',polarity=polarity,solidFraction=None,solidity=None,
                        continuousWindow=True,continuousDarkWindow=polarity=='dark',crossFieldVotes=votes,
                        searchBounds=[native[0]-1.1*observed_radius,native[1]-1.1*observed_radius,native[0]+1.1*observed_radius,native[1]+1.1*observed_radius]))
    if not windows:return fields,[],factor
    # The ensemble never consults existing fitted centers or outputs.
    tree=cKDTree(np.array([q['point'] for q in windows]));supported=[]
    for q in windows:
        votes=set(q.get('crossFieldVotes',[q['field']]))
        for j in tree.query_ball_point(q['point'],.40*q['radius']):
            other=windows[j]
            if other['polarity']!=q['polarity'] or not .55<other['area']/q['area']<1.8:continue
            if np.linalg.norm(other['point']-q['point'])<=.40*min(q['radius'],other['radius']):votes.add(other['field'])
        if len(votes)>=2:q=dict(q,crossFieldVotes=sorted(votes));supported.append(q)
    # Stable source-coordinate ordering rather than floating quality ties.
    supported.sort(key=lambda q:(bool(q.get('continuousWindow')),q['point'][1],q['point'][0],q['polarity'],names.index(q['field'])))
    selected=[];cells={};cell=max(8.,float(np.median(radii)))
    for q in supported:
        key=np.floor(q['point']/cell).astype(int);reach=max(1,int(np.ceil(.45*q['radius']/cell)))
        near=[old for dx in range(-reach,reach+1) for dy in range(-reach,reach+1) for old in cells.get((key[0]+dx,key[1]+dy),[])]
        if any(old['polarity']==q['polarity'] and
            np.linalg.norm(old['point']-q['point'])<.45*min(old['classSearchRadius'],q['classSearchRadius']) for old in near):continue
        selected.append(q);cells.setdefault(tuple(key),[]).append(q)
    return fields,selected,factor


def _native_fields(rgb,fields,factor,box):
    x0,y0,x1,y1=box;crop=np.ascontiguousarray(rgb[y0:y1,x0:x1]);values=_field_values(crop)
    yy,xx=np.mgrid[y0:y1,x0:x1]
    maps=[((xx+.5)*factor-.5).astype(np.float32),((yy+.5)*factor-.5).astype(np.float32)]
    output=[];sigma=max(.5,min(1.2,.7/factor))
    for value,field in zip(values,fields):
        background=cv2.remap(field['background'],maps[0],maps[1],cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
        rms=cv2.remap(field['rms'],maps[0],maps[1],cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
        smooth=cv2.GaussianBlur(value,(0,0),sigma,borderType=cv2.BORDER_REFLECT_101)
        output.append((smooth-background)/np.maximum(rms,3.))
    # Native edge proof uses this actual original-pixel scalar patch, not an
    # interpolated survey value. It avoids two extra full-frame float images.
    return output,gaussian_filter(values[0],.4),values


def _native_component(detail,level,window,box):
    sign=1 if window['polarity']=='bright' else -1
    fg=(detail*sign>level).astype(np.uint8)*255
    fg=cv2.morphologyEx(fg,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(3,3)))
    contours,_=cv2.findContours(fg,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    best=None;x0,y0,x1,y1=box
    for contour in contours:
        q=contour[:,0,:].astype(np.float64)
        if len(q)<8:continue
        bx,by,bw,bh=cv2.boundingRect(contour)
        if min(bx,by)<1 or bx+bw>=x1-x0-1 or by+bh>=y1-y0-1:continue
        q+=[x0,y0];m=_shape_metrics(q)
        if m is None or m['radius']<16. or m['circularity']<.48 or m['aspect']>2.3 or m['solidity']<.78:continue
        distance=float(np.linalg.norm(m['point']-window['point']))
        ratio=m['area']/window['area']
        center_reach=1.10 if window.get('continuousDarkWindow') else .65
        if distance>max(center_reach*window['classSearchRadius'],.55*window['radius']) or not .35<ratio<7.:continue
        mask=np.zeros((bh,bw),np.uint8)
        cv2.drawContours(mask,[contour-np.array([[[bx,by]]])],0,255,cv2.FILLED)
        solid=float(np.count_nonzero((mask>0)&(fg[by:by+bh,bx:bx+bw]>0))/max(np.count_nonzero(mask),1))
        if solid<.75:continue
        cost=distance/max(window['radius'],1.)+.25*abs(math.log(ratio))
        if best is None or cost<best['matchingCost']:
            best=dict(m,polygon=q,matchingCost=cost,solidFraction=solid,nativeIsoLevel=float(level))
    return best


def _multiple_body_cores(component,class_radius):
    """A closed peanut is not evidence for one physical owner."""
    q=np.asarray(component['polygon']);lo=np.floor(q.min(0)).astype(int)-2;hi=np.ceil(q.max(0)).astype(int)+3
    mask=np.zeros(tuple((hi-lo)[::-1]),np.uint8)
    cv2.fillPoly(mask,[np.rint(q-lo).astype(np.int32)],255)
    distance=cv2.distanceTransform(mask,cv2.DIST_L2,cv2.DIST_MASK_PRECISE)
    size=max(3,int(round(.85*class_radius))|1)
    maxima=(distance>=cv2.dilate(distance,np.ones((size,size),np.uint8))-1e-5)&(distance>=.55*class_radius)
    count,labels,stats,centers=cv2.connectedComponentsWithStats(maxima.astype(np.uint8),8)
    peaks=[]
    order=sorted(range(1,count),key=lambda i:-float(distance[labels==i].max()))
    for i in order:
        c=centers[i]+lo
        if all(np.linalg.norm(c-p)>=1.15*class_radius for p in peaks):peaks.append(c)
    return [p.tolist() for p in peaks]


def _native_watershed(rgb,window,box):
    """Actual color-gradient watershed for a body enclosed by a dark network.

    Geometry is a native label boundary. Markers only initialize observed
    foreground/background pixels; no marker disk or survey shape is output.
    """
    x0,y0,x1,y1=box;crop=np.ascontiguousarray(rgb[y0:y1,x0:x1]);h,w=crop.shape[:2]
    gb=crop[:,:,1:].astype(np.float32).mean(2)
    signed=gb if window['polarity']=='bright' else 255.-gb
    signed=gaussian_filter(signed,max(.6,min(1.5,window['classSearchRadius']/40.)))
    local=np.asarray(window['point'])-[x0,y0];r=float(window['classSearchRadius'])
    ax=max(1,int(local[0]-.35*r));bx=min(w-1,int(local[0]+.35*r)+1)
    ay=max(1,int(local[1]-.35*r));by=min(h-1,int(local[1]+.35*r)+1)
    if bx<=ax or by<=ay:return None
    yy,xx=np.mgrid[:h,:w];d=np.hypot(xx-local[0],yy-local[1])
    inner=signed[ay:by,ax:bx];iy,ix=np.unravel_index(inner.argmax(),inner.shape);sx=ax+ix;sy=ay+iy
    outer=d>1.05*r
    if np.count_nonzero(outer)<12:return None
    # The far surround may contain other dark rims. Background markers use
    # the genuinely bright surround for a dark body, not those dark neighbors.
    background_level=float(np.percentile(signed[outer],20))
    if signed[sy,sx]-background_level<6.:return None
    markers=np.zeros((h,w),np.int32);markers[outer&(signed<=background_level)]=1
    markers[[0,-1],:]=1;markers[:,[0,-1]]=1
    seed_radius=max(1.,min(3.,.06*r));seed=np.hypot(xx-sx,yy-sy)<=seed_radius
    observed_core=(d<.40*r)&(signed>=background_level+6.)
    markers[observed_core| (seed&(signed>=signed[sy,sx]-3.))]=2
    image=cv2.GaussianBlur(crop,(0,0),.6,borderType=cv2.BORDER_REFLECT_101)
    labels=cv2.watershed(image,markers)
    mask=(labels==2).astype(np.uint8)*255
    contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    if not contours:return None
    contour=max(contours,key=cv2.contourArea);q=contour[:,0,:].astype(np.float64)
    bx,by,bw,bh=cv2.boundingRect(contour)
    if min(bx,by)<1 or bx+bw>=w-1 or by+bh>=h-1:return None
    q+=[x0,y0];m=_shape_metrics(q)
    if m is None or m['radius']<16. or m['aspect']>2.3 or m['solidity']<.78 or m['circularity']<.48:return None
    center_reach=1.10 if window.get('continuousDarkWindow') else .65
    if np.linalg.norm(m['point']-window['point'])>center_reach*r:return None
    return dict(m,polygon=q,solidFraction=1.,nativeIsoLevel=0.,isoDelta=0.,
        boundaryMethod='native_color_gradient_watershed',nativeWatershedSeed=[int(sx+x0),int(sy+y0)])


def _native_contrast(poly,rgb,polarity,narrow=False):
    """Coherent signed RGB evidence on the actual native silhouette."""
    p=np.asarray(poly,np.float64);shape=Polygon(p);radius=np.sqrt(shape.area/np.pi)
    d=np.linalg.norm(np.roll(p,-1,axis=0)-p,axis=1);s=np.r_[0,np.cumsum(d)];t=np.arange(96)*s[-1]/96
    raw=np.column_stack([np.interp(t,s,np.r_[p[:,k],p[0,k]]) for k in range(2)])
    guide=gaussian_filter(raw,(1.,0),mode=('wrap','nearest'))
    tangent=np.roll(guide,-2,axis=0)-np.roll(guide,2,axis=0)
    orientation=np.sign(np.sum(raw[:,0]*np.roll(raw[:,1],-1)-raw[:,1]*np.roll(raw[:,0],-1)))
    normal=np.column_stack([tangent[:,1],-tangent[:,0]])*orientation
    normal/=np.maximum(np.linalg.norm(normal,axis=1)[:,None],1e-9)
    offsets=np.array([-max(2.,.10*radius),max(3.,.18*radius)]) if not narrow else np.array([-1.,1.])*min(3.,max(1.,.07*radius))
    pp=raw[:,None,:]+normal[:,None,:]*offsets[None,:,None]
    values=np.stack([map_coordinates(rgb[:,:,c],[pp[:,:,1],pp[:,:,0]],order=1,mode='nearest') for c in range(3)],axis=-1).astype(float)
    difference=(values[:,0]-values[:,1])*(1 if polarity=='bright' else -1)
    gb=difference[:,1:].mean(1);medians=np.median(difference,axis=0)
    return dict(support=float(np.mean(gb>4.)),medianContrast=float(np.median(gb)),
        rgbChannelMedians=medians.tolist(),rgbAgreement=int(np.count_nonzero(medians>4.)),narrowOriginalEdge=bool(narrow))


def _native_cycles(contour):
    """Remove only zero-area backtracking walks; retain actual closed cycles."""
    points=contour[:,0,:];stack=[];positions={};output=[]
    for point in list(points)+[points[0]]:
        key=tuple(point)
        if key in positions:
            start=positions[key];loop=np.asarray(stack[start:],np.float64)
            if len(loop)>=3 and abs(cv2.contourArea(loop.astype(np.float32)))>4:output.append(loop)
            for old in stack[start+1:]:positions.pop(tuple(old),None)
            stack=stack[:start+1]
        else:positions[key]=len(stack);stack.append(point)
    return output


def _native_closed_edges(rgb,native_gray,native_colors,window,box):
    """Native multicolor edge cycles for non-isointense reflected bodies.

    Closing links at most 3/5 native pixels; every result must still pass the
    original-pixel narrow signed RGB edge and localization tests. No hull,
    buffer repair, ellipse, template or rescaled survey polygon is used.
    """
    output=[];offset=np.asarray(box[:2]);h,w=native_gray.shape
    for field_index in [1,0,2]:
        source=native_colors[field_index]
        for sigma,lower,upper in [(1.2,30.,90.),(2.,10.,30.)]:
            smooth=cv2.GaussianBlur(source,(0,0),sigma,borderType=cv2.BORDER_REFLECT_101)
            edges=cv2.Canny(np.uint8(np.clip(np.rint(smooth),0,255)),lower,upper)
            for gap in (3,5):
                closed=cv2.morphologyEx(edges,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(gap,gap)))
                contours,_=cv2.findContours(closed,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
                for contour in contours:
                    for local in _native_cycles(contour):
                        metric=_shape_metrics(local+offset)
                        if metric is None or metric['radius']<16. or metric['solidity']<.84 or metric['circularity']<.50 or metric['aspect']>2.3:continue
                        if np.linalg.norm(metric['point']-window['point'])>1.1*window['classSearchRadius']:continue
                        if min(local[:,0].min(),local[:,1].min())<2 or local[:,0].max()>w-3 or local[:,1].max()>h-3:continue
                        scale=max(1.,min(3.,metric['radius']/12.));phase=[]
                        for polarity,g in [('bright',native_gray),('dark',255.-native_gray)]:
                            q,e=normal_boundary_quality(local,g,2.,scale);phase.append((q,e,polarity))
                        quality,evidence,polarity=max(phase,key=lambda q:round(q[0],7))
                        if quality<.65 or evidence['medianPeakDistancePx']>1. or evidence['edgeLocalizationSupport']<.75:continue
                        polygon=local+offset;contrast=_native_contrast(polygon,rgb,polarity,narrow=True)
                        if contrast['support']<.75 or contrast['medianContrast']<6. or contrast['rgbAgreement']<2:continue
                        votes=['GB_mean'];agreement=[]
                        for i,name in [(1,'Lab_L'),(2,'R')]:
                            gray=gaussian_filter(native_colors[i],.4)
                            if polarity=='dark':gray=255.-gray
                            cq,ce=normal_boundary_quality(local,gray,2.,scale)
                            if cq>=.65 and ce['edgeLocalizationSupport']>=.75 and ce['medianPeakDistancePx']<=1.5:
                                votes.append(name);agreement.append(dict(field=name,nativeBoundaryNormalQuality=float(cq),nativeBoundaryEvidence=ce))
                        if len(votes)<2:continue
                        output.append(dict(metric,polygon=polygon,normalQuality=quality,normalEvidence=evidence,
                            sourcePolarity=polarity,appearance='bright_body' if polarity=='bright' else 'dark_body',
                            solidFraction=0.,nativeIsoLevel=0.,isoDelta=0.,
                            boundaryMethod='native_multicolor_closed_edge_cycle',nativeRingContrast=contrast,
                            nativeRingColorVotes=votes,nativeRingColorAgreement=agreement,
                            nativeEdgeLinking=dict(sigma=sigma,lowerThreshold=lower,upperThreshold=upper,
                                closeKernelNativePx=gap,sourceComponent=['GB_mean','Lab_L','R'][field_index],
                                zeroAreaBacktrackingOnly=True,requiresReview=True)))
    return output


def _native_hole(detail,level,window,box):
    """A closed native hole inside an observed dark network; window only."""
    fg=(-detail>level).astype(np.uint8)*255
    fg=cv2.morphologyEx(fg,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(3,3)))
    contours,hierarchy=cv2.findContours(fg,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
    best=None;x0,y0,x1,y1=box
    for i,contour in enumerate(contours):
        if hierarchy is None or hierarchy[0,i,3]<0:continue
        q=contour[:,0,:].astype(float)+[x0,y0];m=_shape_metrics(q)
        if m is None or m['radius']<16. or m['aspect']>2.3 or m['solidity']<.84 or m['circularity']<.50:continue
        distance=float(np.linalg.norm(m['point']-window['point']))
        if distance>1.1*window['classSearchRadius']:continue
        if best is None or distance<best['distance']:best=dict(m,polygon=q,distance=distance)
    return best



def _nested_source_falls(inner,outer,gray,rgb,class_radius):
    """Two distinct actual source FALLS, not area growth or an ideal radius.

    Rays intersect BOTH measured native polygons. They only sample photograph
    evidence; their radii never construct or alter the returned geometry.
    """
    inside=Polygon(inner);outside=Polygon(outer);center=np.array([inside.centroid.x,inside.centroid.y])
    coverage=float(inside.intersection(outside).area/max(inside.area,1e-9))
    result=dict(method='two_measured_native_boundaries_original_source_falls',confirmedDistinctOuterBoundary=False,
        markerCoveredFraction=coverage,sourceCoordinates=True,noIdealGeometry=True)
    if coverage<.95 or not outside.contains(Point(center)):return result
    theta=np.arange(96)*2*np.pi/96;unit=np.column_stack([np.cos(theta),np.sin(theta)])
    def actual_radii(p):
        a=np.asarray(p,float)-center;e=np.roll(a,-1,axis=0)-a
        den=unit[:,0,None]*e[None,:,1]-unit[:,1,None]*e[None,:,0]
        good=abs(den)>1e-12;safe=np.where(good,den,1.)
        t=(a[:,0]*e[:,1]-a[:,1]*e[:,0])[None,:]/safe
        fraction=(a[None,:,0]*unit[:,1,None]-a[None,:,1]*unit[:,0,None])/safe
        valid=good&(t>0)&(fraction>=-1e-9)&(fraction<=1+1e-9)
        return np.min(np.where(valid,t,np.inf),axis=1)
    ri,ro=actual_radii(inner),actual_radii(outer);separation=ro-ri
    if not np.isfinite(ri).all() or not np.isfinite(ro).all():return result
    offsets=np.arange(-3.,max(4.,float(separation.max())+3.)+.125,.25)
    positions=center[None,None,:]+unit[:,None,:]*(ri[:,None,None]+offsets[None,:,None])
    values=map_coordinates(gray,[positions[:,:,1],positions[:,:,0]],order=1,mode='nearest')
    gradients=np.gradient(values,.25,axis=1);supported=[];inner_strength=[];outer_strength=[];rgb_support=[]
    for k,distance in enumerate(separation):
        if distance<max(4.,.05*class_radius):supported.append(False);rgb_support.append(False);continue
        first=np.flatnonzero(abs(offsets)<=2.);last=np.flatnonzero(abs(offsets-distance)<=2.)
        i=int(first[np.argmin(gradients[k,first])]);j=int(last[np.argmin(gradients[k,last])])
        di,do=-float(gradients[k,i]),-float(gradients[k,j]);middle=np.flatnonzero((offsets>offsets[i]+1.5)&(offsets<offsets[j]-1.5))
        distinct=bool(len(middle) and gradients[k,middle].max()>-.25*min(di,do))
        ok=bool(di>=1.5 and do>=1.5 and distinct)
        inner_strength.append(di);outer_strength.append(do);supported.append(ok)
        rr=np.array([ri[k]+offsets[i]-2.,ri[k]+offsets[i]+2.,ri[k]+offsets[j]-2.,ri[k]+offsets[j]+2.])
        pp=center+unit[k]*rr[:,None]
        channels=np.stack([map_coordinates(rgb[:,:,c],[pp[:,1],pp[:,0]],order=1,mode='nearest')for c in range(3)],axis=1).astype(float)
        rgb_support.append(bool(np.count_nonzero((channels[0]-channels[1]>4.)&(channels[2]-channels[3]>4.))>=2))
    support=float(np.mean(supported));colors=float(np.mean(np.array(supported)&np.array(rgb_support)))
    result.update(dualFallSupport=support,dualFallRGBSupport=colors,medianMeasuredSeparationPx=float(np.median(separation)),
        medianInnerFall=float(np.median(inner_strength)) if inner_strength else 0.,medianOuterFall=float(np.median(outer_strength)) if outer_strength else 0.,
        confirmedDistinctOuterBoundary=bool(support>=.65 and colors>=.60))
    return result


def _native_closed_marker_bodies(rgb,native_gray,native_colors,window,box):
    """Measure a connected dark body's outside from a native closed interior.

    Internal glare is genuine photograph geometry but is not the body's outside.
    Its measured closed path can initialize a FULL foreground marker, preventing
    a small center disk from classifying that glare as background. The connected
    native dark mask supplies unknown pixels; only its actual exterior supplies
    background markers. Original-color watershed and its computed -1 ridge give
    the proposal. Marker dilation, Canny closing and ridge recovery are recorded;
    neither the marker nor an ideal radius is returned as the outside boundary.
    """
    polarity=window['polarity'];direction=1 if polarity=='bright' else -1
    offset=np.asarray(box[:2]);h,w=native_gray.shape;r=float(window['classSearchRadius'])
    crop=np.ascontiguousarray(rgb[box[1]:box[3],box[0]:box[2]])
    raw=np.clip(np.rint(native_gray),0,255).astype(np.uint8)
    otsu,_=cv2.threshold(raw,0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
    # Fixed original 0..255 intensity coordinates: no local histogram stretch.
    levels=sorted({float(np.clip(round(otsu+d),1,254)) for d in (-16.,-8.,0.,8.)}|
                  {float(np.clip(round(v),1,254)) for v in np.percentile(native_gray,[62.5,87.5] if polarity=='bright' else [12.5,37.5])})
    markers=[]
    def add_marker(local,method):
        m=_shape_metrics(local+offset)
        if m is None or not .40*r<=m['radius']<=1.30*r or m['solidity']<.80 or m['circularity']<.20 or m['aspect']>2.3:return
        if min(local[:,0].min(),local[:,1].min())<2 or local[:,0].max()>w-3 or local[:,1].max()>h-3:return
        if np.linalg.norm(m['point']-window['point'])>1.1*r:return
        q,e=normal_boundary_quality(local,native_gray,2.,max(1.,min(3.,m['radius']/12.)))
        if q<.65 or e['medianPeakDistancePx']>1.5 or e['edgeLocalizationSupport']<.75:return
        color=_native_contrast(local+offset,rgb,'bright',narrow=True)
        if color['support']<.65 or color['medianContrast']<4. or color['rgbAgreement']<2:return
        if any(old['shape'].intersection(m['shape']).area/min(old['area'],m['area'])>.85 for old in markers):return
        markers.append(dict(m,local=local,markerMethod=method,markerNormal=e,markerSignedRGB=color))
    # Actual enclosed holes can be strongly noncircular because of glare. They
    # only initialize a search; final outside geometry retains the strict gates.
    for level in levels:
        fg=cv2.morphologyEx(np.uint8(native_gray*direction>level*direction)*255,cv2.MORPH_OPEN,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(3,3)))
        contours,hierarchy=cv2.findContours(fg,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
        if hierarchy is None:continue
        for i,contour in enumerate(contours):
            if polarity=='dark' and hierarchy[0,i,3]<0:continue
            if polarity=='bright':
                filled=np.zeros((h,w),np.uint8);cv2.drawContours(filled,[contour],0,255,cv2.FILLED)
                if np.count_nonzero((filled>0)&(fg>0))/max(np.count_nonzero(filled),1)<.75:continue
            for local in _native_cycles(contour):add_marker(local,dict(method='native_closed_bright_interior' if polarity=='bright' else 'native_enclosed_intensity_hole',originalGrayLevel=level))
    # A reflected interior need not be a single iso-intensity hole. Only when
    # no measured hole exists, low-frequency native closed edge cycles may
    # initialize a marker. They still require original narrow signed RGB proof.
    if not markers:
        sigma=round(max(2.,min(4.,r*.13)),1)
        for index in (1,0):
            smooth=cv2.GaussianBlur(native_colors[index],(0,0),sigma,borderType=cv2.BORDER_REFLECT_101)
            edges=cv2.Canny(np.clip(np.rint(smooth),0,255).astype(np.uint8),2.,6.)
            closed=cv2.morphologyEx(edges,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(5,5)))
            contours,_=cv2.findContours(closed,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
            for contour in contours:
                for local in _native_cycles(contour):add_marker(local,dict(method='native_closed_edge_interior',
                    sourceComponent=['GB_mean','Lab_L','R'][index],sigma=float(sigma),lowerThreshold=2.,upperThreshold=6.,
                    closeKernelNativePx=5,zeroAreaBacktrackingOnly=True,requiresReview=True))
            if markers:break
    markers.sort(key=lambda q:(np.linalg.norm(q['point']-window['point']),-q['markerNormal']['combinedSupport'],q['point'][1],q['point'][0]))
    signed_gray=native_gray if polarity=='bright' else 255.-native_gray
    outputs=[];image=cv2.GaussianBlur(crop,(0,0),.7,borderType=cv2.BORDER_REFLECT_101)
    for marker in markers[:2]:
        core=np.zeros((h,w),np.uint8);cv2.fillPoly(core,[np.rint(marker['local']).astype(np.int32)],255)
        for sigma in (.4,2.):
            smooth=gaussian_filter(native_gray,sigma)
            for level in levels:
                fg=cv2.morphologyEx(np.uint8(smooth*direction>level*direction)*255,cv2.MORPH_OPEN,
                    cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(3,3)))
                for pad in (0,4):
                    seed=core if pad==0 else cv2.dilate(core,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9)))
                    labels=np.zeros((h,w),np.int32);labels[(fg==0)&(seed==0)]=1
                    labels[[0,-1],:]=1;labels[:,[0,-1]]=1;labels[seed>0]=2
                    labels=cv2.watershed(image,labels)
                    foreground=labels==2
                    # Recover only ACTUALLY COMPUTED watershed ridge pixels
                    # adjacent to this label, never a model/dilated boundary.
                    ridge=(labels==-1)&(cv2.dilate(foreground.astype(np.uint8),np.ones((3,3),np.uint8))>0)
                    contours,_=cv2.findContours(np.uint8(foreground|ridge)*255,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
                    if not contours:continue
                    cycles=_native_cycles(max(contours,key=cv2.contourArea))
                    if not cycles:continue
                    local=max(cycles,key=lambda q:abs(cv2.contourArea(q.astype(np.float32))))
                    m=_shape_metrics(local+offset)
                    if m is None or not .60*r<=m['radius']<=1.65*r or m['solidity']<.84 or m['circularity']<.50 or m['aspect']>2.3:continue
                    if min(local[:,0].min(),local[:,1].min())<2 or local[:,0].max()>w-3 or local[:,1].max()>h-3:continue
                    if np.linalg.norm(m['point']-window['point'])>1.1*r:continue
                    scale=max(1.,min(3.,m['radius']/12.));quality,evidence=normal_boundary_quality(local,signed_gray,2.,scale)
                    # Watershed raster conventions can sit a fraction of a pixel
                    # from the actual ridge peak. Only source-gradient refinement
                    # within .7 native pixels is allowed in this branch.
                    refinement=None
                    if evidence['medianPeakDistancePx']>1.:
                        moved,proof=edge_refine(local,signed_gray,max_shift=.7)
                        if proof.get('accepted'):
                            mm=_shape_metrics(moved+offset)
                            if mm is not None and mm['solidity']>=.84 and mm['circularity']>=.50:
                                q2,e2=normal_boundary_quality(moved,signed_gray,2.,max(1.,min(3.,mm['radius']/12.)))
                                if e2['medianPeakDistancePx']<evidence['medianPeakDistancePx'] and q2>=quality-.05:
                                    local,m,quality,evidence=moved,mm,q2,e2;refinement=proof
                    if quality<.65 or evidence['medianPeakDistancePx']>1. or evidence['edgeLocalizationSupport']<.75:continue
                    contrast=_native_contrast(local+offset,rgb,polarity,narrow=True)
                    if contrast['support']<.70 or contrast['medianContrast']<6. or contrast['rgbAgreement']<2:continue
                    votes=['GB_mean'];cross=[]
                    for index,name in [(1,'Lab_L'),(2,'R')]:
                        color=gaussian_filter(native_colors[index],.4)
                        if polarity=='dark':color=255.-color
                        q,e=normal_boundary_quality(local,color,2.,scale)
                        if q>=.65 and e['medianPeakDistancePx']<=1.5 and e['edgeLocalizationSupport']>=.75:
                            votes.append(name);cross.append(dict(field=name,nativeBoundaryNormalQuality=float(q),nativeBoundaryEvidence=e))
                    if len(votes)<2 or len(_multiple_body_cores(dict(m,polygon=local+offset),r))>1:continue
                    nested=_nested_source_falls(marker['local'],local,native_gray,crop,r) if polarity=='bright' else None
                    if polarity=='bright' and not nested['confirmedDistinctOuterBoundary']:continue
                    outputs.append(dict(m,polygon=local+offset,normalQuality=quality,normalEvidence=evidence,
                        sourcePolarity=polarity,appearance='bright_body' if polarity=='bright' else 'dark_body',solidFraction=1.,nativeIsoLevel=level,isoDelta=0.,
                        boundaryMethod='native_closed_interior_color_watershed',nativeRingContrast=contrast,
                        nativeRingColorVotes=votes,nativeRingColorAgreement=cross,nativeEdgeRefinement=refinement,
                        nativeClosedMarker=dict(markerMethod=marker['markerMethod'],markerNormal=marker['markerNormal'],
                            markerPolygon=(marker['local']+offset).tolist(),nestedOuterBoundaryEvidence=nested,
                            markerSignedRGB=marker['markerSignedRGB'],originalGrayParentLevel=level,parentGaussianSigmaNativePx=sigma,
                            markerPaddingNativePx=pad,computedAdjacentWatershedRidgeOnly=True,requiresReview=True),
                        nativeEdgeLinking=dict(method='measured_closed_interior_watershed',closeKernelNativePx=marker['markerMethod'].get('closeKernelNativePx',0),
                            sourceComponent=marker['markerMethod'].get('sourceComponent','GB_mean'),requiresReview=True)))
    return outputs


def _ring_contrast(poly,rgb):
    p=np.asarray(poly,float);shape=Polygon(p);radius=np.sqrt(shape.area/np.pi)
    d=np.linalg.norm(np.roll(p,-1,axis=0)-p,axis=1);s=np.r_[0,np.cumsum(d)];t=np.arange(96)*s[-1]/96
    raw=np.column_stack([np.interp(t,s,np.r_[p[:,k],p[0,k]]) for k in range(2)])
    guide=gaussian_filter(raw,(1.,0),mode=('wrap','nearest'));tangent=np.roll(guide,-2,axis=0)-np.roll(guide,2,axis=0)
    sign=np.sign(np.sum(raw[:,0]*np.roll(raw[:,1],-1)-raw[:,1]*np.roll(raw[:,0],-1)))
    n=np.column_stack([tangent[:,1],-tangent[:,0]])*sign;n/=np.maximum(np.linalg.norm(n,axis=1)[:,None],1e-9)
    pp=raw[:,None,:]+n[:,None,:]*np.array([-max(4.,.45*radius),-max(1.,.06*radius),max(1.,.06*radius)])[None,:,None]
    samples=np.stack([map_coordinates(rgb[:,:,c],[pp[:,:,1],pp[:,:,0]],order=1,mode='nearest') for c in range(3)],axis=-1).astype(float)
    response=np.minimum(samples[:,0]-samples[:,1],samples[:,2]-samples[:,1]);med=np.median(response,axis=0);gb=response[:,1:].mean(1)
    return dict(support=float(np.mean(gb>4.)),medianContrast=float(np.median(gb)),rgbChannelMedians=med.tolist(),
        rgbAgreement=int(np.count_nonzero(med>4.)),appearanceEvidence='both_original_sides_brighter_than_same_dark_rim')


def _native_outer_ring(details,fields,native_gray,native_colors,rgb,window,box):
    """Measure the outer recovery of a native closed hole, never a circle."""
    outputs=[];offset=np.asarray(box[:2])
    for delta in (0.,.4,.8,1.2,1.6,2.0):
        level=max(.05,fields[0]['thresholds']['dark']+delta)
        hole=_native_hole(details[0],level,window,box)
        if hole is None:continue
        measured=[]
        for extent in (.25,.45):
            candidate,profile=observed_silhouette_candidate(hole['polygon']-offset,hole['point']-offset,native_gray,2.,outward_fraction=extent)
            if candidate is None:continue
            polygon=candidate['polygon']+offset;m=_shape_metrics(polygon)
            if m is None:continue
            quality,evidence=normal_boundary_quality(candidate['polygon'],native_gray,2.,max(1.,min(3.,m['radius']/12.)))
            if evidence['darkRimRecoverySupport']<.75 or evidence['medianPeakDistancePx']>1. or evidence['edgeLocalizationSupport']<.75 or quality<.65:continue
            measured.append((polygon,m,quality,evidence,profile))
        if not measured:continue
        measured.sort(key=lambda q:(-round(q[3]['darkRimRecoverySupport'],7),q[3]['medianPeakDistancePx'],-round(q[2],7)))
        polygon,m,quality,evidence,profile=measured[0]
        contrast=_ring_contrast(polygon,rgb)
        if contrast['support']<.75 or contrast['medianContrast']<6. or contrast['rgbAgreement']<2:continue
        votes=['GB_mean'];cross=[]
        for i,name in [(1,'Lab_L'),(2,'R')]:
            other=_native_hole(details[i],max(.05,fields[i]['thresholds']['dark']+delta),window,box)
            if other is None:continue
            iou=hole['shape'].intersection(other['shape']).area/hole['shape'].union(other['shape']).area
            if iou>=.55:votes.append(name);cross.append(dict(field=name,nativeHoleIoU=float(iou)))
        if len(votes)<2:continue
        outputs.append(dict(m,polygon=polygon,solidFraction=1.,nativeIsoLevel=level,isoDelta=delta,
            normalQuality=quality,normalEvidence=evidence,sourcePolarity='bright',appearance='dark_ring',
            boundaryMethod='native_hole_original_dark_rim_recovery',nativeRingContrast=contrast,
            nativeRingColorVotes=votes,nativeRingColorAgreement=cross,nativeRimProfile=profile))
    return outputs


def _prefer_native_body(a,b):
    """Compare actual boundary roles/evidence, never incidental output order."""
    def original(body):
        proof=body['nativeBoundaryEvidence']
        return float(proof['originalGBNormal'].get('phaseContrastQuality',proof['originalGBNormalQuality'])),proof['originalGBNormal']
    qa,ea=original(a);qb,eb=original(b)
    def rim(body,e):
        measured=body['nativeBoundaryEvidence'].get('actualDarkRimProof',{})
        return max(e.get('darkRimRecoverySupport',0),measured.get('support',0))>=.75 and e.get('medianPeakDistancePx',3)<=1. and e.get('edgeLocalizationSupport',0)>=.75
    ra,rb=rim(a,ea),rim(b,eb)
    def nested(parent,child,qparent,qchild,child_rim):
        marker=parent['provenance'].get('nativeClosedMarker') or {}
        proof=marker.get('nestedOuterBoundaryEvidence') or {}
        child_marker=child['provenance'].get('nativeClosedMarker') or {}
        child_proof=child_marker.get('nestedOuterBoundaryEvidence') or {}
        # An inner->outer proof is about those TWO actual paths. Once child
        # is itself a confirmed measured outer, that same inner proof cannot
        # establish a further child->parent layer. Compare localized evidence
        # normally; never repeatedly upgrade to a larger path by reusing it.
        if child_proof.get('confirmedDistinctOuterBoundary'):return False
        if child_rim or not proof.get('confirmedDistinctOuterBoundary') or qparent<qchild-.05 or parent['classIndex']!=child['classIndex']:return False
        path=marker.get('markerPolygon')
        if not path:return False
        p,c,m=Polygon(parent['polygon']),Polygon(child['polygon']),Polygon(path)
        return bool(p.intersection(c).area/max(c.area,1e-9)>=.95 and m.intersection(c).area/max(min(m.area,c.area),1e-9)>=.80)
    if nested(a,b,qa,qb,rb):return a
    if nested(b,a,qb,qa,ra):return b
    area_a=Polygon(a['polygon']).area;area_b=Polygon(b['polygon']).area
    if ra and not rb and area_a>1.01*area_b and qa>=qb-.02:return a
    if rb and not ra and area_b>1.01*area_a and qb>=qa-.02:return b
    def measured_key(body):
        evidence=body['nativeBoundaryEvidence'];normal=evidence['normal']
        return (bool(evidence['confirmedBoundaryLocalization']),round(float(evidence['normalQuality']),7),
            round(float(body['evidence']),7),round(float(body['support']),7),len(evidence['nativeColorVotes']),
            -round(float(normal['medianPeakDistancePx']),7),-round(float(body['point'][1]),7),-round(float(body['point'][0]),7),body['sourcePolarity'])
    return a if measured_key(a)>=measured_key(b) else b


def _primary_photo_bodies(rgb,standards,p,notify=None,_survey_data=None,_failures=None):
    """Return (actual native photo body observations, source diagnostics).

    No old polygon is an input. Class standards select appropriate observed
    sizes; they never prescribe a center, an ideal circle, or a body boundary.
    Small reference kernels are intentionally unaffected by this macro branch.
    """
    rgb=np.asarray(rgb)
    if rgb.ndim!=3 or rgb.shape[2]!=3 or rgb.dtype!=np.uint8:raise ValueError('Native photo bodies require RGB uint8 photograph pixels')
    classes=[(i,s) for i,s in enumerate(standards) if float(s.get('radius',0))>=16.]
    diagnostic=dict(version=VERSION,sourceOnly=True,sourceCoordinates=True,coarsePolygonsReturned=False,
        finalImageResized=False,accepted=0,rejectionCounts={},reviewWindows=[])
    if not classes:return [],dict(diagnostic,reason='no_macro_class_standard')
    fields,windows,factor=_survey(rgb,classes) if _survey_data is None else _survey_data
    diagnostic.update(surveyScale=float(factor),surveyWindows=len(windows),
        backgroundSigmaSourcePx=float(fields[0]['backgroundSigmaSurveyPx']/factor),rmsSigmaSourcePx=float(fields[0]['rmsSigmaSurveyPx']/factor),
        backgroundField='continuous RGB/Lab Gaussian field; reduced field is interpolated, native photograph is not',
        globalReferenceThresholds={f['name']:f['thresholds'] for f in fields})
    h,w=rgb.shape[:2]
    bodies=[];counts=diagnostic['rejectionCounts'];complete_cells={};cache_cell=max(8.,float(np.median([s['radius'] for _,s in classes])))
    def reject(reason,window,evidence=None):
        counts[reason]=counts.get(reason,0)+1
        if _failures is not None:_failures.append((window,reason))
        if len(diagnostic['reviewWindows'])<256:
            diagnostic['reviewWindows'].append(dict(point=np.asarray(window['point']).tolist(),radius=float(window['radius']),
                sourcePolarity=window['polarity'],reason=reason,evidence=evidence))
    class_radii=np.array([s['radius'] for _,s in classes],float)
    for no,window in enumerate(windows):
        if notify and no%100==0:notify('centers',40,no+1,len(windows))
        # Skip only redundant same-phase searches already INSIDE an actually
        # proven complete outer target. A bright internal glare/core cannot
        # shield a later dark outer-body hypothesis.
        cache_key=np.floor(window['point']/cache_cell).astype(int);reach=max(1,int(np.ceil(1.65*max(s['radius'] for _,s in classes)/cache_cell)))
        covered=False
        for dx in range(-reach,reach+1):
            for dy in range(-reach,reach+1):
                for known,shape in complete_cells.get((cache_key[0]+dx,cache_key[1]+dy),[]):
                    if known['sourcePolarity']!=window['polarity']:continue
                    point=Point(window['point'])
                    if shape.contains(point) and shape.boundary.distance(point)>.15*window['classSearchRadius']:covered=True;break
                if covered:break
            if covered:break
        if covered:
            counts['redundant_same_phase_complete_source_window']=counts.get('redundant_same_phase_complete_source_window',0)+1
            continue
        bound=window['searchBounds'];pad=max(8.,.75*window['radius'],.85*window['classSearchRadius'])
        box=(max(0,int(np.floor(bound[0]-pad))),max(0,int(np.floor(bound[1]-pad))),
             min(w,int(np.ceil(bound[2]+pad))+1),min(h,int(np.ceil(bound[3]+pad))+1))
        if window.get('continuousWindow'):
            half=2.75*window['classSearchRadius'];x,y=window['point']
            box=(max(0,min(box[0],int(np.floor(x-half)))),max(0,min(box[1],int(np.floor(y-half)))),
                 min(w,max(box[2],int(np.ceil(x+half))+1)),min(h,max(box[3],int(np.ceil(y+half))+1)))
        details,native_gray,native_colors=_native_fields(rgb,fields,factor,box)
        signed_gray=native_gray if window['polarity']=='bright' else 255.-native_gray
        candidates=[]
        # Shared normalized iso-levels, not arbitrary per-window min/max or
        # histogram stretching. Selection is by original-photo edge location.
        base=fields[0]['thresholds'][window['polarity']]
        # A real bright body can lie BELOW a global background estimate while
        # still being brighter than its actual local surround. Otsu candidates
        # use the SAME fixed global z-to-gray mapping; no per-window min/max
        # stretching or tile grayscale output is performed.
        direction=1 if window['polarity']=='bright' else -1
        work=np.clip(np.rint(127.+32.*details[0]*direction),0,255).astype(np.uint8)
        local_otsu,_=cv2.threshold(work,0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
        local_level=float((local_otsu-127.)/32.)
        levels=sorted({round(base+d,7) for d in (-.4,0.,.4,.8,1.2,1.6,2.,2.4)}|
                      {round(local_level+d,7) for d in (-.4,-.2,0.,.2,.4)})
        for level in levels:
            delta=level-base
            component=_native_component(details[0],level,window,box)
            if component is None:continue
            ratio=component['radius']/class_radii
            if component['solidity']<.84 or component['circularity']<.50 or not np.any((ratio>=.60)&(ratio<=1.65)):continue
            scale=max(1.,min(3.,component['radius']/12.))
            quality,evidence=normal_boundary_quality(component['polygon']-np.asarray(box[:2]),signed_gray,2.,scale)
            component.update(normalQuality=quality,normalEvidence=evidence,isoDelta=delta)
            candidates.append(component)
        # Direct original-GB local Otsu is an additional native proposal, useful
        # when a broad illumination field leaves both body and surround on the
        # same side of normalized zero. Histogram bins stay original 0..255.
        local_point=window['point']-np.asarray(box[:2]);half=1.75*window['classSearchRadius']
        ax=max(0,int(local_point[0]-half));bx=min(native_gray.shape[1],int(local_point[0]+half)+1)
        ay=max(0,int(local_point[1]-half));by=min(native_gray.shape[0],int(local_point[1]+half)+1)
        raw_level,_=cv2.threshold(np.clip(np.rint(native_gray[ay:by,ax:bx]),0,255).astype(np.uint8),0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
        for delta in (-8.,-4.,0.,4.,8.):
            level=direction*(raw_level+delta)
            component=_native_component(native_gray,level,window,box)
            if component is None:continue
            ratio=component['radius']/class_radii
            if component['solidity']<.84 or component['circularity']<.50 or not np.any((ratio>=.60)&(ratio<=1.65)):continue
            quality,evidence=normal_boundary_quality(component['polygon']-np.asarray(box[:2]),signed_gray,2.,max(1.,min(3.,component['radius']/12.)))
            component.update(normalQuality=quality,normalEvidence=evidence,isoDelta=0.,rawIntensity=True,
                nativeIsoLevel=float(raw_level+delta),boundaryMethod='native_original_GB_local_otsu_contour')
            candidates.append(component)
        if window.get('continuousWindow') or (window['polarity']=='dark' and (window.get('enclosedNetworkWindow') or not candidates)):
            component=_native_watershed(rgb,window,box)
            if component is not None:
                quality,evidence=normal_boundary_quality(component['polygon']-np.asarray(box[:2]),signed_gray,2.,max(1.,min(3.,component['radius']/12.)))
                component.update(normalQuality=quality,normalEvidence=evidence)
                candidates.append(component)
        if window['polarity']=='dark':
            candidates.extend(_native_outer_ring(details,fields,native_gray,native_colors,rgb,window,box))
            candidates.extend(_native_closed_edges(rgb,native_gray,native_colors,window,box))
            # A complete proven outside is already sufficient. Internal bright
            # glare/edge cycles cannot suppress the connected-parent fallback.
            complete=False
            for component in candidates:
                if component.get('sourcePolarity',window['polarity'])!='dark':continue
                ev=component['normalEvidence']
                if component['normalQuality']<.65 or ev['medianPeakDistancePx']>1. or ev['edgeLocalizationSupport']<.75:continue
                if component['radius']<.85*window['classSearchRadius']:continue
                proof=_native_contrast(component['polygon'],rgb,'dark',narrow=True)
                if proof['support']>=.85 and proof['medianContrast']>=6. and proof['rgbAgreement']>=2:
                    complete=True;break
            if not complete:candidates.extend(_native_closed_marker_bodies(rgb,native_gray,native_colors,window,box))
        if window['polarity']=='bright':
            complete=False
            for component in candidates:
                if component.get('sourcePolarity',window['polarity'])!='bright':continue
                ev=component['normalEvidence']
                if component['normalQuality']<.65 or ev['medianPeakDistancePx']>1. or ev['edgeLocalizationSupport']<.75:continue
                rim=_ring_contrast(component['polygon'],rgb)
                if rim['support']>=.75 and rim['medianContrast']>=6. and rim['rgbAgreement']>=2:complete=True;break
            if not complete:candidates.extend(_native_closed_marker_bodies(rgb,native_gray,native_colors,window,box))
        if not candidates:reject('no_closed_native_component',window);continue
        best_native_quality=max(q['normalQuality']for q in candidates)
        def measured_outer_priority(q):
            marker=q.get('nativeClosedMarker') or {};evidence=marker.get('nestedOuterBoundaryEvidence') or {}
            return int(bool(evidence.get('confirmedDistinctOuterBoundary') and q['normalQuality']>=best_native_quality-.05))
        candidates.sort(key=lambda q:(-measured_outer_priority(q),q['normalEvidence']['medianPeakDistancePx'],
            -q['normalEvidence']['edgeLocalizationSupport'],-q['normalQuality'],abs(q['isoDelta'])))
        # A fine iso-level is another real native candidate, not permission
        # to overwrite a valid body by a better-localized invalid fragment.
        seed=candidates[0]
        if seed['normalEvidence']['medianPeakDistancePx']>1. and not seed.get('rawIntensity'):
            for delta in (-.10,-.05,.05,.10):
                component=_native_component(details[0],seed['nativeIsoLevel']+delta,window,box)
                if component is None:continue
                ratio=component['radius']/class_radii
                if component['solidity']<.84 or component['circularity']<.50 or not np.any((ratio>=.60)&(ratio<=1.65)):continue
                q2,e2=normal_boundary_quality(component['polygon']-np.asarray(box[:2]),signed_gray,2.,max(1.,min(3.,component['radius']/12.)))
                component.update(isoDelta=seed['isoDelta']+delta,normalQuality=q2,normalEvidence=e2)
                candidates.append(component)
        candidates.sort(key=lambda q:(-measured_outer_priority(q),q['normalEvidence']['medianPeakDistancePx'],
            -q['normalEvidence']['edgeLocalizationSupport'],-round(q['normalQuality'],7),abs(q['isoDelta'])))
        admitted=False;alternative_rejections=[]
        for chosen in candidates:
            ev=chosen['normalEvidence'];quality=chosen['normalQuality']
            source_polarity=chosen.get('sourcePolarity',window['polarity'])
            signed_gray=native_gray if source_polarity=='bright' else 255.-native_gray
            # A threshold iso-contour need not lie on a soft photograph edge.
            # Refine it only to bounded ACTUAL local gradient peaks, then validate
            # the moved polygon and remeasure edge location. Never lower the gate.
            if ev['medianPeakDistancePx']>1. and ev['edgeLocalizationSupport']>=.75:
                maximum=1.5 if chosen['radius']<48. else 3.
                moved,refinement=edge_refine(chosen['polygon']-np.asarray(box[:2]),signed_gray,max_shift=maximum)
                if refinement.get('accepted'):
                    actual=_shape_metrics(moved+np.asarray(box[:2]))
                    if actual is not None:
                        q2,e2=normal_boundary_quality(moved,signed_gray,2.,max(1.,min(3.,actual['radius']/12.)))
                        if e2['medianPeakDistancePx']<ev['medianPeakDistancePx'] and q2>=quality-.05:
                            chosen.update(actual,polygon=moved+np.asarray(box[:2]),nativeEdgeRefinement=refinement)
                            ev,quality=e2,q2
            confirmed=bool(ev['medianPeakDistancePx']<=1. and ev['edgeLocalizationSupport']>=.75 and quality>=.65)
            possible_review=bool(ev['medianPeakDistancePx']<=2. and ev['edgeLocalizationSupport']>=.90 and quality>=.80)
            if not confirmed and not possible_review:
                alternative_rejections.append(('native_boundary_not_located',window,ev));continue
            contrast=chosen.get('nativeRingContrast') or _native_contrast(chosen['polygon'],rgb,source_polarity)
            if contrast['support']<.70 or contrast['medianContrast']<6. or contrast['rgbAgreement']<2:
                alternative_rejections.append(('native_signed_body_contrast_insufficient',window,contrast));continue
            votes=list(chosen.get('nativeRingColorVotes',['GB_mean']));cross=list(chosen.get('nativeRingColorAgreement',[]))
            for name,detail,field in zip(['Lab_L','R'],details[1:],fields[1:]):
                if name in votes:continue
                other=_native_component(detail,field['thresholds'][window['polarity']]+chosen['isoDelta'],window,box)
                if other is not None:
                    iou=chosen['shape'].intersection(other['shape']).area/chosen['shape'].union(other['shape']).area
                    center_error=float(np.linalg.norm(chosen['point']-other['point']))
                    if iou>=.55 and center_error<=.25*chosen['radius']:
                        votes.append(name);cross.append(dict(field=name,IoU=float(iou),nativeCenterDistancePx=center_error));continue
                # An actual watershed boundary can be corroborated directly in a
                # native color component even when an iso-contour joins a network.
                index=1 if name=='Lab_L' else 2
                color=gaussian_filter(native_colors[index],.4)
                if window['polarity']=='dark':color=255.-color
                cq,ce=normal_boundary_quality(chosen['polygon']-np.asarray(box[:2]),color,2.,max(1.,min(3.,chosen['radius']/12.)))
                if cq>=.65 and ce['edgeLocalizationSupport']>=.75 and ce['medianPeakDistancePx']<=1.5:
                    votes.append(name);cross.append(dict(field=name,nativeBoundaryNormalQuality=float(cq),nativeBoundaryEvidence=ce))
            if len(votes)<2:alternative_rejections.append(('native_color_components_disagree',window));continue
            if not confirmed and (len(votes)<3 or contrast['support']<.85 or chosen['solidity']<.90):
                alternative_rejections.append(('unlocalized_boundary_without_strong_closed_body_extent',window,dict(normal=ev,signedContrast=contrast)));continue
            class_pos=int(np.argmin(abs(np.log(chosen['radius']/class_radii))));ci,s=classes[class_pos]
            ratio=chosen['radius']/s['radius']
            if not .60<=ratio<=1.65:alternative_rejections.append(('native_scale_inconsistent_with_class',window));continue
            peaks=_multiple_body_cores(chosen,float(s['radius']))
            if len(peaks)>1:
                alternative_rejections.append(('multiple_native_body_cores_requires_review',window,dict(nativePeaks=peaks)));continue
            # A noncompact background junction must not become an owner just from
            # high contrast. Preserve the rejected source window as review data.
            if chosen['solidity']<.84 or chosen['circularity']<.50:
                alternative_rejections.append(('noncompact_source_region_requires_review',window));continue
            confidence=float(np.clip(.40*quality+.35*contrast['support']+.25*min(1.,len(votes)/3.),0,1))
            if not confirmed:confidence=min(.70,confidence)
            if source_polarity=='bright':original_quality,original_evidence=quality,ev
            else:original_quality,original_evidence=normal_boundary_quality(chosen['polygon']-np.asarray(box[:2]),native_gray,2.,max(1.,min(3.,chosen['radius']/12.)))
            actual_rim_proof=_ring_contrast(chosen['polygon'],rgb)
            body=dict(point=chosen['point'].copy(),polygon=chosen['polygon'].copy(),radius=float(chosen['radius']),
                classIndex=int(ci),visualClass=s.get('visualClass','unresolved'),classRadius=float(s['radius']),
                sourcePolarity=source_polarity,appearance=chosen.get('appearance','bright_body' if source_polarity=='bright' else 'dark_body'),
                evidence=confidence,support=float(contrast['support']),confidence=confidence,
                nativeBoundaryEvidence=dict(normal=ev,normalQuality=float(quality),signedContrast=contrast,
                    originalGBNormal=original_evidence,originalGBNormalQuality=float(original_quality),
                    actualDarkRimProof=actual_rim_proof,
                    confirmedBoundaryLocalization=confirmed,boundaryLocalizationStatus='confirmed_original_edge' if confirmed else 'measured_body_extent_boundary_uncertain',
                    nativeColorVotes=votes,nativeColorAgreement=cross,solidFraction=float(chosen['solidFraction']),
                    circularity=float(chosen['circularity']),solidity=float(chosen['solidity']),classRadiusRatio=float(ratio)),
                provenance=dict(method=VERSION,boundarySource=chosen.get('boundaryMethod','native_pixel_iso_contour'),centerSource='native_polygon_centroid',
                    nativeWindow=list(box),nativeIsoLevel=float(chosen['nativeIsoLevel']),isoDelta=float(chosen['isoDelta']),
                    nativeEdgeRefinement=chosen.get('nativeEdgeRefinement'),
                    nativeEdgeLinking=chosen.get('nativeEdgeLinking'),
                    nativeClosedMarker=chosen.get('nativeClosedMarker'),
                    coarseUse='search_window_and_continuous_background_field_only',surveyScale=float(factor),
                    originalPhotographPixels=True,noTemplateCircle=True),
                reviewReasons=['native_photo_body_outer_dark_rim_not_yet_adjudicated']+([] if confirmed else ['native_closed_body_boundary_localization_uncertain'])+
                    ([] if not chosen.get('nativeEdgeLinking') else ['native_edge_gap_linking_requires_review']),kind='external')
            bodies.append(body)
            if confirmed and actual_rim_proof['support']>=.75 and .85<=body['radius']/body['classRadius']<=1.65:
                key=tuple(np.floor(body['point']/cache_cell).astype(int))
                complete_cells.setdefault(key,[]).append((body,Polygon(body['polygon'])))
            admitted=True
            break
        if not admitted:
            if alternative_rejections:
                reason,old_window,*proof=alternative_rejections[-1]
                reject(reason,window,proof[0] if proof else None)
            else:reject('no_admissible_native_alternative',window)
        if notify and no%100==0:notify('centers',40,no+1,len(windows))
    # Cross-polarity duplicates are resolved with actual native polygons, not
    # circular radius exclusion that could erase a genuine smaller class.
    bodies.sort(key=lambda q:(q['point'][1],q['point'][0],q['sourcePolarity']))
    accepted=[];cells={};cell=max(8.,float(np.median(class_radii)))
    for body in bodies:
        key=np.floor(body['point']/cell).astype(int);reach=max(1,int(np.ceil(max(.6*body['radius'],1.65*max(class_radii))/cell)))
        near=[old for dx in range(-reach,reach+1) for dy in range(-reach,reach+1) for old in cells.get((key[0]+dx,key[1]+dy),[])]
        shape=Polygon(body['polygon']);duplicate=False
        for old in near:
            other=Polygon(old['polygon']);fraction=shape.intersection(other).area/min(shape.area,other.area)
            near_center=np.linalg.norm(old['point']-body['point'])<=.45*min(old['radius'],body['radius'])
            containing=body if shape.area>=other.area else old
            contained_appearance=(body['classIndex']==old['classIndex'] and fraction>=.95 and
                containing['nativeBoundaryEvidence']['actualDarkRimProof']['support']>=.75 and
                containing['nativeBoundaryEvidence']['confirmedBoundaryLocalization'])
            if not near_center and not contained_appearance:continue
            if fraction>.65:duplicate=True;break
        if duplicate:
            counts['duplicate_native_body']=counts.get('duplicate_native_body',0)+1
            if _prefer_native_body(body,old) is body:
                old_key=tuple(np.floor(old['point']/cell).astype(int))
                cells[old_key]=[item for item in cells[old_key] if item is not old]
                old.clear();old.update(body)
                cells.setdefault(tuple(key),[]).append(old)
            continue
        accepted.append(body);cells.setdefault(tuple(key),[]).append(body)
    accepted.sort(key=lambda q:(q['point'][1],q['point'][0],q['sourcePolarity']))
    diagnostic.update(accepted=len(accepted),reason='native_photo_body_ensemble_completed')
    return accepted,diagnostic


# This text is appended to the private body module by the QA builder.

def _source_trace_metrics(raw):
    """Keep only an independently measured source trace, never repair a hull.

    The center is the contour's actual area moment, not a survey/QA location.
    Valid paths are unchanged. The common helper only separates source cycles.
    """
    raw=np.asarray(raw,np.float64)
    metric=_shape_metrics(raw)
    if metric is not None:return dict(metric,polygon=raw,sourceTraceTopology=None)
    if len(raw)<3:return None
    moment=cv2.moments(raw.astype(np.float32))
    if abs(moment['m00'])<1e-9:return None
    center=np.array([moment['m10']/moment['m00'],moment['m01']/moment['m00']])
    actual_area=abs(float(cv2.contourArea(raw.astype(np.float32))))
    path,evidence=source_trace_component(raw,center,actual_area)
    if path is None:return None
    metric=_shape_metrics(path)
    return None if metric is None else dict(metric,polygon=path,sourceTraceTopology=evidence)


def _source_fg_occupancy(poly,foreground):
    if foreground is None:return None
    q=np.asarray(poly);h,w=foreground.shape
    lo=np.maximum(0,np.floor(q.min(0)).astype(int));hi=np.minimum([w,h],np.ceil(q.max(0)).astype(int)+1)
    if np.any(hi<=lo):return 0.
    mask=np.zeros(tuple((hi-lo)[::-1]),np.uint8)
    cv2.fillPoly(mask,[np.rint(q-lo).astype(np.int32)],1)
    return float(np.count_nonzero((mask>0)&(foreground[lo[1]:hi[1],lo[0]:hi[0]]>0))/max(np.count_nonzero(mask),1))


def _context_body_from_path(path,rgb,colors,gray,box,window,classes,foreground,provenance,marker=None):
    """Actual original-pixel gates also apply AFTER all marker operations."""
    off=np.asarray(box[:2]);metric=_shape_metrics(path+off)
    if metric is None:return None,'invalid_actual_native_path'
    r=float(window['classSearchRadius']);radius=metric['radius']
    ratios=np.array([radius/s['radius'] for _,s in classes]);pos=int(np.argmin(abs(np.log(ratios))))
    ci,standard=classes[pos];margin=float(min(path.min(),gray.shape[1]-1-path[:,0].max(),gray.shape[0]-1-path[:,1].max()))
    if not .60<=ratios[pos]<=1.65 or metric['aspect']>2.3 or metric['solidity']<.84:return None,'class_or_source_extent_inconsistent'
    if np.linalg.norm(metric['point']-window['point'])>1.1*r:return None,'source_window_not_its_observed_body'
    if not metric['shape'].contains(Point(window['point'])):return None,'source_window_outside_actual_component'
    if margin<max(3.,.05*r):return None,'source_frame_cut_path'
    if len(_multiple_body_cores(dict(metric,polygon=path+off),float(standard['radius'])))>1:return None,'multiple_source_body_cores'
    proofs=[]
    for phase,source in [('bright',gray),('dark',255.-gray)]:
        quality,evidence=normal_boundary_quality(path,source,2.,max(1.,min(3.,radius/12.)))
        proofs.append((quality,evidence,phase))
    quality,evidence,phase=max(proofs,key=lambda item:(item[0],-item[1]['medianPeakDistancePx']))
    contrast=_native_contrast(path+off,rgb,phase,narrow=True)
    confirmed=bool(quality>=.65 and evidence['medianPeakDistancePx']<=1. and evidence['edgeLocalizationSupport']>=.75)
    if not confirmed:return None,'actual_source_edge_not_localized'
    if contrast['support']<.70 or contrast['medianContrast']<6. or contrast['rgbAgreement']<2:return None,'actual_source_RGB_edge_insufficient'
    votes=['GB_mean'];cross=[]
    for name,field in zip(['Lab_L','R'],colors[1:]):
        signed=gaussian_filter(field,.4);signed=signed if phase=='bright' else 255.-signed
        cq,ce=normal_boundary_quality(path,signed,2.,max(1.,min(3.,radius/12.)))
        if cq>=.65 and ce['medianPeakDistancePx']<=1.5 and ce['edgeLocalizationSupport']>=.75:
            votes.append(name);cross.append(dict(field=name,nativeBoundaryNormalQuality=float(cq),nativeBoundaryEvidence=ce))
    if len(votes)<2:return None,'actual_source_colour_edges_disagree'
    source_trace=provenance.get('sourceTraceTopology')
    occupancy=_source_fg_occupancy(path+off,foreground)
    if metric['circularity']<.50:
        # An explicitly separate measured-source-trace case. A broken walk is
        # not a physical-body proof: demand independent native RGB + current
        # source-FG occupancy and single-class extent before retaining it.
        if not (source_trace and source_trace.get('applied') and metric['circularity']>=.35 and
                metric['solidity']>=.90 and .65<=ratios[pos]<=1.60 and occupancy is not None and occupancy>=.95 and
                quality>=.80 and evidence['edgeLocalizationSupport']>=.90 and contrast['support']>=.85 and
                contrast['rgbAgreement']==3 and len(votes)==3):
            return None,'noncompact_actual_source_path'
    if phase=='bright':original_quality,original_evidence=quality,evidence
    else:original_quality,original_evidence=normal_boundary_quality(path,gray,2.,max(1.,min(3.,radius/12.)))
    actual_rim=_ring_contrast(path+off,rgb)
    nested=None
    if marker is not None:nested=_nested_source_falls(marker-off,path,gray,np.ascontiguousarray(rgb[box[1]:box[3],box[0]:box[2]]),r)
    marker_info=dict(markerPolygon=None if marker is None else np.asarray(marker).tolist(),nestedOuterBoundaryEvidence=nested,
        sourceOnly=True,partialFrameMarkersAreInitializationOnly=True,neighborContext=provenance)
    confidence=float(np.clip(.4*quality+.35*contrast['support']+.25*len(votes)/3,0,1))
    body=dict(point=metric['point'].copy(),polygon=(path+off).copy(),radius=float(radius),classIndex=int(ci),
        visualClass=standard.get('visualClass','unresolved'),classRadius=float(standard['radius']),sourcePolarity=phase,
        appearance='bright_body' if phase=='bright' else 'dark_body',evidence=confidence,support=contrast['support'],confidence=confidence,
        nativeBoundaryEvidence=dict(normal=evidence,normalQuality=float(quality),signedContrast=contrast,
            originalGBNormal=original_evidence,originalGBNormalQuality=float(original_quality),actualDarkRimProof=actual_rim,
            confirmedBoundaryLocalization=True,boundaryLocalizationStatus='confirmed_original_edge',nativeColorVotes=votes,
            nativeColorAgreement=cross,solidFraction=1.,circularity=metric['circularity'],solidity=metric['solidity'],
            classRadiusRatio=float(ratios[pos]),sourceForegroundOccupancy=occupancy),
        provenance=dict(method=VERSION,boundarySource=provenance['method'],centerSource='native_polygon_centroid',
            nativeWindow=list(box),nativeIsoLevel=float(provenance.get('level',0)),isoDelta=0.,nativeEdgeRefinement=provenance.get('refinement'),
            nativeClosedMarker=marker_info,sourceTraceTopology=source_trace,coarseUse='search_window_and_continuous_background_field_only',
            originalPhotographPixels=True,noTemplateCircle=True),
        reviewReasons=['native_photo_body_outer_dark_rim_not_yet_adjudicated','native_source_context_attachment_requires_review'],kind='external')
    if source_trace and source_trace.get('applied'):body['reviewReasons'].append('source_trace_component_retained_not_outer_rim_proof')
    return body,None


def _source_context_bodies(rgb,fields,factor,window,classes,foreground,notify=None,outer_target=False):
    """Second pass, only source-proven unresolved windows; no ideal geometry.

    Full and frame-partial neighbour markers are recomputed from the current
    photograph. A marker selects pixels only; a source RGB watershed label and
    its actual adjacent -1 ridge supply every returned contour vertex.
    """
    r=float(window['classSearchRadius']);center=np.asarray(window['point']);h,w=rgb.shape[:2]
    ci,standard=min(classes,key=lambda item:abs(item[1]['radius']-r));pitch=float(standard.get('arrayPitch',standard.get('pitch',3.4*r)))
    half=4.5*r;box=(max(0,int(center[0]-half)),max(0,int(center[1]-half)),min(w,int(center[0]+half)+1),min(h,int(center[1]+half)+1))
    off=np.asarray(box[:2]);details,gray,colors=_native_fields(rgb,fields,factor,box)
    patch=np.ascontiguousarray(rgb[box[1]:box[3],box[0]:box[2]])
    yy,xx=np.mgrid[:gray.shape[0],:gray.shape[1]];distance=np.hypot(xx-(center[0]-off[0]),yy-(center[1]-off[1]))
    partial=np.zeros(gray.shape,np.uint8);pool=[];seen=set();simple=[];rejections={}
    def rejected(reason):rejections[reason]=rejections.get(reason,0)+1
    for index,(field,detail) in enumerate(zip(colors,details)):
        raw=gaussian_filter(field,.7);raw_u8=np.clip(np.rint(raw),0,255).astype(np.uint8)
        otsu,_=cv2.threshold(raw_u8,0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
        raw_levels=sorted({float(otsu+d)for d in[-16,-8,0,8,16]}|{float(round(v))for v in np.percentile(raw,[12.5,25,37.5,50,62.5,75,87.5])})
        for phase,direction in [('bright',1),('dark',-1)]:
            work=np.clip(np.rint(127.+32.*detail*direction),0,255).astype(np.uint8)
            local_otsu,_=cv2.threshold(work,0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU);local_level=(local_otsu-127.)/32.
            normalized=sorted({float(fields[index]['thresholds'][phase]+d)for d in[-.4,0,.4,.8,1.2,1.6,2.,2.4]}|
                              {float(local_level+d)for d in[-.4,-.2,0.,.2,.4]})
            levels=[('raw',raw,value)for value in raw_levels]+[('normalized',detail,direction*level)for level in normalized]
            for method,source,level in levels:
                fg=np.uint8(direction*source>direction*level)*255
                # The un-opened source trace is also inspected; no closure,
                # dilation or ideal polygon silently replaces its shape.
                variants=[fg] if method=='raw' else [cv2.morphologyEx(fg,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(3,3)))]
                for measured_fg in variants:
                    contours,_=cv2.findContours(measured_fg,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
                    for contour in contours:
                        bx,by,bw,bh=cv2.boundingRect(contour);touch=min(bx,by)<1 or bx+bw>=gray.shape[1]-1 or by+bh>=gray.shape[0]-1
                        if touch and phase==window['polarity']:
                            source_mask=np.zeros(gray.shape,np.uint8);cv2.drawContours(source_mask,[contour],0,255,cv2.FILLED)
                            actual=(source_mask>0)&(measured_fg>0)&(distance>1.75*r)
                            if np.count_nonzero(actual)>.08*np.pi*r*r:partial[actual]=255
                        # A passing source marker must be .45..1.30 classR;
                        # the broad guard cannot exclude it, including the
                        # common helper's <=1% discarded positive source area.
                        raw_area=abs(float(cv2.contourArea(contour)))
                        if not np.pi*(.40*r)**2<=raw_area<=np.pi*(1.40*r)**2:continue
                        actual=_source_trace_metrics(contour[:,0,:].astype(np.float64)+off)
                        candidates=[] if actual is None else [actual]
                        if actual is None:
                            candidates=[dict(metric,polygon=local+off,sourceTraceTopology=None)for local in _native_cycles(contour)
                                if (metric:=_shape_metrics(local+off))is not None]
                        for metric in candidates:
                            if not .45*r<metric['radius']<1.30*r or metric['solidity']<.88 or metric['aspect']>2.2:continue
                            local=metric['polygon']-off
                            if min(local.min(0))<3 or local[:,0].max()>gray.shape[1]-4 or local[:,1].max()>gray.shape[0]-4:continue
                            is_target=metric['shape'].contains(Point(center)) and np.linalg.norm(metric['point']-center)<.65*r
                            if metric['circularity']<.50 and not (is_target and metric.get('sourceTraceTopology',{} )and metric['sourceTraceTopology'].get('applied')):continue
                            key=(tuple(np.round(metric['point'],1)),round(metric['radius'],1),phase)
                            if key in seen:continue
                            seen.add(key);mask=np.zeros(gray.shape,np.uint8);cv2.fillPoly(mask,[np.rint(local).astype(np.int32)],255)
                            occupancy=np.count_nonzero((mask>0)&(measured_fg>0))/max(np.count_nonzero(mask),1)
                            if occupancy<.85:continue
                            signed=gaussian_filter(field,.4);signed=signed if phase=='bright' else 255.-signed
                            q,e=normal_boundary_quality(local,signed,2.,max(1.,min(3.,metric['radius']/12.)))
                            source_component=metric['polygon'].copy();source_refinement=None
                            if e['medianPeakDistancePx']>1.:
                                moved,info=edge_refine(local,signed,max_shift=1.5 if metric['radius']<48 else 3.)
                                newer=_shape_metrics(moved+off)if info['accepted']else None
                                if newer is not None and newer['solidity']>=.88 and newer['circularity']>=.50:
                                    q2,e2=normal_boundary_quality(moved,signed,2.,max(1.,min(3.,newer['radius']/12.)))
                                    if e2['medianPeakDistancePx']<e['medianPeakDistancePx'] and q2>=q-.05:
                                        trace=metric.get('sourceTraceTopology');metric=dict(newer,polygon=moved+off,sourceTraceTopology=trace);local=moved;q,e=q2,e2
                                        source_refinement=info
                                        mask=np.zeros(gray.shape,np.uint8);cv2.fillPoly(mask,[np.rint(local).astype(np.int32)],255)
                            if q<.65 or e['medianPeakDistancePx']>1.5 or e['edgeLocalizationSupport']<.75:continue
                            color=_native_contrast(local+off,rgb,phase,narrow=True)
                            if color['support']<.70 or color['medianContrast']<6. or color['rgbAgreement']<2:continue
                            item=dict(metric,local=local,mask=mask,phase=phase,quality=q,normal=e,sourceField=['GB','LabL','R'][index],sourceMethod=method,originalLevel=level)
                            pool.append(item)
                            if is_target:
                                body,reason=_context_body_from_path(local,rgb,colors,gray,box,window,classes,foreground,
                                    dict(method='native_closed_source_component',sourceField=item['sourceField'],level=level,
                                        sourceTraceTopology=metric.get('sourceTraceTopology'),originalSourceTraceComponent=source_component.tolist(),
                                        refinement=source_refinement,sourceTraceProofAppliesTo='originalSourceTraceComponent_before_optional_gradient_refinement',
                                        finalBoundaryProof='remeasured_original_RGB_and_normal_edge_localization'))
                                if body is not None:simple.append(body)
                                else:rejected(reason)
    # A localized inner face is not proof that the requested outer boundary
    # was evaluated. Continue the SAME source context only when its actual
    # simple boundary has no measured annulus proof and outer-target is active.
    # Appearance-default and proven outer-rim cases retain the original exit.
    simple_inner=None
    if simple:
        simple_inner=simple[0]
        for body in simple[1:]:simple_inner=_prefer_native_body(body,simple_inner)
        complete_rim=any(body['nativeBoundaryEvidence']['confirmedBoundaryLocalization'] and
            max(body['nativeBoundaryEvidence']['actualDarkRimProof'].get('support',0),
                body['nativeBoundaryEvidence']['originalGBNormal'].get('darkRimRecoverySupport',0))>=.75 for body in simple)
        if not outer_target or complete_rim:
            return simple,dict(nativeContextBox=list(box),method='independent_native_closed_components',sourceMarkers=len(pool),rejections=rejections,watershedRuns=0)
    pool.sort(key=lambda item:(-round(item['quality'],5),item['radius'],item['point'][1],item['point'][0]));unique=[]
    for item in pool:
        if any(np.linalg.norm(item['point']-old['point'])<.5*r and item['shape'].intersection(old['shape']).area/min(item['area'],old['area'])>.7 for old in unique):continue
        unique.append(item)
    near=[item for item in unique if item['shape'].contains(Point(center))and np.linalg.norm(item['point']-center)<.65*r]
    if simple_inner is not None:
        marker=np.asarray(simple_inner['polygon']);core=np.zeros(gray.shape,np.uint8)
        cv2.fillPoly(core,[np.rint(marker-off).astype(np.int32)],255)
        seed_method='actual_proven_simple_body_polygon_interior'
    elif near:
        target=min(near,key=lambda item:np.linalg.norm(item['point']-center));core=target['mask'].copy();marker=target['polygon'];seed_method='actual_closed_native_interior'
    else:
        outer=distance>1.1*r;level=float(np.percentile(gray[outer],20))if np.any(outer)else 0.
        core=np.uint8((distance<.4*r)&(gray>=level+6.))*255;marker=None;seed_method='actual_source_window_central_photo_pixels'
    neighbours=[item for item in unique if max(1.25*r,.60*pitch)<=np.linalg.norm(item['point']-center)<=1.5*pitch]
    diagnostic=dict(nativeContextBox=list(box),sourceMarkers=len(unique),neighborMarkers=len(neighbours),partialFrameSourcePixels=int(np.count_nonzero(partial)),
        centralSourcePixels=int(np.count_nonzero(core)),seedMethod=seed_method,rejections=rejections,watershedRuns=0)
    if np.count_nonzero(core)<5 or not (neighbours or np.any(partial)):return simple,dict(diagnostic,reason='no_independent_source_context_markers')
    parents=[('source_frame_and_actual_neighbors',None)]
    for index,detail in enumerate(details):
        for phase,direction in [('bright',1),('dark',-1)]:
            for delta in[-.4,0.,.4]:
                level=fields[index]['thresholds'][phase]+delta
                parents.append(('native_parent_'+['GB','LabL','R'][index]+'_'+phase+'_'+str(delta),direction*detail>level))
    output=list(simple)
    for method,parent in parents:
        for sigma in[.7,2.]:
            markers=np.zeros(gray.shape,np.int32)
            if parent is not None:markers[~parent]=1
            markers[partial>0]=1;markers[[0,-1],:]=1;markers[:,[0,-1]]=1
            for number,item in enumerate(neighbours,3):markers[item['mask']>0]=number
            markers[core>0]=2;labels=cv2.watershed(cv2.GaussianBlur(patch,(0,0),sigma),markers);diagnostic['watershedRuns']+=1
            fg=labels==2;ridge=(labels==-1)&(cv2.dilate(fg.astype(np.uint8),np.ones((3,3),np.uint8))>0)
            contours,_=cv2.findContours(np.uint8(fg|ridge)*255,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
            if not contours:continue
            cycles=_native_cycles(max(contours,key=cv2.contourArea))
            if not cycles:continue
            local=max(cycles,key=lambda path:abs(cv2.contourArea(path.astype(np.float32))))
            for shift in[0.,.7]:
                path=local;refinement=None
                if shift:
                    path,refinement=edge_refine(local,gray,max_shift=shift)
                    if not refinement['accepted']:continue
                body,reason=_context_body_from_path(path,rgb,colors,gray,box,window,classes,foreground,
                    dict(method='native_source_neighbor_marker_watershed',parent=method,gaussianSigma=sigma,refinement=refinement,
                        computedAdjacentRidgeOnly=True,sourceNeighborMarkers=len(neighbours),partialFrameSourcePixels=diagnostic['partialFrameSourcePixels']),marker)
                if body is not None:
                    if simple_inner is not None:
                        proof=(body['provenance'].get('nativeClosedMarker')or{}).get('nestedOuterBoundaryEvidence')or{}
                        if not proof.get('confirmedDistinctOuterBoundary'):
                            rejected('localized_parent_has_no_distinct_measured_outer_edge');continue
                    output.append(body)
                else:rejected(reason)
    return output,diagnostic


def native_photo_bodies(rgb,standards,p,notify=None,observed_foreground=None):
    """Original source scan, unchanged primary path plus gated source context.

    The source FG is an internal measurement of THIS photograph, never a
    user-supplied completion flag or a previous preprocessed output image.
    """
    rgb=np.asarray(rgb)
    if rgb.ndim!=3 or rgb.shape[2]!=3 or rgb.dtype!=np.uint8:raise ValueError('Native photo bodies require RGB uint8 photograph pixels')
    if observed_foreground is not None:
        observed_foreground=np.asarray(observed_foreground)
        if observed_foreground.shape!=rgb.shape[:2]:raise ValueError('Native context foreground must match the current photograph shape')
    classes=[(i,s)for i,s in enumerate(standards)if float(s.get('radius',0))>=16.]
    proof=dict(VERSION=VERSION,actuallyCompleted=False,sourcePixelSHA256=hashlib.sha256(np.ascontiguousarray(rgb).view(np.uint8)).hexdigest(),
        sourceShape=list(rgb.shape),coveredClasses=[dict(classIndex=int(i),visualClass=s.get('visualClass','unresolved'),radius=float(s['radius']))for i,s in classes],
        contextEvidenceAvailable=observed_foreground is not None,contextForegroundShape=None if observed_foreground is None else list(observed_foreground.shape))
    if not classes:return [],dict(proof,version=VERSION,reason='no_macro_class_standard',accepted=0)
    fields,windows,factor=_survey(rgb,classes);failures=[]
    bodies,diagnostic=_primary_photo_bodies(rgb,standards,p,notify,_survey_data=(fields,windows,factor),_failures=failures)
    diagnostic.update(proof);diagnostic['contextFallback']=dict(available=observed_foreground is not None,triggered=0,accepted=0,rejectedTriggers={},windows=[])
    context=diagnostic['contextFallback']
    if observed_foreground is not None:
        h,w=rgb.shape[:2];done=set()
        original_shapes=[Polygon(body['polygon'])for body in bodies]
        source_tree=STRtree(original_shapes);additional_shapes=[]
        for no,(window,failure_reason)in enumerate(failures):
            if notify and no%100==0:notify('centers',40,no+1,len(failures))
            r=float(window['classSearchRadius']);point=np.asarray(window['point'])
            if float(window['radius'])<.75*r:
                context['rejectedTriggers']['source_window_below_body_scale']=context['rejectedTriggers'].get('source_window_below_body_scale',0)+1;continue
            source_point=Point(point)
            if len(source_tree.query(source_point,predicate='within'))or any(shape.contains(source_point)for shape in additional_shapes):continue
            class_index=min(classes,key=lambda item:abs(float(item[1]['radius'])-r))[0]
            # Failure at a nearby point does not establish failure of this
            # different context. Only bit-identical source-window inputs reuse
            # a completed context computation, with class identity included.
            cache_key=(int(class_index),r,float(window['radius']),tuple(point.tolist()),window['polarity'],tuple(window['searchBounds']))
            if cache_key in done:continue
            x0=max(0,int(point[0]-.4*r));x1=min(w,int(point[0]+.4*r)+1);y0=max(0,int(point[1]-.4*r));y1=min(h,int(point[1]+.4*r)+1)
            yy,xx=np.mgrid[y0:y1,x0:x1];inner=(xx-point[0])**2+(yy-point[1])**2<(.4*r)**2
            fraction=float(np.count_nonzero((observed_foreground[y0:y1,x0:x1]>0)&inner)/max(np.count_nonzero(inner),1))
            if fraction<.85:
                context['rejectedTriggers']['source_foreground_core_not_supported']=context['rejectedTriggers'].get('source_foreground_core_not_supported',0)+1;continue
            candidates,info=_source_context_bodies(rgb,fields,factor,window,classes,observed_foreground,notify,outer_target=p.get('boundaryTarget','outer-visible-including-dark-rim')=='outer-visible-including-dark-rim')
            done.add(cache_key);context['triggered']+=1
            info.update(sourceWindowPoint=point.tolist(),sourceWindowRadius=float(window['radius']),sourceClassRadius=r,
                initialFailureReason=failure_reason,sourceForegroundCoreFraction=fraction,acceptedCandidates=len(candidates))
            # Complete per-window metadata is retained; no silent arbitrary cap.
            context['windows'].append(info)
            if not candidates:continue
            chosen=candidates[0]
            for body in candidates[1:]:chosen=_prefer_native_body(body,chosen)
            shape=Polygon(chosen['polygon'])
            nearby=[original_shapes[int(index)]for index in source_tree.query(shape,predicate='intersects')]+additional_shapes
            overlap=[other for other in nearby if other.intersection(shape).area/min(other.area,shape.area)>.65]
            if overlap:
                # Context is a fallback, never authority to swallow an already
                # supported neighbour or replace it merely by a larger area.
                context['rejectedTriggers']['new_context_overlaps_existing_source_body']=context['rejectedTriggers'].get('new_context_overlaps_existing_source_body',0)+1;continue
            bodies.append(chosen);additional_shapes.append(shape);context['accepted']+=1
    bodies.sort(key=lambda body:(body['point'][1],body['point'][0],body['sourcePolarity']))
    diagnostic.update(accepted=len(bodies),actuallyCompleted=True,reason='native_photo_body_primary_and_source_context_completed')
    return bodies,diagnostic


def original_source_core_consensus(c,photograph,gray,frozen_centers):
    """One freshly measured appearance guide, never another physical owner.

    The native source channels nominate closed first-fall paths. Consensus
    chooses an actual path; it never averages vertices or rewards small area.
    Nothing in a previous model can attest this source measurement.
    """
    center=np.asarray(c['seed'],float);radius=float(c.get('classRadius',0.))
    diagnostic=dict(method='current-original-source-three-channel-first-fall',accepted=False,
        geometryIsAppearanceGuideOnly=True,createsOwner=False,centerUnchanged=True,sourcePixelsUnchanged=True)
    if (radius<16. or c.get('seedSource')!='native_photo_body' or c.get('kind','external')!='external' or
        c.get('recoverySourceComponent')):return None,dict(diagnostic,reason='not_native_macro_appearance_reference')
    observed=c.get('observedBoundaryPolygon',c.get('polygon'));source_shape=Polygon(observed)if observed is not None and len(observed)>=3 else None
    if source_shape is None or not source_shape.is_valid or not source_shape.contains(Point(center)):
        return None,dict(diagnostic,reason='no_strictly_owned_measured_source')
    h,w=gray.shape;half=2.*radius
    box=(max(0,int(center[0]-half)),max(0,int(center[1]-half)),min(w,int(center[0]+half)+1),min(h,int(center[1]+half)+1))
    x0,y0,x1,y1=box;offset=np.asarray(box[:2]);patch=np.asarray(photograph)[y0:y1,x0:x1]
    lab=cv2.cvtColor(patch,cv2.COLOR_RGB2LAB)
    fields=[('GB',gray[y0:y1,x0:x1]),('R',gaussian_filter(patch[:,:,0].astype(float),.4)),('Lab_L',gaussian_filter(lab[:,:,0].astype(float),.4))]
    footprint=np.zeros(patch.shape[:2],np.uint8);cv2.fillPoly(footprint,[np.rint(np.asarray(observed)-offset).astype(np.int32)],255)
    centers=np.asarray(frozen_centers,float).reshape(-1,2)
    distance=np.linalg.norm(centers-center,axis=1);nearby=centers[(distance>1e-8)&(distance<3.3*radius)]
    found=[];seen=set();noise=max(2.,float(c.get('noiseEstimate',2.)))
    for field_name,field in fields:
        source=np.clip(np.rint(field),0,255).astype(np.uint8);levels=[]
        for scope,values in [('native_window',source),('measured_source_footprint',source[footprint>0])]:
            if not values.size:continue
            otsu,_=cv2.threshold(values,0,255,cv2.THRESH_OTSU|cv2.THRESH_BINARY)
            levels.extend((scope,float(otsu+delta))for delta in (-8.,-4.,0.,4.,8.))
        for scope,level in levels:
            binary=np.uint8(field>level)*255;paths,_=cv2.findContours(binary,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
            for path in paths:
                q=path.reshape(-1,2).astype(float)+offset
                if len(q)<3:continue
                shape=Polygon(q)
                if not shape.is_valid or not shape.contains(Point(center)):continue
                measured_radius=float(np.sqrt(shape.area/np.pi))
                # This is an INNER appearance reference of an already measured
                # macro owner, not a new macro class or minimum-size override.
                if not .60*radius<=measured_radius<=1.65*radius:continue
                if q[:,0].min()<=x0 or q[:,0].max()>=x1-1 or q[:,1].min()<=y0 or q[:,1].max()>=y1-1:continue
                if any(shape.contains(Point(point))for point in nearby):continue
                variants=[('original_pixel_trace',q)]
                refined,refinement=edge_refine(q-offset,gray[y0:y1,x0:x1],max_shift=1.5)
                if refinement.get('accepted'):variants.append(('original_photo_edge_refinement',refined+offset))
                for method,actual in variants:
                    key=(field_name,actual.tobytes())
                    if key in seen:continue
                    seen.add(key);actual_shape=Polygon(actual)
                    if not actual_shape.is_valid or not actual_shape.contains(Point(center)):continue
                    actual_radius=float(np.sqrt(actual_shape.area/np.pi))
                    quality,evidence=normal_boundary_quality(actual,gray,noise,max(1.,min(3.,actual_radius/12.)))
                    contrast=_native_contrast(actual,photograph,'bright',narrow=True)
                    if (quality<.65 or evidence['brightDropSupport']<.75 or evidence['medianPeakDistancePx']>1. or evidence['edgeLocalizationSupport']<.75 or
                        contrast['support']<.70 or contrast['medianContrast']<6. or contrast['rgbAgreement']<2):continue
                    nominal=np.zeros(patch.shape[:2],np.uint8);cv2.fillPoly(nominal,[np.rint(actual-offset).astype(np.int32)],1)
                    found.append(dict(field=field_name,scope=scope,level=level,method=method,polygon=actual.copy(),
                        shape=actual_shape,mask=nominal>0,quality=quality,normal=evidence,RGBFirstFall=contrast))
    for i,candidate in enumerate(found):
        group=[i];ious=[1.]
        for name,_ in fields:
            if name==candidate['field']:continue
            options=[]
            for j,other in enumerate(found):
                if other['field']!=name:continue
                # Pixel-mask IoU is NOMINATION ONLY. The selected original
                # subpixel contour and all final geometry remain unchanged.
                intersection=int(np.count_nonzero(candidate['mask']&other['mask']));union=int(np.count_nonzero(candidate['mask']|other['mask']))
                iou=intersection/max(union,1)
                if iou>=.80 and candidate['shape'].centroid.distance(other['shape'].centroid)<=.15*radius:options.append((iou,j))
            if options:
                iou,j=max(options);group.append(j);ious.append(iou)
        members=[found[j]for j in group]
        candidate.update(consensusFields=[q['field']for q in members],consensusMinimumQuality=min(q['quality']for q in members),
            consensusMaximumPeak=max(q['normal']['medianPeakDistancePx']for q in members),consensusMinimumIoU=min(ious),consensusMeanIoU=float(np.mean(ious)))
    eligible=[q for q in found if len(q['consensusFields'])>=2]
    eligible.sort(key=lambda q:(-len(q['consensusFields']),-q['consensusMinimumQuality'],q['consensusMaximumPeak'],
        -q['consensusMinimumIoU'],-q['consensusMeanIoU'],q['normal']['medianPeakDistancePx']))
    diagnostic.update(measuredCandidates=len(found),sourceWindow=list(box),consensusIsNominationOnly=True)
    if not eligible:return None,dict(diagnostic,reason='no_cross_channel_source_core_consensus')
    selected=eligible[0]
    diagnostic.update(accepted=True,reason='one_actual_current_source_contour_selected',
        **{k:selected[k]for k in ('field','scope','level','method','quality','normal','RGBFirstFall','consensusFields','consensusMinimumQuality','consensusMaximumPeak','consensusMinimumIoU')})
    return selected['polygon'].copy(),diagnostic
