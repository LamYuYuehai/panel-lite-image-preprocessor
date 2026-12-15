'use strict';
(function(){
 const A=ImagePreprocessorContours.reviewAccess;
 const words={
 en:{title:'CNN · how this contour is classified',open:'Show feature maps',close:'Hide feature maps',intro:'Select a contour, then open this panel. Only that original RGB crop is evaluated. Moving or zooming the image never reruns the CNN.',pick:'Click a contour or its table ID to inspect it.',process:'Process an original image first, or use One-click analysis.',model:'Select a published J/D model first, or use One-click analysis.',wait:'Waiting for image processing to finish…',loading:'Loading the selected original crop and actual CNN feature maps…',error:'Feature maps could not be loaded: ',input:'Original RGB crop',conv:'Convolution',relu:'After ReLU',channel:'Channel',previous:'Previous channels',next:'Next channels',range:'{from}–{to} of {total} channels',legend:'Each map uses its own displayed min/max scale. Bright activation is not a defect marker.',decision:'J/D decision',context:'Whole-crop contribution',center:'Center-region contribution',bias:'Bias',logit:'Logit',result:'Model suggestion',unknown:'Unknown',threshold:'Accept only if the larger score ≥ 0.80 and the J/D score difference ≥ 0.20.',actual:'Current: max score {score}; difference {margin}.',caution:'Scores are uncalibrated. This explains the selected crop, without confirming an object or defect or changing saved classes and outlines.',pool:'Final 12×12×64 features → whole-crop / center 6×6 average pooling → 128 features → linear head → softmax → thresholds.',cached:'Cached feature maps · no new inference',timing:'Actual CNN inference {ms} ms · one contour only',source:'Original-source RGB SHA',shape:'Tensor',export:'Export CNN explanation',reference:'Visualization approach inspired by CNN Explainer'},
 zh:{title:'CNN 可视化 · 查看轮廓的 J/D 判断过程',open:'展开特征图',close:'收起特征图',intro:'选中一个轮廓后展开，只计算该目标的原始 RGB 图块。拖动和缩放图片不会重新运行 CNN。',pick:'点击轮廓或表格中的编号，即可查看该目标。',process:'请先处理原图，或点击“一键分析”。',model:'请先选择已发布的 J/D 模型，或点击“一键分析”。',wait:'等待图像处理完成…',loading:'正在加载选中目标的原图图块和真实 CNN 特征图…',error:'特征图加载失败：',input:'原始 RGB 图块',conv:'卷积输出',relu:'ReLU 后',channel:'通道',previous:'上一组通道',next:'下一组通道',range:'第 {from}–{to} / {total} 个通道',legend:'每张图分别使用显示的最小／最大值归一化。亮色激活不表示缺陷位置。',decision:'J/D 判断过程',context:'整个图块的贡献',center:'中心区域的贡献',bias:'偏置',logit:'原始分数',result:'模型建议',unknown:'未知',threshold:'最大得分 ≥ 0.80，且 J/D 得分差 ≥ 0.20 时才给出类别。',actual:'当前：最大得分 {score}；两类差值 {margin}。',caution:'得分未经校准。本面板解释当前原图图块，不确认对象存在或缺陷，也不改写已保存的类别和轮廓。',pool:'最后的 12×12×64 特征 → 全图／中心 6×6 均值池化 → 128 个特征 → 全连接 → Softmax → 阈值判断。',cached:'已复用缓存特征图 · 未重新推理',timing:'实际 CNN 推理 {ms} ms · 仅一个轮廓',source:'原始 RGB 校验值',shape:'张量',export:'导出 CNN 解释',reference:'可视化展示方式参考 CNN Explainer'},
 ja:{title:'CNN 可視化 · 輪郭のJ/D判定過程',open:'特徴マップを表示',close:'特徴マップを隠す',intro:'輪郭を選んで開くと、その原画像RGB領域だけを計算します。画像移動や拡大ではCNNを再実行しません。',pick:'輪郭または表のIDを選択してください。',process:'先に原画像を処理するか、ワンクリック解析を使用してください。',model:'公開J/Dモデルを選択するか、ワンクリック解析を使用してください。',wait:'画像処理の完了を待っています…',loading:'選択領域と実際のCNN特徴を読み込み中…',error:'特徴マップを読み込めません：',input:'原画像RGB領域',conv:'畳み込み出力',relu:'ReLU後',channel:'チャネル',previous:'前のチャネル',next:'次のチャネル',range:'{total}チャネル中 {from}–{to}',legend:'各マップは表示された最小／最大値で正規化します。明るい活性は欠陥位置を示しません。',decision:'J/D判定過程',context:'領域全体の寄与',center:'中心領域の寄与',bias:'バイアス',logit:'ロジット',result:'モデルの候補',unknown:'未判定',threshold:'最大スコア ≥ 0.80 かつJ/Dスコア差 ≥ 0.20で分類します。',actual:'現在：最大 {score}、差 {margin}。',caution:'スコアは未校正です。原画像領域を説明し、存在や欠陥を確定せず、保存した分類や輪郭を変更しません。',pool:'12×12×64 → 全体／中心6×6の平均プーリング → 128特徴 → 全結合 → softmax → しきい値。',cached:'キャッシュを使用 · 新しい推論なし',timing:'実際のCNN推論 {ms} ms · 輪郭1件のみ',source:'原画像RGB SHA',shape:'テンソル',export:'CNN説明を書き出す',reference:'可視化の参考：CNN Explainer'}
 };
 const t=(k,p={})=>words[I.getLanguage().startsWith('zh')?'zh':I.getLanguage()==='ja'?'ja':'en'][k].replace(/\{(\w+)\}/g,(_,k)=>p[k]??'');
 const el=(tag,text,className)=>{const e=document.createElement(tag);if(text!=null)e.textContent=text;if(className)e.className=className;return e};
 const panel=el('section',null,'cnn-panel');panel.id='cnnPanel';panel.innerHTML='<div class="cnn-bar"><h2 id="cnnTitle"></h2><button id="cnnToggle" aria-expanded="false" aria-controls="cnnBody"></button></div><p id="cnnIntro" class="cnn-note"></p><div id="cnnBody" hidden><p id="cnnStatus" class="assist-status cnn-loading" role="status"></p><div id="cnnContent"></div></div>';$('reviewWorkspace').after(panel);
 let open=false,picked=null,hasSelection=false,timer=null,worker=null,workerTask=null,serial=0,inflight=false,inflightKey=null,retryAfterFlight=false,sourcePin=null,shownKey=null,current=null,channelPage=0,layerIndex=0,kind='activation',notice='pick';
 const cache=new Map();
 const selected=()=>hasSelection?picked:A.state().selectedId;
 function key(){const s=A.state(),m=$('classModel').value,id=selected();return s.valid&&id&&m!=='off'?[s.epoch,s.resultRevision,s.model.sourcePixelSHA256,m,id].join(':'):null}
 function stopWorker(){if(worker){worker.terminate();worker=null}if(workerTask){workerTask.reject(Error('Explanation cancelled'));workerTask=null}}
 function updateLabels(){ $('cnnTitle').textContent=t('title');$('cnnToggle').textContent=t(open?'close':'open');$('cnnToggle').setAttribute('aria-expanded',String(open));$('cnnIntro').textContent=t('intro');$('cnnBody').hidden=!open;if(!current)$('cnnStatus').textContent=t(notice); }
 function clearView(){current=null;shownKey=null;$('cnnContent').replaceChildren()}
 function inspectState(){
  const s=A.state(),pin=s.valid?[s.epoch,s.resultRevision,s.model.sourcePixelSHA256].join(':'):null;
  if(pin!==sourcePin){sourcePin=pin;cache.clear();clearView();stopWorker()}
  updateLabels();if(!open)return;
  if(!s.valid){notice='process';clearView();updateLabels();return}
  if(s.busy){notice='wait';$('cnnStatus').textContent=t(notice);return}
  if($('classModel').value==='off'){notice='model';clearView();stopWorker();updateLabels();return}
  if(!selected()){notice='pick';clearView();updateLabels();return}
  const wanted=key();if(shownKey===wanted)return;
  if(cache.has(wanted)){const v=cache.get(wanted);cache.delete(wanted);cache.set(wanted,v);shownKey=wanted;current=v;render(true);return}
  if(inflight&&inflightKey===wanted)return;
  clearTimeout(timer);timer=setTimeout(load,220);
 }
 function runWorker(input,modelId,requestKey){
  if(!worker){worker=new Worker(new URL('cnn-worker.js?release=v25-manual-model-20261216-1',document.baseURI));worker.onmessage=({data})=>{const p=workerTask;if(!p||p.id!==data.id)return;workerTask=null;data.ok?p.resolve(data):p.reject(Error(data.error))};worker.onerror=e=>{const p=workerTask;workerTask=null;p?.reject(Error(e.message||'CNN worker failed'));worker?.terminate();worker=null}}
  return new Promise((resolve,reject)=>{const id=++serial;workerTask={id,resolve,reject};worker.postMessage({id,key:requestKey,modelId,input:input.buffer},[input.buffer])});
 }
 async function load(){
  if(!open||document.visibilityState==='hidden'||A.state().busy||!key())return;if(inflight){retryAfterFlight=true;return}
  const requestKey=key(),id=selected(),modelId=$('classModel').value;inflight=true;inflightKey=requestKey;clearView();notice='loading';updateLabels();
  try{
   const crop=await A.explainCrop(id,modelId);if(!open||key()!==requestKey)return;
   const response=await runWorker(new Float32Array(crop.input),modelId,requestKey);if(!open||key()!==requestKey)return;
   const r=response.result;if(response.key!==requestKey||r.schema_version!=='imprint-cnn-explanation-v1'||r.model_id!==modelId||r.base_model_sha256!==crop.modelSHA256||r.explanation_only!==true||r.layers?.length!==3)throw Error('CNN response source/model mismatch');
   current={...r,instance_id:id,source_pixel_sha256:crop.sourcePixelSHA256,result_revision:crop.resultRevision,crop:crop.crop,rgb:new Uint8Array(crop.rgb)};
   cache.set(requestKey,current);while(cache.size>4)cache.delete(cache.keys().next().value);shownKey=requestKey;render(false);
  }catch(e){if(open&&key()===requestKey){$('cnnStatus').textContent=t('error')+String(e.message||e);notice='pick'}}
  finally{inflight=false;inflightKey=null;const retry=retryAfterFlight;retryAfterFlight=false;if(open&&key()&&(key()!==requestKey||retry))inspectState()}
 }
 function heat(data,side,offset=0){
  const c=el('canvas');c.width=c.height=side;const q=c.getContext('2d'),image=q.createImageData(side,side);let min=Infinity,max=-Infinity;
  for(let i=0;i<side*side;i++){min=Math.min(min,data[offset+i]);max=Math.max(max,data[offset+i])}
  const span=max-min;for(let i=0;i<side*side;i++){const n=span>0?(data[offset+i]-min)/span:0,p=i*4;image.data[p]=Math.round(20+235*n);image.data[p+1]=Math.round(35+203*n);image.data[p+2]=Math.round(64+50*(1-n));image.data[p+3]=255}q.putImageData(image,0,0);return {canvas:c,min,max};
 }
 function rgbCanvas(bytes){const c=el('canvas');c.width=c.height=96;const q=c.getContext('2d'),im=q.createImageData(96,96);for(let i=0;i<96*96;i++){im.data[i*4]=bytes[i*3];im.data[i*4+1]=bytes[i*3+1];im.data[i*4+2]=bytes[i*3+2];im.data[i*4+3]=255}q.putImageData(im,0,0);return c}
 function render(cached=false){
  if(!current)return;updateLabels();const data=current,content=$('cnnContent');content.replaceChildren();$('cnnStatus').textContent=data.instance_id;
  const flow=el('div',null,'cnn-flow'),input=el('div',null,'cnn-stage');input.append(el('span',t('input')),rgbCanvas(data.rgb),el('small','96 × 96 × 3'));flow.append(input);
  data.layers.forEach((layer,index)=>{flow.append(el('span','→','cnn-bridge'));const b=el('button',null,'cnn-stage');b.setAttribute('aria-pressed',String(index===layerIndex));b.setAttribute('aria-label','Conv '+(index+1));b.append(el('span','Conv '+(index+1)+' + ReLU'),heat(layer.activation,layer.shape[2]).canvas,el('small',layer.shape.slice(1).join(' × ')));b.onclick=()=>{layerIndex=index;channelPage=0;render(cached)};flow.append(b)});content.append(flow,el('p',t('pool'),'cnn-note'));
  const controls=el('div',null,'cnn-gallery-controls'),operation=el('select');operation.id='cnnOperation';operation.setAttribute('aria-label',t('conv')+' / ReLU');for(const [value,label] of [['activation','relu'],['conv','conv']]){const o=el('option',t(label));o.value=value;operation.append(o)}operation.value=kind;operation.onchange=()=>{kind=operation.value;render(cached)};
  const channels=data.layers[layerIndex].shape[1],pages=Math.ceil(channels/8),prev=el('button',t('previous')),next=el('button',t('next'));channelPage=Math.min(channelPage,pages-1);prev.disabled=channelPage===0;next.disabled=channelPage===pages-1;prev.onclick=()=>{channelPage--;render(cached)};next.onclick=()=>{channelPage++;render(cached)};
  controls.append(el('strong','Conv '+(layerIndex+1)),operation,prev,el('span',t('range',{from:channelPage*8+1,to:Math.min(channels,(channelPage+1)*8),total:channels})),next);content.append(controls);
  const gallery=el('div',null,'cnn-gallery'),layer=data.layers[layerIndex],side=layer.shape[2];gallery.id='cnnGallery';
  for(let i=channelPage*8;i<Math.min(channels,(channelPage+1)*8);i++){const tile=el('div',null,'cnn-channel'),map=heat(layer[kind],side,i*side*side);tile.append(map.canvas,el('span',t('channel')+' '+(i+1)),el('small','min '+map.min.toPrecision(3)+' / max '+map.max.toPrecision(3)));gallery.append(tile)}content.append(gallery,el('p',t('legend'),'cnn-note'));
  content.append(el('h3',t('decision')));const decisions=el('div',null,'cnn-decision');for(let i=0;i<2;i++){const name=i?'Drain':'Jet',p=data.parts[i],card=el('div',null,'cnn-score'+(i?' drain':'')),bar=el('progress');bar.max=1;bar.value=data.class_scores[name];bar.setAttribute('aria-label',name+' score');card.append(el('strong',(i?'D':'J')+' · '+(100*data.class_scores[name]).toFixed(2)+'%'),bar);for(const [label,value] of [['context',p.context],['center',p.center],['bias',p.bias],['logit',data.logits[i]]])card.append(el('div',t(label)+': '+value.toFixed(4)));decisions.append(card)}content.append(decisions);
  const result=el('div',null,'cnn-result');result.append(el('strong',t('result')+': '+(data.physical_role==='Jet'?'J':data.physical_role==='Drain'?'D':t('unknown'))),el('div',t('threshold')),el('div',t('actual',{score:data.confidence.toFixed(4),margin:data.margin.toFixed(4)})));content.append(result,el('p',t('caution'),'cnn-note'),el('p',cached?t('cached'):t('timing',{ms:data.inference_ms.toFixed(1)}),'cnn-timing'));
  const provenance=el('details'),summary=el('summary',t('source'));provenance.append(summary,el('p',data.source_pixel_sha256+'\n'+data.model_id+'\n'+data.base_model_sha256,'cnn-detail'));content.append(provenance);
  const exportButton=el('button',t('export'));exportButton.id='cnnExport';exportButton.onclick=()=>{const snapshot={...data,layers:data.layers.map(l=>({...l,conv:Array.from(l.conv),activation:Array.from(l.activation)})),rgb:Array.from(data.rgb),draft_only:true,does_not_train:true};A.download(new Blob([JSON.stringify(snapshot)],{type:'application/json'}),'cnn_explanation.json')};content.append(exportButton);
  const reference=el('a',t('reference'),'cnn-note');reference.href='https://poloclub.github.io/cnn-explainer/';reference.target='_blank';reference.rel='noopener noreferrer';const footer=el('p');footer.append(reference);content.append(footer);
 }
 $('cnnToggle').onclick=()=>{open=!open;if(!open){clearTimeout(timer);stopWorker()}else if(inflight)retryAfterFlight=true;updateLabels();if(open)inspectState()};
 document.addEventListener('imprint-contour-selection',e=>{hasSelection=true;picked=e.detail.ids.at(-1)||null;inspectState()});
 document.addEventListener('imprint-review-reset',()=>{hasSelection=false;picked=null;sourcePin=null;clearView();cache.clear();clearTimeout(timer);stopWorker();notice='process';updateLabels()});
 document.addEventListener('imprint-review-state',inspectState);document.addEventListener('imprint-review-frame',inspectState);
 $('language').addEventListener('change',()=>{updateLabels();if(current)render(true)});
 document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden'){clearTimeout(timer);stopWorker()}else inspectState()});
 window.addEventListener('pagehide',stopWorker);updateLabels();
})();
