'use strict';
(function(root){
 function create({roi,sourceDimensions,defaults}){
  if(!sourceDimensions?.every(v=>Number.isInteger(v)&&v>=16)||!roi||roi.length!==4)throw Error('Import an original image first');
  const d=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
  const even=v=>{const low=Math.floor(v);return v-low===.5?low+(low%2):Math.round(v)};
  const w=even(Math.max(d(roi[0],roi[1]),d(roi[2],roi[3])))+1,h=even(Math.max(d(roi[0],roi[3]),d(roi[1],roi[2])))+1;
  if(![w,h].every(Number.isFinite)||Math.min(w,h)<16)throw Error('The selected image region is too small');
  let scale=Math.min(1,2047/Math.max(w-1,h-1),Math.sqrt(2000000/(w*h)));
  const size=s=>[Math.floor((w-1)*s)+1,Math.floor((h-1)*s)+1];
  if(size(scale).reduce((a,b)=>a*b)>2000000){let low=0,high=scale;for(let i=0;i<48;i++){const mid=(low+high)/2;if(size(mid).reduce((a,b)=>a*b)<=2000000)low=mid;else high=mid}scale=low}
  if(Math.min((w-1)*scale+1,(h-1)*scale+1)<16){if(w*h<=2000000&&Math.max(w,h)<=8192)scale=1;else throw Error('The selected image region is too elongated')}
  const width=Math.floor((w-1)*scale)+1,height=Math.floor((h-1)*scale)+1,reduced=scale<.999999;
  const parameters={...defaults,autoScale:true,diagnostics:false,maxRefinementRounds:1,featurePitch:0,
   polarity:'bright',thresholdMode:'otsu',morphology:'none',invert:false,analysisRasterScale:width*height<=500000?2:1,
   outputWidth:reduced?width:0,outputHeight:reduced?height:0};
  return {parameters,width,height,reduced,sourceDimensions:sourceDimensions.slice(),roiPreserved:true,maximumPixels:2000000};
 }
 const api=Object.freeze({create});root.ImprintQuickPlan=api;if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(globalThis);
