
'use strict';
const $=id=>document.getElementById(id),canvas=$('canvas'),ctx=canvas.getContext('2d');
const I=PanelI18n;
let activeWorker=null,requestCounter=0;
const pending=new Map();
let original=null,importedSource=null,sourceName='',roi=[],picking=false,drag=null,shown=null,activeView='original',zoom=1,pan={x:0,y:0},busy=false,dirty=true,hasResult=false,roiPresets={},cache={};
const cornerNames=()=>['topLeft','topRight','bottomRight','bottomLeft'].map(key=>I.t(key));
let currentStatus={key:'welcome',params:{}};
function status(key,params={}){currentStatus={key,params};renderStatus()}
function renderStatus(){
  const {key,params}=currentStatus;
  let message=key==='runtimeError'?I.runtime(params.message):I.t(key,key==='progress'?{stage:I.runtime(params.stage)}:key==='workerError'?{}:params);
  if(key==='workerError')message=I.t('workerFailed',{message:I.runtime(params.message)});
  if(key==='complete'&&params.warnings?.length)message+='\n'+params.warnings.map(I.runtime).join('\n');
  $('status').textContent=message;
}
function uiError(key,params={}){const error=Error(key);error.uiKey=key;error.uiParams=params;return error}
function applyLanguage(){
  document.documentElement.lang=I.getLanguage();document.title=I.t('pageTitle');$('language').value=I.getLanguage();
  document.querySelectorAll('[data-i18n]').forEach(el=>el.textContent=I.t(el.dataset.i18n));
  document.querySelectorAll('[data-i18n-aria]').forEach(el=>el.setAttribute('aria-label',I.t(el.dataset.i18nAria)));
  labels();info();renderStatus();draw();
}
function labels(){
  $('step').textContent=I.t('step',{step:Math.round(Number($('tileSize').value)*(1-Number($('overlap').value)))});
  $('radiusValue').textContent=Number($('backgroundRadius').value)===0?I.t('auto'):$('backgroundRadius').value+' px';
  ['gray','structure','reflection'].forEach((name,index)=>{$(name+'Value').textContent=Math.round(Number($(['grayPreservation','structurePreservation','reflectionSuppression'][index]).value)*100)+'%'});
  const adaptive=$('thresholdMode').value==='adaptive';$('adaptiveControls').hidden=!adaptive;$('threshold').disabled=busy||adaptive;
  $('thresholdValue').textContent=$('threshold').value;
}
function markDirty(){if(activeWorker){activeWorker.terminate();activeWorker=null}dirty=true;hasResult=false;cache={};updateExport();labels();if(original)status('dirty')}
function updateExport(){$('export').disabled=busy||dirty||!hasResult||!['grayscale','binary'].includes(activeView)}
function readData(blob){return new Promise((resolve,reject)=>{const reader=new FileReader;reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(uiError('readFailed'));reader.readAsDataURL(blob)})}
function loadImage(url){return new Promise((resolve,reject)=>{const im=new Image;im.onload=()=>resolve(im);im.onerror=()=>reject(uiError('decodeFailed'));im.src=url})}
async function pngImage(blob){const url=URL.createObjectURL(blob);try{return await loadImage(url)}finally{URL.revokeObjectURL(url)}}
function dataPng(base64){return loadImage('data:image/png;base64,'+base64)}
function payload(){
  if(!importedSource||!original)throw uiError('needOriginal');
  if(roi.length!==4)throw uiError('needCorners');
  return {tileSize:Number($('tileSize').value),overlap:Number($('overlap').value),backgroundRadius:Number($('backgroundRadius').value),grayPreservation:Number($('grayPreservation').value),structurePreservation:Number($('structurePreservation').value),reflectionSuppression:Number($('reflectionSuppression').value),polarity:$('polarity').value,threshold:{mode:$('thresholdMode').value,value:Number($('threshold').value),radius:Number($('adaptiveRadius').value),offset:Number($('adaptiveOffset').value),invert:$('invert').checked}};
}
function workerCall(message,transfers=[]){
  if(!activeWorker)throw uiError('needProcess');
  const id=++requestCounter;
  return new Promise((resolve,reject)=>{pending.set(id,{resolve,reject});activeWorker.postMessage({...message,id},transfers)});
}
function newWorker(){
  if(activeWorker)activeWorker.terminate();
  activeWorker=new Worker(new URL('worker.js?release=v23-learning-20261214-1',document.baseURI));
  activeWorker.onmessage=({data})=>{
    const task=pending.get(data.id);if(!task)return;
    if(data.progress){status('progress',{stage:data.progress});return}
    pending.delete(data.id);data.ok?task.resolve(data):task.reject(data.error?Error(data.error):uiError('processFailed'));
  };
  activeWorker.onerror=event=>{for(const task of pending.values())task.reject(uiError('workerError',{message:event.message}));pending.clear()};
}
async function finalPng(result){
  status('encoding');
  const blob=await GrayPNG.encode(new Uint8Array(result.pixels),result.width,result.height);
  return {blob,image:await pngImage(blob)};
}
function setView(name){activeView=name;document.querySelectorAll('[data-view]').forEach(button=>button.classList.toggle('active',button.dataset.view===name));updateExport()}
function info(){$('imageInfo').textContent=shown?`${sourceName} · ${shown.width} × ${shown.height} px${activeView==='original'?'':I.t('grayscaleInfo')}`:I.t('noImage')}
function fit(){if(!shown)return;zoom=Math.min(canvas.width/shown.width,canvas.height/shown.height)*.94;pan={x:(canvas.width-shown.width*zoom)/2,y:(canvas.height-shown.height*zoom)/2};draw()}
function draw(){
  ctx.clearRect(0,0,canvas.width,canvas.height);if(!shown)return;
  ctx.save();ctx.translate(pan.x,pan.y);ctx.scale(zoom,zoom);ctx.imageSmoothingEnabled=zoom<2;ctx.drawImage(shown,0,0);
  if(activeView==='original'){
    ctx.beginPath();roi.forEach((point,index)=>index?ctx.lineTo(...point):ctx.moveTo(...point));if(roi.length===4)ctx.closePath();ctx.lineWidth=2/zoom;ctx.strokeStyle='#8ff2c8';ctx.stroke();
    roi.forEach((point,index)=>{ctx.beginPath();ctx.arc(...point,6/zoom,0,Math.PI*2);ctx.fillStyle='#a5ffce';ctx.fill();ctx.font=`${13/zoom}px sans-serif`;ctx.fillText(`${index+1} ${cornerNames()[index]}`,point[0]+11/zoom,point[1]+18/zoom)});
  }
  ctx.restore();$('coords').textContent=roi.map((point,index)=>`${index+1} ${cornerNames()[index]} (${point[0].toFixed(1)}, ${point[1].toFixed(1)})`).join('\n');info();
}
new ResizeObserver(()=>{canvas.width=canvas.clientWidth;canvas.height=canvas.clientHeight;fit()}).observe($('canvasWrap'));
function position(event){const r=canvas.getBoundingClientRect();return [(event.clientX-r.left-pan.x)/zoom,(event.clientY-r.top-pan.y)/zoom]}
function clamped(point){return [Math.max(0,Math.min(original.width-1,point[0])),Math.max(0,Math.min(original.height-1,point[1]))]}
function convex(points){if(points.length!==4)return true;const turns=points.map((a,i)=>{const b=points[(i+1)%4],c=points[(i+2)%4];return (b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])});return turns.every(v=>v>0)||turns.every(v=>v<0)}
canvas.onpointerdown=event=>{
  if(!shown||busy)return;try{canvas.setPointerCapture(event.pointerId)}catch(_){/* Pointer may already have been released. */}const point=position(event);
  if(activeView==='original'&&picking){const next=[...roi,clamped(point)];if(!convex(next)){status('invalidQuad');return}roi=next;if(roi.length===4)picking=false;markDirty();draw();return}
  const index=activeView==='original'?roi.findIndex(p=>Math.hypot(p[0]-point[0],p[1]-point[1])*zoom<16):-1;drag={index,x:event.clientX,y:event.clientY};
};
canvas.onpointermove=event=>{if(!drag)return;if(drag.index>=0){const next=roi.map(p=>p.slice());next[drag.index]=clamped(position(event));if(convex(next)){roi=next;markDirty()}}else{pan.x+=event.clientX-drag.x;pan.y+=event.clientY-drag.y}drag.x=event.clientX;drag.y=event.clientY;draw()};
canvas.onpointerup=canvas.onpointercancel=()=>drag=null;
canvas.onwheel=event=>{event.preventDefault();if(!shown)return;const point=position(event),r=canvas.getBoundingClientRect();zoom=Math.max(.015,Math.min(24,zoom*Math.exp(-event.deltaY*.001)));pan={x:event.clientX-r.left-point[0]*zoom,y:event.clientY-r.top-point[1]*zoom};draw()};
async function add(blob,name){
  const data=await readData(blob),im=await loadImage(data);if(im.width*im.height>36000000)throw uiError('imageTooLarge');
  importedSource=Object.freeze({imageBase64:data,name});sourceName=name;original=im;shown=im;picking=false;roi=(roiPresets[name]||[[0,0],[im.width-1,0],[im.width-1,im.height-1],[0,im.height-1]]).map(p=>p.slice());markDirty();setView('original');$('empty').hidden=true;fit();status('imported');
}
async function work(fn){if(busy)return;busy=true;document.querySelectorAll('aside button,aside input,aside select,[data-view]').forEach(el=>el.disabled=true);updateExport();try{await fn()}catch(error){status(error.uiKey||'runtimeError',error.uiParams||{message:error.message})}finally{busy=false;document.querySelectorAll('aside button,aside input,aside select,[data-view]').forEach(el=>el.disabled=false);labels();updateExport()}}
$('import').onclick=()=>$('files').click();
$('files').onchange=()=>work(async()=>{const f=$('files').files[0];if(f)await add(f,f.name);$('files').value=''});
$('resetRoi').onclick=()=>{if(!original)return;roi=[[0,0],[original.width-1,0],[original.width-1,original.height-1],[0,original.height-1]];picking=false;markDirty();shown=original;setView('original');fit()};
$('reselect').onclick=()=>{if(!original)return;roi=[];picking=true;markDirty();shown=original;setView('original');fit();status('selectCorners')};
$('fit').onclick=fit;
document.querySelectorAll('[data-param]').forEach(el=>el.oninput=markDirty);
$('process').onclick=()=>work(async()=>{
  const params=payload();dirty=true;hasResult=false;cache={};newWorker();
  status('starting');
  // The source element is assigned only on import. Never read the preview canvas.
  const sourceCanvas=document.createElement('canvas');sourceCanvas.width=original.naturalWidth;sourceCanvas.height=original.naturalHeight;
  const context=sourceCanvas.getContext('2d',{willReadFrequently:true});context.fillStyle='white';context.fillRect(0,0,sourceCanvas.width,sourceCanvas.height);context.drawImage(original,0,0);
  const width=sourceCanvas.width,height=sourceCanvas.height,rgba=context.getImageData(0,0,width,height).data.buffer;
  sourceCanvas.width=sourceCanvas.height=1;
  const result=await workerCall({type:'process',params,width,height,rgba,roiCorners:roi.map(p=>p.slice())},[rgba]);
  cache={grayscale:await finalPng(result)};dirty=false;hasResult=true;shown=cache.grayscale.image;setView('grayscale');fit();
  status('complete',{warnings:result.warnings});
});
document.querySelectorAll('[data-view]').forEach(button=>button.onclick=()=>work(async()=>{
  const mode=button.dataset.view;if(!original)throw uiError('needImage');
  if(mode==='original'){shown=original;setView(mode);fit();return}
  if(dirty||!hasResult)throw uiError('needProcess');
  if(!cache[mode]){status('thresholding');cache[mode]=await finalPng(await workerCall({type:'binary'}))}
  shown=cache[mode].image;setView(mode);fit();status(mode==='binary'?'binaryReady':'grayReady');
}));
$('export').onclick=()=>work(async()=>{
  if(dirty||!hasResult||!['grayscale','binary'].includes(activeView))throw uiError('needFinal');
  const url=URL.createObjectURL(cache[activeView].blob),link=document.createElement('a');link.href=url;link.download='preprocessed_current.png';link.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
  status('exported');
});
$('language').onchange=()=>{I.setLanguage($('language').value);applyLanguage()};
if(location.protocol==='file:')status('useWebsite');
applyLanguage();
