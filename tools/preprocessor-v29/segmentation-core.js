'use strict';
/* Pure numeric operations. Probabilities are proposals, never measurement truth. */
(function (root) {
 const HEADS = ['center', 'foreground', 'boundary'];
 const MAX_PIXELS = 8388608;
 function assert(ok, message) { if (!ok) throw Error(message); }
 function validateManifest(m) {
  assert(m && m.schema_version === 'imprint-segmentation-review-v1', 'Unsupported segmentation manifest');
  assert(m.architecture === 'imprint-unet-b24-d3-v1', 'Unsupported segmentation architecture');
  assert(Number.isInteger(m.trained_steps) && m.trained_steps > 0, 'A trained checkpoint is required');
  assert(['verified_supervision','pseudo_diagnostic','mixed_sources_diagnostic'].includes(m.training_policy), 'Unknown training provenance');
  assert(typeof m.training_scope === 'string' && m.training_scope.length > 0 && !/synthetic_contract_only|random|untrained/i.test(m.training_scope), 'Test or untrained weights are not accepted');
  assert(m.test_only === false && m.diagnostic_only === true && m.auto_accept_geometry === false, 'The model must be a diagnostic candidate');
  assert(m.input_name === 'rgb' && m.input_normalization === 'uint8_rgb_div255' && m.input_layout === 'NCHW', 'Input contract mismatch');
  const t = m.tile_size;
  assert(Number.isInteger(t) && t >= 64 && t <= 512 && t % 8 === 0 && JSON.stringify(m.input_shape) === JSON.stringify([1,3,t,t]), 'Invalid fixed tile shape');
  assert(Number.isInteger(m.overlap) && m.overlap >= 8 && m.overlap < t, 'Invalid tile overlap');
  assert(JSON.stringify(m.heads) === JSON.stringify(HEADS), 'Head order mismatch');
  assert(HEADS.every(h => m.outputs?.[h] === 'prob_' + h), 'Output names mismatch');
  assert(m.output_transform === 'sigmoid_in_graph' && m.output_shape?.join(',') === [1,1,t,t].join(','), 'Expected per-pixel probabilities');
  assert(['outer_visible_including_dark_ring','unverified_or_mixed'].includes(m.boundary_definition), 'Boundary definition is required');
  assert(m.probabilities_calibrated === false && m.independent_accuracy === null, 'This workbench requires an explicitly diagnostic model');
  assert(typeof m.weights === 'string' && /^[A-Za-z0-9_.-]+\.onnx$/.test(m.weights), 'Invalid weights filename');
  assert(/^[a-f0-9]{64}$/.test(m.onnx_sha256) && /^[a-f0-9]{64}$/.test(m.checkpoint_sha256), 'Missing weight hashes');
  assert(Number.isInteger(m.onnx_bytes) && m.onnx_bytes > 0 && m.onnx_bytes <= 134217728, 'Unexpected model size');
  assert(m.parity?.passed === true && Number.isFinite(m.parity.max_abs) && m.parity.max_abs <= 2e-4, 'A native ONNX parity check is required');
  return m;
 }
 function starts(length, tile, overlap) {
  assert(Number.isInteger(length) && length > 0, 'Invalid image dimension');
  assert(Number.isInteger(tile) && tile > 0 && Number.isInteger(overlap) && overlap >= 0 && overlap < tile, 'Invalid tiling');
  if (length <= tile) return [0];
  const out = [], step = tile - overlap;
  for (let p=0; p < length-tile; p+=step) out.push(p);
  if (out.at(-1) !== length-tile) out.push(length-tile);
  return out;
 }
 function reflected(i,n) {
  if (n===1) return 0;
  const period=2*n-2, p=((i%period)+period)%period;
  return p<n ? p : period-p;
 }
 function tileRGB(rgb,width,height,x,y,size) {
  assert(rgb.length===width*height*3, 'RGB byte count mismatch');
  const out=new Float32Array(3*size*size), plane=size*size;
  for(let yy=0;yy<size;yy++) for(let xx=0;xx<size;xx++) {
   const edge=Math.min(width,height)===1, sy=edge?Math.min(height-1,y+yy):reflected(y+yy,height), sx=edge?Math.min(width-1,x+xx):reflected(x+xx,width);
   const src=(sy*width+sx)*3, dst=yy*size+xx;
   for(let c=0;c<3;c++) out[c*plane+dst]=rgb[src+c]/255;
  }
  return out;
 }
 function blendWeights(size) {
  const v=Float32Array.from({length:size},(_,i)=>Math.max(.02,size===1?1:(.5-.5*Math.cos(2*Math.PI*i/(size-1)))));
  const out=new Float32Array(size*size);
  for(let y=0;y<size;y++)for(let x=0;x<size;x++)out[y*size+x]=v[y]*v[x];
  return out;
 }
 function accumulate(sums,weightSum,probabilities,width,height,x,y,size,weights) {
  assert(sums.length===3 && probabilities.length===3, 'Three probability heads required');
  for(let yy=0;yy<size && y+yy<height;yy++)for(let xx=0;xx<size && x+xx<width;xx++) {
   const a=yy*size+xx, b=(y+yy)*width+x+xx, w=weights[a];
   weightSum[b]+=w;
   for(let h=0;h<3;h++) {
    const value=probabilities[h][a];
    assert(Number.isFinite(value) && value>=-1e-5 && value<=1.00001, 'Nonfinite or out-of-range probability');
    sums[h][b]+=Math.max(0,Math.min(1,value))*w;
   }
  }
 }
 function finish(sums,weightSum) {
  for(let i=0;i<weightSum.length;i++) {
   assert(weightSum[i]>0, 'Uncovered tile seam');
   for(const a of sums)a[i]/=weightSum[i];
  }
  return sums;
 }
 class MinHeap {
  constructor(){this.a=[]}
  push(cost,index,label){const a=this.a;let i=a.length;const v={cost,index,label};a.push(v);while(i>0){const p=(i-1)>>1;if(a[p].cost<cost||(a[p].cost===cost&&a[p].index<=index))break;a[i]=a[p];i=p}a[i]=v}
  pop(){const a=this.a,v=a[0],last=a.pop();if(a.length){let i=0;while(true){let j=2*i+1;if(j>=a.length)break;if(j+1<a.length&&(a[j+1].cost<a[j].cost||(a[j+1].cost===a[j].cost&&a[j+1].index<a[j].index)))j++;if(a[j].cost>last.cost||(a[j].cost===last.cost&&a[j].index>=last.index))break;a[i]=a[j];i=j}a[i]=last}return v}
  get length(){return this.a.length}
 }
 function candidates(maps,width,height,options={}) {
  const [center,foreground,boundary]=maps, n=width*height;
  assert(Number.isInteger(width)&&width>0&&Number.isInteger(height)&&height>0&&n<=MAX_PIXELS&&maps.every(a=>a.length===n), 'Invalid image/probability size');
  const opt={centerThreshold:.4,foregroundThreshold:.5,minDistance:4,minPixels:4,boundaryWeight:.6,...options};
  assert([opt.centerThreshold,opt.foregroundThreshold].every(x=>Number.isFinite(x)&&x>=0&&x<=1), 'Invalid thresholds');
  assert(Number.isInteger(opt.minDistance)&&opt.minDistance>=1&&opt.minDistance<=32&&Number.isInteger(opt.minPixels)&&opt.minPixels>=1&&opt.minPixels<=4096, 'Invalid object scale');
  assert(Number.isFinite(opt.boundaryWeight)&&opt.boundaryWeight>=0&&opt.boundaryWeight<=2,'Invalid boundary weight');
  const peaks=[];
  for(let y=0;y<height;y++)for(let x=0;x<width;x++) {
   const i=y*width+x, value=center[i];
   if(value<opt.centerThreshold||foreground[i]<opt.foregroundThreshold)continue;
   let high=true;
   for(let dy=-1;dy<=1&&high;dy++)for(let dx=-1;dx<=1;dx++){
    const xx=x+dx,yy=y+dy;if(xx<0||yy<0||xx>=width||yy>=height)continue;
    const j=yy*width+xx;if(center[j]>value||(center[j]===value&&j<i)){high=false;break}
   }
   if(high)peaks.push(i);
  }
  peaks.sort((a,b)=>center[b]-center[a]||a-b);
  const selected=[], suppressed=new Uint8Array(n), radius=opt.minDistance;
  for(const i of peaks){if(suppressed[i])continue;selected.push(i);assert(selected.length<=30000,'Too many peaks; raise center threshold');const x=i%width,y=(i/width)|0;for(let dy=-radius;dy<=radius;dy++)for(let dx=-radius;dx<=radius;dx++){if(dx*dx+dy*dy>=radius*radius)continue;const xx=x+dx,yy=y+dy;if(xx>=0&&yy>=0&&xx<width&&yy<height)suppressed[yy*width+xx]=1}}
  const labels=new Uint32Array(n), queued=new Uint8Array(n), costs=new Float32Array(n);costs.fill(Infinity);
  const heap=new MinHeap(), reserved=new Map(selected.map((i,k)=>[i,k+1]));
  for(let k=0;k<selected.length;k++){const i=selected[k],cost=0;costs[i]=cost;heap.push(cost,i,k+1);queued[i]=1}
  while(heap.length){const p=heap.pop(),i=p.index;if(labels[i]||p.cost>costs[i]+1e-6)continue;labels[i]=p.label;const x=i%width,y=(i/width)|0;
   const neighbors=[];if(x)neighbors.push(i-1);if(x+1<width)neighbors.push(i+1);if(y)neighbors.push(i-width);if(y+1<height)neighbors.push(i+width);
   for(const j of neighbors){if(labels[j]||foreground[j]<opt.foregroundThreshold||(reserved.has(j)&&reserved.get(j)!==p.label))continue;const cost=Math.fround(p.cost+Math.max(1e-4,1-foreground[j]+opt.boundaryWeight*boundary[j]));if(!queued[j]||cost<costs[j]-1e-6){queued[j]=1;costs[j]=cost;heap.push(cost,j,p.label)}}
  }
  let objects=selected.map((i,k)=>({id:k+1,seed:[i%width,(i/width)|0],center_score:center[i],pixels:0,sumX:0,sumY:0,bbox:[width,height,-1,-1],status:'candidate_not_measured'}));
  for(let i=0;i<n;i++){const k=labels[i];if(!k)continue;const a=objects[k-1],x=i%width,y=(i/width)|0;a.pixels++;a.sumX+=x;a.sumY+=y;a.bbox[0]=Math.min(a.bbox[0],x);a.bbox[1]=Math.min(a.bbox[1],y);a.bbox[2]=Math.max(a.bbox[2],x);a.bbox[3]=Math.max(a.bbox[3],y)}
  const remap=new Uint32Array(objects.length+1);objects=objects.filter(o=>o.pixels>=opt.minPixels);objects.forEach((o,k)=>{remap[o.id]=k+1;o.id=k+1;o.centroid=[o.sumX/o.pixels,o.sumY/o.pixels];delete o.sumX;delete o.sumY;o.bbox[2]++;o.bbox[3]++});
  let foregroundPixels=0,unassignedPixels=0;for(let i=0;i<n;i++){labels[i]=remap[labels[i]];if(foreground[i]>=opt.foregroundThreshold){foregroundPixels++;if(!labels[i])unassignedPixels++}}
  return {labels,objects,options:opt,foreground_pixels:foregroundPixels,unassigned_foreground_pixels:unassignedPixels,separation_method:'center_seeded_geodesic_foreground_boundary_cost',nonoverlap_contract:'one integer instance ID per image pixel; no physical accuracy claim'};
 }
 function validateMapping(value,width,height) {
  if(value===null||value===undefined)return {schema_version:'imprint-rectified-source-map-v1',image_shape:[height,width],source_shape:[height,width],matrix:[[1,0,0],[0,1,0],[0,0,1]],coordinate_space:'selected_image_pixels'};
  assert(value.schema_version==='imprint-rectified-source-map-v1'&&JSON.stringify(value.image_shape)===JSON.stringify([height,width]), 'Mapping image dimensions do not match');
  const m=value.matrix;assert(Array.isArray(m)&&m.length===3&&m.every(r=>Array.isArray(r)&&r.length===3&&r.every(Number.isFinite)), 'Expected finite 3x3 image-to-source matrix');
  assert(Array.isArray(value.source_shape)&&value.source_shape.length===2&&value.source_shape.every(v=>Number.isInteger(v)&&v>0), 'Source image dimensions required');
  const determinant=m[0][0]*(m[1][1]*m[2][2]-m[1][2]*m[2][1])-m[0][1]*(m[1][0]*m[2][2]-m[1][2]*m[2][0])+m[0][2]*(m[1][0]*m[2][1]-m[1][1]*m[2][0]);
  assert(Math.abs(determinant)>1e-12,'Singular image-to-source transform');
  let sign=0;for(const [x,y]of [[0,0],[width-1,0],[width-1,height-1],[0,height-1]]){const d=m[2][0]*x+m[2][1]*y+m[2][2];assert(Math.abs(d)>1e-9,'Transform crosses infinity');if(!sign)sign=Math.sign(d);assert(Math.sign(d)===sign,'Transform crosses infinity')}
  return {...value,coordinate_space:'source_pixels_via_homography'};
 }
 function transform(point,mapping){const[x,y]=point,m=mapping.matrix,d=m[2][0]*x+m[2][1]*y+m[2][2];return[(m[0][0]*x+m[0][1]*y+m[0][2])/d,(m[1][0]*x+m[1][1]*y+m[1][2])/d]}
 function encodeLabels(labels){const out=[];if(!labels.length)return out;let value=labels[0],run=1;for(let i=1;i<labels.length;i++){if(labels[i]===value)run++;else{out.push(value,run);value=labels[i];run=1}}out.push(value,run);return out}
 function boundaries(labels,width,height){const out=[];for(let y=0;y<height;y++)for(let x=0;x<width;x++){const i=y*width+x,k=labels[i];if(k&&(x===0||y===0||x===width-1||y===height-1||labels[i-1]!==k||labels[i+1]!==k||labels[i-width]!==k||labels[i+width]!==k))out.push(i)}return out}
 const api={HEADS,MAX_PIXELS,validateManifest,starts,reflected,tileRGB,blendWeights,accumulate,finish,candidates,validateMapping,transform,encodeLabels,boundaries};
 root.ImprintSegmentationCore=Object.freeze(api);if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(globalThis);
