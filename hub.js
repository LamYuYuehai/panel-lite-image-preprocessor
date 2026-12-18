'use strict';
const hubMessages={
  language:['语言','言語','Language'],
  workspace:['工程工具集','エンジニアリングツール','ENGINEERING WORKSPACE'],
  collection:['PANEL LITE / 工具中心','PANEL LITE / ツール一覧','PANEL LITE / TOOL COLLECTION'],
  intro:['图像预处理、面板工作区、GDS版图与堵孔材料排布。','画像の前処理、パネル作業、GDS表示、プラグ配置まで。','Image preprocessing, panel workspaces, GDS layouts and plug placement planning.'],
  introDetail:['选择工具，在浏览器中开始工作。','ツールを選び、ブラウザーで作業を始めます。','Choose a tool and start working in your browser.'],
  downloadAll:['↓ 旧版离线合集（3款工具）','↓ 旧オフライン一式（3ツール）','↓ Legacy Offline Bundle (3 tools)'],
  releaseNote:['旧合集 2026.12.08-rc2 · Plug优化器请单独下载','旧一式 2026.12.08-rc2 · プラグ最適化は個別保存','Legacy bundle 2026.12.08-rc2 · Plug Optimizer downloads separately'],
  toolList:['工具列表','ツール一覧','Available tools'],
  future:['更多工具，逐步接入','ツールを順次追加予定','More tools, added over time'],
  comingSoon:['即将上线','近日公開','Coming soon'],
  slot04:['工具扩展位 04','追加ツール 04','Tool slot 04'],
  slot05:['工具扩展位 05','追加ツール 05','Tool slot 05'],
  slot06:['工具扩展位 06','追加ツール 06','Tool slot 06'],
  onlineLabel:['在线使用：','オンライン利用：','Online use: '],
  onlineNotice:['工具默认使用英语，可在语言列表选择日语或中文。GDS首次使用需加载浏览器运行时，然后在本机解析版图。','ツールの既定言語は英語です。言語メニューから日本語・中国語を選択できます。GDSの初回利用時にブラウザー実行環境を読み込み、その後は端末内でレイアウトを解析します。','All tools default to English, with Japanese and Chinese available in the language selector. GDS loads its browser runtime on first use, then parses layouts on your device.'],
  privacyLabel:['数据处理：','データの処理：','Data handling: '],
  privacyNotice:['图片和GDS版图在本机浏览器处理，不上传到远程解析服务。可选回传仅发送加密后的备份；密码与授权码不保存。','画像とGDSレイアウトは端末のブラウザー内で処理し、外部の解析サービスには送信しません。任意の保存操作では暗号化データのみGitHubへ送信。パスワードやトークンは保存しません。','Images and GDS layouts are processed in your browser, without uploading them to a remote parsing service. Optional backup sends encrypted data to GitHub; passwords and tokens are not stored.'],
  localLabel:['离线使用：','オフライン利用：','Offline use: '],
  localNotice:['旧三工具合集为2026.12.08-rc2，按包内说明启动；Plug优化器独立离线包直接打开index.html，无需Python。在线更新独立发布。','旧3ツール一式は2026.12.08-rc2で、同梱手順で起動します。プラグ最適化の単独版はindex.htmlを開くだけで、Pythonは不要です。オンライン更新は別途公開します。','The legacy three-tool bundle is 2026.12.08-rc2; follow its startup instructions. The separate Plug Optimizer ZIP opens directly in the browser without Python. Online updates are published separately.'],
  footer:['Lam Panel · 工具中心 · 离线包 2026.12.08-rc2','Lam Panel · ツール一覧 · オフライン版 2026.12.08-rc2','Lam Panel · Tool collection · Offline package 2026.12.08-rc2'],
  onlineV29:['V2.9.1 同图对照 ↗','V2.9.1 同一画像比較 ↗','V2.9.1 Comparison ↗'],
  legacy26:['V2.6 旧版','V2.6 旧版','V2.6 Classic'],
  online:['在线使用 ↗','ブラウザーで開く ↗','Open Online ↗'],
  calculationGuide:['CNN 计算说明 · 跨电脑学习','CNN計算・別PCで学習','CNN Guide · Train on Another PC'],
  instructions:['运行说明','利用手順','Instructions'],
  download:['下载到本地 ↓','端末に保存 ↓','Download Locally ↓'],
  'version-preprocessor':["V2.9.1 · 同图对照", "V2.9.1 · 同一画像比較", "V2.9.1 · Same-image comparison"],
  'description-preprocessor':["导入本地模型包，比较同一张照片的新旧整板分类。同步视图、人工修正和导出保存在本机。保留V2.6、V2.8与V2.9。", "端末内のモデル一括ZIPを読み込み、同じ写真の新旧一括分類を比較。同期表示、手動修正、保存・出力に対応。V2.6・V2.8・V2.9を保持。", "Load a local model bundle to compare old and new whole-board classifications on the same image. Linked views, manual review and exports stay on your device. V2.6, V2.8 and V2.9 remain available."],
  'version-studio-v5':['V5 · 交互修正版','V5 · 操作改善版','V5 · InteractionFixed'],
  'description-studio-v5':['面板数据与图像分析工作区，提供画布交互、项目导入导出，以及现有Flow Analysis／ImageJ相关功能。','パネルデータと画像の解析用ワークスペースです。キャンバス操作、プロジェクトの入出力、既存のFlow Analysis／ImageJ関連機能を利用できます。','A workspace for panel data and image analysis, with canvas interaction, project import/export, and the existing Flow Analysis / ImageJ features.'],
  'version-gds-viewer':['浏览器版 · 中日英界面','ブラウザー版 · 中国語・日本語・英語','Browser edition · English / Japanese / Chinese'],
  'description-gds-viewer':['在浏览器Worker中用原版gdstk解析GDSII，查看Cell层级、图层、二维测距和三维层叠。切换语言保留版图及视角，文件不上传。','ブラウザーWorker内のgdstkでGDSIIを解析します。セル階層、レイヤー、2D測距、3D積層を表示し、言語を切り替えてもレイアウトと視点を保持します。ファイルは送信されません。','Parse GDSII with upstream gdstk in a browser worker. Explore cell hierarchies, layers, 2D measurements and 3D stacks. Language switching preserves the layout and view; files stay on your device.'],
  'version-plug-optimizer':['V1.1.0 · 库存约束排布','V1.1.0 · 在庫制約付き配置','V1.1.0 · Stock-aware layout planning'],
  'description-plug-optimizer':['比较最少裁剪和最少材料，查看2D/3D安装位置、原条余料及安装报告。工程数据在浏览器计算；真实材料模板须核对确认。','切断回数と材料消費を比較し、2D/3D の取付位置、元材・余材、取付レポートを確認できます。端末内で計算し、実際の材料テンプレートの確認が必要です。','Compare minimum cutting and minimum material, inspect 2D/3D placement, track reusable source strips and export installation reports. Calculations stay in your browser; actual templates must be verified.'],
  meta:['Lam Panel 工具中心：图像预处理、Studio V5、GDS Viewer 与 Plug 排布优化。','Lam Panel ツール一覧：画像前処理、Studio V5、GDS Viewer、プラグ配置最適化。','Lam Panel tools: Image Preprocessor, Studio V5, GDS Viewer and Panel Plug Layout Optimizer.']
};
const hubDefaultKey='lam-panel-language.defaultVersion';
const hubDefaultVersion='english-primary-v2';
let hubLocale='en';
try{
  if(localStorage.getItem(hubDefaultKey)===hubDefaultVersion){const saved=localStorage.getItem('lam-panel-language');if(['en','ja','zh'].includes(saved))hubLocale=saved}
  else{localStorage.setItem('lam-panel-language','en');localStorage.setItem(hubDefaultKey,hubDefaultVersion)}
}catch(_){/* English remains available when preference storage is blocked. */}
const hubText=key=>hubMessages[key]?.[{zh:0,ja:1,en:2}[hubLocale]]??key;
function createCards(){
  for(const tool of window.PANEL_TOOLS){
    const card=document.createElement('article');card.className='card';card.dataset.tool=tool.id;
    const icon=document.createElement('div');icon.className='icon';icon.textContent=tool.icon;card.append(icon);
    const version=document.createElement('span');version.className='status';version.dataset.i18n='version-'+tool.id;card.append(version);
    const title=document.createElement('h2');title.textContent=tool.name;card.append(title);
    const description=document.createElement('p');description.dataset.i18n='description-'+tool.id;card.append(description);
    const actions=document.createElement('div');actions.className='actions';
    const online=document.createElement('a');online.className='button primary';online.dataset.i18n=tool.id==='preprocessor'?'onlineV29':tool.available?'online':'instructions';online.href=tool.url;actions.append(online);if(tool.id==='preprocessor'){for(const [label,url]of[['V2.9','tools/preprocessor-v29/'],['V2.8','tools/preprocessor-v28/']]){const old29=document.createElement('a');old29.className='button';old29.textContent=label;old29.href=url;actions.append(old29)}}if(tool.id==='preprocessor'){for(const [label,url]of[['V2.9','tools/preprocessor-v29/'],['V2.8','tools/preprocessor-v28/']]){const old29=document.createElement('a');old29.className='button';old29.textContent=label;old29.href=url;actions.append(old29)}}if(tool.id==='preprocessor'){for(const [label,url]of[['V2.9','tools/preprocessor-v29/'],['V2.8','tools/preprocessor-v28/']]){const old29=document.createElement('a');old29.className='button';old29.textContent=label;old29.href=url;actions.append(old29)}}if(tool.id==='preprocessor'){const old=document.createElement('a');old.className='button';old.dataset.i18n='legacy26';old.href='tools/preprocessor/';actions.append(old)}
    if(tool.download){const download=document.createElement('a');download.className='button';download.dataset.i18n='download';download.href=tool.download.startsWith('https://')||tool.download.startsWith('tools/')?tool.download:'downloads/'+tool.download;download.download=tool.download;actions.append(download)}
    if(tool.guide){const guide=document.createElement('a');guide.className='button';guide.dataset.i18n='instructions';guide.href=tool.guide;actions.append(guide)}
    if(tool.id==='preprocessor'){const guide=document.createElement('a');guide.className='button';guide.dataset.i18n='calculationGuide';guide.href='tools/preprocessor/calculation.html';actions.append(guide)}
    card.append(actions);document.getElementById('tools').append(card);
  }
}
function renderHub(){
  document.documentElement.lang={zh:'zh-CN',ja:'ja',en:'en'}[hubLocale];
  document.querySelectorAll('[data-i18n]').forEach(element=>element.textContent=hubText(element.dataset.i18n));
  document.querySelectorAll('[data-i18n-aria]').forEach(element=>element.setAttribute('aria-label',hubText(element.dataset.i18nAria)));
  document.querySelector('meta[name="description"]').content=hubText('meta');
  const select=document.getElementById('hub-language');select.value=hubLocale;select.setAttribute('aria-label',hubText('language'));
}
createCards();renderHub();
document.getElementById('hub-language').onchange=event=>{
  if(!['zh','ja','en'].includes(event.target.value))return;
  hubLocale=event.target.value;
  try{localStorage.setItem('lam-panel-language',hubLocale);localStorage.setItem(hubDefaultKey,hubDefaultVersion);localStorage.setItem('panelLite.interfaceLanguage',{zh:'zh-CN',ja:'ja',en:'en'}[hubLocale]);localStorage.setItem('panelLite.interfaceLanguage.defaultVersion','english-primary-v1');localStorage.setItem('panel-studio-language',hubLocale);localStorage.setItem('panel-studio-language.defaultVersion','english-primary-v2')}catch(_){}
  renderHub();
};

