'use strict';
(function(){
 const A=ImagePreprocessorContours.reviewAccess,defaults=Object.freeze({...ImagePreprocessorContours.getParameters()});
 const text={en:{button:'One-click analysis',help:'Import an original, then click once. Keeps your four-corner region, selects polarity and scale, limits large-image analysis size, and runs the published J/D model. Review the result.',running:'Automatic analysis is running…',ready:'Ready for review · {w} × {h} analysis · {polarity} targets{reduced}',bright:'bright',dark:'dark',reduced:' · reduced analysis size; original coordinates preserved',failed:'Automatic analysis did not complete. Check the processing message below.',import:'Choose an original image to start automatic analysis.'},
  zh:{button:'一键分析（自动参数）',help:'导入原图后点一次：保留四角区域，自动选择极性和尺度、限制大图分析尺寸，并运行已发布 J/D 模型。结果仍需复核。',running:'正在自动设置并分析…',ready:'可开始复核 · 分析尺寸 {w} × {h} · {polarity}目标{reduced}',bright:'亮',dark:'暗',reduced:' · 已缩小分析尺寸，导出仍用原图坐标',failed:'一键分析未完成，请查看下方处理提示。',import:'请选择原始图片，导入后自动开始分析。'},
  ja:{button:'ワンクリック解析',help:'原画像を読み込んで1回クリック。四隅領域を保ち、極性とスケールを選び、大画像の解析サイズを制限して公開J/Dモデルを実行します。結果を確認してください。',running:'自動設定して解析中…',ready:'確認可能 · 解析 {w} × {h} · {polarity}対象{reduced}',bright:'明るい',dark:'暗い',reduced:' · 解析を縮小、出力は原画像座標',failed:'自動解析を完了できませんでした。処理メッセージを確認してください。',import:'原画像を選択すると自動解析を開始します。'}};
 const lang=()=>I.getLanguage().startsWith('zh')?'zh':I.getLanguage()==='ja'?'ja':'en';
 const t=(key,p={})=>text[lang()][key].replace(/\{(\w+)\}/g,(_,k)=>p[k]??'');
 const box=document.createElement('div');box.className='quick-analysis';box.innerHTML='<button id="quickAnalyze" class="primary full"></button><p id="quickHelp" class="hint"></p><p id="quickStatus" class="assist-status" role="status"></p>';$('inputWarning').after(box);
 let running=false,waiting=false,notice=null;
 function render(){const s=A.state();$('quickAnalyze').textContent=t('button');$('quickAnalyze').disabled=s.busy||running;$('quickHelp').textContent=t('help');if(notice)$('quickStatus').textContent=t(notice.key,notice.values||{})}
 async function start(){
  if(running||A.state().busy)return;
  if(!A.state().hasOriginal){waiting=true;notice={key:'import'};render();$('import').click();return}
  waiting=false;running=true;notice={key:'running'};render();
  try{const result=await A.quickAnalyze(defaults);notice={key:'ready',values:{w:result.width,h:result.height,polarity:t(result.polarity),reduced:result.reduced?t('reduced'):''}}}
  catch(e){notice={key:'failed'};console.warn('Automatic analysis:',String(e.message||e))}
  finally{running=false;render()}
 }
 $('quickAnalyze').onclick=start;$('files').addEventListener('cancel',()=>{waiting=false;notice=null;$('quickStatus').textContent='';render()});
 document.addEventListener('imprint-review-state',()=>{render();if(waiting&&A.state().hasOriginal&&!A.state().busy)queueMicrotask(start)});
 document.addEventListener('imprint-review-reset',()=>{if(!running&&!waiting){notice=null;$('quickStatus').textContent=''}});
 $('language').addEventListener('change',render);render();
})();
