'use strict';
const $=id=>document.getElementById(id);
const words={
local:['照片仅在本机处理','Photos stay on your device','画像は端末内で処理'],
restore:['读取记录','Restore session','結果を読込'],
heading:['印记图像检验','Inspect imprint images','印影画像の検査'],
intro:['导入照片，点选四角，一次生成波形、检测图和信赖度报告。','Open a photo, select four corners, and generate all three outputs.','画像を開き、四隅を選択すると、波形・検査画像・信頼性レポートを生成します。'],
beta:['实际照片验证阶段','Real-photo validation phase','実画像で検証中'],
uploadStep:['导入图片','Open photo','画像を開く'],regionStep:['选择四角范围','Select four corners','四隅を選択'],resultStep:['获取三份结果','Get three outputs','3つの結果'],
sourceTitle:['图片与检测范围','Photo & inspection region','画像と検査範囲'],change:['更换图片','Change photo','画像を変更'],
openPhoto:['选择一张照片','Choose a photo','画像を選択'],dropHint:['或将照片拖到此处','or drop a photo here','またはドラッグして追加'],
cornerTitle:['依次点选四角','Select four corners in order','四隅を順に選択'],
cornerHint:['左上 → 右上 → 右下 → 左下。已选 {n}/4，选完可拖动微调。','Top left → top right → bottom right → bottom left. {n}/4 selected; drag to refine.','左上 → 右上 → 右下 → 左下。{n}/4 選択済。ドラッグで調整できます。'],
cornerDone:['四角已选好。点击图片上方“确认范围并分析”继续。','Four corners selected. Use Confirm region & analyze above the image.','四隅を選択しました。画像上部の「範囲を確定して解析」で続行します。'],
cornerSequence:['左上 → 右上 → 右下 → 左下','Top left → top right → bottom right → bottom left','左上 → 右上 → 右下 → 左下'],
topLeft:['1 左上 ↖','1 Top left','1 左上 ↖'],topRight:['2 右上 ↗','2 Top right','2 右上 ↗'],bottomRight:['3 右下 ↘','3 Bottom right','3 右下 ↘'],bottomLeft:['4 左下 ↙','4 Bottom left','4 左下 ↙'],
regionReady:['范围已就绪','Region ready','範囲の準備完了'],regionNeedsSetup:['范围已选好，请先校准间距或调整四角','Region selected; calibrate spacing or adjust corners','範囲を選択済みです。間隔の校正または四隅の調整が必要です'],
calibrateNext:['放大并量取胞心间距','Zoom in & measure spacing','拡大して胞心間隔を測定'],
hdTitle:['高清透视校正图','Full-resolution rectified image','高解像度の透視補正画像'],hdPreview:['查看高清校正图','View full resolution','高解像度で確認'],saveHD:['保存高清校正图 ↓','Save full-resolution PNG ↓','高解像度PNGを保存 ↓'],
hdGenerating:['正在生成原图尺度的高清校正图','Generating a source-scale rectified image','元画像の縮尺で高解像度画像を生成中'],
hdNote:['高清校正图 {w} × {h} px；检测使用单独的标定尺度，标记映射回高清图。','Full-resolution image: {w} × {h} px. Detection uses a separate calibrated scale; markers map back to the full-resolution image.','高解像度画像は{w} × {h} pxです。検査は別の校正済み縮尺で行い、結果を高解像度画像に重ねます。'],
hdLimit:['此透视范围超过浏览器的 3200 万像素图像容量，请调整四角比例。','This perspective region exceeds the browser image budget of 32 MP. Adjust the corner geometry.','透視範囲がブラウザーの3200万画素の画像容量を超えています。四隅の配置を調整してください。'],
imported:['使用已导入的透视校准。重选四角可重新设置范围。','Using imported calibration. Reselect corners to change the region.','読込済みの透視校正を使用中。四隅を再選択して範囲を変更できます。'],
measureHint:['依次点击两个相邻胞心，测量中心间距。','Click two adjacent cell centers to measure their spacing.','隣接する胞心を2点クリックして間隔を測定します。'],
redraw:['重选四角','Reselect corners','四隅を再選択'],full:['使用全图','Use full image','画像全体'],
pitch:['相邻胞心间距','Adjacent cell spacing','隣接胞心の間隔'],measure:['在图上量取','Measure','画像で測定'],
pitchHint:['默认沿用 23.56 px 标定。拍摄尺度不同，请量取胞心间距；这不是印记直径。','Default calibration: 23.56 px. Measure adjacent centers when photo scale differs; this is not the mark diameter.','既定の校正値は23.56 pxです。撮影倍率が異なる場合は胞心間隔を測定してください。直径ではありません。'],
advanced:['透视与校准设置','Perspective & calibration','透視と校正の設定'],aspect:['校正后比例','Rectified aspect','補正後の比率'],keepAspect:['保持宽高比','Keep aspect','比率を保持'],square:['正方形','Square','正方形'],
loadSetup:['读取校准','Load setup','校正を読込'],saveSetup:['保存校准','Save setup','校正を保存'],
run:['确认范围并分析','Confirm region & analyze','範囲を確定して解析'],
canvasTitle:['原图 · 四角范围选择','Source · four-corner selection','元画像 · 四隅を選択'],
empty:['从一张照片开始','Start with a photo','画像を開いて開始'],emptyHint:['四角选区会自动进行透视校正','The four-corner region is perspective-corrected automatically','四隅で指定した範囲を自動的に透視補正します'],
canvasHelp:['单击选角 · 拖动平移 · 滚轮缩放','Click to select · drag to pan · scroll to zoom','クリックで選択 · ドラッグで移動 · ホイールで拡大'],
undoCorner:['撤回一点','Undo point','1点戻す'],cancel:['取消分析','Cancel','中止'],
outputs:['分析输出','ANALYSIS OUTPUTS','解析結果'],resultTitle:['三份结果，一处查看','Three outputs, one workspace','3つの結果をまとめて確認'],
saveSession:['保存本地记录','Save session','結果を端末に保存'],editRegion:['返回调整范围','Edit region','範囲を調整'],
waveTitle:['FFT 波形图','FFT waveform','FFT 波形'],savePNG:['保存 PNG ↓','Save PNG ↓','PNGを保存 ↓'],
waveNote:['全局二维 FFT 滤波后的空间波形','Spatial waveform after global 2D FFT filtering','全体2次元FFTで処理した空間波形'],
waveView:['滤波波形','Filtered wave','処理後の波形'],peakView:['增强峰值','Enhanced peaks','強調ピーク'],planeView:['透视校正图','Rectified image','透視補正画像'],
waiting:['等待分析','Waiting for analysis','解析待ち'],enlarge:['点击放大 · 支持缩放与平移','Click to enlarge · zoom and pan','クリックで拡大 · ズームと移動に対応'],
defectTitle:['蜂窝拓扑与缺陷图','Honeycomb topology & defects','ハニカム構造と欠陥'],outlines:['实测边缘','Measured edges','実測輪郭'],
topologyLayer:['蜂窝拓扑','Topology','ハニカム構造'],cellCenters:['胞心','Cell centers','胞心'],showFlags:['缺陷标记','Defect flags','欠陥マーク'],pendingTopology:['照片未确认网格','Unconfirmed grid','画像で未確認の格子'],
grayPhoto:['灰度照片','Grayscale photo','グレー画像'],colorPhoto:['彩色照片','Color photo','カラー画像'],
topologyPass1:['累计至第一轮','Through pass 1','第1段階まで'],topologyPass2:['累计至第二轮','Through pass 2','第2段階まで'],topologyPass3:['累计至第三轮','Through pass 3','第3段階まで'],topologyPass4:['累计至第四轮','Through pass 4','第4段階まで'],
topologyStage1:['1 · 全局','1 · Global','1 · 全体'],topologyStage2:['2 · 连片','2 · Clusters','2 · 連続'],topologyStage3:['3 · 共边','3 · Shared edges','3 · 共有辺'],topologyStage4:['4 · 反向','4 · Local FFT','4 · 局所FFT'],
centerKey:['胞心 · 红点','Cell centers · red dots','胞心 · 赤い点'],centerKeyPure:['胞心','Cell centers','胞心'],unresolvedKey:['红虚线 · 理论预测，照片未确认','Red dashed · predicted, unconfirmed','赤い破線 · 予測位置、画像で未確認'],supportedKey:['已支持网格','Supported grid','支持された格子'],
topologyNote:['红色虚线是理论预测，表示照片中尚未确认；不等同于已确认缺失。点击图像可放大。','Red dashed cells are theoretical predictions unconfirmed in the photo, not confirmed missing marks. Click to inspect.','赤い破線は理論上の予測位置で、画像では未確認です。欠落の確定を意味しません。クリックで拡大できます。'],
topologyStatus:['{n} 个 Jet 评价位点 · 胞心支持 {supported}/{cells}','{n} Jet sites · supported cells {supported}/{cells}','Jet評価点 {n} · 支持された胞心 {supported}/{cells}'],
responseTitle:['峰值与陡坡响应图','Peak & slope response','ピーク・勾配応答'],responseNote:['颜色表示响应强弱，不代表缺陷概率。点选 A、B 位置可比较局部三维数据。','Color represents response strength, not defect probability. Pick A and B to compare local 3D data.','色は応答の強さで、欠陥確率ではありません。A・Bを選択して局所3Dデータを比較できます。'],
pureTitle:['纯拓扑与缺陷图','Topology & defects only','構造と欠陥のみ'],pureNote:['深色底图，仅显示网格、胞心与缺陷标记。','Dark background with the mesh, centers and defect flags.','暗い背景に格子・胞心・欠陥マークを表示します。'],
weak:['弱响应','Low response','弱い応答'],strong:['强响应','High response','強い応答'],
enlargeShort:['放大','Enlarge','拡大'],
surfaceTitle:['局部三维波形与峰值','Local 3D waveform & response','局所3D波形・応答'],refreshSurfaces:['生成 / 刷新三维图','Generate / refresh 3D','3Dを生成・更新'],
surfaceNote:['左列为真实滤波波形数值，右列为峰值响应；A、B 共用全图最大峰值归一化。坐标采用分析像素。可拖动旋转、滚轮缩放。','Left: numerical filtered waveform. Right: response normalized by the same full-image maximum for A and B. Coordinates are analysis pixels. Drag to rotate; scroll to zoom.','左は実際の処理後波形、右は全画像の共通最大値で正規化した応答です。座標は解析画素です。ドラッグで回転、ホイールで拡大できます。'],
surfaceIdle:['FFT 完成后可生成局部三维图；旧记录会按需重算 FFT 数值，不重新判定缺陷。','After FFT, generate local surfaces. Legacy sessions recompute FFT values on demand without reclassifying defects.','FFT完了後に局所3D図を生成できます。旧記録では必要に応じてFFT数値のみ再計算し、欠陥は再判定しません。'],
surfaceLoading:['正在读取真实局部波形数值…','Reading numerical waveform samples…','実際の局所波形データを読込中…'],surfaceRecompute:['正在重算 FFT 数值，已有缺陷判定保持不变…','Recomputing FFT values; existing defect decisions are preserved…','FFT数値を再計算中です。既存の欠陥判定は保持します…'],
surfaceReady:['局部三维图已生成 · 每点最多 81×81 个真实样本','Local surfaces ready · up to 81×81 real samples per point','局所3D図を生成しました · 各点最大81×81の実サンプル'],surfaceError:['三维数据暂不可用：','3D data unavailable: ','3Dデータを利用できません：'],
waveSurface:['滤波波形 / 相对灰度','Filtered wave / relative grayscale','処理後波形 / 相対輝度'],peakSurface:['峰值与陡坡 / 归一化响应','Peak & slope / normalized response','ピーク・勾配 / 正規化応答'],sampleHint:['点击响应图设置 {point} 点','Click the response map to set point {point}','応答画像をクリックして{point}点を指定'],
noTopology:['无法建立可靠的整体定位，不能生成预测网格。','No reliable global localization; a predicted mesh cannot be generated.','全体の位置を信頼して推定できないため、予測格子を生成できません。'],
reportTitle:['信赖度报告','Reliability report','信頼性レポート'],saveReport:['保存报告 ↓','Save report ↓','レポートを保存 ↓'],
reportIntro:['报告展示本次检测的证据、支持程度和待复核项。信赖度依据现有判定门槛，不等同于已验证的准确率。','This report summarizes evidence, support and review items using existing gates. It does not claim a validated accuracy.','既存の判定条件に基づき、根拠・支持状況・要確認項目を示します。検証済みの正解率ではありません。'],
reportWaiting:['分析完成后，自动生成定位支持、轮廓质量和异常复核报告。','Evidence and review statistics will appear after analysis.','解析完了後、位置支持・輪郭品質・異常確認の統計を生成します。'],
auditTitle:['异常与复核明细','Findings & review','異常・確認の詳細'],flags:['疑似异常','Flagged sites','異常候補'],review:['待复核','Needs review','要確認'],all:['全部位点','All sites','全点'],
state:['判定','State','判定'],radius:['半径 px','Radius px','半径 px'],arc:['轮廓覆盖','Arc coverage','輪郭被覆率'],gates:['质量门槛','Quality gates','品質条件'],coordinates:['校正图坐标','Rectified coordinates','補正後の座標'],
previous:['上一页','Previous','前へ'],next:['下一页','Next','次へ'],footer:['本机计算 · 所有异常须人工复核 · 算法与阈值保持冻结','Local processing · Verify all flags manually · Frozen algorithms and thresholds','端末内で処理 · 異常は目視確認が必要 · アルゴリズムと閾値は固定'],
zoomHint:['滚轮缩放 · 拖动平移 · 单击查看位点','Scroll to zoom · drag to pan · click a site','ホイールで拡大 · ドラッグで移動 · 点をクリックして確認'],close:['关闭','Close','閉じる'],
usual:['常规','Usual','通常'],shape:['疑似变形','Shape flag','変形候補'],large:['疑似偏大','Large flag','過大候補'],small:['疑似偏小','Small flag','過小候補'],missing:['疑似缺失','Missing flag','欠落候補'],
na:['不可测','N/A','測定不可'],none:['当前筛选无记录','No matching sites','該当する記録はありません'],
geometry:['拓扑支撑','Topology support','位相的な支持'],arcGate:['有效轮廓弧','Usable arcs','有効な輪郭弧'],peak:['峰值强度','Peak strength','ピーク強度'],slope:['边缘斜率','Edge slope','輪郭の勾配'],offset:['圆心偏移','Center offset','中心のずれ'],context:['邻域证据','Local context','近傍の根拠'],
total:['Jet 评价位点','Jet evaluation sites','Jet評価点'],flagTotal:['疑似异常位点','Flagged sites','異常候補数'],qualityTotal:['全部质量门槛通过','All quality gates passed','全品質条件を通過'],arcMedian:['径向覆盖中位数','Median arc coverage','輪郭被覆率の中央値'],
predictionNote:['包含理论预测位置，不能等同于实测印记数','Includes predicted positions, not a measured-mark count','予測位置を含み、実測印影数とは異なります'],
reviewCount:['另有 {n} 个待复核','{n} additional sites need review','ほかに{n}点が要確認'],
outOf:['{n} / {total} 个位点','{n} / {total} sites','{n} / {total} 点'],
gateTitle:['六项既有质量门槛','Six existing quality gates','既存の6つの品質条件'],
stageTitle:['四轮定位累计支持','Cumulative support across four passes','4段階の累積位置支持'],
pass1:['第一轮 · 全局定位','Pass 1 · Global','第1段階 · 全体'],pass2:['第二轮 · 连续区域','Pass 2 · Clusters','第2段階 · 連続領域'],pass3:['第三轮 · 共边审核','Pass 3 · Shared edges','第3段階 · 共有辺'],pass4:['第四轮 · 反向拟合','Pass 4 · Local FFT','第4段階 · 逆方向の推定'],
methodNote:['项目真实照片基准为 2672 个 Jet。当前图片和选区未与私有人工作业标注匹配，因此不计算准确率、召回率或误检率。疑似缺失使用独立缺失判定；其轮廓质量门槛可能不通过，须结合明细复核。','The project real-photo reference is 2,672 Jets. This photo and region have not been matched to private ground truth; accuracy, recall and false-positive rates are not computed. Missing flags use a separate rule and may fail contour-quality gates; review their evidence.','実画像の基準はJet 2,672個です。本画像・範囲は非公開の正解データと対応付けていないため、正解率・再現率・誤検出率は算出しません。欠落候補は別の条件で判定され、輪郭品質条件を満たさない場合があります。'],
gateNote:['以下为通过数 / 全部评价位点；未增加或调整算法阈值。','Passed / all evaluation sites; no algorithm thresholds were added or changed.','通過数 / 全評価点。アルゴリズムの閾値は追加・変更していません。'],
noResult:['尚无可保存结果','No results available','保存できる結果がありません'],
openFirst:['请先导入照片','Open a photo first','先に画像を開いてください'],
selectFour:['请在原图上依次点选四角','Select four corners on the source photo','元画像の四隅を順に選択してください'],
invalidCorners:['四角须按左上、右上、右下、左下顺序形成凸四边形，请重选或拖动调整。','Select a convex region in order: top left, top right, bottom right, bottom left.','左上・右上・右下・左下の順で凸四角形を選択してください。'],
invalidPitch:['胞心间距须不小于 4 px','Cell spacing must be at least 4 px','胞心間隔は4 px以上必要です'],
roiLimit:['当前分析网格为 {w} × {h} px，超出扩容后的范围（单边 96–8192、总量 3200 万像素）。请核对胞心间距或调整范围；高清校正图仍可独立保存。','Analysis grid: {w} × {h} px, exceeding the expanded limits (96–8192 per side, 32 MP total). Verify cell spacing or adjust the region; the full-resolution image can still be saved.','解析格子は{w} × {h} pxで、拡張後の上限（各辺96–8192、合計3200万画素）を超えています。胞心間隔や範囲を確認してください。高解像度画像は別途保存できます。'],
capacity:['分析容量：单边 8192 px · 总量 3200 万像素','Analysis capacity: 8192 px per side · 32 MP total','解析容量：各辺8192 px · 合計3200万画素'],
readySize:['分析网格 {w} × {h} px · 高清校正图另行保留原图尺度','Analysis grid {w} × {h} px · full-resolution rectification retains the source scale','解析格子 {w} × {h} px · 高解像度の補正画像は元の縮尺を保持'],
invalidSetup:['校准与图片不匹配，或变换无效','Setup does not match this image or has an invalid transform','画像に校正が一致しないか、変換が無効です'],
imageType:['请选择 JPEG 或 PNG 图片','Choose a JPEG or PNG photo','JPEGまたはPNGを選択してください'],
imageLarge:['图片超过 3200 万像素，请缩小原图','Image exceeds 32 MP; resize the source photo','画像が3200万画素を超えています。縮小してください'],
init:['正在准备本机分析引擎','Preparing the local analysis engine','端末内の解析エンジンを準備中'],
loadingNote:['首次使用需要加载本机计算资源，照片不会上传。','First use loads computation resources. Your photo is not uploaded.','初回は計算用リソースを読み込みます。画像は送信されません。'],
rectify:['透视校正','Perspective correction','透視補正'],fft:['FFT 滤波与增强','FFT filtering & enhancement','FFT処理と強調'],lattice:['全局蜂窝定位','Global honeycomb localization','全体のハニカム位置推定'],topology:['连续区域与共边审核','Cluster & shared-edge review','連続領域と共有辺の確認'],reverse:['独立反向拟合','Independent local fitting','独立した逆方向の推定'],contours:['Jet 轮廓与缺陷评价','Jet contours & defect evaluation','Jet輪郭と欠陥の評価'],
computingNote:['FFT 图先行生成；检测图和报告会在审核完成后出现。','The FFT image appears first; the map and report follow the completed audits.','FFT画像を先に生成し、確認処理の完了後に検査画像とレポートを表示します。'],
cancelled:['分析已取消。已完成的 FFT 图仍可保存；检测和报告尚未完成。','Analysis cancelled. Completed FFT images remain available; inspection and report are incomplete.','解析を中止しました。生成済みのFFT画像は保存できます。検査とレポートは未完了です。'],
gridError:['蜂窝定位证据不足。请核对胞心间距、四角顺序，或缩小到较清晰区域后重试。','Insufficient honeycomb evidence. Verify spacing and corner order, or retry a clearer, smaller region.','ハニカム位置の根拠が不足しています。間隔・四隅の順序を確認するか、鮮明な小さい領域で再試行してください。'],
failed:['检测未完成','Inspection incomplete','検査未完了'],partial:['FFT 图已保留；未完成的检测不生成信赖度结论。','FFT images are retained. Incomplete inspection has no reliability conclusion.','FFT画像は保持します。検査未完了のため信頼性の結論は生成しません。'],
done:['检测已完成 · {n} 个评价位点','Inspection complete · {n} evaluation sites','検査完了 · {n} 評価点'],
sessionError:['记录格式不完整或数据不匹配','Session is incomplete or inconsistent','結果データが不完全か不整合です'],
restored:['已恢复本地记录','Local session restored','端末内の記録を復元しました'],
passed:['通过','Passed','通過'],failedGates:['未通过','Not passed','未通過'],
sourceCoords:['原图坐标','Source coordinates','元画像の座標'],relativePeak:['相对峰值','Relative peak','相対ピーク'],relativeSlope:['相对斜率','Relative slope','相対勾配'],
reportFile:['来源','Source','画像'],reportDate:['分析时间','Analyzed','解析日時'],
emptyReport:['尚未生成完整检测结果。不能据此判断照片中没有缺陷。','Inspection is incomplete. This does not indicate an absence of defects.','検査は未完了です。欠陥がないことを意味しません。'],
page:['第 {page}/{pages} 页 · {n} 条记录','Page {page}/{pages} · {n} records','{page}/{pages} ページ · {n} 件'],
setupLoaded:['已使用导入校准','Imported calibration active','読込済みの校正を使用中']
};
let language='zh';
function t(k,args={}){let s=words[k]?.[{zh:0,en:1,ja:2}[language]]??k;for(const [a,b] of Object.entries(args))s=s.replaceAll('{'+a+'}',String(b));return s}
const states=['usual','shape','large','small','missing','review'];
const colors={usual:'#35c7a2',shape:'#e868ad',large:'#f6be4f',small:'#b092f1',missing:'#f06464',review:'#7eaeeb'};
const topologyColors=['#788491','#69b9ff','#ffd35a','#dc9ee8','#59d8bd'];
const gateNames={geometry:'geometry',arc:'arcGate',peak:'peak',slope:'slope',offset:'offset',context:'context'};
let source=null,photo=null,photoName='',corners=[],imported=null,measurePoints=null,result=null,records=[],images={},urls={},busy=false,worker=null,token=0,timer=null,started=0,analysisTime='',selected=-1,page=0,currentStep=-1;
let sourceCamera={s:1,x:0,y:0},sourceDrag=null,zoomCamera={s:1,x:0,y:0},zoomDrag=null,zoomKind='wave',hdConfig=null,topologyGraph=null;
let surfaceData=null,surfaceView=null,surfaceLoading=false,surfaceRequestId=0,diagnosticReady=false,samplePoints=null,pickSample=0,surfaceErrorText='',surfaceModule=null;
const sourceCanvas=$('sourceCanvas'),sourceContext=sourceCanvas.getContext('2d');
const message=(text='')=>{$('message').textContent=text;$('message').hidden=!text};
const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
function clockwiseCorners(points){
 const center=points.reduce((a,p)=>[a[0]+p[0]/4,a[1]+p[1]/4],[0,0]);
 const sorted=points.slice().sort((a,b)=>Math.atan2(a[1]-center[1],a[0]-center[0])-Math.atan2(b[1]-center[1],b[0]-center[0]));
 const start=sorted.reduce((best,p,i)=>p[0]+p[1]<sorted[best][0]+sorted[best][1]?i:best,0);
 return [...sorted.slice(start),...sorted.slice(0,start)];
}
const finite=v=>String(v??'').trim()!==''&&Number.isFinite(Number(v));
const radius=v=>finite(v)?Number(v).toFixed(2):t('na');
const percentage=(n,d)=>d?(100*n/d).toFixed(1)+'%':'—';
const escapeHTML=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function localize(){
 document.documentElement.lang={zh:'zh-CN',en:'en',ja:'ja'}[language];
 document.querySelectorAll('[data-t]').forEach(n=>n.textContent=t(n.dataset.t));
 updateControls();renderOutputs();drawSource();if(result){renderReport();renderAudit()}renderSurfaces();
}
function validateConfig(c,image=source){
 if(!image||c?.version!==1||String(c.size)!==[image.width,image.height].join()||c.matrix?.length!==3||!c.matrix.every(r=>Array.isArray(r)&&r.length===3&&r.every(Number.isFinite))||c.out?.length!==2||!c.out.every(n=>Number.isInteger(n)&&n>=96&&n<=8192&&n%2===0)||c.out[0]*c.out[1]>32000000)throw Error(t('invalidSetup'));
 let [[a,b,d],[e,f,g],[i,j,k]]=c.matrix;
 if(Math.abs(a*(f*k-g*j)-b*(e*k-g*i)+d*(e*j-f*i))<1e-10||!Array.isArray(c.limits||[])||(c.limits||[]).some(v=>!Array.isArray(v)||v.length!==3||!v.every(Number.isFinite)))throw Error(t('invalidSetup'));
 return c;
}
function config(){
 if(!source)throw Error(t('openFirst'));
 if(imported)return validateConfig(imported);
 if(corners.length!==4)throw Error(t('selectFour'));
 let [[x,y],[a,b],[c,d],[e,f]]=corners;
 for(let n=0;n<4;n++){let [u,v]=corners[n],[l,m]=corners[(n+1)%4],[r,s]=corners[(n+2)%4];if((l-u)*(s-m)-(m-v)*(r-l)<=1)throw Error(t('invalidCorners'))}
 let i=a-c,j=e-c,k=b-d,l=f-d,p=x-a+c-e,q=y-b+d-f;
 let g=(p*l-q*j)/(i*l-j*k),h=(q*i-p*k)/(i*l-j*k);
 let w=(distance(corners[0],corners[1])+distance(corners[3],corners[2]))/2+1,H=(distance(corners[0],corners[3])+distance(corners[1],corners[2]))/2+1;
 if($('aspect').value==='square')w=H=(w+H)/2;
 let pitch=Number($('pitch').value);
 if(!Number.isFinite(pitch)||pitch<4)throw Object.assign(Error(t('invalidPitch')),{code:'PITCH'});
 let width=Math.round(w*23.56/pitch/2)*2,height=Math.round(H*23.56/pitch/2)*2;
 if(Math.min(width,height)<96||Math.max(width,height)>8192||width*height>32000000)throw Object.assign(Error(t('roiLimit',{w:width,h:height})),{code:'ROI_SIZE'});
 let matrix=[[a-x+g*a,e-x+h*e,x],[b-y+g*b,f-y+h*f,y],[g,h,1]].map(([u,v,t])=>[u/(width-1),v/(height-1),t]);
 return validateConfig({version:1,size:[source.width,source.height],out:[width,height],matrix});
}
function updateControls(){
 $('empty').hidden=!!source;$('fileName').textContent=photoName;
 $('cornerHint').textContent=t(measurePoints?'measureHint':imported?'imported':corners.length===4?'cornerDone':'cornerHint',{n:corners.length});
 $('canvasHelp').textContent=t(measurePoints?'measureHint':'canvasHelp');
 $('sourceDimensions').textContent=source?source.width+' × '+source.height+' px':t('canvasTitle');
 for(const id of ['photo','change','redraw','full','measure','pitch','aspect','setupFile','loadSetup','sessionFile','restore','undoCorner'])$(id).disabled=busy||(!source&&!['photo','change','sessionFile','restore'].includes(id));
 $('aspect').disabled=busy||!!imported;$('pitch').disabled=busy||!!imported;$('measure').disabled=busy||!source||!!imported;
 $('saveSetup').disabled=busy||!source;
 let ready=false,error='',needsCalibration=false;
 const hasRegion=!!source&&(corners.length===4||!!imported);
 try{let c=config();$('sizeHint').textContent=t('readySize',{w:c.out[0],h:c.out[1]});ready=true}catch(e){error=e.message;needsCalibration=['ROI_SIZE','PITCH'].includes(e.code);$('sizeHint').textContent=hasRegion?error:''}
 $('run').disabled=$('confirmRegion').disabled=busy||!hasRegion||measurePoints!==null;
 $('selectionNotice').hidden=!hasRegion;
 $('selectionNotice').classList.toggle('needs-setup',!ready&&!measurePoints);
 $('regionStatus').textContent=t(measurePoints?'measureHint':ready?'regionReady':'regionNeedsSetup');
 $('regionReason').textContent=measurePoints?'':error||(images.hd?t('hdNote',{w:images.hd.width,h:images.hd.height}):t('cornerDone'));
 $('calibrateRegion').hidden=!needsCalibration||busy||!!measurePoints;
 $('hdActions').hidden=!images.hd;
 $('hdDimensions').textContent=images.hd?images.hd.width+' × '+images.hd.height+' px':'';
 $('downloadHDResults').disabled=!images.hd;
 document.querySelectorAll('.corner-order span').forEach((n,i)=>n.classList.toggle('current',!imported&&!measurePoints&&corners.length<4&&i===corners.length));
 $('undoCorner').disabled=busy||!corners.length;
 $('step1').className=source?'done':'active';$('step2').className=source?(result?'done':'active'):'';$('step3').className=result?'active':'';
 $('saveSession').disabled=!result||busy;
 $('setupInfo').textContent=imported?t('setupLoaded'):'';
 updateDiagnosticControls();
}
function clearResults(preserveHD=false){
 result=null;records=[];selected=-1;page=0;analysisTime='';topologyGraph=null;
 surfaceRequestId++;surfaceLoading=false;surfaceData=null;diagnosticReady=false;samplePoints=null;surfaceErrorText='';surfaceView?.dispose();surfaceView=null;responseCache=null;zoomResponseCanvas=null;$('surfaceHost').replaceChildren();
 const hd=preserveHD?images.hd:null,hdURL=preserveHD?urls.hd:null;
 for(const [name,im] of Object.entries(images))if(name!=='hd'||!preserveHD)im?.close?.();images=hd?{hd}:{};if(!hd)hdConfig=null;
 for(const [name,u] of Object.entries(urls))if(name!=='hd'||!preserveHD)URL.revokeObjectURL(u);urls=hdURL?{hd:hdURL}:{};
 $('results').hidden=true;$('auditCard').hidden=true;$('sourcePanel').classList.remove('compact');$('siteDetail').hidden=true;
 $('waveImage').hidden=true;$('defectCanvas').hidden=true;$('waveEmpty').hidden=false;$('defectEmpty').hidden=false;
 $('downloadWave').disabled=$('downloadDefects').disabled=$('downloadReport').disabled=true;
 $('reportContent').replaceChildren();let p=document.createElement('p');p.className='muted';p.textContent=t('reportWaiting');$('reportContent').append(p);
 message();updateControls();
 renderSurfaces();
}
async function openPhoto(file){
 if(!file||busy)return;const id=++token;let bitmap;
 try{
  if(!['image/jpeg','image/png'].includes(file.type))throw Error(t('imageType'));
  bitmap=await createImageBitmap(file,{colorSpaceConversion:'none'});
  if(id!==token){bitmap.close();return}
  if(bitmap.width*bitmap.height>32000000)throw Error(t('imageLarge'));
  const canvas=new OffscreenCanvas(bitmap.width,bitmap.height);canvas.getContext('2d').drawImage(bitmap,0,0);
  const converted=await canvas.convertToBlob();
  if(id!==token){bitmap.close();return}
  source?.close?.();source=bitmap;photo=converted;photoName=file.name;imported=null;corners=[];measurePoints=null;$('pitch').value=23.56;
  clearResults();requestAnimationFrame(()=>{resizeSource();fitSource()});
 }catch(e){bitmap?.close?.();message(e.message)}
}
function resizeSource(){
 const rect=$('sourceView').getBoundingClientRect(),oldWidth=sourceCanvas.width,oldHeight=sourceCanvas.height;
 sourceCanvas.width=Math.round(rect.width);sourceCanvas.height=Math.round(rect.height);
 if(source&&oldWidth&&oldHeight){sourceCamera.x+=(sourceCanvas.width-oldWidth)/2;sourceCamera.y+=(sourceCanvas.height-oldHeight)/2;drawSource()}else fitSource();
}
function fitSource(){if(source){sourceCamera.s=Math.min(sourceCanvas.width/source.width,sourceCanvas.height/source.height)*.91;sourceCamera.x=(sourceCanvas.width-source.width*sourceCamera.s)/2;sourceCamera.y=(sourceCanvas.height-source.height*sourceCamera.s)/2}drawSource()}
function drawSource(){
 const c=sourceContext,{s,x,y}=sourceCamera;c.setTransform(1,0,0,1,0,0);c.clearRect(0,0,sourceCanvas.width,sourceCanvas.height);if(!source)return;
 c.save();c.setTransform(s,0,0,s,x,y);c.drawImage(source,0,0);
 let points=corners;
 if(imported){let m=imported.matrix;points=[[0,0],[imported.out[0]-1,0],[imported.out[0]-1,imported.out[1]-1],[0,imported.out[1]-1]].map(([a,b])=>{let z=m[2][0]*a+m[2][1]*b+m[2][2];return m.slice(0,2).map(r=>(r[0]*a+r[1]*b+r[2])/z)})}
 if(points.length===4){c.beginPath();c.rect(0,0,source.width,source.height);points.forEach((p,i)=>i?c.lineTo(...p):c.moveTo(...p));c.closePath();c.fillStyle='#071c3270';c.fill('evenodd')}
 if(points.length){c.beginPath();points.forEach((p,i)=>i?c.lineTo(...p):c.moveTo(...p));if(points.length===4)c.closePath();c.lineWidth=2/s;c.strokeStyle='#54f1d2';c.stroke();points.forEach(([a,b],i)=>{c.beginPath();c.arc(a,b,10/s,0,Math.PI*2);c.fillStyle='#087f75';c.fill();c.strokeStyle='white';c.lineWidth=1.5/s;c.stroke();c.fillStyle='white';c.font='600 '+11/s+'px system-ui';c.textAlign='center';c.textBaseline='middle';c.fillText(String(i+1),a,b)})}
 measurePoints?.forEach(([a,b])=>{c.beginPath();c.arc(a,b,5/s,0,Math.PI*2);c.fillStyle='#ffcf60';c.fill()});c.restore();
}
function sourcePoint(e){const r=sourceCanvas.getBoundingClientRect();return [(e.clientX-r.left-sourceCamera.x)/sourceCamera.s,(e.clientY-r.top-sourceCamera.y)/sourceCamera.s]}
function zoom(camera,k,x,y){const scale=Math.max(.03,Math.min(50,camera.s*k));camera.x=x-(x-camera.x)*scale/camera.s;camera.y=y-(y-camera.y)*scale/camera.s;camera.s=scale}
sourceCanvas.oncontextmenu=e=>e.preventDefault();
sourceCanvas.onwheel=e=>{e.preventDefault();const r=sourceCanvas.getBoundingClientRect();zoom(sourceCamera,e.deltaY>0?.84:1.19,e.clientX-r.left,e.clientY-r.top);drawSource()};
sourceCanvas.onpointerdown=e=>{
 if(!source)return;sourceCanvas.setPointerCapture(e.pointerId);
 const p=sourcePoint(e),handle=!busy&&!imported&&!measurePoints&&e.button===0?corners.findIndex(q=>distance(q,p)*sourceCamera.s<16):-1;
 sourceDrag={x:e.clientX,y:e.clientY,ox:sourceCamera.x,oy:sourceCamera.y,handle,moved:false,button:e.button};
};
sourceCanvas.onpointermove=e=>{
 if(!sourceDrag)return;let d=sourceDrag;d.moved=d.moved||Math.hypot(e.clientX-d.x,e.clientY-d.y)>3;if(!d.moved)return;
 if(d.handle>=0){let p=sourcePoint(e);corners[d.handle]=p.map((v,k)=>Math.max(0,Math.min((k?source.height:source.width)-1,v)));if(result||images.plane)clearResults();updateControls()}
 else{sourceCamera.x=d.ox+e.clientX-d.x;sourceCamera.y=d.oy+e.clientY-d.y}drawSource();
};
sourceCanvas.onpointerup=e=>{
 const d=sourceDrag;sourceDrag=null;if(!d||busy||d.button!==0)return;
 if(d.moved){if(d.handle>=0&&corners.length===4){corners=clockwiseCorners(corners);updateControls();drawSource()}return}
 let p=sourcePoint(e);if(p[0]<0||p[1]<0||p[0]>source.width-1||p[1]>source.height-1)return;
 if(measurePoints){measurePoints.push(p);if(measurePoints.length===2){$('pitch').value=distance(...measurePoints).toFixed(3);measurePoints=null;clearResults(true);fitSource()}}
 else if(!imported&&corners.length<4){corners.push(p);if(corners.length===4)corners=clockwiseCorners(corners);updateControls()}drawSource();updateControls();
};
sourceCanvas.onpointercancel=()=>sourceDrag=null;

