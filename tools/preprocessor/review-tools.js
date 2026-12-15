'use strict';
// Independent browser drafts; no mutation of Classic polygons, masks or labels.
(function(){
 const A=ImagePreprocessorContours.reviewAccess,C=ImprintBrowserReview;
 const strings={
  en:{title:'V2.5 · Learning and review',pan:'Move image',select:'Select / box',edit:'Edit draft outline',missing:'Predict missing',anomaly:'Predict anomalies',undo:'Undo',redo:'Redo',clear:'Clear selection',export:'Export drafts',import:'Import drafts',save:'Save locally',selected:'Selected {n} contours',help:'Ctrl+drag pans in any mode; wheel to zoom. Shift+click toggles selection; Shift+drag adds centers in the box. J / D labels the selection, up to100 per action.',draft:'Class and outline changes remain drafts. Predictions mark locations for review; they do not confirm a missing object or defect.',saved:'Draft saved on this device. Export a copy before changing browser or computer.',saveFailed:'Local draft could not be saved. Export your drafts now. ',restored:'Restored the matching local draft and undo history.',changed:'Draft updated; the previous prediction was cleared.',selectFirst:'Select one or more contours first.',selectionLimit:'This selection exceeds100. Use a smaller box; no partial selection was applied.',geometry:'Select a closed outline, then drag its body or a vertex. Changes are independent drafts.',running:'Calculating in a background worker…',none:'No supported candidates. This does not prove that defects are absent.',count:'{n} locations to review',gap:'Possible geometric gap',deviation:'Possible anomaly',zero:'Classify J / D first. At least12 same-class positions are needed for a reliable gap model.',source:'Coordinates refer to the original image. Unknown-class observations still block false gaps.',resultExport:'Export prediction',noResult:'Process an original photo in Contour mode first.',trained64:'Previous J/D candidate · 64 updates (comparison)',model:'Model: robust class lattice and same-class geometry deviation. Sparse or distorted layouts may return no prediction.',imported:'Matching drafts imported. They remain unconfirmed.',cancelled:'Draft drag cancelled.',storagePending:'Saving local draft…'},
  zh:{title:'V2.5 · 学习与复核',pan:'拖动图片',select:'选择／框选',edit:'编辑草稿轮廓',missing:'预测缺失',anomaly:'预测异常',undo:'撤销',redo:'重做',clear:'清空选择',export:'导出标注草稿',import:'导入标注草稿',save:'保存到本机',selected:'已选 {n} 个轮廓',help:'按住 Ctrl 拖动可在任意模式下平移图片，滚轮缩放。Shift＋单击选中或取消，Shift＋拖框追加框内中心。按 J／D 批量标注，每批最多100个。',draft:'类别和轮廓修改仍是草稿。计算只标出待复核位置，不自动确认真实缺失或缺陷。',saved:'草稿已保存在本机。更换浏览器或电脑前请导出副本。',saveFailed:'本机草稿保存失败，请立即导出备份。',restored:'已恢复匹配原图的草稿和撤销历史。',changed:'草稿已修改，之前的预测已清除。',selectFirst:'请先选中一个或多个轮廓。',selectionLimit:'本次超过100个，请缩小框选范围；没有截断选集。',geometry:'选中闭合轮廓后，拖动轮廓内部或节点修改。修改单独保存为草稿。',running:'正在后台计算…',none:'没有可报告候选，不代表没有缺失或异常。',count:'共 {n} 个待复核位置',gap:'疑似几何空位',deviation:'疑似异常位置',zero:'请先识别或标注 J／D。可靠的空位模型至少需要12个同类位置。',source:'所有坐标对应原图。未知类别的位置也参与占位，防止误报空位。',resultExport:'导出预测结果',noResult:'请先在轮廓模式中处理原始照片。',trained64:'J/D 旧学习候选 · 64步（对照）',model:'计算模型：同类点阵拟合＋同类几何偏离。样本不足或透视变化过大时会保留未知。',imported:'已导入匹配的草稿，仍需审核确认。',cancelled:'已取消本次拖动修改。',storagePending:'正在保存本机草稿…'},
  ja:{title:'V2.5 · 学習と確認',pan:'画像を移動',select:'選択／範囲選択',edit:'下書き輪郭を編集',missing:'欠落候補を予測',anomaly:'異常候補を予測',undo:'元に戻す',redo:'やり直す',clear:'選択解除',export:'下書きを書き出す',import:'下書きを読み込む',save:'端末に保存',selected:'{n}個の輪郭を選択',help:'どのモードでも Ctrl＋ドラッグで画像を移動、ホイールで拡大。Shift＋クリックで選択切替、Shift＋ドラッグで範囲内の中心を追加。J／Dで一括分類、1回100件まで。',draft:'分類と輪郭の変更は下書きです。計算候補は欠落や欠陥を確定しません。',saved:'下書きを端末に保存しました。ブラウザーや端末を変更する前に書き出してください。',saveFailed:'端末への保存に失敗しました。下書きを書き出してください。',restored:'一致する下書きと編集履歴を復元しました。',changed:'下書きを変更し、以前の予測を解除しました。',selectFirst:'輪郭を選択してください。',selectionLimit:'100件を超えました。範囲を狭めてください。部分選択は行っていません。',geometry:'閉じた輪郭を選択し、内部や頂点をドラッグしてください。変更は独立した下書きです。',running:'バックグラウンドで計算中…',none:'候補がありません。欠陥がないことを意味しません。',count:'確認対象 {n}件',gap:'幾何的な空き位置候補',deviation:'異常位置候補',zero:'先にJ／Dを分類してください。空き位置モデルには同じ分類の点が12個以上必要です。',source:'すべて原画像座標です。未分類の位置も占有点として扱います。',resultExport:'予測を書き出す',noResult:'先に輪郭モードで原画像を処理してください。',trained64:'J/D 旧学習候補 · 64更新（比較用）',model:'同じ分類の点列と幾何の偏差を計算します。標本不足や透視変形では未判定になります。',imported:'一致する下書きを読み込みました。確認はまだ必要です。',cancelled:'ドラッグ編集を取り消しました。',storagePending:'下書きを保存中…'}
 };
 const text=(k,p={})=>{const lang=I.getLanguage(),d=strings[lang==='zh'||lang.startsWith('zh')?'zh':lang==='ja'?'ja':'en'];return (d[k]||strings.en[k]||k).replace(/\{(\w+)\}/g,(_,k)=>String(p[k]??''))};
 const box=document.createElement('div');box.id='reviewWorkspace';box.className='review-workspace';box.hidden=true;
 box.innerHTML='<div class="review-heading"><h2 data-review="title"></h2><span id="reviewSelection"></span></div><div class="review-modes"><button id="reviewPan" data-review="pan"></button><button id="reviewSelect" data-review="select"></button><button id="reviewEdit" data-review="edit"></button></div><div class="review-primary"><button id="reviewJ">J</button><button id="reviewD">D</button><button id="reviewMissing" data-review="missing"></button><button id="reviewAnomaly" data-review="anomaly"></button></div><p class="review-note" data-review="help"></p><div class="review-actions"><button id="reviewUndo" data-review="undo"></button><button id="reviewRedo" data-review="redo"></button><button id="reviewClear" data-review="clear"></button><button id="reviewSave" data-review="save"></button><button id="reviewExport" data-review="export"></button><button id="reviewImport" data-review="import"></button><input id="reviewFile" type="file" accept="application/json,.json" hidden></div><div id="reviewSelected" class="review-selected"></div><p class="review-note" data-review="draft"></p><div id="reviewStatus" class="review-status" role="status"></div>';
 $('reviewSidebar').prepend(box);
 const resultBox=document.createElement('div');resultBox.id='reviewSpatialResult';resultBox.className='review-workspace review-result';resultBox.hidden=true;$('reviewSidebar').append(resultBox);
 let core=null,reference=null,mode='pan',gesture=null,preview=null,spatial=null,request=0,activePrediction=null,uiSequence=0,paintPending=false,notice=null,calculating=false;
 const paths=new Map(),selectedNodes=new Map(),pendingWrites=new Map();let timer=null,writing=null,databasePromise=null;
 const state=()=>A.state();
 const predictionPin=()=>state().classificationActive?state().model.classification.onnx_sha256:null;
 function show(key,params={},error=false){notice={key,params,error};$('reviewStatus').textContent=text(key,params);$('reviewStatus').classList.toggle('error',error)}
 function failure(e){show(strings.en[e.message]?e.message:'saveFailed',{},true);if(!strings.en[e.message])$('reviewStatus').textContent=String(e.message);}
 function database(){if(!databasePromise)databasePromise=new Promise((resolve,reject)=>{if(!window.indexedDB){reject(Error('IndexedDB unavailable'));return}const r=indexedDB.open('PanelLitePreprocessorReviewV1',1);r.onupgradeneeded=()=>r.result.createObjectStore('drafts');r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error)}).catch(e=>{databasePromise=null;throw e});return databasePromise}
 const storageKey=c=>C.stable(c.binding);
 async function getDraft(key){const db=await database();return new Promise((resolve,reject)=>{const tx=db.transaction('drafts','readonly'),r=tx.objectStore('drafts').get(key);r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error)})}
 async function putDraft(key,value){const db=await database();return new Promise((resolve,reject)=>{const tx=db.transaction('drafts','readwrite');tx.objectStore('drafts').put(value,key);tx.oncomplete=resolve;tx.onerror=tx.onabort=()=>reject(tx.error||Error('Draft write failed'))})}
 async function flush(){clearTimeout(timer);timer=null;if(writing)return writing.then(()=>pendingWrites.size?flush():undefined);
  writing=(async()=>{while(pendingWrites.size){const [key,value]=pendingWrites.entries().next().value;pendingWrites.delete(key);try{await putDraft(key,value)}catch(e){if(!pendingWrites.has(key))pendingWrites.set(key,value);show('saveFailed',{},true);throw e}}})().finally(()=>{writing=null});return writing;
 }
 function persist(){if(!core)return;pendingWrites.set(storageKey(core),core.snapshot());clearTimeout(timer);timer=setTimeout(()=>flush().then(()=>show('saved')).catch(()=>{}),150)}
 function invalidate(){spatial=null;request++;resultBox.hidden=true;}
 function changed(){paths.clear();uiSequence++;invalidate();persist();show('changed');render();draw()}
 function choose(ids,toggle=false){if(!core)return;if(toggle)core.select(ids,true);else core.replaceSelection(ids);uiSequence++;persist();render();draw();document.dispatchEvent(new CustomEvent('imprint-contour-selection',{detail:{ids:core.selected.slice()}}))}
 function bindingValid(){return core&&reference===state().model&&state().valid&&C.stable(core.binding)===C.stable(A.binding())}
 function render(){
  box.hidden=!core||!state().valid;if(box.hidden)return;
  box.querySelectorAll('[data-review]').forEach(el=>el.textContent=text(el.dataset.review));$('reviewSelection').textContent=text('selected',{n:core.selected.length});
  for(const [id,m]of [['reviewPan','pan'],['reviewSelect','select'],['reviewEdit','edit']])$(id).setAttribute('aria-pressed',String(mode===m));
  const disabled=state().busy;for(const id of ['reviewJ','reviewD'])$(id).disabled=disabled||!core.selected.length;
  $('reviewUndo').disabled=disabled||!core.canUndo;$('reviewRedo').disabled=disabled||!core.canRedo;
  for(const id of ['reviewMissing','reviewAnomaly'])$(id).disabled=disabled||calculating;
  const list=$('reviewSelected'),keep=new Set(core.selected);for(const [id,node]of selectedNodes)if(!keep.has(id)){node.remove();selectedNodes.delete(id)}
  for(const id of core.selected){let b=selectedNodes.get(id);if(!b){b=document.createElement('button');b.onclick=()=>A.focus(core.effective(id).center);selectedNodes.set(id,b);list.append(b)}const row=core.effective(id);b.textContent=(row.role==='Jet'?'J':row.role==='Drain'?'D':'?')+' · '+id;}
  if(notice)show(notice.key,notice.params,notice.error);
 }
 function attach(){
  if(!state().valid){core=null;reference=null;gesture=null;preview=null;invalidate();box.hidden=true;return}
  if(reference===state().model&&core){const pin=predictionPin();if(activePrediction!==pin){activePrediction=pin;invalidate()}render();return}
  reference=state().model;core=C.create(A.rows(),A.binding());activePrediction=predictionPin();paths.clear();selectedNodes.clear();$('reviewSelected').replaceChildren();gesture=null;preview=null;invalidate();notice=null;render();
  const c=core,seq=uiSequence;getDraft(storageKey(c)).then(value=>{if(!value||core!==c||uiSequence!==seq||c.revision)return;c.restore(value);show('restored');render();draw()}).catch(e=>{if(core===c)show('saveFailed',{},true)});
 }
 document.addEventListener('imprint-review-frame',attach);document.addEventListener('imprint-review-state',()=>queueMicrotask(attach));
 document.addEventListener('imprint-review-reset',()=>{gesture=null;preview=null;invalidate();queueMicrotask(attach)});
 $('language').addEventListener('change',()=>{const option=$('classModel').querySelector('[value="jet-drain-trained64"]');option.textContent=text('trained64');render();renderSpatial()});
 const newModelOption=$('classModel').querySelector('[value="jet-drain-trained64"]');newModelOption.textContent=text('trained64');
 function action(fn){try{if(!bindingValid()||state().busy)throw Error('noResult');if(fn())changed()}catch(e){failure(e)}}
 for(const [id,m]of [['reviewPan','pan'],['reviewSelect','select'],['reviewEdit','edit']])$(id).onclick=()=>{cancel();mode=m;render();if(m==='edit')show('geometry')};
 $('reviewJ').onclick=()=>action(()=>core.label('Jet'));$('reviewD').onclick=()=>action(()=>core.label('Drain'));
 $('reviewUndo').onclick=()=>action(()=>core.undo());$('reviewRedo').onclick=()=>action(()=>core.redo());
 $('reviewClear').onclick=()=>choose([]);
 $('reviewSave').onclick=()=>{persist();flush().then(()=>show('saved')).catch(()=>show('saveFailed',{},true))};
 $('reviewExport').onclick=()=>{if(!bindingValid())return;A.download(new Blob([JSON.stringify({...core.snapshot(),spatial_review:spatial,export_language:I.getLanguage(),exported_at:new Date().toISOString()},null,2)],{type:'application/json'}),'preprocessor_review_drafts.json')};
 $('reviewImport').onclick=()=>$('reviewFile').click();$('reviewFile').onchange=async()=>{const f=$('reviewFile').files[0],c=core;try{if(!c||!bindingValid())throw Error('noResult');if(f.size>25000000)throw Error('Draft file is too large');const value=JSON.parse(await f.text());if(c!==core||!bindingValid())throw Error('Source changed while importing');c.restore(value);changed();show('imported')}catch(e){failure(e)}finally{$('reviewFile').value=''}};
 function rowPath(id,row){const key=id+':'+core.revision;if(paths.has(key))return paths.get(key);const q=row.polygon;if(!q)return null;const p=new Path2D();q.forEach((v,i)=>i?p.lineTo(...v):p.moveTo(...v));p.closePath();paths.set(key,p);return p}
 function paint(){
  if(!bindingValid()||!state().active)return;
  ctx.save();ctx.translate(pan.x,pan.y);ctx.scale(zoom,zoom);ctx.font=`${12/zoom}px system-ui`;ctx.lineWidth=2/zoom;
  const selection=new Set(core.selected),ids=new Set([...core.editedIds(),...selection]);
  for(const id of ids){const row=preview?.id===id?preview:core.effective(id);if(!row)continue;const p=row.center;if(p[0]<(-pan.x-100)/zoom||p[0]>(canvas.width-pan.x+100)/zoom||p[1]<(-pan.y-100)/zoom||p[1]>(canvas.height-pan.y+100)/zoom)continue;
   const selected=selection.has(id);ctx.strokeStyle=selected?'#fff18d':row.role==='Jet'?'#45adff':row.role==='Drain'?'#ff7185':'#c4ccd3';ctx.fillStyle=ctx.strokeStyle;
   const path=preview?.id===id?(()=>{const v=new Path2D();row.polygon.forEach((p,i)=>i?v.lineTo(...p):v.moveTo(...p));v.closePath();return v})():rowPath(id,row);
   ctx.setLineDash([5/zoom,3/zoom]);if(path)ctx.stroke(path);ctx.setLineDash([]);ctx.beginPath();ctx.moveTo(p[0]-5/zoom,p[1]);ctx.lineTo(p[0]+5/zoom,p[1]);ctx.moveTo(p[0],p[1]-5/zoom);ctx.lineTo(p[0],p[1]+5/zoom);ctx.stroke();
   ctx.fillText((row.role==='Jet'?'J':row.role==='Drain'?'D':'?')+' · '+(row.draft?'*':''),p[0]+7/zoom,p[1]-7/zoom);
   if(selected&&mode==='edit'&&row.polygon){let previous=null;for(const q of row.polygon){if(previous&&Math.hypot(q[0]-previous[0],q[1]-previous[1])*zoom<8)continue;ctx.fillRect(q[0]-2/zoom,q[1]-2/zoom,4/zoom,4/zoom);previous=q}}
  }
  if(gesture?.type==='box'){const a=gesture.start,b=gesture.last;ctx.strokeStyle='#a1dbff';ctx.lineWidth=1/zoom;ctx.setLineDash([5/zoom,3/zoom]);ctx.strokeRect(a[0],a[1],b[0]-a[0],b[1]-a[1]);ctx.setLineDash([])}
  if(spatial&&spatial.local_revision===core.revision&&spatial.local_pin===predictionPin())for(const c of spatial.candidates){const [x,y]=c.source_xy;if(x< -pan.x/zoom-20||x>(canvas.width-pan.x)/zoom+20||y< -pan.y/zoom-20||y>(canvas.height-pan.y)/zoom+20)continue;ctx.strokeStyle=c.kind==='missing'?'#df9dff':'#ffad57';ctx.lineWidth=2/zoom;ctx.beginPath();ctx.arc(x,y,9/zoom,0,Math.PI*2);ctx.stroke()}
  ctx.restore();
 }
 const baseDraw=draw;draw=function(){if(paintPending)return;paintPending=true;requestAnimationFrame(()=>{paintPending=false;baseDraw();paint()})};
 function hit(point){
  if(!core)return null;const hits=[];for(const row of core.rows){const e=core.getEdit(row.id),b=row.bounds;
   if(!e?.polygon&&b?.every(Number.isFinite)&&(point[0]<b[0]-7/zoom||point[0]>b[2]+7/zoom||point[1]<b[1]-7/zoom||point[1]>b[3]+7/zoom))continue;
   const p=e?.center||row.center,dist=Math.hypot(point[0]-p[0],point[1]-p[1]);if(!b&&!e?.polygon&&dist>12/zoom)continue;
   const effective=core.effective(row.id),path=rowPath(row.id,effective);if(path&&ctx.isPointInPath(path,...point)||dist<9/zoom)hits.push({id:row.id,distance:dist});
  }return hits.sort((a,b)=>a.distance-b.distance)[0]?.id||null;
 }
  function cancel(){canvas.classList.remove('ctrl-panning');if(!gesture)return;gesture=null;preview=null;show('cancelled');draw()}
  window.addEventListener('keydown',e=>{if(e.key==='Control')canvas.classList.add('ctrl-pan-ready')});
  window.addEventListener('keyup',e=>{if(e.key==='Control')canvas.classList.remove('ctrl-pan-ready')});
  window.addEventListener('blur',()=>{canvas.classList.remove('ctrl-pan-ready','ctrl-panning');if(gesture?.type==='ctrl-pan'){gesture=null;draw()}});
  canvas.addEventListener('lostpointercapture',()=>{if(gesture?.type==='ctrl-pan'){gesture=null;canvas.classList.remove('ctrl-panning');draw()}});
 canvas.addEventListener('pointerdown',e=>{
   // Ctrl always pans, including Original/ROI view and draft edit/box modes.
   // Avoid hit testing and source coordinate work for this viewport-only gesture.
   if(e.ctrlKey&&e.button===0&&shown&&!busy){
    e.preventDefault();e.stopImmediatePropagation();canvas.setPointerCapture(e.pointerId);
    gesture={type:'ctrl-pan',pointer:e.pointerId,x:e.clientX,y:e.clientY,pan:{...pan}};
    canvas.classList.add('ctrl-panning');return;
   }
   if(!bindingValid()||!state().active||state().busy||e.button!==0)return;e.preventDefault();e.stopImmediatePropagation();canvas.setPointerCapture(e.pointerId);
  const start=A.sourcePosition(e),id=hit(start),type=e.shiftKey||mode==='select'?'box':mode==='edit'&&id&&core.effective(id).polygon?'edit':'pan';
  gesture={type,pointer:e.pointerId,start,last:start,x:e.clientX,y:e.clientY,pan:{...pan},distance:0,id,toggle:e.shiftKey||mode==='select'};
  if(type==='edit'){if(!core.selected.includes(id))choose([id]);const row=core.effective(id);gesture.original=JSON.parse(JSON.stringify(row));gesture.vertex=-1;let best=8/zoom;row.polygon.forEach((p,i)=>{const d=Math.hypot(p[0]-start[0],p[1]-start[1]);if(d<best){best=d;gesture.vertex=i}})}
 },true);
 canvas.addEventListener('pointermove',e=>{
   const g=gesture;if(!g||g.pointer!==e.pointerId)return;e.preventDefault();e.stopImmediatePropagation();
   if(g.type==='ctrl-pan'){pan={x:g.pan.x+e.clientX-g.x,y:g.pan.y+e.clientY-g.y};draw();return}
   g.last=A.sourcePosition(e);g.distance=Math.max(g.distance,Math.hypot(e.clientX-g.x,e.clientY-g.y));
  if(g.type==='pan'){pan={x:g.pan.x+e.clientX-g.x,y:g.pan.y+e.clientY-g.y}}
  if(g.type==='edit'){
   const r=g.original,[w,h]=core.binding.source_dimensions;let dx=g.last[0]-g.start[0],dy=g.last[1]-g.start[1];
   if(g.vertex>=0){const q=r.polygon.map(p=>p.slice());q[g.vertex]=[Math.max(0,Math.min(w-1,g.last[0])),Math.max(0,Math.min(h-1,g.last[1]))];preview={...r,polygon:q}}
   else{const points=[r.center,...r.polygon];dx=Math.max(-Math.min(...points.map(p=>p[0])),Math.min(w-1-Math.max(...points.map(p=>p[0])),dx));dy=Math.max(-Math.min(...points.map(p=>p[1])),Math.min(h-1-Math.max(...points.map(p=>p[1])),dy));preview={...r,center:[r.center[0]+dx,r.center[1]+dy],polygon:r.polygon.map(p=>[p[0]+dx,p[1]+dy])}}
  }draw();
 },true);
 function done(e){const g=gesture;if(!g||g.pointer!==e.pointerId)return;e.preventDefault();e.stopImmediatePropagation();gesture=null;canvas.classList.remove('ctrl-panning');if(g.type==='ctrl-pan'){draw();return}const p=preview;preview=null;
  try{if(e.type==='pointercancel'){show('cancelled');return}if(!bindingValid())return;
   if(g.type==='edit'&&g.distance>2&&p)action(()=>core.geometry(g.id,p.center,p.polygon));
   else if(g.type==='box'&&g.distance>=4){core.selectBox(g.start,g.last);uiSequence++;persist();render();document.dispatchEvent(new CustomEvent('imprint-contour-selection',{detail:{ids:core.selected.slice()}}))}
   else if(g.distance<4&&g.id)choose([g.id],g.toggle);
  }catch(error){failure(error)}finally{draw()}
 }canvas.addEventListener('pointerup',done,true);canvas.addEventListener('pointercancel',done,true);
 $('contourResults').addEventListener('click',e=>{const row=e.target.closest('tr[data-instance-id]');if(!row||!bindingValid())return;if(e.shiftKey){e.preventDefault();e.stopImmediatePropagation();try{choose([row.dataset.instanceId],true)}catch(error){failure(error)}}else choose([row.dataset.instanceId]);},true);
 window.addEventListener('keydown',e=>{if(e.target.closest('input,select,textarea,[contenteditable=true]'))return;if(e.key==='Escape'){cancel();return}if(!bindingValid()||state().busy)return;if(['j','d'].includes(e.key.toLowerCase())&&!e.ctrlKey&&!e.metaKey&&!e.altKey){e.preventDefault();action(()=>core.label(e.key.toLowerCase()==='j'?'Jet':'Drain'))}if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();action(()=>e.shiftKey?core.redo():core.undo())}});
 async function predict(kind){
  if(!bindingValid()||calculating)return;const c=core,revision=c.revision,pin=predictionPin(),token=++request;
  calculating=true;render();show('running');
  try{const payload={type:'spatialReview',kind,binding:c.binding,edits:c.edits,draft_revision:revision,use_predictions:!!pin,classification_sha256:pin};const response=await A.request(payload);
   if(core!==c||c.revision!==revision||token!==request||predictionPin()!==pin||!bindingValid())return;
   const b=response.browser_binding;if(C.stable(b?.binding)!==C.stable(c.binding)||b.draft_revision!==revision||b.result_revision!==state().resultRevision||b.classification_sha256!==pin||response.annotation_unchanged!==true||response.original_rgb_independently_verified!==true)throw Error('Spatial response source/version mismatch');
   spatial={...response,local_revision:revision,local_pin:pin};renderSpatial();show(response.candidates.length?'count':response.summary.known_class_positions<12?'zero':'none',{n:response.candidates.length});draw();
  }catch(e){failure(e)}finally{calculating=false;render()}
 }
 function renderSpatial(){
  resultBox.replaceChildren();resultBox.hidden=!spatial;if(!spatial)return;
  const h=document.createElement('h2');h.textContent=text(spatial.kind==='missing'?'missing':'anomaly')+' · '+text('count',{n:spatial.candidates.length});resultBox.append(h);
  for(const key of ['draft','source','model']){const p=document.createElement('p');p.className='review-note';p.textContent=text(key);resultBox.append(p)}
  const exportButton=document.createElement('button');exportButton.textContent=text('resultExport');exportButton.onclick=()=>A.download(new Blob([JSON.stringify(spatial,null,2)],{type:'application/json'}),'spatial_review.json');resultBox.append(exportButton);
  if(!spatial.candidates.length){const p=document.createElement('p');p.textContent=text('none');resultBox.append(p)}
  const list=document.createElement('div');list.className='review-candidates';for(const candidate of spatial.candidates.slice(0,100)){const b=document.createElement('button');b.textContent=text(candidate.kind==='missing'?'gap':'deviation')+' · '+candidate.physical_role+' · ('+candidate.source_xy.map(v=>v.toFixed(1)).join(', ')+')';b.onclick=()=>A.focus(candidate.source_xy);list.append(b)}resultBox.append(list);
 }
 $('reviewMissing').onclick=()=>predict('missing');$('reviewAnomaly').onclick=()=>predict('anomaly');
 document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden'){cancel();flush().catch(()=>{})}});window.addEventListener('pagehide',()=>{cancel();flush().catch(()=>{})});
 globalThis.ImprintReviewDrafts=Object.freeze({snapshot:()=>bindingValid()?core.snapshot():null});
 attach();
})();
