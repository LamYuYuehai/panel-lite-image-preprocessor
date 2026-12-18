'use strict';
(()=>{
 const entry=document.getElementById('openBoard28'),classicLang=document.getElementById('language');
 const host=document.createElement('div');host.id='boardHost29';document.body.append(host);
 const root=host.attachShadow({mode:'open'}),$=id=>root.getElementById(id);
 const tr=s=>{const a=s.split('|');return a[{'zh-CN':0,en:1,ja:2}[classicLang.value]]||a[0]};
 const el=(type,id,label,cls='')=>'<'+type+' id="'+id+'" class="'+cls+'" data-lang="'+label+'"></'+type+'>';
 const b=(...args)=>el('button',...args),span=label=>el('span','',label);
 const opt=(k,label)=>'<option value="'+k+'" data-lang="'+label+'"></option>';
 const cb=(k,label,start=true)=>'<label><input id="'+k+'" type="checkbox" '+(start?'checked':'')+'>'+span(label)+'</label>';
 const sep='<i class="sep"></i>',fill='<i class="fill"></i>';
 const statuses={NORMAL:'正常|Normal|正常',ABNORMAL:'异常|Abnormal|異常',UNDETERMINED:'待复核|Review|要確認',SUSPECTED_MISSING:'疑似缺印|Suspected missing|欠落の疑い',EXCLUDED:'排除|Excluded|対象外'};
 const reasons={
  ROW_SHIFT:'整行疑似错位|Row displacement|行ずれの疑い',
  UNSUPPORTED_EDGE:'板边支持不足|Insufficient edge support|端部の支持不足',
  LOW_VISIBILITY:'局部原图证据不足|Low visibility|視認性不足',
  CROP:'靠近裁切边缘|Cropped edge|切断端',
  GLARE_OR_BLUR:'反光或模糊|Glare or blur|反射またはぼけ',
  CROSS_OR_SUPPORT:'支持不足或双向冲突|Insufficient support or disagreement|支持不足・双方向不一致',
  OVERLAP:'轮廓重叠|Overlapping marks|輪郭の重なり',
  CONFLICT_OR_NO_REVIEW:'证据冲突或未复查|Conflicting or incomplete evidence|証拠不一致・再確認不足',
  ONE_SIDED:'单向支持|One-sided support|片側のみの支持',
  CLEAR_NO_TRACE:'清晰区复查无印记|No visible mark on recheck|再確認で印影なし',
  PARTIAL_ARC:'边界不完整|Partial contour|輪郭不完全',
  SHAPE_OR_SHIFT:'尺寸或位置异常|Size or shift|寸法・位置異常',
  OBSERVED:'实测印记|Observed mark|実測印影',
  LoG:'LoG 复检找回|Recovered by LoG|LoG で再検出',
  DESIGN:'设计留空|Design blank|設計空白'
 };
 const symbols={NORMAL:'●',ABNORMAL:'△',UNDETERMINED:'?',SUSPECTED_MISSING:'×',EXCLUDED:'–'};
 const captions={demo:'合成演示|Synthetic demo|合成デモ',photo:'本地图像|Local image|ローカル画像',classic:'Classic 校正图|Classic plane|Classic 補正画像',source:'原始照片|Original photo|原画像'};
 const labels={
  idle:'导入原图或打开演示|Import an image or open the demo|画像を読み込むかデモを開きます',
  choose:'请先导入图像|Load an image first|画像を読み込んでください',
  ready:'就绪|Ready|準備完了',loading:'正在加载本地计算模块|Loading local runtime|ローカル環境を読み込み中',
  correcting:'正在校正图像|Rectifying image|画像を補正中',
  computing:'正在定位晶格并检查原图|Locating lattice and inspecting image|格子検出と原画像確認中',
  rendering:'正在绘制结果|Rendering results|結果を描画中',
  stopped:'已取消|Cancelled|中止しました',timeout:'任务超时，可重新分析|Timed out. Run again to retry.|時間切れです。再実行してください',
  done:'分析完成|Analysis complete|解析完了',
  pending:'已更新设置，请重新分析|Settings changed. Run again.|設定変更後に再実行してください',
  reject:'未定位可靠晶格，请检查区域或选择辅助模式|Grid rejected. Check ROI or use assistance.|格子は不確実です。ROI または補助モードを確認してください',
  mismatch:'图像或记录版本不匹配|Image or schema mismatch|画像または記録バージョンが一致しません',
  invalid:'无效输入|Invalid input|入力エラー',cancelled:'分析任务已取消|Analysis cancelled|解析を中止しました',
  u1:'请导入校正平面上的 px 单位设计模板|Import a design template in rectified pixels|補正面の px 単位の設計を読み込んでください',
  u2:'依次点 Jet 原点、右邻、下邻、Drain 代表点|Click Jet origin, next column, next row, then Drain|Jetの原点・次列・次行・Drainの順で選択',
  u0:'无人工锚点。行列号相对当前图像。|No anchors. IDs are image-relative.|基準点なし。行列番号は画像内の相対値です。',
  imported:'已载入复核记录|Review loaded|判定記録を読み込みました',
  pick:'点击要检查的孔位|Select a site to review|確認する位置を選択',
  noLegacy:'请先导入同一图片的 V2.7 JSON 或 Classic 校正结果|Load matching V2.7 JSON or a Classic result|同一画像の V2.7 JSON または Classic 結果を読み込んでください',
  noModel:'本地分类不可用，保留几何结果|Classifier unavailable. Geometry retained.|分類不可。幾何結果を保持します',
  roi:'点击四角并确认输出尺寸|Pick four corners and verify dimensions|四隅と出力寸法を確認してください',
  norois:'四角无效或尺寸无效|Invalid corners or dimensions|四隅または寸法が無効です',
  size:'大图请先进行局部校正，最多 16 MP|Rectify a smaller region, max 16 MP|16 MP 以下の小さい範囲を補正してください',
  point:'点击图像添加人工点|Click to mark a point|クリックで点を追加',
  circle:'先点圆心，再点圆周|Click center, then circumference|中心、円周の順にクリック',
  export:'已导出|Exported|出力済み',
  manual:'人工修订已保存至当前记录|Revision added to this record|判定を記録しました',
  fail:'计算失败，可返回 Classic|Processing failed. Classic remains available.|解析失敗。Classic で確認できます'
 };
 const opts={fft:'全局 FFT|Global FFT|全体 FFT',cross:'双向检查|Cross-check|双方向確認',local:'局部 FFT|Local FFT|局所 FFT',wave:'小波|Wavelet|ウェーブレット',log:'多尺度 LoG|Multiscale LoG|多尺度 LoG',dark:'暗色印记|Dark marks|暗色印影'};
 root.innerHTML=`<link rel="stylesheet" href="./board28.css">
 <dialog id="panel"><header><div id="brand"><i></i><h1>Panel Lite</h1><span id="badge">2.9.1</span></div>
 ${el('h1','title','整板晶格分析|Global lattice analysis|パネル格子解析')}<span class="muted" id="modeHint"></span>${fill}
 <select id="lang"><option value="zh-CN">中文</option><option value="en">English</option><option value="ja">日本語</option></select>
 ${b('back','← 返回 Classic|← Classic|← Classic に戻る','flat')}</header>
 <div class="actions">
 ${b('image','导入照片|Open image|画像読込')}
 <input id="file" type="file" accept="image/*" hidden>
 ${b('fromClassic','使用 Classic|From Classic|Classic から')}
 ${b('demo','演示|Demo|デモ')}
 <div id="warp">${b('rect','校正 ▾|Rectify ▾|補正 ▾')}
 <div class="pop" hidden><div class="flex">${b('roi','选取四角|Pick corners|四隅選択')}${b('source','还原原图|Original|原画像に戻す')}</div>
 <div class="muted" id="roiCount">0 / 4</div>
 <label>${span('输出|Output|出力')} <input id="w" min="16" max="8192" type="number"> × <input id="h" min="16" max="8192" type="number"> px</label>
 ${b('applyROI','应用透视校正|Apply rectification|透視補正を適用','main')}</div></div>
 ${sep}<select id="mode">${opt('U0','U0  全自动|U0  Automatic|U0  自動')}${opt('U1','U1  模板|U1  Template|U1  設計')}${opt('U2','U2  人工|U2  Anchors|U2  基準点')}</select>
 <input hidden id="tplFile" type="file" accept=".json">
 <div class="flex" id="u1" hidden>${b('tpl','导入设计|Design JSON|設計読込')}<b id="tplName"></b></div>
 <div class="flex" id="u2" hidden>${b('anchor','选择锚点|Pick anchors|基準点選択')}<b id="count">0</b></div>
 <div id="adv">${b('options','高级 ▾|Advanced ▾|詳細 ▾')}
 <div class="pop" hidden>${Object.entries(opts).map(([k,v])=>cb(k,v,!['wave','dark'].includes(k))).join('')}
 <label>${span('方向标记|Direction tag|方向タグ')}<input id="direction" size="9" type="text" value="camera"></label>
 <label>${span('分块尺寸|Tile size|タイル寸法')}<input id="tile" type="number" value="344" min="128" max="2048"></label>
 </div></div>
 ${b('localRun','局部复查|Recheck|局所再確認')}
 ${b('run','整板定位|Analyze board|全体解析','main')}
 ${b('cancel','取消|Cancel|中止')}
 ${b('reset','重置|Reset|リセット','flat')}
 </div>
 <main><div id="area">
 <div class="bar"><select id="layer">
 ${opt('photo','原图叠加|Overlay|重ね表示')}${opt('raw','原图|Source|原画像')}${opt('previous','旧版对照|V2.7 overlay|旧版比較')}${opt('spectrum','全局频谱|Spectrum|全体スペクトル')}${opt('pitch','局部间距与角度|Local pitch / angle|局所ピッチ・角度')}${opt('background','背景干扰|Background|背景干渉')}${opt('mask','质量掩膜|Quality mask|品質マスク')}${opt('residual','位置残差|Residuals|位置残差')}
 </select>
 ${cb('grid','理论|Theory|理論')}${cb('contour','实测|Measured|実測')}${cb('off','偏移|Offset|偏差')}${cb('extra','未关联|Unmatched|未対応',false)}${cb('idtag','编号|IDs|番号',false)}
 ${fill}${b('minus','−')}<span id="zoom"></span>${b('plus','＋')}${b('fit','适合窗口|Fit|全体表示')}</div>
 <div id="viewport"><canvas id="view"></canvas>
 <div id="blank"><div class="tag">IMAGE PREPROCESSOR / 2.9.1</div>
 ${el('h2','blankTitle','在整板上定位，再检查局部印记|Locate the grid and inspect individual marks|全体の格子を検出し、個々の印影を確認')}
 ${el('p','blankHelp','可直接导入原始照片或使用 Classic 的校正图。所有计算都在本机完成。|Open an original photo or import the rectified Classic plane. Processing stays on this device.|原画像または Classic の補正画像を使用します。処理は端末内で実行します。')}
 <div class="flex">${b('start','导入照片|Open image|画像読込','main')}${b('startDemo','查看合成演示|Try synthetic demo|合成デモを試す')}</div></div></div>
 <div id="legend"><span><b style="color:#219bff">○</b> Jet</span><span><b style="color:#ff5065">○</b> Drain</span><span><b style="color:#64ead9">○</b> A / B</span>
 <span class="amber">× ${span(statuses.SUSPECTED_MISSING)}</span><span>△ ${span(statuses.ABNORMAL)}</span><span>? ${span(statuses.UNDETERMINED)}</span>
 ${fill}<span id="position"></span><span id="resolution"></span></div>
 </div>
 <aside>
 <section><div class="line">${el('h2','summary','整板概览|Board summary|全体概要')}${fill}<span id="sourceTag" class="tag"></span></div>
 <div id="stats"></div><div id="pitch" class="metric"></div></section>
 <section><div class="line">${el('h2','inspection','孔位复核|Site review|個別確認')}${fill}
 <select id="filter">${opt('all','全部|All|すべて')}${opt('err','仅异常|Anomalies|異常のみ')}${opt('queue','仅待复核|Review only|要確認のみ')}</select></div>
 <div class="line">${b('prev','‹')}<select id="site"></select>${b('next','›')}</div>
 <canvas id="crop" width="560" height="280"></canvas><div class="line"><span id="reason"></span>${fill}<span id="role"></span></div>
 <div id="details"></div>
 <div class="flex"><select id="setStatus">${opt('','自动原判|Automatic|自動判定')}${Object.keys(statuses).map(k=>opt(k,statuses[k])).join('')}</select><select id="setRole"><option>—</option><option>Jet</option><option>Drain</option></select>
 ${b('save','修订|Revise|修正')}</div>
 <div class="flex">${b('point','打点|Point|点')}${b('circle','画圆|Circle|円')}${b('undo','撤销|Undo|取消す')}</div>
 <details><summary>${span('人工修改记录|Revision history|変更履歴')}</summary><div id="history"></div></details>
 <details id="cnn"><summary>${span('九层 CNN 建议|9-layer CNN review|9層 CNN 提案')}</summary>
 <p class="muted">${span('仅供复核，D1 需要确认 Jet 的直径更大。|Advisory only. D1 requires larger Jets.|確認専用。D1 は Jet が大きい場合のみ。')}</p>
 ${cb('cal','已确认 Jet 更大|Jet is larger|Jet の方が大きい',false)}
 <div class="line">${b('d0','D0')}${b('d1','D1')}<span id="cnnText"></span></div></details>
 </section>
 <section><div class="line">${el('h2','fftHeading','频谱与周期|Spectrum & pitch|スペクトルと周期')}${fill}<span class="keys">cycles / px</span></div>
 <img id="spectrum" hidden alt="FFT"><details><summary>${span('频谱峰及模型评分|Peaks and model scores|ピークと格子スコア')}</summary><div id="peaks"></div></details></section>
 </aside></main>
 <footer><span id="status" role="status"></span><progress id="progress" hidden></progress><span id="latency"></span>${fill}
 <span class="muted" id="hint"></span>
 ${b('load','载入记录|Load JSON|記録読込')}<input id="loadFile" type="file" accept=".json" hidden>
 <div id="exportBox">${b('export','导出 ▴|Export ▴|保存 ▴','main')}<div class="pop" style="bottom:calc(100% + 8px);top:auto" hidden>
 ${b('pack','训练包 ZIP|Training ZIP|学習 ZIP')}${b('json','JSON')}${b('csv','CSV')}${b('png','叠加图 PNG|Overlay PNG|重ね図 PNG')}${b('errors','异常图 PNG|Anomalies PNG|異常図 PNG')}${b('review','待复核 PNG|Review PNG|確認図 PNG')}</div></div></footer></dialog>`;
 const panel=$('panel'),view=$('view'),crop=$('crop');
 const id3=()=>[[1,0,0],[0,1,0],[0,0,1]],clock=()=>performance.now();
 const txt=(k,t)=>$(k).textContent=t,rect=()=>view.getBoundingClientRect(),px=n=>Number.isFinite(n)?n.toFixed(2):'—';
 const mode=()=>$('mode').value,layer=()=>$('layer').value,check=k=>$(k).checked;
 let rawBlob=null,originalPlane=null,photo=null,meta={},sourceType='photo',legacy=null,report=null,selection=null;
 let tx=0,ty=0,zoom=1,drag,anchors=[],corners=[],template=null,action='',first=null;
 let epoch=0,worker=null,timeout=null,waiting=false,statusKey='idle',statusNote='',warning=false;
 let marks=[],log=[],tensorReview=0,images={},items=[],filtered=[],lastRun=0,auto29=null;
 const status=s=>s.manual?.status||s.status,role=s=>s.manual?.role||s.role;
 function note(k,detail='',warn=false){statusKey=k;statusNote=detail;warning=warn;txt('status',tr(labels[k]||k)+(detail?' · '+detail:''));$('status').classList.toggle('warn',warn)}
 function language(){
  txtEntry();$('lang').value=classicLang.value;
  root.querySelectorAll('[data-lang]').forEach(e=>e.textContent=tr(e.dataset.lang));
  note(statusKey,statusNote,warning);update();
 }
 function txtEntry(){
  entry.textContent=tr('V2.9.1  整板与学习中心|V2.9.1  Board and learning|V2.9.1  全体・学習');
  document.title='Panel Lite · Image Preprocessor V2.9.1';
  document.querySelector('header .subtitle').textContent='Image Preprocessor 2.9';
  document.getElementById('health').textContent=tr('本机处理|On device|端末内で処理');
 }
 classicLang.addEventListener('change',()=>queueMicrotask(txtEntry));txtEntry();
 $('lang').onchange=()=>{classicLang.value=$('lang').value;classicLang.dispatchEvent(new Event('change'));language()};
 entry.onclick=()=>{panel.showModal();language();requestAnimationFrame(fit)};
 $('back').onclick=()=>panel.close();panel.onclose=()=>{cancel();pop()};
 function pop(except){for(const box of root.querySelectorAll('.pop'))if(box!==except)box.hidden=true}
 for(const k of ['options','rect','export'])$(k).onclick=e=>{e.stopPropagation();const box=$(k).nextElementSibling;pop(box);box.hidden=!box.hidden};
 panel.addEventListener('click',e=>{if(!e.target.closest('.pop'))pop()});
 function busy(value){
  waiting=value;$('progress').hidden=!value;$('cancel').disabled=!value;
  for(const k of ['run','localRun','applyROI','save','d0','d1','fromClassic'])$(k).disabled=value;
  $('export').disabled=value||!report;
 }
 function cancel(force=false){
  epoch++;tensorReview++;clearTimeout(timeout);
  if(waiting||force){worker?.terminate();worker=null}
  busy(false)
 }
 function clear(){
  cancel();report=null;auto29=null;selection=null;marks=[];log=[];images={};first=null;action='';items=[];filtered=[];
  $('layer').value='photo';$('filter').value='all';txt('latency','');txt('cnnText','');$('export').disabled=true
 }
 function reset(){clear();anchors=[];corners=[];template=null;legacy=null;originalPlane=null;photo=null;meta={};$('mode').value='U0';txt('tplName','');$('cal').checked=false;$('direction').value='camera';for(const k in opts)$(k).checked=!['wave','dark'].includes(k);$('tile').value=344;update();note('idle')}
 $('cancel').onclick=()=>{cancel(true);note('stopped')};$('reset').onclick=reset;
 function change(){clear();note('pending');update()}
 for(const k of [...Object.keys(opts),'direction','tile'])$(k).onchange=change;
 $('mode').onchange=()=>{anchors=[];change()};
 $('cal').onchange=()=>{tensorReview++;txt('cnnText','')};
 function matrix(){
  const offset=[tx+.5*zoom,ty+.5*zoom];
  return {pixel_to_canvas:[[zoom,0,offset[0]],[0,zoom,offset[1]],[0,0,1]],canvas_to_pixel:[[1/zoom,0,-offset[0]/zoom],[0,1/zoom,-offset[1]/zoom],[0,0,1]]};
 }
 function make(w,h){const c=document.createElement('canvas');c.width=w;c.height=h;return c}
 function setPhoto(img,kind,src={},old=null){
  clear();photo=originalPlane=img;sourceType=kind;legacy=old;
  const w=img.width,h=img.height;anchors=[];corners=[];template=null;txt('tplName','');$('mode').value='U0';
  $('direction').value='camera';$('cal').checked=false;
  meta={source_shape:[h,w],H:id3(),inverse:id3(),roi:[[0,0],[w-1,0],[w-1,h-1],[0,h-1]],source_type:kind,...src};
  $('w').value=w;$('h').value=h;fit();update();note('ready');window.dispatchEvent(new CustomEvent('imprint291:photo'))
 }
 function deliver(blob,name){const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),45000)}
 const getPixels=c=>c.getContext('2d',{willReadFrequently:true}).getImageData(0,0,c.width,c.height).data;
 const sha=async b=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b)),x=>x.toString(16).padStart(2,'0')).join('');
 async function decode(blob,kind,v,src={},old=null){window.dispatchEvent(new CustomEvent('imprint291:loading',{detail:true}));try{
  const t=clock(),bytes=await blob.arrayBuffer();let c;
  if(new Uint8Array(bytes)[0]===255){
   const {decodeJpeg}=await import('./jpeg-source.js');const d=await decodeJpeg(bytes);
   if(v!==epoch)return;
   if(d.width*d.height>36000000){note('size','',true);return}
   c=make(d.width,d.height);const rgba=new Uint8ClampedArray(d.width*d.height*4);
   for(let i=0,j=0;i<d.rgb.length;i+=3){rgba[j++]=d.rgb[i];rgba[j++]=d.rgb[i+1];rgba[j++]=d.rgb[i+2];rgba[j++]=255}
   c.getContext('2d').putImageData(new ImageData(rgba,d.width,d.height),0,0);
  }else{
   const b=await createImageBitmap(blob,{imageOrientation:'from-image',colorSpaceConversion:'none'});
   if(v!==epoch){b.close();return}if(b.width*b.height>36000000){b.close();note('size','',true);return}
   c=make(b.width,b.height);c.getContext('2d').drawImage(b,0,0);b.close();
  }
  const decode_s=(clock()-t)/1000,source_file_sha256=await sha(bytes);if(v!==epoch)return;
  rawBlob=blob;setPhoto(c,kind,{decode_s,source_file_sha256,decoder:'pinned MozJPEG for JPEG; EXIF once',orientation:'upright pixel centers',...src},old);
  window.dispatchEvent(new CustomEvent('imprint29:image'));
  if(kind==='demo')run()
 }finally{window.dispatchEvent(new CustomEvent('imprint291:loading',{detail:false}))}}
 function failure(e){console.warn('Board 2.8',e);note('fail',String(e?.message||e).slice(-145),true)}
 $('start').onclick=$('image').onclick=()=>$('file').click();
 $('file').onchange=e=>{const f=e.target.files[0];e.target.value='';if(f){cancel();decode(f,'photo',epoch).catch(failure)}};
 $('startDemo').onclick=$('demo').onclick=async()=>{
  cancel();let v=epoch;try{const b=await(await fetch('demo.png')).blob();await decode(b,'demo',v)}catch(e){failure(e)}
 };
 $('fromClassic').onclick=async()=>{
  cancel();const v=epoch;
  try{
   const CP=globalThis.ImagePreprocessorContours;
   const data=await CP.labPlane();
   if(v!==epoch)return;
   if(!data)return note('noLegacy','',true);
   const m=CP.getResult();
   await decode(new Blob([data],{type:'image/png'}),'classic',v,{roi:m.roiCorners,H:m.homography,inverse:m.inverseHomography,orientation:m.sourceOrientation,source_file_sha256:m.sourceFileSHA256,source_shape:[m.sourceHeight,m.sourceWidth]}, {sites:m.contours.map(c=>({contour:c.rectifiedPoints,role:c.physicalRole||'Unknown',status:'NORMAL'}))})
  }catch(e){failure(e)}
 };
 function project(points){
  const x=points.reduce((n,p)=>n+p[0]/4,0),y=points.reduce((n,p)=>n+p[1]/4,0);
  const a=points.slice().sort((a,b)=>Math.atan2(a[1]-y,a[0]-x)-Math.atan2(b[1]-y,b[0]-x));
  const index=a.reduce((i,p,k)=>p[0]+p[1]<a[i][0]+a[i][1]?k:i,0);
  const q=[...a.slice(index),...a.slice(0,index)];
  if(!q.every(([x,y],i)=>{let [u,v]=q[(i+1)%4],[r,s]=q[(i+2)%4];return (u-x)*(s-y)-(v-y)*(r-x)>1e-4}))return null;
  return q
 }
 $('roi').onclick=()=>{if(!photo)return note('choose');clear();meta=meta.initial||meta;legacy=null;photo=originalPlane;corners=[];anchors=[];action='roi';pop();fit();update();note('roi')};
 $('source').onclick=()=>{if(!photo)return;const src=meta.initial||meta;setPhoto(originalPlane,sourceType,src);pop()};
 $('applyROI').onclick=()=>{
  pop();const w=+$('w').value,h=+$('h').value;
  const p=corners.length===4?project(corners):null;
  if(!p||![w,h].every(n=>Number.isInteger(n)&&n>=16&&n<=8192)||w*h>16e6)return note('norois','',true);
  call({op:'rectify',output:[w,h],corners:p},originalPlane)
 };
 $('anchor').onclick=()=>{if(!photo)return note('choose');clear();anchors=[];action='anchor';update();note('u2')};
 $('tpl').onclick=()=>$('tplFile').click();
 $('tplFile').onchange=async e=>{
  const f=e.target.files[0];if(!f)return;e.target.value='';const v=epoch;
  try{const a=JSON.parse(await f.text());if(v!==epoch)return;
   const vec=v=>Array.isArray(v)&&v.length===2&&v.every(Number.isFinite);
   if(a.unit!=='px'||!vec(a.origin)||!Array.isArray(a.A)||a.A.length!==2||!a.A.every(vec)||!Array.isArray(a.offsets)||!a.offsets.every(vec)||a.offsets.length<1||Math.abs(a.A[0][0]*a.A[1][1]-a.A[0][1]*a.A[1][0])<4)throw Error('origin / A / offsets / unit');
   template=a;txt('tplName',String(a.board||'U1').slice(0,30));$('direction').value=a.direction||'camera';change()
  }catch(e){note('invalid',String(e),true)}
 };
 $('run').onclick=()=>run();$('localRun').onclick=()=>{ $('local').checked=true;$('log').checked=true;run() };
 function run(){
  if(!photo)return note('choose');
  if(photo.width*photo.height>16000000)return note('size','',true);
  const cfg={mode:mode(),direction:$('direction').value||'camera',tile:Number($('tile').value)};
  if(!Number.isInteger(cfg.tile)||cfg.tile<128||cfg.tile>2048)return note('invalid','Tile',true);
  for(const k in opts)cfg[k]=check(k);
  if(mode()==='U2'){if(anchors.length<3)return note('u2','',true);cfg.anchors=anchors}
  if(mode()==='U1'){if(!template)return note('u1','',true);cfg.template=template;cfg.board=template.board||'U1'}
  if(corners.length||action==='roi')return note('roi','',true);
  clear();update();call({op:'analyze',cfg},photo)
 }
 function call(req,plane){
  cancel();const id=epoch;busy(true);
  const start=clock();note(worker?'computing':'loading');
  timeout=setTimeout(()=>{if(id===epoch){cancel(true);note('timeout','',true)}},300000);
  worker??=new Worker('board291-worker.js');
  worker.onerror=e=>{if(id===epoch){cancel(true);failure(e)}};
  worker.onmessage=async({data:d})=>{
   if(d.id!==epoch||id!==epoch)return;
   if(d.stage){note(d.stage);return}
   clearTimeout(timeout);
   if(d.error){cancel(true);failure(d.error);return}
   try{
    const t=clock(),r=JSON.parse(typeof d.json==='string'?d.json:new TextDecoder().decode(d.json));
    if(d.rgba){
     const [h,w]=r.shape;photo=make(w,h);
     photo.getContext('2d',{willReadFrequently:true}).putImageData(new ImageData(d.rgba,w,h),0,0);
     meta={...(meta.initial||meta),initial:meta.initial||meta,...r,rectification_s:(clock()-start)/1000};
     anchors=[];corners=[];action='';legacy=null;template=null;txt('tplName','');fit();update();busy(false);note('ready');window.dispatchEvent(new CustomEvent('imprint291:calibrated'));return
    }
    report={...r,sites:r.sites||[],config:r.config||req.cfg,meta,review_history:[],manual_marks:[],unit:'px',flow:null};
    report.user_inputs={mode:req.cfg.mode,anchor_count:req.cfg.anchors?.length||0};
    auto29=structuredClone(report);window.dispatchEvent(new CustomEvent('imprint29:result'));
    await loadImages(report,id);if(id!==epoch)return;
    update();note(r.grid?'done':'reject',r.grid?'':r.reason||'',!r.grid);busy(false);
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    if(id!==epoch)return;
    const elapsed=(clock()-start)/1000;
    report.browser={...d.perf,presentation_s:(clock()-t)/1000,wall_s:elapsed};
    txt('latency',elapsed.toFixed(2)+' s');lastRun++;
    panel.dataset.runs=String(lastRun);window.dispatchEvent(new CustomEvent('imprint29:ready'));
    panel.dataset.performance=JSON.stringify({browser:report.browser,decode_s:meta.decode_s,rectification_s:meta.rectification_s,timing:r.timing,calls:r.calls,n:report.sites.length,image_id:report.image_id,grid:!!r.grid,reason:r.reason||null});
   }catch(e){cancel(true);failure(e)}
  };
  const pixels=getPixels(plane);worker.postMessage({id,pixels,req:{...req,shape:[plane.height,plane.width]}},[pixels.buffer])
 }
 async function loadImages(r,id){
  const output={};await Promise.all(['spectrum','mask','background','residual'].map(async key=>{
   const b=r?.diagnostics?.[key];if(typeof b!=='string'||!b.length)return;
   const im=new Image();im.src='data:image/png;base64,'+b;
   try{await im.decode();output[key]=im}catch{}
  }));if(id===epoch)images=output
 }
 const palette={Jet:'#249eff',Drain:'#ff5766',A:'#5ce0cc',B:'#c8ed86',C:'#afa2ff',Unknown:'#aedcfe'};
 const include=(s,filter)=>filter==='all'||(filter==='queue'?status(s)==='UNDETERMINED':['SUSPECTED_MISSING','ABNORMAL'].includes(status(s)));
 function line(g,pts,c,closed=false){
  if(!pts?.length)return;
  g.beginPath();let first=true;
  for(const p of pts){if(!p){first=true;continue}if(first)g.moveTo(...p);else g.lineTo(...p);first=false}
  if(closed&&!pts.includes(null))g.closePath();
  g.strokeStyle=c;g.stroke()
 }
 function circle(g,xy,r,c){g.beginPath();g.arc(...xy,r,0,2*Math.PI);g.strokeStyle=c;g.stroke()}
 function overlay(g,s,z,focus=false,show=true,exporting=false){
  const p=s.theory,r=s.radius||5,u=(focus?1:Math.min(1,Math.max(.24,r*z/6)))/z,c=palette[role(s)]||palette.Unknown,st=status(s),sp=st==='SUSPECTED_MISSING',a=st==='ABNORMAL',q=st==='UNDETERMINED';
  if(st==='EXCLUDED')return;
  g.lineWidth=1.25*u;
  if(p&&(show?check('grid'):true)){
   g.lineWidth=u;g.setLineDash([2.7*u,2.2*u]);circle(g,p,r,c);g.setLineDash([]);
  }
  if((!show||check('contour'))&&s.contour?.length){g.lineWidth=1.55*u;line(g,s.contour,c,true)}
  if(!p)return;
  if((!show||check('off'))&&s.observed){
   line(g,[p,s.observed],'#fff');if(r*z>=4)circle(g,s.observed,1.15*u,'#fff')
  }
  if((q||a||sp)&&(sp||r*z>=3.5||exporting||focus)){
   if(sp&&r*z<3.5)circle(g,p,4/z,'#ffbd46');g.fillStyle=sp?'#ffda62':q?'#ffc172':'#fafdff';
   g.font='bold '+Math.max(7*u,Math.min(15*u,r*1.5))+'px sans-serif';g.textAlign='center';g.textBaseline='middle';g.fillText(symbols[st],...p)
  }
  if(((check('idtag')&&show&&z*r>11)||(exporting&&st!=='NORMAL'))&&s.site_id!=null){
   g.fillStyle='white';g.font=(9*u)+'px monospace';g.textAlign='left';g.fillText(String(s.site_id),p[0]+r,p[1]-r)
  }
  if(focus){g.lineWidth=1.55*u;circle(g,p,r+4*u,'#fff')}
 }
 function drawLayer(g,z,dx,dy,width,height,options={}){
  const exporting=!!options.exporting,kind=exporting?'photo':layer(),filter=options.filter||$('filter').value;
  const w=photo.width,h=photo.height;
  g.save();g.translate(dx,dy);g.scale(z,z);
  if(kind==='spectrum'&&images.spectrum){
   g.drawImage(images.spectrum,0,0,w,h);
   const [sx,sy]=report.diagnostics.scale||[1,1];
   for(const peak of report.diagnostics.peaks||[]){
    if(!Array.isArray(peak))continue;
    const [u,v]=peak;
    for(const k of [-1,1])circle(g,[w*(.5+k*u/sx),h*(.5+k*v/sy)],3.5/z,'#68e4ff');
   }
   g.restore();return
  }
  if(images[kind]){g.drawImage(images[kind],0,0,w,h);g.restore();return}
  g.drawImage(photo,0,0,w,h);g.translate(.5,.5);
  if(kind==='raw'){g.restore();return}
  if(kind==='pitch'){
   g.fillStyle='rgba(0,15,31,.52)';g.fillRect(0,0,w,h);g.lineWidth=1/z;
   const ws=report?.windows||[],size=Math.min(...ws.map(a=>a.size));
   for(const a of ws){
    if(a.size!==size)continue;
    const {x,y,pitch,angle,quality}=a,r=size*.18;
    g.strokeStyle=quality>.5?'#6effda':'#ffe389';
    g.strokeRect(x-r,y-r,r*2,r*2);
    g.textAlign='center';g.fillStyle='white';g.font=(Math.min(12/z,r*.32))+'px monospace';
    g.fillText(px(pitch)+' px',x,y-2/z);g.fillText(px(angle)+'°',x,y+10/z)
   }
   g.restore();return
  }
  const source=kind==='previous'?legacy:report;
  const minX=(-dx)/z-32,minY=(-dy)/z-32,maxX=(width-dx)/z+32,maxY=(height-dy)/z+32;
  for(const s of source?.sites||[]){
   if(!include(s,filter))continue;
   const [x,y]=s.theory||s.observed||s.contour?.[0]||[0,0];
   if(x<minX||x>maxX||y<minY||y>maxY)continue;
   overlay(g,s,z,!exporting&&s===selection,true,exporting)
  }
  if(check('extra')||filter==='queue'&&exporting){
   g.setLineDash([]);g.lineWidth=1.3/z;
   for(const a of source?.unmatched||[])if(a.xy)circle(g,a.xy,a.r||2,'#d584ff')
  }
  if(!exporting){
   g.lineWidth=1.2/z;
   for(const m of [anchors,corners]){
    line(g,m,'#fff',m===corners&&m.length===4);
    m.forEach((p,i)=>{circle(g,p,4/z,'#ffd56b');g.font=14/z+'px sans-serif';g.textAlign='center';g.fillStyle='#fff';g.fillText(i+1,p[0],p[1]-8/z)})
   }
   if(first)circle(g,first,4/z,'#ffd56b')
  }
  for(const m of marks){g.lineWidth=1.5/z;circle(g,m.center,m.radius||3/z,'#eb91ff')}
  g.restore()
 }
 function draw(){
  const d=window.devicePixelRatio||1,b=rect(),width=Math.round(b.width*d),height=Math.round(b.height*d);
  if(view.width!==width||view.height!==height){view.width=width;view.height=height}
  const g=view.getContext('2d');g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,b.width,b.height);
  txt('zoom',photo?Math.round(zoom*100)+'%':'—');txt('resolution',photo?photo.width+' × '+photo.height+' px':'');
  if(photo)drawLayer(g,zoom,tx,ty,b.width,b.height)
 }
 let frame=0;
 function schedule(){if(!frame)frame=requestAnimationFrame(()=>{frame=0;draw()})}
 function fit(){
  if(!photo)return;
  const b=rect();zoom=Math.max(.001,Math.min((b.width-8)/photo.width,(b.height-8)/photo.height));tx=(b.width-zoom*photo.width)/2;ty=(b.height-zoom*photo.height)/2;draw()
 }
 new ResizeObserver(()=>{if(panel.open)fit()}).observe($('viewport'));
 function resize(k,x=rect().width/2,y=rect().height/2){
  if(!photo)return;
  const value=Math.min(64,Math.max(.02,zoom*k));
  tx=x-(x-tx)*value/zoom;ty=y-(y-ty)*value/zoom;zoom=value;schedule()
 }
 $('fit').onclick=fit;$('plus').onclick=()=>resize(1.28);$('minus').onclick=()=>resize(.78125);
 for(const k of ['grid','contour','extra','off','idtag'])$(k).onchange=draw;
 $('layer').onchange=()=>{
  const k=layer();
  if(k==='previous'&&!legacy){note('noLegacy','',true);$('layer').value='photo'}
  if(k==='pitch'&&!report?.windows?.length||['spectrum','mask','background','residual'].includes(k)&&!images[k]){
    note('图层不可用，请检查模块开关|Layer unavailable. Check module settings.|レイヤーなし。設定を確認してください','',true);$('layer').value='photo'
  }
  draw()
 };
 function stats(){
  const rows=(report?.sites||[]).filter(s=>status(s)!=='EXCLUDED');
  const values=[
   ['理论有效位|Expected sites|有効位置',rows.length,'#d3e6fa'],
   ['实测关联|Matched|実測対応',rows.filter(s=>!!s.observed).length,'#64ead9'],
   ['疑似缺印|Suspected missing|欠落の疑い',rows.filter(s=>status(s)==='SUSPECTED_MISSING').length,'#ffd77e'],
   ['待复核|Review|要確認',rows.filter(s=>status(s)==='UNDETERMINED').length,'#b7cae1']
  ];
  $('stats').replaceChildren(...values.map(([name,n,color])=>{
   const el=document.createElement('div'),v=document.createElement('b'),k=document.createElement('span');v.style.color=color;v.textContent=report?.grid?n.toLocaleString():'—';k.textContent=tr(name);el.append(k,v);return el
  }));
  const g=report?.grid;
  txt('pitch',g?'P  '+(g.pitch_px||[]).map(px).join(' × ')+' px   ∠ '+px(g.angle)+'°':'');
  txt('history',log.slice(-24).map(h=>h.utc.slice(11,19)+' · '+(h.site_id||'')+' '+h.op+' '+(h.value?.status||'')).join('\n'));
 }
 function update(){
  txt('roiCount',corners.length+' / 4');
  $('u1').hidden=mode()!=='U1';$('u2').hidden=mode()!=='U2';$('blank').hidden=!!photo;
  txt('sourceTag',photo?tr(captions[sourceType]):'');
  txt('modeHint',tr(labels[mode().toLowerCase()]));txt('roiCount',corners.length+' / 4');txt('count',anchors.length);
  txt('hint',action?tr(labels[action==='anchor'?'u2':action]):'');
  $('export').disabled=!report||waiting;
  $('spectrum').hidden=!images.spectrum;
  if(images.spectrum)$('spectrum').src=images.spectrum.src;
  txt('peaks',report?JSON.stringify({peaks:report.diagnostics?.peaks,scores:report.scores},(k,v)=>typeof v==='number'?Number(v.toFixed(5)):v,2):'');
  stats();
  filtered=(report?.sites||[]).filter(s=>include(s,$('filter').value));
  const s=filtered.includes(selection)?selection:filtered.find(s=>status(s)==='SUSPECTED_MISSING')||filtered.find(s=>status(s)==='ABNORMAL')||filtered[0];
  select(s)
 }
 function select(s,refocus=false){
  tensorReview++;selection=s;txt('cnnText','');
  const list=$('site'),i=s?filtered.indexOf(s):-1;
  if(i>=0){
   const start=Math.max(0,Math.min(i-70,filtered.length-150));
   items=filtered.slice(start,start+150);list.replaceChildren(...items.map((a,j)=>new Option(symbols[status(a)]+'  '+a.site_id,j,false,a===s)));
  }else{list.replaceChildren();items=[]}
  const g=crop.getContext('2d');g.clearRect(0,0,crop.width,crop.height);
  $('prev').disabled=$('next').disabled=$('save').disabled=!s;$('setStatus').value=s?.manual?.status||'';$('setRole').value=s?.manual?.role||'—';
  txt('role',s?role(s):'');txt('reason',s?tr(statuses[status(s)]||status(s))+' · '+tr(reasons[s.reason]||s.reason||''):'');
  if(!s){txt('details',tr(labels.pick));draw();return}
  const [x,y]=s.theory,side=Math.max(12,s.radius*5||24),z=280/side;
  for(let i=0;i<2;i++){
   g.save();g.beginPath();g.rect(i*280,0,280,280);g.clip();g.translate(140+280*i,140);g.scale(z,z);g.translate(-x-.5,-y-.5);g.drawImage(photo,0,0);
   if(i){g.translate(.5,.5);overlay(g,s,z,false,false)}
   g.restore()
  }
  g.fillStyle='#102036';g.fillRect(278,0,4,280);
  const xy=p=>p?p.map(px).join(', '):'—';
  txt('details',tr('理论|Theory|理論')+'  ('+xy(s.theory)+')  ·  '+tr('实测|Observed|実測')+'  ('+xy(s.observed)+')\nΔ '+px(s.error)+' px    A '+px(s.area)+' px²    Ø '+px(s.diameter)+' px');
  if(refocus&&!(x*zoom+tx>=0&&x*zoom+tx<=rect().width&&y*zoom+ty>=0&&y*zoom+ty<=rect().height)){tx=rect().width/2-(x+.5)*zoom;ty=rect().height/2-(y+.5)*zoom}
  draw();window.dispatchEvent(new CustomEvent('imprint29:selected'))
 }
 $('site').onchange=e=>select(items[+e.target.value],true);
 $('filter').onchange=update;
 for(const [k,j] of [['prev',-1],['next',1]])$(k).onclick=()=>{if(filtered.length)select(filtered[(filtered.indexOf(selection)+filtered.length+j)%filtered.length],true)};
 const mark=(op,h)=>{if(!['undo','redo'].includes(op))for(const x of log)if(x.undone)x.abandoned=true;log.push({...h,op,utc:new Date().toISOString()});window.dispatchEvent(new CustomEvent('imprint29:changed'))};
 function clickMark(p){
  if(action==='roi'){
   corners.push(p);
   if(corners.length===4){
    const pts=project(corners);
    if(!pts){corners.pop();note('norois','',true)}
    else{
     corners=pts;const dist=(i,j)=>Math.hypot(...pts[i].map((v,k)=>v-pts[j][k]));
     $('w').value=Math.round(Math.max(dist(0,1),dist(2,3)))+1;$('h').value=Math.round(Math.max(dist(0,3),dist(1,2)))+1;
     setTimeout(()=>{$('rect').nextElementSibling.hidden=false},0);action=''
    }
   }
   txt('roiCount',corners.length+' / 4')
  }else if(action==='anchor'){
   anchors.push(p);if(anchors.length>=4){action='';note('ready')}
   txt('count',anchors.length)
  }else if(action==='point'||action==='circle'){
   if(action==='circle'&&!first){first=p;draw();return}
   const edit={center:first||p,radius:first?Math.hypot(first[0]-p[0],first[1]-p[1]):null,source:'manual_estimate',area:null,flow:null,type:action};
   marks.push(edit);mark('annotate',{value:edit});first=null;action='';stats();note('manual')
  }else if(report?.sites.length&&layer()==='photo'&&filtered.length){
   const dist=s=>Math.hypot(p[0]-s.theory[0],p[1]-s.theory[1]);
   const s=filtered.reduce((a,b)=>dist(a)<dist(b)?a:b);
   if(dist(s)<Math.max(10/zoom,(s.radius||3)*1.6))select(s)
   return
  }
  if(!action)txt('hint','');
  draw()
 }
 const local=e=>[e.clientX-rect().left,e.clientY-rect().top];
 const at=e=>{const [x,y]=local(e);return [(x-tx)/zoom-.5,(y-ty)/zoom-.5]};
 view.onpointerdown=e=>{if(!photo)return;view.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,tx,ty]};
 view.onpointermove=e=>{
  if(!photo)return;const [x,y]=at(e);txt('position',px(x)+', '+px(y));
  if(!drag)return;
  tx=drag[2]+e.clientX-drag[0];ty=drag[3]+e.clientY-drag[1];schedule()
 };
 view.onpointerup=e=>{
  if(!drag)return;const d=drag;drag=null;
  if(!photo||waiting||Math.hypot(e.clientX-d[0],e.clientY-d[1])>3)return;
  const [x,y]=at(e);if(x<-.5||x>=photo.width-.5||y<-.5||y>=photo.height-.5)return;
  clickMark([Math.min(photo.width-1,Math.max(0,x)),Math.min(photo.height-1,Math.max(0,y))])
 };
 view.onpointercancel=()=>{drag=null};view.onwheel=e=>{e.preventDefault();resize(Math.exp(-e.deltaY*.0012),...local(e))};
 for(const key of ['point','circle'])$(key).onclick=()=>{
  if(!report||waiting)return note('请先运行整板分析|Analyze the board first|先に全体解析を実行してください');
  action=action===key?'':key;first=null;$('layer').value='photo';txt('hint',action?tr(labels[key]):'');draw()
 };
 $('save').onclick=()=>{
  if(!selection||waiting)return;
  const s=selection,st=$('setStatus').value,physicalRole=$('setRole').value;
  const prev=s.manual||null;
  s.manual=st||physicalRole!=='—'?{status:st||s.status,role:physicalRole==='—'?s.role:physicalRole,role_confirmed:physicalRole!=='—',status_confirmed:!!st,human_confirmed:true,source:'human_explicit',revision:(prev?.revision||0)+1,utc:new Date().toISOString()}:null;
  mark('revise',{site_id:s.site_id,previous:prev,value:s.manual});update();note('manual')
 };
 $('undo').onclick=()=>{
  if(waiting)return;
  if(first)first=null;
  else if(action==='roi'||corners.length){corners.pop();action='roi'}
  else if(log.some(x=>!x.undone&&!['undo','redo'].includes(x.op))){
   const h=log.slice().reverse().find(x=>!x.undone&&!['undo','redo'].includes(x.op));
   if(h.op==='revise'){const s=report.sites.find(a=>a.site_id===h.site_id);if(s)s.manual=h.previous}
   if(h.op==='add_sample')report.sites=report.sites.filter(s=>s.site_id!==h.site_id);if(h.op==='restore_auto'){report=structuredClone(h.previous.report);marks=structuredClone(h.previous.marks)}if(h.op==='annotate')marks.pop();h.undone=true;mark('undo',{site_id:h.site_id,at:h.utc})
  }else if(mode()==='U2'&&anchors.length){clear();anchors.pop();action='anchor'}
  update()
 };
 async function reviewCNN(m){
  if(!selection||!report||!selection.observed||!(selection.area>0))return note('请选择实测边界完整的印记|Select a complete measured mark|輪郭が確定した印影を選択してください','',true);
  if(m==='D1'&&!check('cal'))return note('D1 需要确认 Jet 更大|Confirm larger Jets before D1|D1 は Jet が大きい場合のみ','',true);
  const v=++tensorReview,s=selection,t=clock();
  txt('cnnText','…');
  try{
   const answer=await window.cnn28Review(photo,report,m,s);
   if(v!==tensorReview)return;
   s.cnn_review={...answer,elapsed_s:(clock()-t)/1000};
   txt('cnnText',answer.mode+' · '+answer.role+(m==='D1'&&!answer.priorUsed?' · '+tr('先验关闭|Priors off|事前情報なし'):''));
   note('ready')
  }catch(e){if(v===tensorReview){txt('cnnText','—');note('noModel',e.message,true)}}
 }
 $('d0').onclick=()=>reviewCNN('D0');$('d1').onclick=()=>reviewCNN('D1');
 function serialize(){
  return {...report,review_history:log,manual_marks:marks,display:matrix(),display_resolution:[rect().width,rect().height]}
 }
 $('pack').onclick=async()=>{
 if(!report||waiting||!rawBlob)return;
 pop();
 try{
 const snap=serialize(), source=rawBlob, img=photo, files=[];
 const put=(name,data)=>files.push({name,data}), json=(name,v)=>put(name,new TextEncoder().encode(JSON.stringify(v)));
 const corrections=snap.sites.filter(s=>s.manual).map(s=>({site_id:s.site_id,...s.manual}));
 const auto=snap.sites.map(({manual,...a})=>a);
 json('Prediction.json',{...snap,sites:auto,manual_marks:[],review_history:[]});
 json('Annotation.json',{corrections,estimates:marks,history:log,unreviewed:'ignore'});
 json('Review.json',snap);
 const bytes=new Uint8Array(await source.arrayBuffer());
 const ext=bytes[0]===255?'jpg':bytes[0]===137?'png':bytes[0]===82?'webp':'bin';
 const sourceName=(sourceType==='classic'?'ClassicInput.':'Original.')+ext;
 put(sourceName,bytes);
 const rect=new Uint8Array(await (await new Promise(r=>img.toBlob(r,'image/png'))).arrayBuffer());
 put('Corrected.png',rect);
 json('Metadata.json',{schema:'v28-beta-1',source:sourceName,source_sha256:await sha(bytes),corrected_sha256:await sha(rect),board_id:null,capture_id:snap.image_id,roi:snap.config,coordinates:'corrected pixels',image_meta:meta,training:'Only explicit human role_confirmed edits. Check physical board ID before splitting.'});
 deliver(CP.zipStored(files),'imprint28_review_'+snap.image_id.slice(0,10)+'.zip');note('export')
 }catch(e){failure(e)}
};
function exportData(k){
  if(!report||waiting)return;pop();const name='imprint28_'+report.image_id.slice(0,10);
  if(k==='json')deliver(new Blob([JSON.stringify(serialize())],{type:'application/json'}),name+'.json');
  else if(k==='csv'){
   const keys=['site_id','row','col','basis_id','role','theory','observed','observation_id','area','diameter','error','pitch_error','coverage','status','reason','manual','recovered','flow','contour','support','disagreement','cnn_review'];
   const field=v=>{let s=typeof v==='string'?v:JSON.stringify(v??null);if(typeof v==='string'&&/^[\s]*[=+@-]/.test(v))s="'"+s;return '"'+s.replaceAll('"','""')+'"'};
   const rows=report.sites.map(s=>keys.map(a=>field(s[a])).join(','));
   deliver(new Blob(['\ufeff',keys.join(','),'\r\n',rows.join('\r\n')],{type:'text/csv;charset=utf-8'}),name+'.csv')
  }else{
   const c=make(photo.width,photo.height);drawLayer(c.getContext('2d'),1,0,0,c.width,c.height,{exporting:true,filter:{png:'all',errors:'err',review:'queue'}[k]});
   c.toBlob(blob=>{if(blob)deliver(blob,name+'_'+k+'.png')},'image/png')
  }
  note('export')
 }
 for(const k of ['json','csv','png','errors','review'])$(k).onclick=()=>exportData(k);
 $('load').onclick=()=>$('loadFile').click();
 $('loadFile').onchange=async e=>{
  const f=e.target.files[0];e.target.value='';if(!f||!photo)return note('choose');
  cancel();const v=epoch;
  try{
   const a=JSON.parse(await f.text());
   const old=a.schema_version==='imprint.geometry.1';
   if(!old&&a.schema_version!=='imprint.board.2.8'||!Array.isArray(a.sites))throw Error('schema');
   const rgba=getPixels(photo),rgb=new Uint8Array(photo.width*photo.height*3);
   for(let i=0,j=0;i<rgba.length;i+=4){rgb[j++]=rgba[i];rgb[j++]=rgba[i+1];rgb[j++]=rgba[i+2]}
   const digest=await sha(rgb);if(v!==epoch)return;
   if(a.image_id!==digest||a.shape[0]!==photo.height||a.shape[1]!==photo.width)throw Error('SHA256');
   if(!a.sites.every(s=>Array.isArray(s.theory)&&s.theory.length===2&&s.theory.every(Number.isFinite)&&typeof s.site_id==='string'&&Object.hasOwn(statuses,s.status)))throw Error('sites');
   if(old){
    legacy=a;
    if(report){$('layer').value='previous';draw();note('imported','V2.7');return}
    a.migrated_from=a.schema_version;a.schema_version='imprint.board.2.8';a.windows=[];a.config.mode=a.config.anchors?.length?'U2':'U0'
   }
   clear();report=a;const cfg=a.config||{};
   $('mode').value=cfg.mode||'U0';template=cfg.template||null;anchors=cfg.anchors?.slice()||[];
   for(const k in opts)$(k).checked=cfg[k]??!['wave','dark'].includes(k);
   $('tile').value=cfg.tile||344;$('direction').value=cfg.direction||'camera';txt('tplName',template?.board||'');
   log=a.review_history||[];marks=a.manual_marks||[];
   const version=epoch;await loadImages(a,version);if(version!==epoch)return;
   update();note('imported')
  }catch(err){note('mismatch',String(err),true)}
 };

 // Explicit local extension API for the V2.9 learning center and test harness.
 const api29={
  root,open(){if(!panel.open)panel.showModal();language();requestAnimationFrame(fit)},
  context(){return {photo,originalPlane,rawBlob,meta,report,selection,marks,history:log,auto:auto29,waiting,sourceType}},
  select(id){const s=report?.sites.find(s=>s.site_id===id);if(!s)return false;if(!filtered.includes(s)){$('filter').value='all';update()}select(s,true);return true},
  revise(id,value){const s=report?.sites.find(s=>s.site_id===id);if(!s||waiting)throw Error('No editable selected site');const previous=structuredClone(s.manual||null);s.manual=value?structuredClone(value):null;mark('revise',{site_id:id,previous,value:structuredClone(s.manual)});update()},
  undo(){$('undo').click();window.dispatchEvent(new CustomEvent('imprint29:changed'))},
  redo(){const h=log.slice().reverse().find(x=>x.undone&&!x.abandoned&&!['undo','redo'].includes(x.op));if(!h)return false;if(h.op==='revise'){const s=report?.sites.find(s=>s.site_id===h.site_id);if(s)s.manual=structuredClone(h.value)}else if(h.op==='annotate')marks.push(structuredClone(h.value));else if(h.op==='add_sample')report.sites.push(structuredClone(h.value));else if(h.op==='restore_auto'){report=structuredClone(auto29);marks=[]}h.undone=false;mark('redo',{site_id:h.site_id,at:h.utc});update();return true},
  restoreAuto(){if(!report||!auto29)return;const previous={report:structuredClone(report),marks:structuredClone(marks)};report=structuredClone(auto29);marks=[];mark('restore_auto',{previous});update();window.dispatchEvent(new CustomEvent('imprint29:changed'))},
  addSample(center,radius){if(!report||!photo||center.some((x,i)=>!Number.isFinite(x)||x<0||x>=[photo.width,photo.height][i]))throw Error('Sample outside image');const id=report.image_id+'/manual/'+crypto.randomUUID();const s={site_id:id,theory:center.slice(),observed:center.slice(),radius:radius||8,area:null,contour:null,status:'UNDETERMINED',reason:'MANUAL_SAMPLE',role:'Unknown',manual:null,_manual_created:true};report.sites.push(s);$('filter').value='all';update();select(s,true);mark('add_sample',{site_id:id,value:structuredClone(s)});return id},
  async restoreProject(p){cancel(true);const bytes=await p.original.arrayBuffer();let orig;if(new Uint8Array(bytes)[0]===255){const {decodeJpeg}=await import('./jpeg-source.js');const d=await decodeJpeg(bytes);orig=make(d.width,d.height);const rgba=new Uint8ClampedArray(d.width*d.height*4);for(let i=0,j=0;i<d.rgb.length;i+=3){rgba[j++]=d.rgb[i];rgba[j++]=d.rgb[i+1];rgba[j++]=d.rgb[i+2];rgba[j++]=255}orig.getContext('2d').putImageData(new ImageData(rgba,d.width,d.height),0,0)}else{const im=await createImageBitmap(p.original,{imageOrientation:'from-image',colorSpaceConversion:'none'});orig=make(im.width,im.height);orig.getContext('2d').drawImage(im,0,0);im.close()}const b=await createImageBitmap(p.corrected,{colorSpaceConversion:'none'});const c=make(b.width,b.height);c.getContext('2d').drawImage(b,0,0);b.close();rawBlob=p.original;photo=c;originalPlane=orig;meta=p.meta.image_meta||{};sourceType='photo';report=structuredClone(p.prediction.base||p.prediction);auto29=structuredClone(report);report.sites=report.sites||[];
   for(const a of p.annotations.records||[]){let s=report.sites.find(x=>x.site_id===a.site_id);if(!s&&a.manual_created){s={site_id:a.site_id,theory:a.corrected_center,observed:a.corrected_center,radius:a.radius||8,status:'UNDETERMINED',role:'Unknown',area:null,contour:null,_manual_created:true};report.sites.push(s)}if(s&&a.manual)s.manual=structuredClone(a.manual)}
   log=structuredClone(p.annotations.history||[]);marks=structuredClone(p.annotations.estimates||[]);corners=[];anchors=[];action='';first=null;$('mode').value=report.config?.mode||'U0';await loadImages(report,epoch);fit();update();api29.open();window.dispatchEvent(new CustomEvent('imprint29:restored'));return true},
  async exportPlane(){return new Promise(r=>photo.toBlob(r,'image/png'))},
  serialize(){return structuredClone(serialize())},
  lang(){return classicLang.value},setLanguage(v){classicLang.value=v;classicLang.dispatchEvent(new Event('change'));language()},

  applyKnownCalibration(cal){
   if(!originalPlane||waiting)throw Error('IMAGE_NOT_READY');
   if(cal.original_sha256!==meta.source_file_sha256)throw Error('CALIBRATION_SOURCE_MISMATCH');
   if(!Array.isArray(cal.roi)||cal.roi.length!==4||!cal.roi.every(q=>Array.isArray(q)&&q.length===2&&q.every(Number.isFinite)))throw Error('CALIBRATION_ROI');
   const [w,h]=cal.corrected_dimensions;if(![w,h].every(x=>Number.isInteger(x)&&x>=16&&x<=8192)||w*h>16e6)throw Error('CALIBRATION_SIZE');
   const initial=meta.initial||meta;clear();photo=originalPlane;meta=initial;anchors=[];corners=[];action='';if(!Array.isArray(cal.H)||cal.H.length!==3||!cal.H.every(r=>Array.isArray(r)&&r.length===3&&r.every(Number.isFinite)))throw Error('CALIBRATION_H');call({op:'rectify',output:[w,h],corners:cal.roi,registered_H:cal.H},originalPlane);
  },
  bindReviewReference(s){
   if(!report||!photo||waiting||typeof s.site_id!=='string'||s.site_id.length>240||!Array.isArray(s.center)||s.center.some((v,i)=>!Number.isFinite(v)||v<0||v>=[photo.width,photo.height][i]))throw Error('REFERENCE_CANDIDATE');
   if(report.sites.some(a=>a.site_id===s.site_id))return s.site_id;
   const a={site_id:s.site_id,theory:s.center.slice(),observed:s.center.slice(),radius:s.radius||8,area:null,contour:null,status:'UNDETERMINED',reason:'LOCAL_REVIEW_REFERENCE_NOT_AUTO_DETECTION',role:'Unknown',manual:null,_manual_created:true,_classification_reference:true};report.sites.push(a);mark('add_sample',{site_id:a.site_id,value:structuredClone(a)});update();return a.site_id;
  },
  hash:sha,deliver,run,cancel,make
 };
 window.ImprintBoard29=Object.freeze(api29);
 const launch=document.createElement('button');launch.id='openLearning29';launch.textContent=tr('学习中心|Learning Center|学習センター');launch.style.margin='6px';launch.onclick=()=>window.ImprintLearning29?.open();
 root.querySelector('footer').prepend(launch);
 const globalLaunch=document.createElement('button');globalLaunch.id='learningCenter29';globalLaunch.className='primary';globalLaunch.textContent=tr('学习中心|Learning Center|学習センター');globalLaunch.onclick=()=>window.ImprintLearning29?.open();entry.parentElement.append(globalLaunch);
 classicLang.addEventListener('change',()=>{launch.textContent=globalLaunch.textContent=tr('学习中心|Learning Center|学習センター');window.dispatchEvent(new CustomEvent('imprint29:language'))});
 $('pack').onclick=()=>window.ImprintLearning29?.exportTraining();
 $('d0').onclick=()=>window.ImprintLearning29?.classifySelected('D0');
 $('d1').onclick=()=>window.ImprintLearning29?.classifySelected('D1');

 busy(false);language();setTimeout(()=>api29.open(),0)
})();