// Presentation-only rectification. Detection continues to use config() and the
// six unchanged Python sources at their original calibrated analysis scale.
function fullResolutionConfig(){
 if(!source)throw Error(t('openFirst'));
 if(imported){
  const c=validateConfig(imported),m=c.matrix;
  const pts=[[0,0],[c.out[0]-1,0],[c.out[0]-1,c.out[1]-1],[0,c.out[1]-1]].map(([x,y])=>{const z=m[2][0]*x+m[2][1]*y+m[2][2];return m.slice(0,2).map(r=>(r[0]*x+r[1]*y+r[2])/z)});
  const w=(distance(pts[0],pts[1])+distance(pts[3],pts[2]))/2+1,h=(distance(pts[0],pts[3])+distance(pts[1],pts[2]))/2+1,scale=Math.sqrt(w*h/(c.out[0]*c.out[1]));
  const width=Math.max(2,Math.round(c.out[0]*scale)),height=Math.max(2,Math.round(c.out[1]*scale));
  return checkDisplayConfig({...c,out:[width,height],matrix:m.map(r=>[r[0]*(c.out[0]-1)/(width-1),r[1]*(c.out[1]-1)/(height-1),r[2]])});
 }
 if(corners.length!==4)throw Error(t('selectFour'));
 for(let n=0;n<4;n++){let [u,v]=corners[n],[l,m]=corners[(n+1)%4],[r,s]=corners[(n+2)%4];if((l-u)*(s-m)-(m-v)*(r-l)<=1)throw Error(t('invalidCorners'))}
 const [[x,y],[a,b],[c,d],[e,f]]=corners,i=a-c,j=e-c,k=b-d,l=f-d,p=x-a+c-e,q=y-b+d-f,g=(p*l-q*j)/(i*l-j*k),h=(q*i-p*k)/(i*l-j*k);
 let w=(distance(corners[0],corners[1])+distance(corners[3],corners[2]))/2+1,H=(distance(corners[0],corners[3])+distance(corners[1],corners[2]))/2+1;
 if($('aspect').value==='square')w=H=(w+H)/2;
 const width=Math.max(2,Math.round(w)),height=Math.max(2,Math.round(H));
 return checkDisplayConfig({version:1,size:[source.width,source.height],out:[width,height],matrix:[[a-x+g*a,e-x+h*e,x],[b-y+g*b,f-y+h*f,y],[g,h,1]].map(([u,v,t])=>[u/(width-1),v/(height-1),t])});
}
function checkDisplayConfig(c,image=source){
 if(!image||String(c.size)!==[image.width,image.height].join()||!Array.isArray(c.out)||c.out.length!==2||!c.out.every(n=>Number.isInteger(n)&&n>=2)||c.out[0]*c.out[1]>32000000)throw Error(t('hdLimit'));
 if(!Array.isArray(c.matrix)||c.matrix.length!==3||!c.matrix.every(r=>Array.isArray(r)&&r.length===3&&r.every(Number.isFinite))||!Array.isArray(c.limits||[])||(c.limits||[]).some(v=>!Array.isArray(v)||v.length!==3||!v.every(Number.isFinite)))throw Error(t('invalidSetup'));
 return c;
}
async function gpuRectify(cfg){
 const [w,h]=cfg.out,canvas=new OffscreenCanvas(w,h),gl=canvas.getContext('webgl',{alpha:false,antialias:false,preserveDrawingBuffer:true});
 if(!gl)throw Error('WebGL unavailable');
 try{
  const limit=gl.getParameter(gl.MAX_TEXTURE_SIZE),viewport=gl.getParameter(gl.MAX_VIEWPORT_DIMS);
  if(Math.max(source.width,source.height)>limit||w>viewport[0]||h>viewport[1])throw Error('Texture limit');
  const shader=(type,text)=>{const s=gl.createShader(type);gl.shaderSource(s,text);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s};
  const masks=(cfg.limits||[]).map(v=>'if(dot(vec3(p,1.0),vec3('+v.map(n=>Number(n).toExponential(12)).join(',')+'))<=0.0){gl_FragColor=vec4(0.0,0.0,0.0,1.0);return;}').join('');
  const program=gl.createProgram();gl.attachShader(program,shader(gl.VERTEX_SHADER,'attribute vec2 position;void main(){gl_Position=vec4(position,0.0,1.0);}'));
  gl.attachShader(program,shader(gl.FRAGMENT_SHADER,'precision highp float;uniform sampler2D photo;uniform mat3 mapping;uniform vec2 sourceSize;uniform float outputHeight;void main(){vec3 q=mapping*vec3(gl_FragCoord.x-0.5,outputHeight-gl_FragCoord.y-0.5,1.0);vec2 p=q.xy/q.z;if(p.x<0.0||p.y<0.0||p.x>sourceSize.x-1.0||p.y>sourceSize.y-1.0){gl_FragColor=vec4(0.0,0.0,0.0,1.0);return;}'+masks+'gl_FragColor=texture2D(photo,(p+0.5)/sourceSize);}'));
  gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));gl.useProgram(program);
  const buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,1]),gl.STATIC_DRAW);
  const pos=gl.getAttribLocation(program,'position');gl.enableVertexAttribArray(pos);gl.vertexAttribPointer(pos,2,gl.FLOAT,false,0,0);
  const texture=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,texture);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL,gl.NONE);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,source);
  const m=cfg.matrix;gl.uniformMatrix3fv(gl.getUniformLocation(program,'mapping'),false,new Float32Array([m[0][0],m[1][0],m[2][0],m[0][1],m[1][1],m[2][1],m[0][2],m[1][2],m[2][2]]));
  gl.uniform2f(gl.getUniformLocation(program,'sourceSize'),source.width,source.height);gl.uniform1f(gl.getUniformLocation(program,'outputHeight'),h);gl.viewport(0,0,w,h);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
  if(gl.getError()!==gl.NO_ERROR)throw Error('Rectification rendering failed');
  return await canvas.convertToBlob({type:'image/png'});
 }finally{gl.getExtension('WEBGL_lose_context')?.loseContext()}
}
async function cpuRectify(cfg,id){
 const [w,h]=cfg.out,src=new OffscreenCanvas(source.width,source.height),sc=src.getContext('2d',{willReadFrequently:true});sc.drawImage(source,0,0);
 const input=sc.getImageData(0,0,source.width,source.height).data,sw=source.width,sh=source.height,canvas=new OffscreenCanvas(w,h),ctx=canvas.getContext('2d'),image=ctx.createImageData(w,h),out=image.data,m=cfg.matrix;
 for(let y=0;y<h;y++){
  for(let x=0;x<w;x++){
   const z=m[2][0]*x+m[2][1]*y+m[2][2],sx=(m[0][0]*x+m[0][1]*y+m[0][2])/z,sy=(m[1][0]*x+m[1][1]*y+m[1][2])/z,k=(y*w+x)*4;out[k+3]=255;
   if(!Number.isFinite(sx+sy)||sx<0||sy<0||sx>sw-1||sy>sh-1||(cfg.limits||[]).some(v=>v[0]*sx+v[1]*sy+v[2]<=0))continue;
   const ix=Math.floor(sx),iy=Math.floor(sy),fx=sx-ix,fy=sy-iy,a=(iy*sw+ix)*4,b=(iy*sw+Math.min(ix+1,sw-1))*4,c=(Math.min(iy+1,sh-1)*sw+ix)*4,d=(Math.min(iy+1,sh-1)*sw+Math.min(ix+1,sw-1))*4;
   for(let ch=0;ch<3;ch++)out[k+ch]=(input[a+ch]*(1-fx)+input[b+ch]*fx)*(1-fy)+(input[c+ch]*(1-fx)+input[d+ch]*fx)*fy;
  }
  if(y%64===0){if(id!==token)throw Error('Cancelled');await new Promise(r=>setTimeout(r,0))}
 }
 ctx.putImageData(image,0,0);return canvas.convertToBlob({type:'image/png'});
}
async function makeHighResolution(cfg,id){
 let blob;try{blob=await gpuRectify(cfg)}catch{if(id!==token)return;blob=await cpuRectify(cfg,id)}
 if(id!==token)return;await putImage('hd',blob,id);if(id!==token)return;hdConfig=cfg;updateControls();
}

