/* Individual measured-candidate review. No response writes a site status or geometry. */
(()=>{
'use strict';
const base=new URL('.',document.currentScript.src),sessions=new Map(),models=new Map(),grids=new WeakMap();
const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
const med=x=>{const s=x.slice().sort((a,b)=>a-b);return (s[s.length>>1]+s[(s.length-1)>>1])*.5};
const med2=x=>[med(x.map(t=>t[0])),med(x.map(t=>t[1]))];
const norm=p=>Math.hypot(p[0],p[1]);
function candidates(result){
 if(grids.has(result))return grids.get(result);
 const points=[];
 for(const s of result.sites||[]){
  if(!s.observed||!(s.area>0)||!['NORMAL','ABNORMAL'].includes(s.status))continue;
  points.push({site:s,p:s.observed,r:Math.sqrt(s.area/Math.PI)})
 }
 // Translation estimates use other measured centres only. Sample the board uniformly
 // on very large panels to keep a point selection bounded.
 const radii=points.map(a=>a.r).sort((a,b)=>a-b),n=radii.length;
 if(n<14)return null;
 let lo=radii[Math.floor(.2*(n-1))],hi=radii[Math.round(.8*(n-1))];
 for(let k=0;k<6;k++){
  const low=radii.filter(x=>x<(lo+hi)/2),high=radii.slice(low.length);
  if(Math.min(low.length,high.length)<.15*n)return null;
  lo=med(low);hi=med(high)
 }
 if(hi-lo<Math.max(1,.19*hi))return null;
 const refs=[hi,lo],votes=new Map(),delta=[],step=Math.ceil(n/512),bucketSize=Math.max(16,8*hi),buckets=new Map();
 function bucket(p){return [Math.floor(p[0]/bucketSize),Math.floor(p[1]/bucketSize)]}
 for(let a of points){let id=bucket(a.p).join(',');if(!buckets.has(id))buckets.set(id,[]);buckets.get(id).push(a)}
 function nearby(p,range){const [ix,iy]=bucket(p),out=[];
  for(let i=-range;i<=range;i++)for(let j=-range;j<=range;j++){const items=buckets.get([ix+i,iy+j].join(','));if(items)out.push(...items)}return out}
 for(let i=0;i<n;i+=step){
  const a=points[i],all=n<512?points:nearby(a.p,2);
  const peers=all.map(b=>[distance(a.p,b.p),b]).sort((x,y)=>x[0]-y[0]).slice(1,14);
  for(const [,b] of peers){const d=[b.p[0]-a.p[0],b.p[1]-a.p[1]];delta.push(d);if(Math.abs(b.r-a.r)>=1.1)continue;
   const id=d.map(u=>Math.round(u/2)).join(',');votes.set(id,(votes.get(id)||0)+1)}
 }
 const vec=[];
 for(const [key,k] of [...votes].sort((a,b)=>b[1]-a[1]).slice(0,10)){
  const v=key.split(',').map(x=>2*Number(x));
  if(k<Math.max(4,.12*Math.ceil(n/step))||norm(v)<=6)continue;
  const keep=delta.filter(d=>distance(v,d)<1.5);if(keep.length)vec.push(med2(keep))
 }
 const g={refs,vec,nearby};grids.set(result,g);return g
}
function crop(canvas,site){
 const p=site.observed,r=Math.sqrt(site.area/Math.PI);
 const lo=p.map(x=>Math.floor(x-2.5*r)),hi=p.map(x=>Math.ceil(x+2.5*r));
 const n=Math.max(hi[0]-lo[0],hi[1]-lo[1]);
 if(!(n>0&&n<=4096))throw Error('CROP_SIZE');
 const [x0,y0]=lo.map((x,i)=>Math.floor((x+hi[i]-n)*.5));
 const c=document.createElement('canvas');c.width=c.height=n;
 const ctx=c.getContext('2d',{willReadFrequently:true});ctx.fillStyle='white';ctx.fillRect(0,0,n,n);ctx.drawImage(canvas,-x0,-y0);
 const rgba=ctx.getImageData(0,0,n,n).data;
 const rgb=new Float32Array(3*96*96);let sum=0,sq=0;
 // Separable bilinear interpolation, rounding after each axis as in the Python reference.
 function weights(x){
  const at=(x+.5)*n/96-.5,start=Math.max(0,Math.floor(at)),end=Math.min(n-1,start+1);
  return [start,end,Math.max(0,at-start)]
 }
 const table=Array.from({length:96},(_,i)=>weights(i));
 for(let y=0;y<96;y++){const [a,b,f]=table[y];
  for(let x=0;x<96;x++){const [i,j,g]=table[x];
   for(let k=0;k<3;k++){
    const u=Math.round(rgba[(a*n+i)*4+k]*(1-g)+rgba[(a*n+j)*4+k]*g);
    const v=Math.round(rgba[(b*n+i)*4+k]*(1-g)+rgba[(b*n+j)*4+k]*g);
    const value=Math.round(u*(1-f)+v*f);rgb[k*9216+y*96+x]=value/255;sum+=value;sq+=value*value
   }
  }
 }
 return {p,r,n,x0,y0,rgb,sd:Math.sqrt(Math.max(0,sq/rgb.length-(sum/rgb.length)**2))}
}
function prior(c,site,grid,x){
 if(!grid||c.sd<=9)return false;
 let enabled=false;
 const {refs,vec,nearby}=grid;
 for(let role=0;role<2;role++){
  const votes=[];
  for(const v of vec){
   const dest=[c.p[0]+v[0],c.p[1]+v[1]];
   let min=Math.max(3,c.r),best;
   for(const q of nearby(dest,1)){let d=distance(dest,q.p);if(d<min){min=d;best=q}}
   if(best&&best.site!==site&&Math.abs(best.r-refs[role])<.95)votes.push([best.p[0]-v[0],best.p[1]-v[1]])
  }
  if(votes.length<2)continue;
  enabled=true;const mu=med2(votes),scale=96/c.n,sigma=(1.4+med(votes.map(p=>distance(p,mu))))*scale;
  const u=(mu[0]-c.x0+.5)*scale-.5,v=(mu[1]-c.y0+.5)*scale-.5;
  for(let j=0;j<96;j++)for(let i=0;i<96;i++)x[(role+3)*9216+j*96+i]=Math.min(1,votes.length/4)*Math.exp(-((i-u)**2+(j-v)**2)/(2*sigma*sigma))
 }
 return enabled
}
async function model(mode){
 const dir=new URL('../vendor/onnxruntime/',base);ort.env.wasm.numThreads=1;ort.env.wasm.wasmPaths=dir.href;
 const response=await fetch(new URL(mode+'.json',base),{cache:'no-store'});if(!response.ok)throw Error('MANIFEST');
 const manifest=await response.json();
 if(manifest.mode!==mode||manifest.conv_count!==9)throw Error('MODEL_CONTRACT');
 const url=new URL(mode+'.onnx',base),res=await fetch(url,{cache:'no-store'});if(!res.ok)throw Error('MODEL');
 const buf=await res.arrayBuffer();
 const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',buf)),x=>x.toString(16).padStart(2,'0')).join('');
 if(hash!==manifest.onnx_sha256)throw Error('SHA256');
 const session=await ort.InferenceSession.create(buf,{executionProviders:['wasm']});
 return {session,hash}
}
window.ImprintPrior29=Object.freeze({candidates,crop,prior});
window.cnn28Review=async(canvas,result,mode,site)=>{
 if(!['D0','D1'].includes(mode))throw Error('MODE');
 if(!site?.observed||!['NORMAL','ABNORMAL'].includes(site.status)||!(site.area>0)||!Array.isArray(site.contour)||site.contour.length<3)throw Error('NO_MEASURED_BOUNDARY');
 if(result.shape&&(result.shape[0]!==canvas.height||result.shape[1]!==canvas.width))throw Error('SOURCE_SHAPE');
 const c=crop(canvas,site),ch=mode==='D0'?3:5,x=new Float32Array(ch*9216);x.set(c.rgb);
 const used=mode==='D1'&&prior(c,site,candidates(result),x);
 if(!sessions.has(mode))sessions.set(mode,model(mode).catch(e=>{sessions.delete(mode);throw e}));
 const {session,hash}=await sessions.get(mode);
 const input=new ort.Tensor('float32',x,[1,ch,96,96]);let y;
 try{y=(await session.run({input})).role;
  const logits=Array.from(y.data);
  if(logits.length!==2||!logits.every(Number.isFinite))throw Error('INVALID_LOGITS');
  return {role:logits[0]>logits[1]?'Jet':'Drain',logits,mode,sha256:hash,priorUsed:used,reason:mode==='D0'?'RGB':used?'SIZE_ORDER':'PRIOR_DISABLED'}
 }finally{input.dispose?.();y?.dispose?.()}
};
})();
