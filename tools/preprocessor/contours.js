'use strict';
// Extend the existing V2.2 application; the geometry/phase mode and its Worker
// remain available. Scientific computation belongs to Python, never this UI.
const CP=(()=>{
  const t=(k,p)=>I.t(k,p), settings=$('contourSettings');
  let encodedOriginal=null,pyWorker=null,pySequence=0,epoch=0,model=null,sourcePoints=null,rectifiedPoints=null;
  let tasks=new Map(),selectedId=null,preferredInstanceId=null,page=0,lastProgress=null,progressTimer=null;
  let missingSelected=null,missingPage=0,missingKind='all',missingConfidence=0,showMissingMarkers=true;
  let resultRevision=null,classificationJobId=null,classifying=false,classifierFailure=null,automaticRequest=false;
  const CLASSIFIER_SHA='08e9e1ac25db1ffea3c82f63fa00ef33a500a90f3999b5423726aa4e9e82c8a7';
  const PAGE_SIZE=100,paths=new Map();
  const instanceKey=c=>String(c.instanceId??c.stableInstanceId??c.id);
  const isPython=()=>$('processingMode').value==='python_contours';
  const numeric=(key,value,min,max,step='1')=>`<label><span data-i18n="${key}">${t(key)}</span><input id="py_${key}" type="number" value="${value}" min="${min}" max="${max}" step="${step}" data-py-param></label>`;
  const option=(value,key)=>`<option value="${value}" data-i18n="${key}">${t(key)}</option>`;
  const selectControl=(key,options)=>`<label><span data-i18n="${key}">${t(key)}</span><select id="py_${key}" data-py-param>${options}</select></label>`;
  const check=(key,checked=true,param=true)=>`<label class="check"><input id="${param?'py_':''}${key}" type="checkbox" ${checked?'checked':''} ${param?'data-py-param':''}><span data-i18n="${key}">${t(key)}</span></label>`;
  settings.innerHTML=
    '<div class="row">'+selectControl('tileSize',[128,192,256,384,512].map(v=>option(v,String(v))).join(''))+selectControl('overlap',[.5,.75].map(v=>`<option value="${v}">${v*100}%</option>`).join(''))+'</div>'+
    selectControl('boundaryTarget',option('outer-visible-including-dark-rim','outerVisibleBoundary')+option('appearance-default','appearanceDefaultBoundary'))+
    check('jointFit')+check('recoverVisible')+selectControl('maxRefinementRounds',[1,2,3,4,5].map(v=>`<option value="${v}">${v}</option>`).join(''))+check('diagnostics',false)+
    numeric('jointSearchGap',.12,0,8,'.02')+numeric('separationGap',.8,0,8,'.05')+selectControl('analysisRasterScale',[1,2,3,4].map(v=>`<option value="${v}">${v}×</option>`).join(''))+'<p id="py_rasterInfo" class="hint"></p>'+
    `<p class="hint" data-i18n="jointFitHint">${t('jointFitHint')}</p>`+
    check('autoScale')+`<p class="hint" data-i18n="autoScaleHint">${t('autoScaleHint')}</p><p id="py_autoScaleInfo" class="hint" role="status" hidden></p>`+
    numeric('backgroundRadius',14,1,512,'.5')+numeric('contrast',47,1,127,'.5')+numeric('noiseRemoval',.36,0,3,'.05')+
    selectControl('binarization',option('otsu','otsu')+option('manual','manual')+option('adaptive','adaptive'))+
    numeric('finalThreshold',127,0,255)+numeric('localBlockSize',65,3,511,'2')+numeric('adaptiveOffset',5,-64,64,'.5')+
    selectControl('polarity',option('bright','bright')+option('dark','dark'))+`<p class="hint" data-i18n="contourPolarityHint">${t('contourPolarityHint')}</p>`+check('invert',false)+
    selectControl('morphology',['none','open','close','open_close'].map(v=>option(v,v)).join(''))+numeric('morphologySize',3,1,15,'2')+
    '<div class="row">'+numeric('minimumArea',12,0,100000000,'.5')+numeric('maximumArea',10000,0,100000000,'.5')+'</div>'+
    '<div class="row">'+numeric('minimumWidth',2,0,100000,'.5')+numeric('maximumWidth',256,0,100000,'.5')+'</div>'+
    '<div class="row">'+numeric('minimumHeight',2,0,100000,'.5')+numeric('maximumHeight',256,0,100000,'.5')+'</div>'+
    check('splitMerged')+check('overlapSuppression')+numeric('overlapIoU',.65,.1,1,'.05')+check('borderExclusion')+check('includeInternal',false)+check('fitOuter')+check('edgeRefinement')+
    numeric('reflectionSuppression',.85,0,1,'.05')+
    numeric('featurePitch',0,0,512,'.5')+
    `<details id="py_dimensionControls"><summary data-i18n="outputDimensions">${t('outputDimensions')}</summary><div class="row">`+numeric('outputWidth',0,0,8192)+numeric('outputHeight',0,0,8192)+'</div></details>'+`<p id="py_sizeInfo" class="hint" role="status"></p><button id="py_useRecommendedSize" type="button" hidden></button>`+
    `<p class="hint" data-i18n="unitsHint">${t('unitsHint')}</p>`;
  $('py_tileSize').value='192';$('py_overlap').value='0.75';$('py_maxRefinementRounds').value='1';$('py_analysisRasterScale').value='2';
  function sizePlan(){return RectifiedSizePlan.dimensions(roi,Number($('py_outputWidth').value),Number($('py_outputHeight').value),Number($('py_analysisRasterScale').value))}
  function sizeUI(){
    const plan=original?sizePlan():null,info=$('py_sizeInfo'),button=$('py_useRecommendedSize');
    info.textContent=plan?(plan.width?t(plan.error||'sizeReady',plan.errorParams||plan)+(plan.largeImage&&!plan.error?' '+t('sizeMemoryNotice',plan):''):t(plan.error)):'';
    info.classList.toggle('input-warning',!!plan?.error);
    button.hidden=(!plan?.error&&!plan?.largeImage)||!plan?.canRecommend;button.disabled=busy;
    if(plan?.canRecommend)button.textContent=t('applyRecommendedSize',plan);
  }
  $('py_useRecommendedSize').onclick=()=>{
    const plan=sizePlan();if(!plan.canRecommend||busy)return;
    $('py_outputWidth').value=plan.recommendedWidth;$('py_outputHeight').value=plan.recommendedHeight;
    markDirty();$('py_dimensionControls').open=true;status('sizeAccepted',{width:plan.recommendedWidth,height:plan.recommendedHeight});
  };
  $('contourDisplay').innerHTML=check('showLines',true,false)+check('showBoxes',true,false)+check('showIds',true,false)+check('showReview',true,false);
  const sizeLabel=document.createElement('label');sizeLabel.className='check';
  sizeLabel.innerHTML=`<span data-i18n="labelSize">${t('labelSize')}</span><select id="labelSize"><option>10</option><option selected>13</option><option>16</option><option>20</option></select>`;
  $('contourDisplay').append(sizeLabel);
  const inputWarning=document.createElement('p');inputWarning.id='inputWarning';inputWarning.className='input-warning';inputWarning.hidden=true;$('import').after(inputWarning);
  const missingButton=document.createElement('button');missingButton.id='findMissing';missingButton.className='primary contour-only';missingButton.textContent=t('findMissing');
  $('contourDisplay').before(missingButton);
  const recoveryActions=document.createElement('div');recoveryActions.className='row contour-only recovery-actions';
  for(const [id,key,selectedOnly] of [['recoverSelected','recoverSelected',true],['recoverAllVisible','recoverAllVisible',false]]){
    const button=document.createElement('button');button.id=id;button.dataset.i18n=key;button.textContent=t(key);button.onclick=()=>recoverCandidates(selectedOnly);recoveryActions.append(button);
  }
  missingButton.after(recoveryActions);
  const pointHint=document.createElement('div');pointHint.id='pointHint';pointHint.className='subtle';pointHint.textContent=t('pointHint');$('contourDisplay').after(pointHint);
  const missingBox=document.createElement('div');missingBox.id='missingResults';missingBox.className='contour-only';$('contourResults').after(missingBox);
  const exportSelect=document.createElement('label');exportSelect.className='contour-export contour-only';
  exportSelect.innerHTML=`<span data-i18n="exportType">${t('exportType')}</span><select id="exportType">`+
    ['currentImage','overlayPng','binaryPng','acceptedMaskPng','grayPng','contourJson','contourCsv','paramsJson','stageImages','debugBundle','missingJson','missingCsv'].map(k=>option(k,k)).join('')+'</select>';
  $('export').before(exportSelect);
  function params(){
    const out={};
    for(const el of settings.querySelectorAll('[data-py-param]')){
      const key=el.id.slice(3);out[key]=el.type==='checkbox'?el.checked:el.tagName==='SELECT'&&!['tileSize','overlap','maxRefinementRounds','analysisRasterScale'].includes(key)?el.value:Number(el.value);
    }
    out.thresholdMode=out.binarization;delete out.binarization;
    out.threshold=out.finalThreshold;delete out.finalThreshold;
    return out;
  }
  function autoScaleUI(){
    const auto=$('py_autoScale').checked;
    for(const key of ['backgroundRadius','noiseRemoval','maximumArea','maximumWidth','maximumHeight'])$('py_'+key).disabled=busy||auto;
    const info=$('py_autoScaleInfo'),plan=model?.scalePlan;
    info.hidden=dirty||!plan||!auto;
    if(info.hidden){info.textContent='';return}
    if(!plan.active){info.textContent=t('autoScaleInactive');return}
    const effective={...model.parameters,...plan.overrides},values={};
    for(const key of ['backgroundRadius','noiseRemoval','maximumArea','maximumWidth','maximumHeight']){
      const value=Number(effective[key]);values[key]=Number.isFinite(value)?String(Number(value.toFixed(3))):'—';
    }
    info.textContent=t('autoScaleApplied',values);
    if(plan.segmentationStrategy==='original_photo_center_topology')info.textContent+=' '+t('autoScalePhotoSplit');
  }
  function modeUI(){
    const yes=isPython();$('legacySettings').hidden=yes;$('pythonHint').hidden=!yes;settings.hidden=!yes;
    document.querySelectorAll('.contour-only').forEach(el=>el.hidden=!yes);
    $('py_finalThreshold').disabled=busy||$('py_binarization').value!=='manual';
    $('py_localBlockSize').disabled=busy||$('py_binarization').value!=='adaptive';
    $('py_adaptiveOffset').disabled=busy||$('py_binarization').value!=='adaptive';
    $('py_morphologySize').disabled=busy||$('py_morphology').value==='none';
    $('py_overlapIoU').disabled=busy||!$('py_overlapSuppression').checked;
    $('py_jointFit').disabled=busy||!$('py_fitOuter').checked;
    autoScaleUI();
    missingButton.disabled=busy||dirty||!model;
    missingButton.textContent=t('findMissing');
    const candidates=model?.missingPoints?.candidates||[],selected=candidates.find(c=>c.id===missingSelected);
    $('recoverSelected').disabled=busy||dirty||selected?.kind!=='visible_untraced';
    $('recoverAllVisible').disabled=busy||dirty||!candidates.some(c=>c.kind==='visible_untraced'&&missingMatches(c));
    document.querySelector('[data-view="binary"]').textContent=t(yes?'candidateBinaryView':'binary');
    const scale=Number($('py_analysisRasterScale').value),gap=Number($('py_separationGap').value),safe=gap>0?Math.ceil(Math.SQRT2/gap):'∞',rasterHint=$('py_rasterInfo');
    rasterHint.textContent=t(scale*gap>=Math.SQRT2?'rasterGridHint':'rasterGapWarning',{scale,gap,minimum:safe});rasterHint.classList.toggle('input-warning',scale*gap<Math.SQRT2);
    const marked=/overlay|contour|binary|preprocessed|mask|轮廓|叠加|二值/i.test(sourceName)||model?.warnings?.includes('annotated_source_warning');
    inputWarning.hidden=!marked;inputWarning.textContent=t('annotated_source_warning');
    sizeUI();classifierUI();document.dispatchEvent(new CustomEvent('imprint-review-state'));
    updateExport();
  }
  function terminate(reason='cancelled'){
    epoch++;if(pyWorker)pyWorker.terminate();pyWorker=null;
    for(const task of tasks.values())task.reject(uiError(reason));tasks.clear();
    $('cancelProcess').hidden=true;$('computeProgress').hidden=true;
  }
  function reset(){
    document.dispatchEvent(new CustomEvent('imprint-review-reset'));
    resultRevision=null;classificationJobId=null;classifierFailure=null;classifying=false;model=null;sourcePoints=null;rectifiedPoints=null;selectedId=null;missingSelected=null;missingPage=0;page=0;paths.clear();
    missingButton.disabled=true;$('recoverSelected').disabled=true;$('recoverAllVisible').disabled=true;$('computeProgress').hidden=true;lastProgress=null;renderTable();renderMissing();
  }
  const oldDirty=markDirty;
  markDirty=function(){
    if(selectedId)preferredInstanceId=selectedId;
    if(busy&&pyWorker)terminate();
    epoch++;reset();oldDirty();modeUI();
    if(original&&isPython())status('rerunHint');
  };
  const oldAdd=add;
  add=async function(blob,name){const bytes=await blob.arrayBuffer();await oldAdd(blob,name);preferredInstanceId=null;encodedOriginal=bytes};
  const oldUpdate=updateExport;
  updateExport=function(){
    if(!isPython()){$('export').textContent=t('export');oldUpdate();return}
    $('export').textContent=t('exportSelected');
    const type=$('exportType')?.value||'currentImage';
    $('export').disabled=busy||dirty||!model||(type==='currentImage'&&activeView==='original');
  };
  const oldLabels=labels;labels=function(){oldLabels();modeUI()};
  function renderProgress(){
    if(!lastProgress)return;
    const keys={binary:'binaryStage',complete:'completeStage'};
    const {stage,percent,current,total}=lastProgress;
    status('pipelineProgress',{stage:t(keys[stage]||stage),percent,detail:total?`${current} / ${total}`:''});
    $('computeProgress').value=percent;
  }
  function makeWorker(){
    if(pyWorker)return;
    pyWorker=new Worker(new URL('contour-worker.js?release=v26-neural-candidates-20261217',document.baseURI));
    pyWorker.onmessage=({data})=>{
      if(data.type==='progress'){lastProgress=data;renderProgress();return}
      if(data.type==='diagnostic'){console.debug(data.message);return}
      const task=tasks.get(data.id);if(!task)return;tasks.delete(data.id);
      if(data.ok)task.resolve(data);else{const error=Error(data.error||'Python processing failed');if(data.errorKind==='validation'||data.errorKind==='module-version-mismatch'){error.uiKey=data.errorKind==='validation'?'pythonValidation':'runtimeVersionMismatch';error.uiParams={message:data.error}}task.reject(error)}
    };
    pyWorker.onerror=e=>{
      for(const task of tasks.values())task.reject(Error(e.message||'Python Worker failed'));tasks.clear();
      pyWorker?.terminate();pyWorker=null;
    };
  }
  function call(message,transfers=[]){
    makeWorker();const id=++pySequence;
    return new Promise((resolve,reject)=>{tasks.set(id,{resolve,reject});pyWorker.postMessage({...message,id},transfers)})
  }
  async function commit(response,turn=epoch){
    const nextCache={grayscale:{blob:new Blob([response.grayscale],{type:'image/png'})},binary:{blob:new Blob([response.binary],{type:'image/png'})}};
    for(const value of Object.values(nextCache))value.image=await pngImage(value.blob);
    if(turn!==epoch)throw uiError('cancelled');
    sourcePoints=new Float64Array(response.sourcePoints);rectifiedPoints=new Float64Array(response.rectifiedPoints);
    resultRevision=response.resultRevision??null;classificationJobId=null;classifierFailure=null;model=response.result;cache=nextCache;dirty=false;hasResult=true;paths.clear();missingSelected=null;missingPage=0;
    selectedId=model.contours.some(c=>instanceKey(c)===preferredInstanceId)?preferredInstanceId:null;
    page=selectedId?Math.floor(model.contours.findIndex(c=>instanceKey(c)===selectedId)/PAGE_SIZE):0;
    shown=original;setView('final');fit();renderTable();renderMissing();modeUI();document.dispatchEvent(new CustomEvent('imprint-review-frame'));
  }
  const oldProcess=$('process').onclick;
  $('process').onclick=()=>{
    if(!isPython())return oldProcess();
    return work(async()=>{
      if(!original||!encodedOriginal)throw uiError('needOriginal');if(roi.length!==4)throw uiError('needCorners');
      const plan=sizePlan();if(plan.error){$('py_dimensionControls').open=true;throw uiError(plan.error,plan.errorParams||plan)}
      const turn=++epoch,autoPreset=automaticRequest;automaticRequest=false;dirty=true;hasResult=false;cache={};reset();
      $('cancelProcess').hidden=false;$('computeProgress').hidden=false;$('computeProgress').value=0;
      status('runtime');
      try{
        const bytes=encodedOriginal.slice(0);
        const response=await call({type:'process',bytes,roiCorners:roi.map(p=>p.slice()),params:params(),autoPreset},[bytes]);
        if(turn!==epoch)throw uiError('cancelled');
        await commit(response,turn);
        status('pythonComplete');
        renderStatus();
      }finally{$('cancelProcess').hidden=true;$('computeProgress').hidden=true;modeUI()}
    });
  };
  $('cancelProcess').onclick=()=>{terminate();reset();dirty=true;hasResult=false;cache={};status('cancelled');updateExport()};
  settings.querySelectorAll('[data-py-param]').forEach(el=>el.oninput=markDirty);
  $('processingMode').oninput=()=>{markDirty();if(original){shown=original;setView('original');fit()}};
  $('exportType').onchange=updateExport;
  missingButton.onclick=()=>work(async()=>{
    if(!model||dirty)throw uiError('needProcess');
    missingButton.disabled=true;
    const turn=epoch;$('cancelProcess').hidden=false;$('computeProgress').hidden=false;
    try{
      const response=await call({type:'missing'});
      if(turn!==epoch)throw uiError('cancelled');
      model.missingPoints=response.missing;missingSelected=null;missingPage=0;
      shown=original;setView('final');fit();renderMissing();status('missingReady',{count:model.missingPoints.candidates.length});
    }finally{$('cancelProcess').hidden=true;$('computeProgress').hidden=true}
  });
  function recoverCandidates(selectedOnly){return work(async()=>{
    if(!model||dirty)throw uiError('needProcess');
    const candidates=(model.missingPoints?.candidates||[]).filter(c=>c.kind==='visible_untraced'&&(selectedOnly?c.id===missingSelected:missingMatches(c)));
    if(!candidates.length)throw uiError('noVisibleRecovery');
    const turn=epoch;preferredInstanceId=selectedId;$('cancelProcess').hidden=false;$('computeProgress').hidden=false;status('recoveryRunning');modeUI();
    try{
      const response=await call({type:'recoverVisible',candidateIds:candidates.map(c=>c.id)});if(turn!==epoch)throw uiError('cancelled');await commit(response,turn);
      if(selectedOnly){const point=candidates[0],owner=model.contours.find(c=>ctx.isPointInPath(path(c),point.x,point.y));if(owner)select(instanceKey(owner),true)}
      status('recoveryComplete');
    }
    finally{$('cancelProcess').hidden=true;$('computeProgress').hidden=true;modeUI()}
  })}
  const CLASSIFIER_CATALOG=Object.freeze({'jet-drain-res9-transfer':'cb06557a5c18879e68301a56d3c2d0806c3cf1bcb56829bdfb13402be4d834f6','jet-drain-manual2000':'50922774c0e862f58a95e73099cfb7cceb81b4df65755bdf1a6502fa0f48975e','jet-drain-v3':CLASSIFIER_SHA,'jet-drain-trained64':'ddcc82407813ed8816857088bc19948fa3d00162ffce403119afed0475a6fcb6'});
  function classifierEnabled(){return !!CLASSIFIER_CATALOG[$('classModel').value]}
  function classificationActive(){return classifierEnabled()&&!dirty&&!classifierFailure&&model?.classification?.model_id===$('classModel').value}
  function prediction(c){return c?.physical_role_prediction||null}
  function storedRole(c){const role=c.physicalRole??c.physical_role;return ['Jet','Drain'].includes(role)?role:'unknown'}
  function displayRole(c){return storedRole(c)!=='unknown'?storedRole(c):classificationActive()?prediction(c)?.physical_role||'unknown':'unknown'}
  function roleTag(c){const role=displayRole(c);return role==='Jet'?'J':role==='Drain'?'D':'?'}
  function classificationView(){return{active:classificationActive(),selectedModel:$('classModel').value,lastDiagnosticSuggestion:!!model?.classification,workerRequestId:classificationJobId,resultRevision,sourcePixelSHA256:model?.sourcePixelSHA256??null,modelSHA256:model?.classification?.onnx_sha256??null,checkpointSHA256:model?.classification?.checkpoint_sha256??null,probabilitiesCalibrated:false,independentAccuracy:null,geometryChanged:false}}
  function exportClassification(){return model?.classification?{...model.classification,active:classificationActive(),lastDiagnosticSuggestion:true,worker_request_id:classificationJobId}:null}
  function predictionFields(c){const p=prediction(c),report=model?.classification;return{classificationActive:classificationActive()&&!!p,predictedPhysicalRole:p?.physical_role??'unknown',classificationReason:p?.reason??'not_classified',classificationConfidence:p?.confidence??null,classificationScores:p?.class_scores??null,classificationModelId:report?.model_id??null,classificationModelSHA256:report?.onnx_sha256??null,classificationCheckpointSHA256:report?.checkpoint_sha256??null,classificationSourcePixelSHA256:report?.source_pixel_sha256??null,classificationResultRevision:report?.result_revision??null,lastDiagnosticSuggestion:p?{...p}:null}}
  function classifierUI(){
    $('classifierPanel').hidden=!isPython();$('classModel').disabled=busy;
    $('classModelNote').hidden=$('classModel').value!=='jet-drain-res9-transfer';$('classModelNote').textContent=t('res9TransferNote');
    $('classify').disabled=busy||dirty||!model||!classifierEnabled()||resultRevision==null;
    const report=model?.classification,counts={Jet:0,Drain:0,unknown:0};for(const p of report?.predictions||[])counts[p.physical_role]++;
    const state=classifying?'classificationRunning':classifierFailure?'classificationFailed':report?classificationActive()?'classificationReady':'classificationOffRetained':classifierEnabled()?'classificationWaiting':'classificationOff';
    $('classificationStatus').textContent=t(state,classifierFailure?{message:classifierFailure}:counts);$('classificationStatus').classList.toggle('input-warning',!!classifierFailure);
    $('classificationMeta').textContent=report?t('classificationProvenance',{model:report.model_id,request:classificationJobId,revision:resultRevision,modelSHA:report.onnx_sha256,sourceSHA:report.source_pixel_sha256}):t('classifierExpectedModel',{modelSHA:CLASSIFIER_CATALOG[$('classModel').value]||CLASSIFIER_SHA});
  }
  function acceptClassification(response,turn,reference,revision){
    const report=response.classification;
    if(turn!==epoch||reference!==model||revision!==resultRevision||response.resultRevision!==revision||!classifierEnabled())throw uiError('classificationStale');
    if(!report||report.schema_version!=='imprint-physical-role-predictions-v1'||report.model_id!==$('classModel').value||report.onnx_sha256!==CLASSIFIER_CATALOG[$('classModel').value]||report.source_pixel_sha256!==model.sourcePixelSHA256||report.source_encoded_sha256!==model.sourceFileSHA256||report.result_revision!==revision||report.independent_metrics!==null||report.classification_never_confirms_presence_or_outer!==true||report.probabilities_calibrated!==false||!Array.isArray(report.predictions))throw uiError('classificationMismatch');
    const rows=[...model.contours,...(model.outerBoundaryReviews||[]),...(model.sourcePositionReviews||[])],known=new Set(rows.map(instanceKey)),map=new Map();
    for(const p of report.predictions){if(!known.has(p.instance_id)||map.has(p.instance_id)||!['Jet','Drain','unknown'].includes(p.physical_role)||p.changes_geometry!==false||p.confidence!=null&&(!Number.isFinite(p.confidence)||p.confidence<0||p.confidence>1))throw uiError('classificationMismatch');map.set(p.instance_id,p)}
    // One atomic UI commit after every frame/model/ID check. Authoritative role,
    // polygon, points, masks, area and labels are never assigned here.
    for(const row of rows)if(map.has(instanceKey(row)))row.physical_role_prediction=structuredClone(map.get(instanceKey(row)));
    model.classification=structuredClone(report);classificationJobId=response.id;classifierFailure=null;
  }
  $('classModel').onchange=()=>{classifierFailure=null;classifierUI();renderTable();draw();status(classifierEnabled()?'classificationSelected':'classificationDisabled')};
  $('classify').onclick=()=>work(async()=>{
    if(!model||dirty||resultRevision==null)throw uiError('needProcess');if(!classifierEnabled())throw uiError('classificationSelectModel');
    const turn=epoch,reference=model,revision=resultRevision;classifying=true;classifierFailure=null;lastProgress=null;$('computeProgress').hidden=false;$('computeProgress').value=0;classifierUI();status('classificationRunning');
    try{const response=await call({type:'classify',modelId:$('classModel').value,sourcePixelSHA256:model.sourcePixelSHA256,resultRevision:revision});acceptClassification(response,turn,reference,revision);renderTable();draw();status('classificationComplete')}
    catch(error){if(turn!==epoch)throw uiError('cancelled');classifierFailure=error.uiKey?t(error.uiKey,error.uiParams):String(error.message||error);throw uiError('classificationFailed',{message:classifierFailure})}
    finally{classifying=false;$('computeProgress').hidden=true;lastProgress=null;classifierUI()}
  });

  function visible(c){return instanceKey(c)===selectedId||$('showReview').checked||c.status==='valid'}
  function path(c){
    const key=instanceKey(c);if(paths.has(key))return paths.get(key);
    const p=new Path2D(),off=c.vertexOffset*2,end=off+c.vertexCount*2;
    for(let j=off;j<end;j+=2)j===off?p.moveTo(sourcePoints[j],sourcePoints[j+1]):p.lineTo(sourcePoints[j],sourcePoints[j+1]);p.closePath();paths.set(key,p);return p;
  }
  function classColor(c){return {Jet:'#4ea3ff',Drain:'#ff6476',unknown:'#aeb8c0'}[displayRole(c)]}
  function paintOverlay(target,displayZoom=1,clip=null){
    if(!model)return;
    const lines=$('showLines').checked,boxes=$('showBoxes').checked,ids=$('showIds').checked;
    const fontSize=Number($('labelSize').value)/displayZoom;
    target.lineWidth=1.1/displayZoom;target.font=`${fontSize}px system-ui`;
    const labels=[];
    for(const c of model.contours){
      if(!visible(c))continue;
      if(clip&&(c.x>clip[2]||c.y>clip[3]||c.x+c.width<clip[0]||c.y+c.height<clip[1]))continue;
      const selected=instanceKey(c)===selectedId;
      target.strokeStyle=selected?'#fff28c':classColor(c);
      target.fillStyle=target.strokeStyle;
      target.lineWidth=(selected?3:1.1)/displayZoom;
      target.setLineDash(c.status==='review'&&!selected?[5/displayZoom,3/displayZoom]:[]);if(lines||selected)target.stroke(path(c));target.setLineDash([]);
      if(boxes||selected){target.setLineDash(selected?[]:[2/displayZoom,2/displayZoom]);target.strokeRect(c.x,c.y,c.width,c.height);target.setLineDash([])}
      if(ids||selected)labels.push({c,color:target.fillStyle});
    }
    // Draw every ID after all contours/boxes, in stable screen-pixel size.
    // Later geometry must not paint over an earlier object's label.
    for(const {c,color} of labels){
      const text=roleTag(c)+' '+String(c.id),width=target.measureText(text).width;
      const left=clip?clip[0]:0,top=clip?clip[1]:0,right=clip?clip[2]:model.sourceWidth,bottom=clip?clip[3]:model.sourceHeight;
      const x=Math.max(left+2/displayZoom,Math.min(c.x,right-width-2/displayZoom));
      const y=Math.max(top+fontSize+1/displayZoom,Math.min(c.y-2/displayZoom,bottom-2/displayZoom));
      target.fillStyle='#10231ed9';target.fillRect(x-1/displayZoom,y-fontSize,width+2/displayZoom,fontSize+3/displayZoom);
      target.fillStyle=color;target.fillText(text,x,y);
    }
    paintMissing(target,displayZoom,clip);
  }
  const oldDraw=draw;draw=function(){
    oldDraw();
    if(!model||dirty||!['overlay','final'].includes(activeView))return;
    ctx.save();ctx.translate(pan.x,pan.y);ctx.scale(zoom,zoom);
    paintOverlay(ctx,zoom,[-pan.x/zoom,-pan.y/zoom,(canvas.width-pan.x)/zoom,(canvas.height-pan.y)/zoom]);ctx.restore();
  };
  const oldInfo=info;info=function(){
    if(isPython()&&shown)$('imageInfo').textContent=activeView==='accepted_contour_mask'?t('analysisMaskInfo',{width:shown.width,height:shown.height,scale:model?.analysisRasterScale??model?.parameters?.analysisRasterScale??'?',rectifiedWidth:model?.width??0,rectifiedHeight:model?.height??0}):`${sourceName} · ${shown.width} × ${shown.height} px`;
    else oldInfo();
  };
  document.querySelectorAll('#contourDisplay input').forEach(el=>el.onchange=()=>{renderTable();draw()});
  $('labelSize').onchange=draw;
  const oldDown=canvas.onpointerdown;
  canvas.onpointerdown=event=>{
    if(model&&!dirty&&!busy&&['overlay','final'].includes(activeView)){
      const [x,y]=position(event);
      const missing=model.missingPoints?.candidates?.find(c=>missingVisible(c)&&Math.hypot(c.x-x,c.y-y)<Math.max(c.sourceRadius,9/zoom));
      if(missing){selectMissing(missing.id,true);return}
      const found=model.contours.filter(c=>visible(c)&&x>=c.x&&x<=c.x+c.width&&y>=c.y&&y<=c.y+c.height).sort((a,b)=>a.area-b.area).find(c=>ctx.isPointInPath(path(c),x,y));
      if(found)select(instanceKey(found),false);
    }
    oldDown(event);
  };
  const oldMove=canvas.onpointermove;
  canvas.onpointermove=event=>{
    oldMove(event);
    if(drag||!model||dirty||!['overlay','final'].includes(activeView))return;
    const [x,y]=position(event),c=model.contours.find(c=>visible(c)&&x>=c.x&&x<=c.x+c.width&&y>=c.y&&y<=c.y+c.height&&ctx.isPointInPath(path(c),x,y));
    pointHint.textContent=c?t('hoverContour',{id:c.id,x:c.centroidX.toFixed(2),y:c.centroidY.toFixed(2)}):t('hoverNoContour',{x:x.toFixed(2),y:y.toFixed(2)});
  };
  const oldViews=new Map();
  document.querySelectorAll('[data-view]').forEach(button=>{
    oldViews.set(button,button.onclick);
    button.onclick=()=>{
      if(!isPython())return oldViews.get(button)?.();
      return work(async()=>{
        const view=button.dataset.view;
        if(!original)throw uiError('needImage');
        if(view==='original'){shown=original;setView(view);fit();return}
        if(!model||dirty)throw uiError('needProcess');
        if(!['overlay','final'].includes(view)&&!cache[view]){
          const response=await call({type:'stage',name:view});const blob=new Blob([response.bytes],{type:'image/png'});cache[view]={blob,image:await pngImage(blob)};
        }
        shown=['overlay','final'].includes(view)?original:cache[view].image;setView(view);fit();status('pythonComplete');
      });
    };
  });
  function select(id,focus){
    const index=model.contours.findIndex(c=>instanceKey(c)===String(id)||c.id===id);if(index<0)return;
    selectedId=instanceKey(model.contours[index]);preferredInstanceId=selectedId;missingSelected=null;
    page=Math.floor(index/PAGE_SIZE);
    if(focus){
      const c=model.contours[index];shown=original;setView('final');
      zoom=Math.max(zoom,Math.min(8,canvas.width/(c.width*5),canvas.height/(c.height*5)));
      pan={x:canvas.width/2-c.centroidX*zoom,y:canvas.height/2-c.centroidY*zoom};
    }
    renderTable();draw();$('contourResults').querySelector('.selected')?.scrollIntoView({block:'nearest'});
    modeUI();
  }
  function missingMatches(c){return (missingKind==='all'||c.kind===missingKind)&&c.confidence>=missingConfidence}
  function missingVisible(c){return c.id===missingSelected||(showMissingMarkers&&missingMatches(c))}
  function paintMissing(target,displayZoom,clip){
    if(!model?.missingPoints)return;
    for(const c of model.missingPoints.candidates){
      if(!missingVisible(c))continue;
      const r=Math.max(c.sourceRadius,5/displayZoom);
      if(clip&&(c.x+r<clip[0]||c.x-r>clip[2]||c.y+r<clip[1]||c.y-r>clip[3]))continue;
      target.strokeStyle=c.id===missingSelected?'#fff385':c.kind==='visible_untraced'?'#ff6787':'#d29aff';
      target.fillStyle=target.strokeStyle;target.lineWidth=(c.id===missingSelected?3:1.7)/displayZoom;
      target.setLineDash([4/displayZoom,3/displayZoom]);target.strokeRect(c.x-r,c.y-r,2*r,2*r);target.setLineDash([]);
      target.beginPath();target.moveTo(c.x-4/displayZoom,c.y);target.lineTo(c.x+4/displayZoom,c.y);target.moveTo(c.x,c.y-4/displayZoom);target.lineTo(c.x,c.y+4/displayZoom);target.stroke();
      target.font=`${13/displayZoom}px system-ui`;target.strokeStyle='#101b17';target.lineWidth=3/displayZoom;target.strokeText(c.id,c.x+r+2/displayZoom,c.y);target.fillText(c.id,c.x+r+2/displayZoom,c.y);
    }
  }
  function selectMissing(id,focus=true){
    const c=model?.missingPoints?.candidates.find(c=>c.id===id);if(!c)return;
    missingSelected=id;selectedId=null;
    const list=model.missingPoints.candidates.filter(missingVisible);missingPage=Math.floor(Math.max(0,list.indexOf(c))/PAGE_SIZE);
    if(focus){
      shown=original;setView('final');zoom=Math.max(zoom,Math.min(10,canvas.width/(c.sourceRadius*12),canvas.height/(c.sourceRadius*12)));
      pan={x:canvas.width/2-c.x*zoom,y:canvas.height/2-c.y*zoom};
    }
    renderTable();renderMissing();draw();modeUI();if(focus)$('canvasWrap').scrollIntoView({block:'center',behavior:'smooth'});
  }
  function renderMissing(){
    missingBox.replaceChildren();if(!model?.missingPoints)return;
    const data=model.missingPoints,head=document.createElement('h2');head.textContent=t('missingPoints');missingBox.append(head);
    const hint=document.createElement('p');hint.className='hint';hint.textContent=t('missingHint');missingBox.append(hint);
    const controls=document.createElement('div');controls.className='missing-controls';
    const toggle=document.createElement('label');toggle.className='check';const cb=document.createElement('input');cb.type='checkbox';cb.id='showMissingMarkers';cb.checked=showMissingMarkers;
    cb.onchange=()=>{showMissingMarkers=cb.checked;draw()};toggle.append(cb,document.createTextNode(t('showMissingMarkers')));controls.append(toggle);
    const filter=document.createElement('select');filter.id='missingKind';filter.setAttribute('aria-label',t('missingKind'));
    for(const k of ['all','visible_untraced','pattern_gap']){const option=document.createElement('option');option.value=k;option.textContent=t(k==='all'?'allMissing':k);filter.append(option)}filter.value=missingKind;
    filter.onchange=()=>{missingKind=filter.value;missingPage=0;renderMissing();draw();modeUI()};controls.append(filter);
    const confidence=document.createElement('label');confidence.textContent=t('minimumConfidence');const slider=document.createElement('input');slider.id='missingConfidence';slider.type='range';slider.min=0;slider.max=1;slider.step=.05;slider.value=missingConfidence;slider.setAttribute('aria-label',t('minimumConfidence'));
    const value=document.createElement('span');value.textContent=Math.round(missingConfidence*100)+'%';
    slider.onchange=()=>{missingConfidence=Number(slider.value);missingPage=0;renderMissing();draw();modeUI()};confidence.append(slider,value);controls.append(confidence);
    const next=document.createElement('button');next.id='nextMissing';next.textContent=t('nextMissing');next.disabled=!data.candidates.some(missingMatches);
    next.onclick=()=>{const list=data.candidates.filter(c=>(missingKind==='all'||c.kind===missingKind)&&c.confidence>=missingConfidence);if(!list.length)return;const i=list.findIndex(c=>c.id===missingSelected);selectMissing(list[(i+1)%list.length].id)};controls.append(next);missingBox.append(controls);
    const list=data.candidates.filter(c=>c.id===missingSelected||missingMatches(c)),summary=document.createElement('p');summary.id='missingSummary';summary.textContent=t('missingSummary',{count:data.candidates.length,visible:data.candidates.filter(c=>c.kind==='visible_untraced').length,gaps:data.candidates.filter(c=>c.kind==='pattern_gap').length});missingBox.append(summary);
    if(!data.candidates.length){const p=document.createElement('p');p.textContent=t('noMissing');missingBox.append(p);return}
    const scroll=document.createElement('div');scroll.className='results-scroll';const table=document.createElement('table'),th=document.createElement('thead'),tr=document.createElement('tr');
    for(const k of ['id','missingKind','confidence','x','y']){const cell=document.createElement('th');cell.scope='col';cell.textContent=t(k);tr.append(cell)}th.append(tr);table.append(th);
    const body=document.createElement('tbody');
    for(const c of list.slice(missingPage*PAGE_SIZE,(missingPage+1)*PAGE_SIZE)){
      const row=document.createElement('tr');row.dataset.missingId=c.id;row.classList.toggle('selected',c.id===missingSelected);row.tabIndex=0;
      for(const text of [c.id,t(c.kind),Math.round(c.confidence*100)+'%',c.x.toFixed(2),c.y.toFixed(2)]){const cell=document.createElement('td');cell.textContent=text;row.append(cell)}
      row.onclick=()=>selectMissing(c.id);row.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();selectMissing(c.id)}};body.append(row);
    }
    table.append(body);scroll.append(table);missingBox.append(scroll);
    const pager=document.createElement('div');pager.className='table-pager';const pages=Math.max(1,Math.ceil(list.length/PAGE_SIZE));
    for(const [key,delta] of [['previous',-1],['next',1]]){const button=document.createElement('button');button.textContent=t(key);button.disabled=missingPage+delta<0||missingPage+delta>=pages;button.onclick=()=>{missingPage+=delta;renderMissing()};pager.append(button)}
    const pageText=document.createElement('span');pageText.textContent=t('page',{page:missingPage+1,pages});pager.append(pageText);missingBox.append(pager);
    const c=data.candidates.find(c=>c.id===missingSelected);
    if(c){const detail=document.createElement('p');detail.className='selection-note';detail.textContent=t('missingSelected',{id:c.id,kind:t(c.kind),x:c.x.toFixed(2),y:c.y.toFixed(2),confidence:Math.round(c.confidence*100)})+'\n'+t(c.reason);missingBox.append(detail)}
  }
  function renderTable(){
    document.dispatchEvent(new CustomEvent('imprint-review-state'));
    const box=$('contourResults');box.replaceChildren();
    const heading=document.createElement('h2');heading.textContent=t('results');box.append(heading);
    if(!model){const p=document.createElement('p');p.className='subtle';p.textContent=t('emptyResults');box.append(p);return}
    const summary=document.createElement('div');summary.id='contourSummary';summary.textContent=t('contourCount',{count:model.contours.length,review:model.contours.filter(c=>c.status==='review').length,seconds:model.elapsedSeconds.toFixed(2)});box.append(summary);
    const hint=document.createElement('p');hint.className='hint';hint.textContent=t('coordinateHint')+' '+t('classColorsHint');box.append(hint);
    const scroll=document.createElement('div');scroll.className='results-scroll';const table=document.createElement('table');
    const columns=['id','instanceId','visualClass','appearanceMode','physicalRole','predictedPhysicalRole','classPredictionState','classScore','x','y','width','height','area','rectifiedArea','rasterArea','perimeter','centroidX','centroidY','circularity','status'];
    const thead=document.createElement('thead'),hr=document.createElement('tr');
    for(const key of columns){const th=document.createElement('th');th.scope='col';th.textContent=t(key);hr.append(th)}thead.append(hr);table.append(thead);
    const body=document.createElement('tbody');
    for(const c of model.contours.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE)){
      const selected=instanceKey(c)===selectedId,row=document.createElement('tr');row.tabIndex=0;row.dataset.contourId=c.id;row.dataset.instanceId=instanceKey(c);row.classList.toggle('selected',selected);row.setAttribute('aria-selected',String(selected));
      for(const key of columns){const td=document.createElement('td'),value=key==='instanceId'?instanceKey(c):key==='predictedPhysicalRole'?prediction(c)?.physical_role??'not_classified':key==='classPredictionState'?prediction(c)?classificationActive()?'classActiveSuggestion':'classLastSuggestion':'not_classified':key==='classScore'?prediction(c)?.confidence??null:c[key];td.textContent=key==='status'?t(c.status):['visualClass','appearanceMode','physicalRole','predictedPhysicalRole','classPredictionState'].includes(key)?t(value??'unknown'):typeof value==='number'?key==='id'?value:value.toFixed(3):String(value??'unknown');if(key==='classScore')td.textContent=value==null?'—':Number(value).toFixed(3);if(key==='predictedPhysicalRole')td.className='role-'+(prediction(c)?.physical_role??'unknown');if(key==='instanceId')td.className='instance-id';if(key==='status'&&c.status==='review')td.className='badge-review';row.append(td)}
      row.onclick=()=>select(instanceKey(c),true);row.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();select(instanceKey(c),true)}};body.append(row);
    }
    table.append(body);scroll.append(table);box.append(scroll);
    const pager=document.createElement('div');pager.className='table-pager';
    const pages=Math.max(1,Math.ceil(model.contours.length/PAGE_SIZE));
    for(const [key,delta] of [['previous',-1],['next',1]]){const button=document.createElement('button');button.textContent=t(key);button.disabled=page+delta<0||page+delta>=pages;button.onclick=()=>{page+=delta;renderTable()};pager.append(button)}
    const pageText=document.createElement('span');pageText.textContent=t('page',{page:page+1,pages});pager.append(pageText);box.append(pager);
    const chosen=model.contours.find(c=>instanceKey(c)===selectedId);
    if(chosen){
      const note=document.createElement('div');note.className='selection-note';note.textContent=t('selected',{id:chosen.id,kind:t(chosen.kind),status:t(chosen.status)})+'\n'+t('selectedIdentity',{instanceId:instanceKey(chosen),visualClass:chosen.visualClass??'unknown',appearance:t(chosen.appearanceMode??'unknown'),role:t(chosen.physicalRole??'unknown')})+'\n'+t('boundingBoxDetail',{box:chosen.boundingBox.map(n=>n.toFixed(3)).join(', '),count:chosen.vertexCount});box.append(note);
      if(prediction(chosen)){const p=document.createElement('p');p.className='selection-note';const fields=predictionFields(chosen);p.textContent=t('selectedClassSuggestion',{role:fields.predictedPhysicalRole,score:fields.classificationConfidence==null?'—':fields.classificationConfidence.toFixed(3),reason:t(fields.classificationReason),active:String(fields.classificationActive),modelSHA:fields.classificationModelSHA256});box.append(p)}
      const details=document.createElement('details'),summary=document.createElement('summary'),pre=document.createElement('pre');summary.textContent=t('objectTrace');pre.className='trace-data';pre.textContent=JSON.stringify(Object.fromEntries(Object.entries(chosen).filter(([key])=>!['vertexOffset','vertexCount'].includes(key))),null,2);details.append(summary,pre);box.append(details);
    }
  }
  function contourJSON(c){
    const out={...c,...predictionFields(c)};delete out.vertexOffset;delete out.vertexCount;
    out.contourPoints=[];out.rectifiedPoints=[];for(let i=c.vertexOffset*2;i<(c.vertexOffset+c.vertexCount)*2;i+=2){out.contourPoints.push([sourcePoints[i],sourcePoints[i+1]]);out.rectifiedPoints.push([rectifiedPoints[i],rectifiedPoints[i+1]])}
    return out;
  }
  function download(blob,name){const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),30000)}
  async function overlayBlob(){
    const out=document.createElement('canvas');out.width=model.sourceWidth;out.height=model.sourceHeight;const context=out.getContext('2d');context.drawImage(original,0,0);paintOverlay(context,1);const blob=await new Promise(resolve=>out.toBlob(resolve,'image/png'));out.width=out.height=1;if(!blob)throw Error('PNG encoding failed');return blob;
  }
  const oldExport=$('export').onclick;
  $('export').onclick=()=>{
    if(!isPython())return oldExport();
    return work(async()=>{
      if(!model||dirty)throw uiError('needProcess');status('exportBusy');
      const type=$('exportType').value;
      if(type==='currentImage'){
        if(activeView==='original')throw uiError('needFinal');
        download(['overlay','final'].includes(activeView)?await overlayBlob():cache[activeView].blob,'preprocessed_current.png');
      }else if(type==='overlayPng')download(await overlayBlob(),'contour_overlay.png');
      else if(type==='binaryPng')download(cache.binary.blob,'binary.png');
      else if(type==='acceptedMaskPng'){const r=await call({type:'stage',name:'accepted_contour_mask'});download(new Blob([r.bytes],{type:'image/png'}),'accepted_contour_mask.png')}
      else if(type==='grayPng')download(cache.grayscale.blob,'preprocessed.png');
      else if(type==='contourJson')download(new Blob([JSON.stringify({...model,classification:exportClassification(),classificationView:classificationView(),filename:sourceName,contours:model.contours.map(contourJSON)},null,2)],{type:'application/json'}),'contours.json');
      else if(type==='paramsJson')download(new Blob([JSON.stringify({version:model.version,classificationView:classificationView(),parameters:model.parameters,requestedParameters:model.requestedParameters??model.parameters,scalePlan:model.scalePlan??null,roiCorners:model.roiCorners,sourceOrientation:model.sourceOrientation,sourceFileSHA256:model.sourceFileSHA256,sourcePixelSHA256:model.sourcePixelSHA256,rectifiedPixelSHA256:model.rectifiedPixelSHA256,moduleHashes:model.moduleHashes,runtime:model.runtime,coordinateSystem:model.coordinateSystem,homography:model.homography,inverseHomography:model.inverseHomography,thresholdUsed:model.thresholdUsed},null,2)],{type:'application/json'}),'parameters.json');
      else if(type==='missingJson'||type==='missingCsv'){
        if(!model.missingPoints)throw uiError('findMissingFirst');
        if(type==='missingJson')download(new Blob([JSON.stringify({sourcePixelSHA256:model.sourcePixelSHA256,...model.missingPoints},null,2)],{type:'application/json'}),'missing_point_candidates.json');
        else{
          const keys=['id','kind','x','y','confidence','status','reason'];
          const rows=[keys.join(','),...model.missingPoints.candidates.map(c=>keys.map(k=>'"'+String(c[k]??'').replaceAll('"','""')+'"').join(','))];
          download(new Blob(['\uFEFF'+rows.join('\r\n')],{type:'text/csv;charset=utf-8'}),'missing_point_candidates.csv');
        }
      }
      else if(type==='contourCsv'){
        const columns=['id','instanceId','visualClass','appearanceMode','physicalRole','classificationActive','predictedPhysicalRole','classificationReason','classificationConfidence','classificationScores','classificationModelId','classificationModelSHA256','classificationCheckpointSHA256','classificationSourcePixelSHA256','classificationResultRevision','lastDiagnosticSuggestion','x','y','width','height','area','rectifiedArea','rasterArea','rasterLabel','analysisRasterScale','perimeter','centroidX','centroidY','circularity','boundingBox','contourPoints','rectifiedPoints','status'];
        const csvValue=value=>'"'+String(typeof value==='object'?JSON.stringify(value):value).replaceAll('"','""')+'"';
        const lines=[columns.join(',')];for(const c of model.contours){const row=contourJSON(c);lines.push(columns.map(k=>csvValue(row[k])).join(','))}
        download(new Blob(['\uFEFF'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'}),'contours.csv');
      }else if(type==='stageImages'){
        const files=[];for(const name of ['rectified','grayscale','binary','background','detail','confidence']){const r=await call({type:'stage',name});files.push({name:name+'.png',data:new Uint8Array(r.bytes)})}
        download(zipStored(files),'preprocessing_stages.zip');
      }else if(type==='debugBundle'){
        status('debugExportRunning');const response=await call({type:'debug'}),files=response.files.map(f=>({name:f.name,data:new Uint8Array(f.data)}));
        const extension=sourceName.match(/\.(png|jpe?g|bmp|webp)$/i)?.[0].toLowerCase()||'.bin';
        files.push({name:'source/original'+extension,data:new Uint8Array(encodedOriginal)});
        files.push({name:'input.json',data:new TextEncoder().encode(JSON.stringify({originalFilename:sourceName,sourceOrientation:model.sourceOrientation,sourceFileSHA256:model.sourceFileSHA256,sourcePixelSHA256:model.sourcePixelSHA256,rectifiedPixelSHA256:model.rectifiedPixelSHA256,sourceWidth:model.sourceWidth,sourceHeight:model.sourceHeight,width:model.width,height:model.height,roiCorners:model.roiCorners,parameters:model.parameters,requestedParameters:model.requestedParameters??model.parameters,scalePlan:model.scalePlan??null,coordinateSystem:model.coordinateSystem,homography:model.homography,inverseHomography:model.inverseHomography,moduleHashes:model.moduleHashes,runtime:model.runtime,classificationView:classificationView(),displayState:{activeView,showLines:$('showLines').checked,showBoxes:$('showBoxes').checked,showIds:$('showIds').checked,showReview:$('showReview').checked,showMissingMarkers,missingKind,minimumConfidence:missingConfidence,selectedInstanceId:selectedId,selectedCandidateId:missingSelected,hiddenInstanceIds:model.contours.filter(c=>!visible(c)).map(instanceKey)},analysisRasterScale:model.analysisRasterScale??model.parameters?.analysisRasterScale,rasterAudit:model.diagnostics?.rasterAudit,analysisPixelCenterMapping:'q=(analysis_index+0.5)/analysisRasterScale-0.5; inverseHomography maps rectified q to source pixels',labels:{format:'NPY','uint32':'instance_labels is never encoded as 8-bit PNG',label_to_instance:model.label_to_instance}},null,2))});
        download(zipStored(files),'preprocessor_debug_bundle.zip');
      }
      status('downloaded');
    });
  };
  // Small deterministic ZIP writer for user-requested stage export only.
  // Image computation remains entirely in Python/OpenCV.
  function zipStored(files){
    const parts=[],central=[];let offset=0,centralSize=0;
    const table=Uint32Array.from({length:256},(_,i)=>{for(let k=0;k<8;k++)i=(i&1)?0xedb88320^(i>>>1):i>>>1;return i>>>0});
    for(const file of files){
      const name=new TextEncoder().encode(file.name),data=file.data;let crc=0xffffffff;for(const byte of data)crc=table[(crc^byte)&255]^(crc>>>8);crc=(crc^0xffffffff)>>>0;
      const header=new Uint8Array(30+name.length),v=new DataView(header.buffer);v.setUint32(0,0x04034b50,true);v.setUint16(4,20,true);v.setUint32(14,crc,true);v.setUint32(18,data.length,true);v.setUint32(22,data.length,true);v.setUint16(26,name.length,true);header.set(name,30);parts.push(header,data);
      const c=new Uint8Array(46+name.length),cv=new DataView(c.buffer);cv.setUint32(0,0x02014b50,true);cv.setUint16(4,20,true);cv.setUint16(6,20,true);cv.setUint32(16,crc,true);cv.setUint32(20,data.length,true);cv.setUint32(24,data.length,true);cv.setUint16(28,name.length,true);cv.setUint32(42,offset,true);c.set(name,46);central.push(c);centralSize+=c.length;offset+=header.length+data.length;
    }
    const end=new Uint8Array(22),v=new DataView(end.buffer);v.setUint32(0,0x06054b50,true);v.setUint16(8,files.length,true);v.setUint16(10,files.length,true);v.setUint32(12,centralSize,true);v.setUint32(16,offset,true);
    return new Blob([...parts,...central,end],{type:'application/zip'});
  }
  const oldRenderStatus=renderStatus;renderStatus=function(){oldRenderStatus();if(model&&currentStatus.key==='pythonComplete'&&model.warnings.length)$('status').textContent+='\n'+model.warnings.map(k=>t(k)).join('\n')};
  const oldLanguage=applyLanguage;
  applyLanguage=function(){oldLanguage();modeUI();renderTable();renderMissing();pointHint.textContent=t('pointHint');if(busy&&lastProgress)renderProgress()};
  $('language').onchange=()=>{I.setLanguage($('language').value);applyLanguage()};
  if(!original&&isPython())status('pythonHint');
  renderTable();applyLanguage();
  // A documented read-only public result accessor is useful for reproducible
  // local verification, without coupling this independent tool to Studio.

  const reviewAccess=Object.freeze({
   state:()=>({model,hasOriginal:!!original&&!!encodedOriginal,selectedId,valid:!!model&&!dirty&&isPython(),busy,epoch,resultRevision,active:['overlay','final'].includes(activeView),classificationActive:classificationActive()}),
   binding:()=>model?{source_pixel_sha256:model.sourcePixelSHA256,source_file_sha256:model.sourceFileSHA256,rectified_pixel_sha256:model.rectifiedPixelSHA256,source_dimensions:[model.sourceWidth,model.sourceHeight],roi:model.roiCorners,parameters:model.parameters,module_hashes:model.moduleHashes}:null,
   rows:()=>{const rows=[...(model?.contours||[]),...(model?.outerBoundaryReviews||[]),...(model?.sourcePositionReviews||[])];return rows.map(c=>({id:instanceKey(c),bounds:[c.x,c.y,c.x+c.width,c.y+c.height],center:c.sourceReviewCenter||c.sourceFittedCenter||(c.kind==='source_position_review'?[c.x,c.y]:[c.centroidX,c.centroidY]),get role(){return displayRole(c)},polygon:()=>{if(!Number.isInteger(c.vertexOffset)||c.filledInstance===false)return null;const q=[];for(let i=c.vertexOffset*2;i<(c.vertexOffset+c.vertexCount)*2;i+=2)q.push([sourcePoints[i],sourcePoints[i+1]]);return q}})).filter(r=>r.center?.length===2&&r.center.every(Number.isFinite)&&r.center[0]>=0&&r.center[1]>=0&&r.center[0]<model.sourceWidth&&r.center[1]<model.sourceHeight)},
   request:async payload=>{const reference=model,turn=epoch,revision=resultRevision;if(!model||dirty||busy)throw Error('Process an original image first');const response=await call({...payload,resultRevision:revision});if(reference!==model||turn!==epoch||revision!==resultRevision||dirty||response.resultRevision!==revision)throw Error('Result changed during review');return response.spatial},
   focus:p=>{shown=original;setView('final');zoom=Math.max(zoom,Math.min(4,canvas.width/250,canvas.height/250));pan={x:canvas.width/2-p[0]*zoom,y:canvas.height/2-p[1]*zoom};draw()},
   explainCrop:async(instanceId,modelId)=>{
    const reference=model,turn=epoch,revision=resultRevision;
    if(!model||dirty||busy||!CLASSIFIER_CATALOG[modelId])throw Error('Choose an original result and a J/D model first');
    const response=await call({type:'explainCrop',instanceId,modelId,sourcePixelSHA256:model.sourcePixelSHA256,resultRevision:revision});
    if(reference!==model||turn!==epoch||revision!==resultRevision||dirty||response.resultRevision!==revision||response.sourcePixelSHA256!==model.sourcePixelSHA256||response.instanceId!==instanceId||response.modelSHA256!==CLASSIFIER_CATALOG[modelId]||$('classModel').value!==modelId)throw Error('CNN crop source/model changed');
    return response;
   },
   quickAnalyze:async defaults=>{
    if(busy||!original||!encodedOriginal)throw Error('Import an original image first');
    const source=encodedOriginal;
    if(roi.length!==4){roi=[[0,0],[original.width-1,0],[original.width-1,original.height-1],[0,original.height-1]];picking=false}
    const plan=ImprintQuickPlan.create({roi,sourceDimensions:[original.width,original.height],defaults});
    $('processingMode').value='python_contours';
    for(const e of settings.querySelectorAll('[data-py-param]')){
     const key=e.id.slice(3),mapped=key==='binarization'?'thresholdMode':key==='finalThreshold'?'threshold':key;
     if(e.type==='checkbox')e.checked=!!plan.parameters[mapped];else e.value=String(plan.parameters[mapped]);
    }
    if(!classifierEnabled())$('classModel').value='jet-drain-manual2000';markDirty();automaticRequest=true;
    try{await $('process').onclick()}finally{automaticRequest=false}
    if(source!==encodedOriginal||dirty||!model?.autoAnalysis)throw Error('Automatic processing did not finish');
    $('py_polarity').value=model.parameters.polarity;
    await $('classify').onclick();
    if(source!==encodedOriginal||dirty||!classificationActive())throw Error('Automatic J/D classification did not finish');
    modeUI();return {...plan,width:model.width,height:model.height,polarity:model.parameters.polarity};
   },
   backupSnapshot:ids=>{
    if(!model||dirty||busy||!encodedOriginal||!Array.isArray(ids))throw Error('Process the original before creating a backup');
    const keep=new Set(ids),result={};
    for(const key of ['version','sourceWidth','sourceHeight','sourceOrientation','sourceFileSHA256','sourcePixelSHA256','rectifiedPixelSHA256','roiCorners','parameters','requestedParameters','moduleHashes','coordinateSystem','homography','inverseHomography','runtime'])result[key]=model[key];
    for(const key of ['contours','outerBoundaryReviews','sourcePositionReviews'])result[key]=(model[key]||[]).filter(c=>keep.has(instanceKey(c))).map(contourJSON);
    const classification=exportClassification();result.classification=classification?{...classification,predictions:(classification.predictions||[]).filter(p=>keep.has(p.instance_id))}:null;
    return {original:encodedOriginal.slice(0),filename:sourceName,result};
   },
   sourcePosition:position,select:id=>select(id,false),download
  });
  return Object.freeze({reviewAccess,getResult:()=>model?{...model,classification:exportClassification(),classificationView:classificationView(),contours:model.contours.map(contourJSON)}:null,
    getParameters:params,zipStored});
})();
globalThis.ImagePreprocessorContours=CP;