function progress(step){
 currentStep=step;$('progressTitle').textContent=t(step===-2?'hdGenerating':step<0?'init':['rectify','fft','lattice','topology','reverse','contours'][step]);
 $('progressNote').textContent=t(step<0?'loadingNote':'computingNote');
 $('progressFill').style.width=(step<0?3:12+step*15)+'%';
}
function finish(){
 busy=false;clearInterval(timer);timer=null;$('progressPanel').hidden=true;updateControls();
}
function retainPartial(note){
 finish();if(images.wave){$('results').hidden=false;$('reportContent').textContent=t('emptyReport');$('defectStatus').textContent=t('failed');$('defectEmpty').textContent=t('failed')}
 message(note);renderOutputs();
}
function cancelAnalysis(){
 if(!busy)return;token++;worker?.terminate();worker=null;retainPartial(t('cancelled'));
}
async function putImage(name,blob,id){
 const bitmap=await createImageBitmap(blob);if(id!==token){bitmap.close();return}
 images[name]?.close?.();images[name]=bitmap;
 if(urls[name])URL.revokeObjectURL(urls[name]);urls[name]=URL.createObjectURL(blob);
}
function parseCSV(text){
 const lines=text.replace(/^\ufeff/,'').trim().split(/\r?\n/);
 if(lines.length<2)throw Error(t('sessionError'));
 const head=lines.shift().split(',');
 return lines.map(line=>Object.fromEntries(line.split(',').map((v,i)=>[head[i],v])));
}
function checkResult(payload){
 if(!payload||!Array.isArray(payload.stage)||!Array.isArray(payload.centers)||payload.stage.length!==payload.centers.length||payload.stage.some(x=>!Number.isInteger(x)||x<0||x>4)||payload.centers.some(p=>!Array.isArray(p)||p.length!==2||!p.every(Number.isFinite))||!Array.isArray(payload.edges)||typeof payload.tables?.JetAudit!=='string')throw Error(t('sessionError'));
 const rows=parseCSV(payload.tables.JetAudit);
 if(rows.length!==payload.edges.length||rows.some((r,i)=>Number(r.id)!==i||!states.includes(r.state)||!finite(r.fit_x)||!finite(r.fit_y)||!finite(r.source_x)||!finite(r.source_y)||!finite(r.closure)||!Number.isFinite(+r.closure)||+r.closure<0||+r.closure>1||typeof r.gates!=='string'||r.gates.split('|').filter(Boolean).some(g=>!Object.hasOwn(gateNames,g)))||payload.edges.some(e=>!Array.isArray(e)||e.some(p=>!Array.isArray(p)||p.length!==2||!p.every(Number.isFinite))))throw Error(t('sessionError'));
 return rows;
}
function installResult(payload,preparedGraph=null){
 const rows=checkResult(payload),graph=preparedGraph||buildTopology(rows,payload);result=payload;records=rows;topologyGraph=graph;selected=-1;page=0;
 $('results').hidden=false;$('auditCard').hidden=false;$('sourcePanel').classList.add('compact');
 $('downloadDefects').disabled=$('downloadReport').disabled=false;
 renderOutputs();renderReport();renderAudit();
}
async function handleMessage(d,id){
 if(id!==token)return;
 if(d.surface){if(d.requestId!==surfaceRequestId)return;surfaceData=validateSurfaceData(d.surface);samplePoints=surfaceData.points.map(p=>[p.x,p.y]);surfaceLoading=false;surfaceErrorText='';diagnosticReady=true;renderDiagnosticImages();await renderSurfaces();return}
 if(d.surfaceError){surfaceFailure(d.surfaceError,d.requestId);return}
 if(d.diagnosticError){diagnosticReady=false;surfaceErrorText=String(d.diagnosticError).trim().split('\n').at(-1);return}
 if(d.diagnosticStep!==undefined){if(surfaceLoading)$('surfaceStatus').textContent=t('surfaceRecompute');return}
 if(d.signal&&d.diagnosticOnly){diagnosticReady=!!d.meta;return}
 if(!busy){if(d.error&&surfaceLoading)surfaceFailure(d.error);return}
 if(d.ready)return;
 if(d.error){worker?.terminate();worker=null;let detail=String(d.error).trim().split('\n').slice(-1)[0];if(/网格|晶格|六重|支持不足|Insufficient|ROI \/ lattice/.test(detail))detail=t('gridError');retainPartial(t('failed')+' · '+detail+(images.wave?'\n'+t('partial'):''));return}
 if(d.step!=null){progress(d.step);return}
 if(d.rectified){await putImage('plane',d.rectified,id);return}
 if(d.signal){diagnosticReady=!!d.meta;await putImage('wave',d.signal.wave,id);await putImage('peak',d.signal.peak,id);if(id!==token)return;$('results').hidden=false;renderOutputs();return}
 if(d.result){
  if(d.images){await putImage('plane',d.images[0],id);await putImage('wave',d.images[1],id);await putImage('peak',d.images[2],id)}
  if(id!==token)return;
  analysisTime=new Date().toISOString();installResult(d.result);finish();message();$('results').scrollIntoView({behavior:'smooth',block:'start'});if(diagnosticReady)requestSurfaces();
 }
}
async function runAnalysis(){
 if(busy||!source)return;
 let id;
 try{
  let cfg,error;try{cfg=config()}catch(e){error=e}
  const display=fullResolutionConfig(),reuse=images.hd&&JSON.stringify(display)===JSON.stringify(hdConfig);clearResults(!!reuse);measurePoints=null;busy=true;id=++token;
  started=performance.now();progress(-2);$('progressPanel').hidden=false;updateControls();
  timer=setInterval(()=>{$('elapsed').textContent=((performance.now()-started)/1000).toFixed(1)+' s'},250);
  if(!images.hd)await makeHighResolution(display,id);if(id!==token||!busy)return;
  if(error){finish();message(error.message);$('selectionNotice').scrollIntoView({behavior:'smooth',block:'nearest'});if(!$('calibrateRegion').hidden)$('calibrateRegion').focus();return}
  worker?.terminate();worker=new Worker('worker.js?v=diagnostics-6');bindWorker(id);
  progress(-1);updateControls();
  worker.postMessage({photo,cfg});
 }catch(e){if(id!==undefined&&id!==token)return;finish();message(e.message)}
}
function buildTopology(rows,payload){
 const pairs=new Map();
 const vertices=rows.map((r,index)=>{
  if(typeof r.parents!=='string'||!/^\d+\/\d+\/\d+$/.test(r.parents))throw Error(t('sessionError'));
  const parents=r.parents.split('/').map(Number);
  if(new Set(parents).size!==3||parents.some(i=>i<0||i>=payload.centers.length||!Number.isSafeInteger(i)))throw Error(t('sessionError'));
  const point=parents.reduce((sum,i)=>[sum[0]+payload.centers[i][0]/3,sum[1]+payload.centers[i][1]/3],[0,0]);
  for(const [a,b] of [[parents[0],parents[1]],[parents[1],parents[2]],[parents[2],parents[0]]]){
   const cells=[Math.min(a,b),Math.max(a,b)],key=cells.join('/');
   if(!pairs.has(key))pairs.set(key,{cells,vertices:[]});
   const edge=pairs.get(key);edge.vertices.push(index);if(edge.vertices.length>2)throw Error(t('sessionError'));
  }
  return {parents,point};
 });
 const edges=[...pairs.values()].filter(e=>e.vertices.length===2);
 return {vertices,edges,boundaryPairs:pairs.size-edges.length,paths:new Map()};
}
function mapView(){
 return {topology:$('topology').checked,centers:$('cellCenters').checked,flags:$('showFlags').checked,pending:$('pendingTopology').checked,outlines:$('outlines').checked,pass:Number($('topologyPass').value),background:$('mapBackground').value};
}
function applyMapView(view={}){
 for(const [id,key,value] of [['topology','topology',true],['cellCenters','centers',true],['showFlags','flags',true],['pendingTopology','pending',true],['outlines','outlines',false]])$(id).checked=typeof view[key]==='boolean'?view[key]:value;
 $('topologyPass').value=[1,2,3,4].includes(view.pass)?String(view.pass):'4';
 $('mapBackground').value=['gray','color'].includes(view.background)?view.background:'gray';
}
function topologyPaths(pass){
 if(topologyGraph.paths.has(pass))return topologyGraph.paths.get(pass);
 const paths=Array.from({length:5},()=>new Path2D()),nodes=Array.from({length:5},()=>new Path2D()),unconfirmed=new Path2D();
 for(const edge of topologyGraph.edges){
  const stages=edge.cells.map(i=>result.stage[i]).map(s=>s>0&&s<=pass?s:0),stage=Math.max(...stages);
  const a=topologyGraph.vertices[edge.vertices[0]].point,b=topologyGraph.vertices[edge.vertices[1]].point;
  const path=edge.cells.some(i=>result.stage[i]===0)?unconfirmed:paths[stage];path.moveTo(...a);path.lineTo(...b);
 }
 result.centers.forEach(([x,y],i)=>{const stage=result.stage[i]===0?0:result.stage[i]<=pass?result.stage[i]:-1;if(stage<0)return;nodes[stage].moveTo(x+.7,y);nodes[stage].arc(x,y,.7,0,2*Math.PI)});
 const cache={paths,nodes,unconfirmed};topologyGraph.paths.set(pass,cache);return cache;
}
function paintTopology(c,scale,pure=false){
 if(!$('topology').checked||!topologyGraph)return;
 const {paths,nodes,unconfirmed}=topologyPaths(Number($('topologyPass').value));
 c.save();c.lineWidth=Math.max(.72,.8/Math.max(scale,.04));c.lineJoin='round';c.lineCap='round';
 for(let stage=1;stage<=4;stage++){c.strokeStyle=pure?'#32bdd5':topologyColors[stage];c.stroke(paths[stage])}
 if($('pendingTopology').checked){c.setLineDash([Math.max(2.5,3/Math.max(scale,.25)),Math.max(1.8,2/Math.max(scale,.25))]);c.strokeStyle='#ff5d68';c.stroke(unconfirmed);c.setLineDash([])}
 if($('cellCenters').checked){
  if($('pendingTopology').checked){c.fillStyle='#ff5d68';c.fill(nodes[0])}
  c.fillStyle=pure?'#9bbdcb':'#ff8a7b';for(let stage=1;stage<=4;stage++)c.fill(nodes[stage]);
 }
 c.restore();
}
function mapLegendRows(pure=false){
 const view=mapView(),rows=[];
 if(view.topology){
  const row=pure?[{color:'#32bdd5',label:t('supportedKey'),kind:'topology-stage'}]:[1,2,3,4].filter(s=>s<=view.pass).map(s=>({color:topologyColors[s],label:t('topologyStage'+s),kind:'topology-stage'}));
  if(view.centers)row.push({color:pure?'#9bbdcb':'#ff8a7b',label:t(pure?'centerKeyPure':'centerKey'),kind:'center-key'});
  if(view.pending)row.push({color:'#ff5d68',label:t('unresolvedKey'),kind:'unconfirmed-key'});
  rows.push(row);
 }
 if(view.flags)rows.push(['missing','shape','large','small',...(view.pending?['review']:[])].map(s=>({color:colors[s],label:t(s)+(result?' '+records.filter(r=>r.state===s).length:''),kind:'defect-key'})));
 return rows;
}
function drawMapBackground(c,im){
 c.save();c.filter=$('mapBackground').value==='gray'?'grayscale(1)':'none';c.drawImage(im,0,0);c.restore();
}

