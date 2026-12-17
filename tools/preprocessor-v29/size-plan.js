'use strict';
// Preflight only. Python remains the authority for perspective/image processing.
// No source pixels, ROI coordinates, or input parameters are mutated here.
const RectifiedSizePlan=(()=>{
  const even=value=>{const floor=Math.floor(value),fraction=value-floor;return fraction===.5?floor+(floor%2):Math.round(value)};
  function dimensions(corners,width=0,height=0,analysisScale=2){
    if(corners.length!==4||corners.some(p=>p.length!==2||p.some(v=>!Number.isFinite(v))))return {error:'needCorners'};
    if(![width,height].every(v=>Number.isInteger(v)&&v>=0))return {error:'sizeInvalid'};
    if((width===0)!==(height===0))return {error:'sizePairRequired'};
    if(!Number.isInteger(analysisScale)||analysisScale<1||analysisScale>4)return {error:'analysisScaleInvalid'};
    const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
    const w=width||even(Math.max(distance(corners[0],corners[1]),distance(corners[2],corners[3])))+1;
    const h=height||even(Math.max(distance(corners[0],corners[3]),distance(corners[1],corners[2])))+1;
    let error=null;
    const pixels=w*h,analysisWidth=w*analysisScale,analysisHeight=h*analysisScale,analysisPixels=pixels*analysisScale*analysisScale;
    const maximumAnalysisScale=Math.min(4,Math.floor(Math.sqrt(64000000/pixels)));
    if(Math.min(w,h)<16)error='sizeTooSmall';else if(Math.max(w,h)>8192)error='sizeSideExceeded';else if(pixels>16000000)error='sizeExceeded';else if(analysisPixels>64000000)error='analysisSizeExceeded';
    let scale=Math.min(1,2047/Math.max(w-1,h-1));
    const recommendation=factor=>[even((w-1)*factor)+1,even((h-1)*factor)+1];
    const allowedPixels=Math.min(16000000,Math.floor(64000000/(analysisScale*analysisScale)));
    let [recommendedWidth,recommendedHeight]=recommendation(scale);
    // The optional recommendation must also fit the CURRENT raster scale.
    // For example, a 4x square needs <=2000x2000, not 2048x2048.
    if(recommendedWidth*recommendedHeight>allowedPixels){
      let low=0,high=scale;
      for(let i=0;i<48;i++){const mid=(low+high)/2,[rw,rh]=recommendation(mid);if(rw*rh<=allowedPixels)low=mid;else high=mid}
      scale=low;[recommendedWidth,recommendedHeight]=recommendation(scale);
    }
    return {width:w,height:h,pixels:w*h,mp:(w*h/1e6).toFixed(3),error,recommendedWidth,recommendedHeight,
      analysisScale,analysisWidth,analysisHeight,analysisPixels,analysisMP:(analysisPixels/1e6).toFixed(3),minimumRasterMB:(analysisPixels*5/1e6).toFixed(1),maximumAnalysisScale,
      errorParams:error==='analysisSizeExceeded'?{width:analysisWidth,height:analysisHeight,pixels:analysisPixels,scale:analysisScale,maximumScale:maximumAnalysisScale}:null,
      largeImage:pixels>12000000,canRecommend:Math.min(recommendedWidth,recommendedHeight)>=16&&scale<1,automatic:width===0};
  }
  return Object.freeze({dimensions});
})();
