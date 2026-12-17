(()=>{
const $=s=>document.getElementById(s),t=s=>s.split('|')[({'zh-CN':0,en:1,ja:2})[$('language').value]??1]||s.split('|')[0];
const ui=document.createElement('dialog');ui.id='geometryLab';document.body.append(ui)
ui.innerHTML=`<style>
#geometryLab{width:96vw;height:94vh;color:#dcf0ff;background:#0c1927;border:1px solid #3d6581;padding:16px;overflow:auto}
#geometryLab label{display:inline-flex!important;align-items:center;gap:3px}#geometryLab section > *{width:auto!important;margin:0!important;flex:none!important}#geometryLab button,#geometryLab select,#geometryLab input{background:#152e45;color:#e6f3ff;padding:6px;border:1px solid #36516d;border-radius:5px;cursor:pointer}#geometryLab button:hover,#geometryLab .go{background:#1669aa}
#geometryLab section{flex-direction:row!important;height:auto!important;overflow:visible!important;display:flex!important;gap:7px;align-items:center;flex-wrap:wrap;margin:6px 0}
#geometryLab .labMain{display:grid;grid-template-columns:minmax(0,1fr) 282px;gap:12px}
#labView{height:60vh;position:relative;overflow:hidden;background:#060c14;touch-action:none}
#labImage{position:absolute;max-width:none;transform-origin:0 0;cursor:crosshair}
#labSide{max-height:60vh;overflow:auto}#labSide pre{white-space:pre-wrap;font-size:12px;color:#b9d7ef}#labSide img{width:47%}
#geometryLab [type=checkbox]{width:auto} #labNote{color:#7ad9ff}#labSide canvas{position:static!important;width:100%!important;height:auto!important;pointer-events:none}#labImage{inset:auto!important;left:0!important;top:0!important}
</style>
<section><b>IMAGE PREPROCESSOR　/　2.7 LAB</b><button id="labBack" data-l="返回 Classic|Back to Classic|Classic に戻る"></button><select id="labLang"><option value="zh-CN">中文</option><option value="en">English</option><option value="ja">日本語</option></select><button id="labDemo" data-l="演示|Demo|デモ"></button>
<button id="labGrid" data-l="定位网格|Locate grid|格子検出"></button><button class="go" id="labRun" data-l="原图复查|Inspect original|原画像で確認"></button><label><input type="checkbox" id="labCNN">Geometry + CNN · D1</label><button id="labCancel" data-l="取消|Cancel|中止"></button><span id="labNote"></span></section>
<details open><summary data-l="配准与图层|Registration & layers|位置合わせとレイヤー"></summary>
<section><button id="labPick" data-l="选锚点|Pick anchors|基準点選択"></button><span data-l="依次点击 Jet、同类右邻、下邻、Drain|Click Jet, next column, next row, Drain|Jet・次列・次行・Drain の順"></span><button id="labUndo" data-l="撤销|Undo|元に戻す"></button><button id="labReset" data-l="重置|Reset|リセット"></button><label><input id="labConfirm" type="checkbox"><span data-l="已核实布局及类别|Verified layout and roles|配置と種別を確認済み"></span></label><label><input type="checkbox" id="labRef">IFFT</label><label><input id="labDark" type="checkbox"><span data-l="暗印|Dark|暗色"></span></label>
<input id="labDisabled" size="19" placeholder="row:col:k, …"><input id="labR" size="9" placeholder="R px,px"></section>
<section id="labLayers"></section></details>
<div class="labMain"><div id="labView"><canvas id="labImage"></canvas></div>
<div id="labSide"><canvas id="labCrop" width="260" height="152"></canvas>
<select id="labList" style="width:100%"></select><section><select id="labStatus"><option>—</option><option>NORMAL</option><option>ABNORMAL</option><option>SUSPECTED_MISSING</option><option>UNDETERMINED</option><option>EXCLUDED</option></select><button id="labSave" data-l="人工复核|Review|手動判定"></button></section>
<pre id="labDetail"></pre><img id="labFFT"><img id="labDiff"><pre id="labStats"></pre></div></div>
<section><button id="labPNG" data-l="整体图|Overview|全体図"></button><button id="labOutline" data-l="轮廓图|Contours|輪郭"></button><button id="labError" data-l="导出异常图|Export anomalies|異常図出力"></button><button id="labReview" data-l="待复核图|Review image|要確認図"></button><button id="labJSON">JSON</button><button id="labCSV">CSV</button><input type="file" id="labLoad" accept=".json"></section>`;
let worker,version=0,im,polys,meta,result,anchors=[],pick=false,history=[],sel,scale,tx,ty,drag
const c=$('labImage'),ctx=c.getContext('2d'),view=$('labView'),note=s=>$('labNote').textContent=t(s)
for(const [k,v] of Object.entries({Photo:'原图|Photo|原画',Theory:'理论|Theory|理論',Obs:'实测|Observed|実測',Mask:'低质量|Low quality|低品質',Arrow:'偏移|Offset|ずれ',ID:'编号|ID|番号',Only:'仅看异常|Only anomalies|異常のみ',Queue:'含待复核|Include review|要確認含む',Extra:'未配对|Unmatched|未対応'})){
 $('labLayers').insertAdjacentHTML('beforeend','<label><input type="checkbox" id="l'+k+'" '+(['Only','Mask','Extra'].includes(k)?'':'checked')+'><span data-l="'+v+'"></span></label>')
 $('l'+k).onchange=()=>draw()
}
function language(){ui.querySelectorAll('[data-l]').forEach(e=>e.textContent=t(e.dataset.l));$('labLang').value=$('language').value}
$('labLang').onchange=()=>{$('language').value=$('labLang').value;$('language').dispatchEvent(new Event('change'));language();show()}
function cancel(){version++;worker?.terminate();worker=null}
function reset(){cancel();result=sel=null;anchors=[];history=[];pick=false;$('labConfirm').checked=false;$('labDisabled').value=$('labR').value='';show();fit()}
function fit(){if(!im)return;scale=Math.min(view.clientWidth/c.width,view.clientHeight/c.height);tx=(view.clientWidth-c.width*scale)/2;ty=(view.clientHeight-c.height*scale)/2;position()}
function position(){c.style.transform='translate('+tx+'px,'+ty+'px) scale('+scale+')';c.style.width=c.width+'px';c.style.height=c.height+'px'}
async function plane(bytes,ps,m){
 cancel();const n=version;let tmp=await createImageBitmap(new Blob([bytes],{type:'image/png'}));if(n!==version)return;
 im=tmp;polys=ps;meta=m;c.width=im.width;c.height=im.height;reset();note('就绪|Ready|準備完了')
}
$('openLab').onclick=async()=>{
 language();ui.showModal();cancel();im=null;polys=null;reset();ctx.clearRect(0,0,c.width,c.height);
 const v=version;let b=await CP.labPlane();if(v!==version)return
 if(!b)return note('请先在 Classic 处理原图，或点演示|Process in Classic first or try Demo|Classicで処理後に開くかデモを選択')
 let m=CP.getResult();await plane(b,m.contours.map(x=>x.rectifiedPoints),{roi:m.roiCorners,H:m.homography,inverse:m.inverseHomography,orientation:m.sourceOrientation,source:m.sourceFileSHA256,parameters:m.parameters})
}
$('labDemo').onclick=async()=>{
 const v=version;let [b,[p]]=await Promise.all([fetch('demo.png').then(r=>r.arrayBuffer()),fetch('demo.json').then(r=>r.json())]);if(v!==version)return
 await plane(b,p,{board:'demo',orientation:0});anchors=[[48,48],[80,48],[48,80],[64,64]];$('labConfirm').checked=true;$('labR').value='6,4';run(3)
}
$('labBack').onclick=()=>ui.close();ui.onclose=()=>cancel()
$('labCancel').onclick=()=>{cancel();note('已取消|Cancelled|中止済み')}
$('labReset').onclick=reset;$('labPick').onclick=()=>{reset();pick=true}
$('labUndo').onclick=()=>{if(history.length){let [s,old]=history.pop();s.manual=old}else{cancel();anchors.pop();result=sel=null;pick=true}show()}
$('labGrid').onclick=()=>run(2);$('labRun').onclick=()=>run(3)
function run(stage){
 if(!im)return;cancel();pick=false;let v=version
 if($('labConfirm').checked&&anchors.length<3)return note('至少三个锚点|Pick ≥3 anchors|基準点を3点以上選択')
 let cfg={anchors,confirmed:$('labConfirm').checked,dark:$('labDark').checked,reference:$('labRef').checked,disabled:$('labDisabled').value.split(',').filter(Boolean).map(x=>x.split(':').map(Number)),radii:$('labR').value.split(',').filter(Boolean).map(Number)}
 if(cfg.radii.some(x=>!(x>0)))return note('半径错误|Invalid radius|半径エラー')
 note('计算中…|Processing…|処理中…');let b=document.createElement('canvas');b.width=c.width;b.height=c.height;let g=b.getContext('2d');g.drawImage(im,0,0);let pixels=g.getImageData(0,0,b.width,b.height).data
 let w=worker=new Worker('geo-worker.js');w.onerror=e=>note(e.message)
 w.onmessage=({data:{a,error}})=>{if(v!==version)return;cancel();if(error){note(error);return}
 result={...a,meta,stage,unit:'px',scale:null};history=[];sel=null;show();note(a.cnn_error?'CNN → Geometry '+a.cnn_error:!a.grid?'网格不可靠|Grid rejected|格子不明':a.sites.length+' sites · '+a.seconds.toFixed(2)+' s')}
 w.postMessage({pixels,req:{polys,cfg,stage,h:c.height,w:c.width},cnn:$('labCNN').checked},[pixels.buffer])
}
const status=s=>s.manual?.status||s.status
function draw(mode=''){
 if(!im)return
 const on=k=>$('l'+k).checked;ctx.fillStyle='#0b1422';ctx.fillRect(0,0,c.width,c.height);if(on('Photo')||mode)ctx.drawImage(im,0,0)
 function circle(p,r,color){ctx.strokeStyle=color;ctx.beginPath();ctx.arc(...p,r,0,7);ctx.stroke()}
 function path(points,color){ctx.strokeStyle=color;ctx.beginPath();let start=true;for(let p of points){if(!p){start=true;continue}if(start)ctx.moveTo(...p);else ctx.lineTo(...p);start=false}ctx.stroke()}
 ctx.lineWidth=Math.max(.7,c.width/1800);ctx.setLineDash([])
 if(!mode)anchors.forEach(p=>circle(p,4,'#fff'))
 if(!result)return
 if((on('Extra')&&!mode)||mode=='review')for(let q of result.unmatched)path(q.contour,'#c880ff')
 for(const s of result.sites){
 let st=status(s),review=st=='UNDETERMINED',ab=['ABNORMAL','SUSPECTED_MISSING'].includes(st)
 if(st=='EXCLUDED'||mode=='error'&&!ab||mode=='review'&&!review||!mode&&on('Only')&&!ab&&!(review&&on('Queue')))continue
 let [x,y]=s.theory,r=s.radius,color=s.role=='Jet'?'#289fff':s.role=='Drain'?'#ff465a':'#9bffdf'
 if(on('Mask')&&s.quality[0]>.1){ctx.fillStyle='#fc7fff66';ctx.fillRect(x-r,y-r,2*r,2*r)}
 if(mode!='outline'&&(mode||on('Theory'))){ctx.setLineDash([2,2]);circle(s.theory,r,color);ctx.setLineDash([])}
 if(mode||on('Obs'))path(s.contour,color)
 if(s.observed&&on('Arrow')&&mode!='outline'){path([s.theory,s.observed],'#fff');circle(s.observed,.65,'white')}
 if(mode!='outline'&&(review||ab)){ctx.fillStyle=review?'#ffd453':'#fff';ctx.font=Math.max(7,r*1.25)+'px sans-serif';ctx.fillText(review?'?':st=='ABNORMAL'?'△':'×',x-2,y+2)
 if(on('ID')||mode)ctx.fillText(s.site_id,x+r,y-r)}
 if(!mode&&s===sel)circle(s.theory,r+2,'white')
 }
}
function show(){
 draw();let list=$('labList');list.replaceChildren()
 for(let s of result?.sites||[])list.add(new Option(s.site_id+' '+status(s),s.site_id))
 $('labStats').textContent=result?JSON.stringify({pitch:result.grid?.pitch_px,groups:result.groups,unmatched:result.unmatched.length,peaks:result.diagnostics.peaks.slice(0,6)},(k,v)=>typeof v=='number'?+v.toFixed(4):v,1):''
 for(let [id,key] of [['labFFT','spectrum'],['labDiff','residual']]){let v=result?.diagnostics[key];if(v)$(id).src='data:image/png;base64,'+v;else $(id).removeAttribute('src')}
 select(sel||result?.sites.find(s=>status(s)=='SUSPECTED_MISSING')||result?.sites[0])
}
function select(s){
 sel=s;let g=$('labCrop').getContext('2d');g.clearRect(0,0,260,152);$('labDetail').textContent='';if(!s)return
 $('labList').value=s.site_id;let [x,y]=s.theory,r=s.radius*2.3
 draw();for(let [i,b] of [im,c].entries())g.drawImage(b,x-r,y-r,2*r,2*r,i*130,0,128,128)
 $('labDetail').textContent=[s.site_id,s.role,s.status,s.reason,'Δ '+(s.error?.toFixed(2)??'—')+' px   A '+(s.area?.toFixed(2)??'—')+' px²',s.cnn?'D1 · '+s.cnn:'',s.manual?.status].join('\n')
}
$('labList').onchange=e=>select(result.sites.find(s=>s.site_id===e.target.value))
$('labSave').onclick=()=>{if(!sel)return;history.push([sel,sel.manual]);sel.manual=$('labStatus').value=='—'?null:{status:$('labStatus').value,source:'human',utc:new Date().toISOString()};show()}
view.onwheel=e=>{e.preventDefault();let b=view.getBoundingClientRect(),x=e.clientX-b.left,y=e.clientY-b.top,k=e.deltaY<0?1.2:1/1.2;tx=x-(x-tx)*k;ty=y-(y-ty)*k;scale*=k;position()}
view.onpointerdown=e=>{view.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,tx,ty]}
view.onpointermove=e=>{if(!drag)return;tx=drag[2]+e.clientX-drag[0];ty=drag[3]+e.clientY-drag[1];position()}
view.onpointerup=e=>{if(!drag)return;let d=drag;drag=null;if(Math.hypot(tx-d[2],ty-d[3])>3)return
 let b=c.getBoundingClientRect(),p=[(e.clientX-b.left)/scale,(e.clientY-b.top)/scale];if(!im||p[0]<0||p[1]<0||p[0]>=c.width||p[1]>=c.height)return
 if(pick){anchors.push(p);draw();note(anchors.length+' · '+p.map(Math.round).join(','));return}
 if(result?.sites.length){let dist=s=>Math.hypot(p[0]-s.theory[0],p[1]-s.theory[1]);select(result.sites.reduce((a,b)=>dist(a)<dist(b)?a:b))}
}
function save(b,name){let a=document.createElement('a');a.href=URL.createObjectURL(b);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)}
for(let [id,m] of Object.entries({PNG:'all',Outline:'outline',Error:'error',Review:'review'}))$('lab'+id).onclick=()=>{if(result){draw(m);c.toBlob(b=>save(b,m+'.png'));draw()}}
$('labJSON').onclick=()=>{if(result)save(new Blob([JSON.stringify(result)]),'imprint.json')}
$('labCSV').onclick=()=>{if(!result?.sites.length)return;let keys=Object.keys(result.sites[0]);let csv=[keys.join(','),...result.sites.map(s=>keys.map(k=>'"'+JSON.stringify(s[k]??null).replaceAll('"','""')+'"').join(','))];save(new Blob(['\ufeff'+csv.join('\r\n')]),'sites.csv')}
$('labLoad').onchange=async e=>{try{let a=JSON.parse(await e.target.files[0].text());if(!result||a.image_id!==result.image_id||a.schema_version!==result.schema_version)throw Error('Image / schema mismatch');cancel();result=a;anchors=a.config.anchors;history=[];sel=null;show()}catch(err){note(String(err))}e.target.value=''}
})()