let responseCache=null,zoomResponseCanvas=null;
function defaultSamples(){
 const im=images.wave||images.peak;if(!im)return;
 if(!samplePoints)samplePoints=[[Math.round(im.width/2),Math.round(im.height*.4)],[Math.round(im.width/2),Math.round(im.height*.72)]];
}
function updateDiagnosticControls(){
 const available=!!images.peak;
 for(const id of ['downloadResponse','zoomResponse'])$(id).disabled=!available;
 $('downloadPure').disabled=!result;
 $('refreshSurfaces').disabled=!available||busy||surfaceLoading;
 $('downloadSurfaces').disabled=!surfaceData||surfaceLoading||!surfaceView;
 $('downloadSurfaceCSV').disabled=!surfaceData||surfaceLoading;
 for(const id of ['pickA','pickB'])$(id).disabled=!available||busy||surfaceLoading;
 defaultSamples();
 if(samplePoints){$('pickA').textContent='A ('+samplePoints[0].join(', ')+')';$('pickB').textContent='B ('+samplePoints[1].join(', ')+')'}
 $('pickA').classList.toggle('active',pickSample===0);$('pickB').classList.toggle('active',pickSample===1);
 $('sampleHint').textContent=t('sampleHint',{point:pickSample?'B':'A'});
}
const responseStops=[[0,[4,15,31]],[.18,[0,51,84]],[.5,[0,130,176]],[.78,[16,208,231]],[.94,[144,241,251]],[1,[255,255,255]]];
function makeResponseCanvas(preview=false){
 const im=images.peak;if(!im)return null;
 if(preview&&responseCache?.image===im)return responseCache.canvas;
 const scale=preview?Math.min(1,1400/Math.max(im.width,im.height)):1,c=new OffscreenCanvas(Math.max(1,Math.round(im.width*scale)),Math.max(1,Math.round(im.height*scale))),g=c.getContext('2d',{willReadFrequently:true});g.drawImage(im,0,0,c.width,c.height);
 const image=g.getImageData(0,0,c.width,c.height),a=image.data,lut=[];
 for(let k=0;k<256;k++){const v=k/255;let n=1;while(n<responseStops.length-1&&v>responseStops[n][0])n++;const [lo,left]=responseStops[n-1],[hi,right]=responseStops[n],f=(v-lo)/(hi-lo);lut.push(left.map((x,i)=>Math.round(x+(right[i]-x)*f)))}
 for(let i=0;i<a.length;i+=4){const rgb=lut[a[i]];a[i]=rgb[0];a[i+1]=rgb[1];a[i+2]=rgb[2]}
 g.putImageData(image,0,0);if(preview)responseCache={image:im,canvas:c};return c;
}
function paintSamplePoints(c,scale){
 if(!samplePoints)return;c.save();c.lineWidth=1.5/scale;c.font='600 '+12/scale+'px system-ui';c.textAlign='left';c.textBaseline='bottom';
 samplePoints.forEach(([x,y],i)=>{c.strokeStyle=c.fillStyle=i?'#ffd36a':'#fff';c.beginPath();c.arc(x,y,7/scale,0,2*Math.PI);c.stroke();c.fillText(i?'B':'A',x+10/scale,y-4/scale)});c.restore();
}
function renderDiagnosticImages(){
 updateDiagnosticControls();
 const heat=makeResponseCanvas(true),cv=$('responseCanvas');cv.hidden=!heat;$('responseEmpty').hidden=!!heat;
 if(heat){cv.width=heat.width;cv.height=heat.height;const c=cv.getContext('2d');c.drawImage(heat,0,0);const ratio=heat.width/images.peak.width;c.scale(ratio,ratio);paintSamplePoints(c,ratio)}
 const pure=$('pureCanvas');pure.hidden=!result;$('pureEmpty').hidden=!!result;$('pureEmpty').textContent=images.wave&&!busy?t('noTopology'):t('waiting');
 $('pureLegend').replaceChildren();
 if(result){
  const im=defectImage(),ratio=Math.min(1,1400/Math.max(im.width,im.height));pure.width=Math.round(im.width*ratio);pure.height=Math.round(im.height*ratio);
  const c=pure.getContext('2d');c.fillStyle='#07172a';c.fillRect(0,0,pure.width,pure.height);c.scale(ratio,ratio);const b=$('pureZoom');paintDefects(c,Math.min(b.clientWidth/im.width,b.clientHeight/im.height)||ratio,true);
  for(const row of mapLegendRows(true)){const line=document.createElement('div');line.className='legend-row';for(const item of row){const s=document.createElement('span');s.className=item.kind;s.style.setProperty('--marker',item.color);s.textContent=item.label;line.append(s)}$('pureLegend').append(line)}
 }
}
function validateSurfaceData(data,expected=null){
 const im=images.wave;
 if(!data||data.normalization!=='global_max'||!Number.isInteger(data.width)||!Number.isInteger(data.height)||!Number.isFinite(data.peakScale)||data.peakScale<0||!Array.isArray(data.points)||data.points.length!==2)throw Error(t('sessionError'));
 const size=expected||(im?[im.width,im.height]:null);if(size&&(data.width!==size[0]||data.height!==size[1]))throw Error(t('sessionError'));
 for(const p of data.points){
  if(!Number.isInteger(p.width)||!Number.isInteger(p.height)||p.width<2||p.height<2||p.width>81||p.height>81||![p.x,p.y,p.x0,p.y0].every(Number.isInteger)||p.x0<0||p.y0<0||p.x0+p.width>data.width||p.y0+p.height>data.height||p.x<0||p.y<0||p.x>=data.width||p.y>=data.height||!Number.isFinite(p.validFraction)||p.validFraction<0||p.validFraction>1)throw Error(t('sessionError'));
  for(const key of ['wave','response'])if(!Array.isArray(p[key])||p[key].length!==p.width*p.height||!p[key].every(Number.isFinite))throw Error(t('sessionError'));
 }
 return data;
}
function surfaceLabels(){
 return {titles:surfaceData.points.flatMap((p,i)=>[t('waveSurface')+' · '+(i?'B':'A')+' ('+p.x+', '+p.y+')',t('peakSurface')+' · '+(i?'B':'A')+' ('+p.x+', '+p.y+')'])};
}
async function renderSurfaces(){
 updateDiagnosticControls();
 $('surfaceStatus').textContent=surfaceLoading?t(diagnosticReady?'surfaceLoading':'surfaceRecompute'):surfaceErrorText?t('surfaceError')+surfaceErrorText:surfaceData?t('surfaceReady'):t('surfaceIdle');
 if(!surfaceData)return;
 const data=surfaceData,id=token;
 try{
  surfaceModule=surfaceModule||import('./surface-view.js?v=diagnostics-6');
  const module=await surfaceModule;if(id!==token||surfaceData!==data)return;
  if(!surfaceView)surfaceView=new module.SurfaceDashboard($('surfaceHost'));
  surfaceView.render(data,surfaceLabels());updateDiagnosticControls();
 }catch(e){surfaceModule=null;surfaceErrorText=String(e);$('surfaceStatus').textContent=t('surfaceError')+surfaceErrorText}
}
function surfaceFailure(error,requestId){
 if(requestId!==undefined&&requestId!==surfaceRequestId)return;
 surfaceLoading=false;surfaceErrorText=String(error).trim().split('\n').at(-1);renderSurfaces();
}
function bindWorker(id){
 let queue=Promise.resolve();
 worker.onmessage=({data})=>{queue=queue.then(()=>handleMessage(data,id)).catch(e=>{if(id!==token)return;if(busy){worker?.terminate();worker=null;retainPartial(t('failed')+' · '+e.message)}else surfaceFailure(e.message)})};
 worker.onerror=e=>{if(id!==token)return;worker?.terminate();worker=null;if(busy)retainPartial(t('failed')+' · '+e.message);else surfaceFailure(e.message)};
}
function requestSurfaces(){
 if(!images.wave||busy||surfaceLoading)return;
 try{
  const cfg=config();defaultSamples();surfaceRequestId++;surfaceLoading=true;surfaceErrorText='';surfaceData=null;surfaceView?.dispose();surfaceView=null;
  const reuse=!!worker&&diagnosticReady;if(!worker)worker=new Worker('worker.js?v=diagnostics-6');diagnosticReady=reuse;bindWorker(token);renderSurfaces();
  worker.postMessage({query:'surface',requestId:surfaceRequestId,points:samplePoints,...(reuse?{}:{photo,cfg})});
 }catch(e){surfaceFailure(e.message)}
}
function chooseSample(x,y){
 if(!images.peak||busy||surfaceLoading)return;defaultSamples();samplePoints[pickSample]=[Math.max(0,Math.min(images.peak.width-1,Math.round(x))),Math.max(0,Math.min(images.peak.height-1,Math.round(y)))];pickSample=1-pickSample;renderDiagnosticImages();requestSurfaces();
}
function renderOutputs(){
 const name=$('waveLayer').value,im=images[name]||images.wave;
 $('waveImage').hidden=!im;$('waveEmpty').hidden=!!im;
 if(im){const key=images[name]?name:'wave';$('waveImage').src=urls[key];$('downloadWave').disabled=false}
 $('defectCanvas').hidden=!result;$('defectEmpty').hidden=!!result;
 $('defectStatus').textContent=result?t('topologyStatus',{n:records.length,supported:result.stage.filter(s=>s>0&&s<=Number($('topologyPass').value)).length,cells:result.stage.length}):busy?t('waiting'):images.wave?t('failed'):t('waiting');
 $('defectEmpty').textContent=t(!busy&&images.wave?'failed':'waiting');
 $('legend').replaceChildren();
 for(const row of mapLegendRows()){const line=document.createElement('div');line.className='legend-row';for(const item of row){const span=document.createElement('span');span.className=item.kind;span.style.setProperty('--marker',item.color);span.textContent=item.label;line.append(span)}$('legend').append(line)}
 if(result)drawDefectMap($('defectCanvas'));
 if(busy)progress(currentStep);
 if($('zoomDialog').open)drawZoom();
 renderDiagnosticImages();
}
function defectImage(){return images.hd||images.plane}
function defectScale(){const im=defectImage();return [(im.width-1)/(images.plane.width-1),(im.height-1)/(images.plane.height-1)]}
function paintDefects(c,s,pure=false){
 const [sx,sy]=defectScale();c.save();c.scale(sx,sy);s*=Math.sqrt(sx*sy);
 paintTopology(c,s,pure);
 for(let i=0;i<records.length;i++){
  const r=records[i],x=+r.fit_x,y=+r.fit_y;
  if($('outlines').checked||i===selected){
   c.fillStyle=colors[r.state];for(const [a,b] of result.edges[i])c.fillRect(a+.18,b+.18,.64,.64);
  }
  if($('showFlags').checked&&r.state!=='usual'&&(r.state!=='review'||$('pendingTopology').checked)){
   const size=r.state==='review'?2.2:8;
   c.beginPath();c.arc(x+.5,y+.5,size,0,2*Math.PI);c.strokeStyle=c.fillStyle=colors[r.state];c.lineWidth=1.5/Math.min(1,s);r.state==='review'?c.fill():c.stroke();
  }
  if(i===selected){c.beginPath();c.arc(x+.5,y+.5,11,0,2*Math.PI);c.strokeStyle='#fff';c.lineWidth=2/s;c.stroke()}
 }c.restore();
}
function drawDefectMap(canvas){
 if(!result||!images.plane)return;
 const im=defectImage();canvas.width=im.width;canvas.height=im.height;
 const c=canvas.getContext('2d');drawMapBackground(c,im);const box=$('defectZoom');paintDefects(c,Math.min(box.clientWidth/im.width,box.clientHeight/im.height)||1);
}
function reportStats(){
 const n=records.length,counts=Object.fromEntries(states.map(s=>[s,records.filter(r=>r.state===s).length]));
 const gates=Object.fromEntries(Object.keys(gateNames).map(g=>[g,records.filter(r=>!r.gates.split('|').includes(g)).length]));
 const covered=records.map(r=>Number(r.closure)).sort((a,b)=>a-b),mid=Math.floor(n/2),median=n?(n%2?covered[mid]:(covered[mid-1]+covered[mid])/2):0;
 return {n,counts,gates,allPassed:records.filter(r=>!r.gates).length,median,stages:[1,2,3,4].map(k=>result.stage.filter(s=>s>0&&s<=k).length),cells:result.stage.length,flags:counts.shape+counts.large+counts.small+counts.missing};
}
function reportHTML(){
 const s=reportStats(),metric=(key,value,note)=>'<div class="metric"><label>'+escapeHTML(t(key))+'</label><strong>'+escapeHTML(value)+'</strong><small>'+escapeHTML(note)+'</small></div>';
 let html='<div class="metrics">'+metric('total',s.n,t('predictionNote'))+metric('flagTotal',s.flags,t('reviewCount',{n:s.counts.review}))+metric('qualityTotal',percentage(s.allPassed,s.n),t('outOf',{n:s.allPassed,total:s.n}))+metric('arcMedian',percentage(s.median,1),t('arc'))+'</div>';
 const row=(kind,label,n,total)=>'<div class="'+kind+'"><span>'+escapeHTML(label)+'</span><div class="meter"><i style="width:'+(total?100*n/total:0)+'%"></i></div><em>'+n+' / '+total+'</em></div>';
 html+='<div class="report-columns"><div><h4>'+escapeHTML(t('gateTitle'))+'</h4>';
 for(const [gate,n] of Object.entries(s.gates))html+=row('gate-row',t(gateNames[gate]),n,s.n);
 html+='<p class="small muted">'+escapeHTML(t('gateNote'))+'</p></div><div><h4>'+escapeHTML(t('stageTitle'))+'</h4>';
 s.stages.forEach((n,i)=>html+=row('stage-row',t('pass'+(i+1)),n,s.cells));
 html+='<div class="legend">'+states.map(state=>'<span style="--marker:'+colors[state]+'">'+escapeHTML(t(state))+' '+s.counts[state]+'</span>').join('')+'</div></div></div>';
 html+='<div class="report-note">'+escapeHTML(t('methodNote'))+'</div>'+(images.hd?'<p class="report-meta">'+escapeHTML(t('hdNote',{w:images.hd.width,h:images.hd.height}))+'</p>':'')+'<div class="report-meta">'+escapeHTML(t('reportFile')+': '+photoName+' · '+t('reportDate')+': '+new Date(analysisTime).toLocaleString({zh:'zh-CN',en:'en-US',ja:'ja-JP'}[language]))+' · Imprint FFT V1.0 Beta</div>';
 return html;
}
function renderReport(){if(result)$('reportContent').innerHTML=reportHTML()}
function gateText(r){const fail=r.gates.split('|').filter(Boolean);return (6-fail.length)+'/6'+(fail.length?' · '+fail.map(g=>t(gateNames[g])).join(' / '):'')}
function detailText(r){
 return '#'+r.id+' · '+t(r.state)+' · '+t('gates')+' '+gateText(r)+'\n'+t('radius')+' '+radius(r.radius_px)+' / '+radius(r.neighbor_radius_px)+' · '+t('arc')+' '+percentage(+r.closure,1)+'\n'+t('relativePeak')+' '+r.relative_peak+' · '+t('relativeSlope')+' '+r.relative_gradient+' · '+t('sourceCoords')+' '+r.source_x+', '+r.source_y;
}
function renderAudit(){
 if(!result)return;
 let filtered=records.filter(r=>{const q=$('find').value.trim().replace(/^#/,'');return q?r.id===q:$('filter').value==='flags'?!['usual','review'].includes(r.state):$('filter').value==='review'?r.state==='review':true});
 const pageSize=50,pages=Math.max(1,Math.ceil(filtered.length/pageSize));page=Math.min(page,pages-1);
 const body=$('auditRows');body.replaceChildren();
 for(const r of filtered.slice(page*pageSize,(page+1)*pageSize)){
  const tr=document.createElement('tr');tr.dataset.id=r.id;
  for(const [i,text] of ['#'+r.id,t(r.state),radius(r.radius_px),percentage(+r.closure,1),gateText(r),r.fit_x+', '+r.fit_y].entries()){
   const td=document.createElement('td');td.textContent=text;if(i===1){let dot=document.createElement('span');dot.className='state-dot';dot.style.backgroundColor=colors[r.state];td.prepend(dot)}tr.append(td);
  }body.append(tr);
 }
 if(!filtered.length){const tr=document.createElement('tr'),td=document.createElement('td');td.colSpan=6;td.className='no-rows';td.textContent=t('none');tr.append(td);body.append(tr)}
 $('auditTotal').textContent=String(records.length);$('pageInfo').textContent=t('page',{page:page+1,pages,n:filtered.length});$('prevPage').disabled=page===0;$('nextPage').disabled=page>=pages-1;
 if(selected>=0){$('siteDetail').hidden=false;$('siteDetail').textContent=detailText(records[selected])}
}
function zoomImage(){return zoomKind==='response'?zoomResponseCanvas:zoomKind==='hd'?images.hd:['defects','pure'].includes(zoomKind)?defectImage():images[$('waveLayer').value]||images.wave}
function openZoom(kind,id=-1){
 if(['defects','pure'].includes(kind)&&!result)return;zoomKind=kind;if(kind==='response')zoomResponseCanvas=makeResponseCanvas(false);const im=zoomImage();if(!im)return;
 $('zoomTitle').textContent=t(kind==='response'?'responseTitle':kind==='pure'?'pureTitle':kind==='hd'?'hdTitle':kind==='defects'?'defectTitle':'waveTitle');$('zoomDialog').showModal();
 const c=$('zoomCanvas'),rect=$('zoomViewport').getBoundingClientRect();c.width=rect.width;c.height=rect.height;
 zoomCamera.s=Math.min(c.width/im.width,c.height/im.height)*.96;zoomCamera.x=(c.width-im.width*zoomCamera.s)/2;zoomCamera.y=(c.height-im.height*zoomCamera.s)/2;
 if(id>=0){const [sx,sy]=defectScale();selected=id;zoomCamera.s=Math.max(5/Math.sqrt(sx*sy),zoomCamera.s);zoomCamera.x=c.width/2-records[id].fit_x*sx*zoomCamera.s;zoomCamera.y=c.height/2-records[id].fit_y*sy*zoomCamera.s}
 drawZoom();
}
function drawZoom(){
 const im=zoomImage();if(!im)return;const c=$('zoomCanvas').getContext('2d'),v=zoomCamera;
 c.setTransform(1,0,0,1,0,0);c.clearRect(0,0,$('zoomCanvas').width,$('zoomCanvas').height);c.save();c.setTransform(v.s,0,0,v.s,v.x,v.y);if(['defects','pure'].includes(zoomKind)){if(zoomKind==='pure'){c.fillStyle='#07172a';c.fillRect(0,0,im.width,im.height)}else drawMapBackground(c,im);paintDefects(c,v.s,zoomKind==='pure')}else{c.drawImage(im,0,0);if(zoomKind==='response')paintSamplePoints(c,v.s)}c.restore();
 $('zoomDetail').textContent=['defects','pure'].includes(zoomKind)&&selected>=0?detailText(records[selected]):zoomKind==='response'?t('sampleHint',{point:pickSample?'B':'A'}):t('zoomHint');
}
$('zoomCanvas').onwheel=e=>{e.preventDefault();let r=$('zoomCanvas').getBoundingClientRect();zoom(zoomCamera,e.deltaY>0?.84:1.19,e.clientX-r.left,e.clientY-r.top);drawZoom()};
$('zoomCanvas').onpointerdown=e=>{$('zoomCanvas').setPointerCapture(e.pointerId);zoomDrag={x:e.clientX,y:e.clientY,ox:zoomCamera.x,oy:zoomCamera.y,moved:false}};
$('zoomCanvas').onpointermove=e=>{if(!zoomDrag)return;let d=zoomDrag;d.moved=d.moved||Math.hypot(e.clientX-d.x,e.clientY-d.y)>3;zoomCamera.x=d.ox+e.clientX-d.x;zoomCamera.y=d.oy+e.clientY-d.y;drawZoom()};
$('zoomCanvas').onpointerup=e=>{
 const d=zoomDrag;zoomDrag=null;if(!d||d.moved)return;
 if(zoomKind==='response'){const r=$('zoomCanvas').getBoundingClientRect();chooseSample((e.clientX-r.left-zoomCamera.x)/zoomCamera.s,(e.clientY-r.top-zoomCamera.y)/zoomCamera.s);drawZoom();return}
 if(!['defects','pure'].includes(zoomKind)||!records.length)return;
 const rect=$('zoomCanvas').getBoundingClientRect(),[sx,sy]=defectScale(),p=[(e.clientX-rect.left-zoomCamera.x)/zoomCamera.s/sx,(e.clientY-rect.top-zoomCamera.y)/zoomCamera.s/sy];
 const r=records.reduce((a,b)=>distance([+a.fit_x,+a.fit_y],p)<distance([+b.fit_x,+b.fit_y],p)?a:b);
 if(distance([+r.fit_x,+r.fit_y],p)<15){selected=+r.id;drawZoom();drawDefectMap($('defectCanvas'));renderAudit()}
};
$('zoomCanvas').onpointercancel=()=>zoomDrag=null;

function download(name,blob){
 const link=document.createElement('a'),url=URL.createObjectURL(blob);link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),5000);
}
function saveJSON(name,obj){download(name,new Blob([JSON.stringify(obj)],{type:'application/json'}))}
async function bitmapBlob(im){const c=new OffscreenCanvas(im.width,im.height);c.getContext('2d').drawImage(im,0,0);return c.convertToBlob()}
function asDataURL(blob){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=reject;reader.readAsDataURL(blob)})}
function fromDataURL(s){
 if(typeof s!=='string'||!s.startsWith('data:image/png;base64,'))throw Error(t('sessionError'));
 return new Blob([Uint8Array.from(atob(s.split(',')[1]),x=>x.charCodeAt(0))],{type:'image/png'});
}
function exportMap(pure=false){
 const im=defectImage(),rows=mapLegendRows(pure),rowHeight=Math.max(52,Math.ceil(im.width*.035)),legendHeight=rowHeight*rows.length,c=document.createElement('canvas');c.width=im.width;c.height=im.height+legendHeight;const g=c.getContext('2d');if(pure){g.fillStyle='#07172a';g.fillRect(0,0,im.width,im.height)}else drawMapBackground(g,im);
 const saved=selected;try{selected=-1;paintDefects(g,1,pure)}finally{selected=saved}
 g.fillStyle='#10202d';g.fillRect(0,im.height,c.width,legendHeight);g.font=Math.max(11,Math.round(im.width*.012))+'px system-ui';g.textBaseline='middle';
 rows.forEach((row,j)=>row.forEach((item,i)=>{g.fillStyle=item.color;g.fillText(item.label,8+i*c.width/row.length,im.height+rowHeight*(j+.5),c.width/row.length-15)}));return c;
}
async function saveReport(){
 if(!result)return;
 const languageAtExport=language,reportMarkup=reportHTML(),title=t('reportTitle'),intro=t('reportIntro'),waveTitle=t('waveTitle'),mapTitle=t('defectTitle');
 const map=exportMap().toDataURL('image/png'),wave=await asDataURL(await bitmapBlob(images.wave));
 const extraFigures=[];const heat=makeResponseCanvas(true);if(heat)extraFigures.push([t('responseTitle'),await asDataURL(await heat.convertToBlob())]);
 if(result)extraFigures.push([t('pureTitle'),$('pureCanvas').toDataURL('image/png')]);
 if(surfaceView)extraFigures.push([t('surfaceTitle'),surfaceView.exportCanvas().toDataURL('image/png')]);
 const extraMarkup=extraFigures.map(([label,url])=>'<figure><figcaption>'+escapeHTML(label)+'</figcaption><img alt="Diagnostic" src="'+url+'"></figure>').join('');
 const css='body{font:14px/1.7 system-ui,sans-serif;color:#20394b;max-width:1080px;margin:35px auto;padding:0 24px}h1{font-size:26px}h2{font-size:17px}.intro,.report-meta,.small{color:#627b8c;font-size:12px}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:25px 0}.metric{background:#f0f6f4;padding:15px;border-radius:7px}.metric label,.metric small{display:block;font-size:11px}.metric strong{font-size:25px}.report-columns,.pictures{display:grid;grid-template-columns:1fr 1fr;gap:25px}.gate-row,.stage-row{display:flex;align-items:center;gap:10px;font-size:12px;margin:8px 0}.gate-row>span,.stage-row>span{min-width:100px}.meter{flex:1;height:5px;background:#e4eeed}.meter i{display:block;height:5px;background:#309d8f}.gate-row em,.stage-row em{font-style:normal;min-width:65px;text-align:right}.legend{display:flex;gap:12px;flex-wrap:wrap;font-size:11px;margin-top:16px}.legend span:before{content:"";display:inline-block;width:7px;height:7px;background:var(--marker);border-radius:50%;margin-right:5px}.report-note{background:#f2f7f5;border-left:3px solid #81b6a9;padding:15px;font-size:12px;margin:25px 0 12px}.pictures{margin-top:25px}.pictures img{width:100%;background:#162532}figure{margin:0}figcaption{font-size:13px;margin-bottom:10px}@media(max-width:700px){.metrics{grid-template-columns:1fr 1fr}.report-columns,.pictures{grid-template-columns:1fr}}@media print{body{margin:0}.metric,.report-columns,figure{break-inside:avoid}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}}';
 const html='<!doctype html><html lang="'+({zh:'zh-CN',en:'en',ja:'ja'}[languageAtExport])+'"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+escapeHTML(title)+'</title><style>'+css+'</style><h1>Imprint FFT · '+escapeHTML(title)+'</h1><p class="intro">'+escapeHTML(intro)+'</p>'+reportMarkup+'<p class="intro">'+escapeHTML(t('topologyNote'))+'</p><div class="pictures"><figure><figcaption>'+escapeHTML(waveTitle)+'</figcaption><img alt="FFT" src="'+wave+'"></figure><figure><figcaption>'+escapeHTML(mapTitle)+'</figcaption><img alt="Inspection" src="'+map+'"></figure>'+extraMarkup+'</div></html>';
 download('FFT-reliability-report-private.html',new Blob([html],{type:'text/html;charset=utf-8'}));
}
async function restoreSession(file){
 if(busy)return;const id=++token,decoded=[];
 try{
  const a=JSON.parse(await file.text());
  if(a.version!=='fft-1'||!Array.isArray(a.pictures)||a.pictures.length!==4)throw Error(t('sessionError'));
  const restoredGraph=buildTopology(checkResult(a.result),a.result);const restoredSurfaces=a.metadata?.diagnostics?validateSurfaceData(a.metadata.diagnostics,a.cfg.out):null;
  const blobs=a.pictures.map(fromDataURL),ims=await Promise.all(blobs.map(async b=>{const im=await createImageBitmap(b);decoded.push(im);return im}));
  validateConfig(a.cfg,ims[0]);
  let restoredHD,restoredHDBlob;const hd=a.metadata?.highResolution;
  if(hd){checkDisplayConfig(hd.config,ims[0]);restoredHDBlob=fromDataURL(hd.picture);restoredHD=await createImageBitmap(restoredHDBlob);decoded.push(restoredHD);if(restoredHD.width!==hd.config.out[0]||restoredHD.height!==hd.config.out[1])throw Error(t('sessionError'))}
  if(ims[0].width*ims[0].height>32000000||ims.slice(1).some(im=>im.width!==a.cfg.out[0]||im.height!==a.cfg.out[1]))throw Error(t('sessionError'));
  if(id!==token){decoded.forEach(im=>im.close());return}
  clearResults();source?.close?.();source=ims[0];photo=blobs[0];photoName=String(a.metadata?.photoName||file.name);imported=a.cfg;corners=[];measurePoints=null;
  ['plane','wave','peak'].forEach((name,i)=>{images[name]=ims[i+1];urls[name]=URL.createObjectURL(blobs[i+1])});
  if(restoredHD){images.hd=restoredHD;urls.hd=URL.createObjectURL(restoredHDBlob);hdConfig=hd.config}
  analysisTime=typeof a.metadata?.analysisTime==='string'&&Number.isFinite(Date.parse(a.metadata.analysisTime))?a.metadata.analysisTime:new Date(file.lastModified).toISOString();
  applyMapView(a.metadata?.mapView);surfaceData=restoredSurfaces;if(surfaceData)samplePoints=surfaceData.points.map(p=>[p.x,p.y]);installResult(a.result,restoredGraph);updateControls();renderSurfaces();message(t('restored'));$('results').scrollIntoView({behavior:'smooth'});
 }catch(e){decoded.forEach(im=>im.close());message(e.message)}
}
function bindFile(id,fn){$(id).onchange=async e=>{const file=e.target.files[0];e.target.value='';if(file)try{await fn(file)}catch(err){message(err.message)}}}
bindFile('photo',openPhoto);bindFile('sessionFile',restoreSession);
bindFile('setupFile',async file=>{if(busy)return;const c=validateConfig(JSON.parse(await file.text()));clearResults();imported=c;corners=[];measurePoints=null;updateControls();drawSource()});
$('change').onclick=()=>$('photo').click();$('restore').onclick=()=>$('sessionFile').click();$('loadSetup').onclick=()=>$('setupFile').click();
$('saveSetup').onclick=()=>{try{saveJSON('FFT-calibration.json',config())}catch(e){message(e.message)}};
$('run').onclick=$('confirmRegion').onclick=runAnalysis;$('cancel').onclick=cancelAnalysis;
$('redraw').onclick=()=>{if(busy)return;clearResults();corners=[];imported=null;measurePoints=null;updateControls();fitSource()};
$('full').onclick=()=>{if(!source||busy)return;clearResults();imported=null;measurePoints=null;let w=source.width-1,h=source.height-1;corners=[[0,0],[w,0],[w,h],[0,h]];updateControls();fitSource()};
$('undoCorner').onclick=()=>{if(busy)return;clearResults();imported=null;corners.pop();updateControls();drawSource()};
function startMeasuring(){
 if(busy||!source||imported)return;const stop=measurePoints!==null;clearResults(true);measurePoints=stop?null:[];
 if(!stop){const center=corners.length===4?corners.reduce((a,p)=>[a[0]+p[0]/4,a[1]+p[1]/4],[0,0]):[source.width/2,source.height/2];sourceCamera.s=Math.max(1,sourceCamera.s);sourceCamera.x=sourceCanvas.width/2-center[0]*sourceCamera.s;sourceCamera.y=sourceCanvas.height/2-center[1]*sourceCamera.s}
 updateControls();drawSource();$('sourceView').scrollIntoView({behavior:'smooth',block:'nearest'});
}
$('measure').onclick=$('calibrateRegion').onclick=startMeasuring;
$('pitch').oninput=()=>{if(!source||busy)return;clearResults(true);updateControls();drawSource()};
$('aspect').onchange=()=>{if(!source||busy)return;clearResults();updateControls();drawSource()};
$('plus').onclick=()=>{zoom(sourceCamera,1.3,sourceCanvas.width/2,sourceCanvas.height/2);drawSource()};
$('minus').onclick=()=>{zoom(sourceCamera,1/1.3,sourceCanvas.width/2,sourceCanvas.height/2);drawSource()};$('fit').onclick=fitSource;
$('waveLayer').onchange=renderOutputs;for(const id of ['outlines','topology','cellCenters','showFlags','pendingTopology','topologyPass','mapBackground'])$(id).onchange=renderOutputs;
$('waveZoom').onclick=()=>openZoom('wave');$('defectZoom').onclick=()=>openZoom('defects');$('pureZoom').onclick=()=>openZoom('pure');$('zoomResponse').onclick=()=>openZoom('response');$('closeZoom').onclick=()=>{$('zoomDialog').close();zoomResponseCanvas=null};
$('lang').onchange=()=>{language=$('lang').value;localize()};
$('editRegion').onclick=()=>{$('sourcePanel').classList.remove('compact');requestAnimationFrame(()=>{resizeSource();fitSource()});$('sourcePanel').scrollIntoView({behavior:'smooth'})};
$('downloadWave').onclick=async()=>{let im=images[$('waveLayer').value]||images.wave;if(im)download('FFT-'+$('waveLayer').value+'.png',await bitmapBlob(im))};
$('downloadDefects').onclick=()=>{if(result)exportMap().toBlob(b=>{if(b)download($('topology').checked?'FFT-topology-defects-private.png':'FFT-defects-private.png',b)})};
$('downloadPure').onclick=()=>{if(result)exportMap(true).toBlob(b=>{if(b)download('FFT-topology-only-private.png',b)})};
$('downloadResponse').onclick=async()=>{const c=makeResponseCanvas(false);if(c)download('FFT-peak-response-private.png',await c.convertToBlob())};
$('refreshSurfaces').onclick=requestSurfaces;
$('pickA').onclick=()=>{pickSample=0;updateDiagnosticControls()};$('pickB').onclick=()=>{pickSample=1;updateDiagnosticControls()};
$('responsePreview').onclick=e=>{if(!images.peak)return;const r=$('responseCanvas').getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)return;chooseSample((e.clientX-r.left)/r.width*images.peak.width,(e.clientY-r.top)/r.height*images.peak.height)};
$('downloadSurfaces').onclick=()=>{if(surfaceView)surfaceView.exportCanvas().toBlob(b=>{if(b)download('FFT-local-3D-private.png',b)})};
$('downloadSurfaceCSV').onclick=()=>{if(!surfaceData)return;const rows=['point,x,y,wave,normalized_response,valid_fraction,global_peak_scale'];surfaceData.points.forEach((p,i)=>{for(let y=0;y<p.height;y++)for(let x=0;x<p.width;x++){const k=y*p.width+x;rows.push([i?'B':'A',p.x0+x,p.y0+y,p.wave[k],p.response[k],p.validFraction,surfaceData.peakScale].join(','))}});download('FFT-local-values-private.csv',new Blob(['\ufeff',rows.join('\r\n')],{type:'text/csv;charset=utf-8'}))};
$('viewHD').onclick=()=>openZoom('hd');
$('downloadHD').onclick=$('downloadHDResults').onclick=async()=>{if(images.hd)download('FFT-rectified-full-resolution-private.png',await bitmapBlob(images.hd))};
$('downloadReport').onclick=()=>saveReport().catch(e=>message(e.message));
$('downloadCSV').onclick=()=>{if(result)download('JetAudit.csv',new Blob(['\ufeff',result.tables.JetAudit.replace(/^\ufeff/,'')],{type:'text/csv;charset=utf-8'}))};
$('saveSession').onclick=async()=>{
 if(!result)return;
 try{const payload={version:'fft-1',cfg:config(),result,metadata:{interface:'diagnostics-6',photoName,analysisTime,mapView:mapView(),...(surfaceData?{diagnostics:surfaceData}:{})}};const hd=images.hd,display=hdConfig;payload.pictures=await Promise.all([source,images.plane,images.wave,images.peak].map(async im=>asDataURL(await bitmapBlob(im))));if(hd)payload.metadata.highResolution={config:display,picture:await asDataURL(await bitmapBlob(hd))};saveJSON('FFT-session-private.json',payload)}catch(e){message(e.message)}
};
$('auditRows').onclick=e=>{const row=e.target.closest('tr[data-id]');if(row){selected=+row.dataset.id;renderAudit();drawDefectMap($('defectCanvas'));openZoom('defects',selected)}};
$('filter').onchange=()=>{page=0;renderAudit()};$('find').oninput=()=>{page=0;renderAudit()};
$('prevPage').onclick=()=>{page--;renderAudit()};$('nextPage').onclick=()=>{page++;renderAudit()};
document.ondragover=e=>e.preventDefault();document.ondrop=e=>{e.preventDefault();openPhoto(e.dataTransfer.files[0])};
new ResizeObserver(()=>{if(!$('sourcePanel').classList.contains('compact'))resizeSource()}).observe($('sourceView'));
window.addEventListener('resize',()=>{if($('zoomDialog').open){const r=$('zoomViewport').getBoundingClientRect();$('zoomCanvas').width=r.width;$('zoomCanvas').height=r.height;drawZoom()}});
localize();
