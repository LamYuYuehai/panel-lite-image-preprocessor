/* Interface text only. Locale never enters the image-processing parameters. */
'use strict';
const PanelI18n=(()=>{
  const languages=Object.freeze({'zh-CN':0,ja:1,en:2});
  const catalog={
    pageTitle:['Panel Lite Image Preprocessor V2.4 · 网页版','Panel Lite Image Preprocessor V2.4 · ブラウザー版','Panel Lite Image Preprocessor V2.4 · Web Edition'],
    subtitle:['图像预处理 V2.2 · 网页版','画像前処理 V2.2 · ブラウザー版','Image Preprocessor V2.4 · Web Edition'],
    health:['V2.2 · 本机浏览器处理 · 图片不上传','V2.2 · ブラウザー内で処理 · 画像は送信されません','V2.2 · Processed on your device · No image uploads'],
    language:['界面语言','表示言語','Interface language'],
    toolCenter:['← 工具中心','← ツール一覧','← Tool Center'],
    import:['导入图片','画像を読み込む','Import Image'],
    reselect:['重新选四角','四隅を選び直す','Reselect Corners'],
    resetRoi:['整图ROI','画像全体のROI','Full Image ROI'],
    roiHint:['在原图视图拖动四角。顺序为左上、右上、右下、左下。滚轮缩放，拖动画面平移。','原画像の四隅をドラッグします。順序は左上、右上、右下、左下です。ホイールで拡大・縮小し、画面をドラッグして移動します。','Drag the four corners in Original view: top left, top right, bottom right, bottom left. Scroll to zoom; drag the image to pan.'],
    processingMode:['预处理模式','前処理モード','Preprocessing Mode'],
    geometryMode:['几何保持／相位归一化','幾何保持／位相正規化','Geometry-Preserving / Phase Normalization'],
    modeHint:['共享百分位与MAD标准，多尺度结构保持。相位模式采用DoG、LoG与梯度一致性。','共通のパーセンタイルとMAD基準で多尺度の構造を保持します。位相モードにはDoG、LoG、勾配の整合性を使用します。','Shared percentile and MAD references preserve structure across scales. Phase mode uses DoG, LoG and gradient consistency.'],
    tileSize:['切片大小','タイルサイズ','Tile Size'],
    overlap:['重叠比例','重なり率','Overlap'],
    step:['切片步长 {step} px · 处理比例 1.0','タイル間隔 {step} px · 処理倍率 1.0','Tile Step {step} px · Processing Scale 1.0'],
    backgroundRadius:['背景半径','背景推定半径','Background Radius'],
    auto:['自动','自動','Auto'],
    radiusHint:['0为自动，手动值单位为矫正后像素。自动背景尺度约为纹理周期的6倍。','0は自動設定です。手動値の単位は補正後のピクセルです。自動設定では模様の周期の約6倍を使用します。','0 selects automatic estimation. Manual values use rectified pixels. The automatic background scale is about 6 times the pattern pitch.'],
    grayPreservation:['灰度保留','階調の保持','Gray Preservation'],
    structurePreservation:['结构保留','構造の保持','Structure Preservation'],
    reflectionSuppression:['反光抑制','反射の抑制','Reflection Suppression'],
    polarity:['前景模式','対象の明暗','Target Polarity'],
    bright:['亮色目标','明るい対象','Bright Target'],
    dark:['暗色目标','暗い対象','Dark Target'],
    polarityHint:['原照中的亮图案选亮色目标；白底深色图案选暗色目标。','元画像の明るい模様には「明るい対象」、白い背景の暗い模様には「暗い対象」を選びます。','Choose Bright Target for bright patterns in the source; choose Dark Target for dark patterns on a white background.'],
    binarization:['最终二值化','最終二値化','Final Binarization'],
    globalThreshold:['全局阈值','全体しきい値','Global Threshold'],
    adaptiveThreshold:['自适应阈值（完整融合图）','適応しきい値（結合後の画像全体）','Adaptive Threshold (Full Fused Image)'],
    finalThreshold:['最终阈值','最終しきい値','Final Threshold'],
    adaptiveRadius:['自适应半径','適応半径','Adaptive Radius'],
    adaptiveOffset:['自适应偏移','適応オフセット','Adaptive Offset'],
    invert:['反转（最终二值图）','反転（最終二値画像）','Invert (Final Binary)'],
    outputHint:['默认输出连续灰度图。反光只抑制，信息不足保留灰色或原始可见的低对比度。最终阈值只作用于二值图。','既定の出力は連続階調の画像です。反射は抑制のみ行い、情報が不足する部分は灰色または元画像に残る低コントラストで保持します。最終しきい値は二値画像にのみ適用します。','Continuous grayscale is the default. Reflections are suppressed; uncertain regions retain gray or visible low contrast. The final threshold affects only Binary.'],
    process:['处理 · 从原图重建','処理 · 原画像から再構成','Process · Rebuild from Original'],
    imageViews:['图片视图','画像表示','Image Views'],
    original:['原图','原画像','Original'],
    processed:['处理图','処理画像','Processed'],
    binary:['二值图','二値画像','Binary'],
    fit:['适合窗口','画面に合わせる','Fit to Window'],
    canvasLabel:['原图四角ROI与当前最终图片','原画像の四隅ROIと現在の最終画像','Original four-corner ROI and current final image'],
    empty:['导入图片，选择四角ROI','画像を読み込み、四隅ROIを選択','Import an image and select the four-corner ROI'],
    localHint:['直接导入图片 · 全部在本机处理','画像を直接読み込み · すべて端末内で処理','Import directly · Everything runs on your device'],
    export:['输出当前图片','現在の画像を保存','Export Current Image'],
    noImage:['尚未导入图片','画像が読み込まれていません','No image imported'],
    grayscaleInfo:[' · 8-bit灰度',' · 8-bitグレースケール',' · 8-bit grayscale'],
    topLeft:['左上','左上','Top left'],
    topRight:['右上','右上','Top right'],
    bottomRight:['右下','右下','Bottom right'],
    bottomLeft:['左下','左下','Bottom left'],
    welcome:['192像素切片、75%重叠。每次处理从原始导入图片开始，只输出当前最终图片。','192ピクセルのタイル、重なり率75%。毎回、最初に読み込んだ原画像から処理し、現在の最終画像のみを保存します。','192 px tiles, 75% overlap. Each run starts from the original import; only the current final image is exported.'],
    dirty:['参数或ROI已更改，请点击处理生成新的最终图片。','設定またはROIが変更されました。「処理」で最終画像を更新してください。','Parameters or ROI changed. Click Process to generate a new final image.'],
    readFailed:['图片读取失败。','画像の読み込みに失敗しました。','Could not read the image.'],
    decodeFailed:['浏览器无法解码此图片，请使用PNG、JPEG、BMP或WebP。','この画像をブラウザーで開けません。PNG、JPEG、BMP、WebPを使用してください。','The browser cannot decode this image. Use PNG, JPEG, BMP or WebP.'],
    needOriginal:['请先导入原始图片。','先に原画像を読み込んでください。','Import the original image first.'],
    needCorners:['请先选择四个ROI角点。','先にROIの四隅を選択してください。','Select all four ROI corners first.'],
    needProcess:['请先从原图运行处理。','先に原画像から処理を実行してください。','Run Process from the original image first.'],
    processFailed:['图片处理失败。','画像処理に失敗しました。','Image processing failed.'],
    workerFailed:['本机图像线程无法完成处理：{message}','端末内の画像処理スレッドで処理できませんでした：{message}','The local image worker could not complete processing: {message}'],
    encoding:['正在本机编码完整单通道灰度PNG…','端末内で原寸の単チャンネル・グレースケールPNGを作成中…','Encoding the full-size, single-channel grayscale PNG on your device…'],
    progress:['{stage}\n保持原始几何坐标；全部计算仅在本机进行。','{stage}\n元の幾何座標を保持します。計算はすべて端末内で行います。','{stage}\nOriginal geometry is preserved. All computation runs on your device.'],
    invalidQuad:['四边形不能交叉或凹陷，请按四角顺序选择。','四角形が交差または凹形にならないよう、四隅を順番に選択してください。','The quadrilateral must not cross or be concave. Select the corners in order.'],
    imageTooLarge:['图片最多支持3600万像素。','画像は最大3,600万ピクセルまで対応しています。','Images up to 36 million pixels are supported.'],
    imported:['已导入图片。请核对四个角点，点击处理进行透视矫正与灰度重建。','画像を読み込みました。四隅を確認し、「処理」で透視補正と階調の再構成を実行してください。','Image imported. Check the four corners, then click Process for perspective correction and grayscale reconstruction.'],
    selectCorners:['依次点击左上、右上、右下、左下四个角。','左上、右上、右下、左下の順に四隅をクリックしてください。','Click the four corners: top left, top right, bottom right, bottom left.'],
    starting:['从最初导入的原始图片重新开始处理…','最初に読み込んだ原画像から処理を開始…','Starting again from the originally imported image…'],
    complete:['处理完成。当前为完整连续灰度图；图片处理与PNG编码全部在本机完成，图片不上传。','処理が完了しました。現在の表示は画像全体の連続階調です。画像処理とPNG作成は端末内で完了し、画像は送信されません。','Processing complete. The full continuous grayscale image is displayed. Image processing and PNG encoding stay on your device; images are not uploaded.'],
    needImage:['请先导入图片。','先に画像を読み込んでください。','Import an image first.'],
    thresholding:['对完整融合灰度图执行一次最终阈值…','結合後の階調画像全体に最終しきい値を1回適用中…','Applying the final threshold once to the full fused grayscale image…'],
    binaryReady:['完整最终二值图：黑色目标、白色背景、灰色128不确定。','画像全体の最終二値画像：対象は黒、背景は白、不確かな部分は灰色128です。','Full final binary image: black target, white background, gray 128 for uncertainty.'],
    grayReady:['当前为完整连续灰度图。','現在の表示は画像全体の連続階調です。','The full continuous grayscale image is displayed.'],
    needFinal:['请先显示当前最终图片。','先に現在の最終画像を表示してください。','Display the current final image first.'],
    exported:['已输出当前最终图片 preprocessed_current.png。单通道8-bit灰度PNG，保持完整矫正尺寸。','現在の最終画像を preprocessed_current.png として保存しました。単チャンネル8-bitグレースケールPNGで、補正後の原寸を保持します。','Exported the current final image as preprocessed_current.png: single-channel 8-bit grayscale PNG at the full rectified size.'],
    useWebsite:['请打开部署后的网页地址使用。','公開されたウェブページのURLから開いてください。','Open the deployed website URL to use this tool.'],
    stageRectify:['原图透视矫正…','原画像の透視補正中…','Correcting the original image perspective…'],
    stageBackground:['原始光度置信度与连续背景场…','原画像の明暗の信頼度と連続背景場を推定中…','Estimating source confidence and the continuous background field…'],
    stageNormalize:['低频分离、共享百分位与MAD归一化…','低周波を分離し、共通のパーセンタイルとMADで正規化中…','Separating low frequencies and normalizing with shared percentile and MAD references…'],
    stageStructure:['多尺度DoG / LoG / 梯度结构保持…','多尺度DoG・LoG・勾配による構造保持処理中…','Preserving structure with multiscale DoG, LoG and gradients…'],
    stageFuse:['同坐标Gain/Offset校正与Hann重叠融合…','共通座標でゲイン・オフセットを補正し、Hann窓で重複領域を結合中…','Matching gain and offset in the same coordinates and blending Hann overlaps…'],
    stageReconstruct:['完整灰度重建与反光抑制…','画像全体の階調を再構成し、反射を抑制中…','Reconstructing full grayscale and suppressing reflections…'],
    backgroundWarning:['背景半径：{radius} px；局部百分位/MAD窗口半径：{localRadius} px。','背景推定半径：{radius} px、局所パーセンタイル・MAD窓半径：{localRadius} px。','Background radius: {radius} px; local percentile/MAD window radius: {localRadius} px.'],
    reflectionWarning:['反光只抑制；完全过曝或缺失信息保留灰色128。','反射は抑制のみ行います。完全に露出過多または情報が失われた部分は灰色128で保持します。','Reflections are suppressed only. Fully overexposed or missing information stays gray 128.'],
    degenerateCorners:['四角退化，请重新选择。','四隅が重なるか一直線上にあります。選び直してください。','The corners are degenerate. Select them again.'],
    invalidSourceSize:['无效的原始图片尺寸。','原画像のサイズが無効です。','Invalid original image dimensions.'],
    cornersOutside:['四个ROI角点必须在原图内。','ROIの四隅は原画像の内側で指定してください。','All four ROI corners must be inside the original image.'],
    concaveRoi:['ROI不能交叉或凹陷。','ROIが交差または凹形にならないようにしてください。','The ROI must not cross or be concave.'],
    roiTooSmall:['ROI太小。','ROIが小さすぎます。','The ROI is too small.'],
    invalidRectifiedSize:['矫正尺寸超出范围。','補正後のサイズが許容範囲を超えています。','Rectified dimensions are outside the supported range.'],
    invalidTile:['无效的切片大小或重叠比例。','タイルサイズまたは重なり率が無効です。','Invalid Tile Size or Overlap.'],
    invalidParams:['预处理参数超出范围。','前処理の設定値が許容範囲を超えています。','Preprocessing parameters are outside the supported range.'],
    invalidPolarity:['请选择亮色目标或暗色目标。','明るい対象または暗い対象を選択してください。','Select Bright Target or Dark Target.'],
    invalidThreshold:['无效的最终阈值。','最終しきい値が無効です。','Invalid final threshold.'],
    invalidTask:['未知图片处理请求。','画像処理の要求が不明です。','Unknown image-processing request.'],
    invalidPng:['无效的灰度PNG尺寸或像素长度。','グレースケールPNGのサイズまたは画素数が無効です。','Invalid grayscale PNG dimensions or pixel length.']
  };
  Object.assign(catalog,{"pythonContours": ["Python / OpenCV 轮廓流程", "Python / OpenCV 輪郭処理", "Python / OpenCV Contour Pipeline"], "pythonHint": ["在后台 Worker 中运行 Python、NumPy、SciPy 与 OpenCV。首次加载需要时间，图片留在本机。", "バックグラウンド Worker で Python、NumPy、SciPy、OpenCV を実行します。初回読込には時間がかかります。画像は端末に保持されます。", "Runs Python, NumPy, SciPy and OpenCV in a background Worker. The first load may take a moment. Images stay on this device."], "contourOverlay": ["轮廓叠加图", "輪郭オーバーレイ", "Contour Overlay"], "finalResult": ["最终结果", "最終結果", "Final Result"], "cancel": ["取消处理", "処理を中止", "Cancel"], "cancelled": ["处理已取消；未提交任何部分结果。", "処理を中止しました。途中結果は適用されません。", "Processing cancelled; no partial results were committed."], "minimumArea": ["最小面积", "最小面積", "Minimum Area"], "maximumArea": ["最大面积", "最大面積", "Maximum Area"], "minimumWidth": ["最小宽度", "最小幅", "Minimum Width"], "maximumWidth": ["最大宽度", "最大幅", "Maximum Width"], "minimumHeight": ["最小高度", "最小高さ", "Minimum Height"], "maximumHeight": ["最大高度", "最大高さ", "Maximum Height"], "contrast": ["对比度", "コントラスト", "Contrast"], "noiseRemoval": ["降噪半径", "ノイズ除去半径", "Noise Removal"], "morphology": ["形态学", "モルフォロジー", "Morphology"], "none": ["无", "なし", "None"], "open": ["开运算", "オープニング", "Opening"], "close": ["闭运算", "クロージング", "Closing"], "open_close": ["开后闭", "オープニング→クロージング", "Opening + Closing"], "morphologySize": ["形态学核尺寸", "カーネルサイズ", "Morphology Kernel Size"], "localBlockSize": ["局部窗口大小", "局所ブロックサイズ", "Local Block Size"], "overlapSuppression": ["删除重复并约束重叠", "重複除去と重なり抑制", "Overlap Suppression"], "overlapIoU": ["重复 IoU 阈值", "重複 IoU しきい値", "Duplicate IoU Threshold"], "borderExclusion": ["排除接触 ROI 边缘的轮廓", "ROI 境界の輪郭を除外", "Border Exclusion"], "includeInternal": ["显示内部轮廓", "内部輪郭を含める", "Include Internal Contours"], "fitOuter": ["拟合照片支持的外部边界", "画像根拠のある外周をフィット", "Fit Photo-Supported Outer Boundary"], "featurePitch": ["图案间距（0 为自动）", "パターン間隔（0＝自動）", "Feature Pitch (0 = Auto)"], "outputWidth": ["矫正宽度（0 为自动）", "補正後の幅（0＝自動）", "Rectified Width (0 = Auto)"], "outputHeight": ["矫正高度（0 为自动）", "補正後の高さ（0＝自動）", "Rectified Height (0 = Auto)"], "unitsHint": ["面积、宽高筛选与导出坐标均为原图像素。背景、间距和局部窗口采用矫正像素。0/0 输出尺寸为自动。", "面積・幅・高さの条件と出力座標は原画像の画素単位です。背景・間隔・局所窓は補正画像の画素単位です。出力寸法 0/0 は自動です。", "Area/size filters and exported coordinates use source image pixels. Background, pitch and local windows use rectified pixels. Output dimensions 0/0 select automatic sizing."], "otsu": ["全图 Otsu", "全体 Otsu", "Global Otsu"], "manual": ["手动全局阈值", "手動全体しきい値", "Manual Global Threshold"], "adaptive": ["全图自适应阈值", "全体の適応しきい値", "Full-Image Adaptive Threshold"], "showLines": ["轮廓线", "輪郭線", "Contour Lines"], "showBoxes": ["矩形框", "矩形枠", "Bounding Boxes"], "showIds": ["编号", "番号", "IDs"], "showReview": ["包含待核轮廓", "要確認の輪郭も表示", "Show Review Contours"], "results": ["轮廓数据", "輪郭データ", "Contour Data"], "emptyResults": ["处理完成后在此显示轮廓数据。", "処理後に輪郭データを表示します。", "Contour data appears here after processing."], "contourCount": ["{count} 个轮廓 · {review} 个待核 · {seconds} 秒", "輪郭 {count} 件 · 要確認 {review} 件 · {seconds} 秒", "{count} contours · {review} for review · {seconds} s"], "coordinateHint": ["坐标：原始图像像素中心（从 0 开始）。待核表示图像证据不足，不代表已确认缺陷。", "座標：原画像の画素中心（0 始まり）。要確認は画像根拠が不足していることを示し、欠陥の確定ではありません。", "Coordinates: original image pixel centers, zero-based. Review indicates uncertain image evidence, not a confirmed defect."], "id": ["编号", "ID", "ID"], "x": ["X", "X", "X"], "y": ["Y", "Y", "Y"], "width": ["宽度", "幅", "Width"], "height": ["高度", "高さ", "Height"], "area": ["面积", "面積", "Area"], "perimeter": ["周长", "周長", "Perimeter"], "centroidX": ["质心 X", "重心 X", "Centroid X"], "centroidY": ["质心 Y", "重心 Y", "Centroid Y"], "circularity": ["圆度", "円形度", "Circularity"], "status": ["状态", "状態", "Status"], "valid": ["有效", "有効", "Valid"], "review": ["待核", "要確認", "Review"], "external": ["外部", "外側", "External"], "internal": ["内部", "内側", "Internal"], "previous": ["上一页", "前へ", "Previous"], "next": ["下一页", "次へ", "Next"], "page": ["第 {page} / {pages} 页", "{page} / {pages} ページ", "Page {page} / {pages}"], "selected": ["已选轮廓 {id} · {kind} · {status}", "選択中 {id} · {kind} · {status}", "Selected contour {id} · {kind} · {status}"], "exportType": ["导出内容", "出力内容", "Export Content"], "currentImage": ["当前最终图片", "現在の最終画像", "Current Final Image"], "overlayPng": ["轮廓叠加图 PNG", "輪郭オーバーレイ PNG", "Contour Overlay PNG"], "binaryPng": ["二值图 PNG", "二値画像 PNG", "Binary PNG"], "grayPng": ["预处理图 PNG", "前処理画像 PNG", "Preprocessed PNG"], "contourJson": ["轮廓数据 JSON", "輪郭データ JSON", "Contour Data JSON"], "contourCsv": ["轮廓数据 CSV", "輪郭データ CSV", "Contour Data CSV"], "paramsJson": ["当前参数 JSON", "現在のパラメータ JSON", "Current Parameters JSON"], "stageImages": ["中间阶段图片 ZIP", "中間段階画像 ZIP", "Intermediate Stage Images ZIP"], "rerunHint": ["参数已改变，请重新处理原图。旧结果不可导出。", "パラメータが変更されました。原画像から再処理してください。以前の結果は出力できません。", "Parameters changed. Reprocess from the original image; previous results cannot be exported."], "pythonComplete": ["Python 处理完成。点击轮廓或表格行可互相定位。", "Python 処理が完了しました。輪郭と表の行をクリックして相互に選択できます。", "Python processing complete. Click a contour or table row to select its counterpart."], "uncertain_photo_regions": ["过曝或证据不足区域保留为灰色，未生成缺失图案。", "白飛び・根拠不足の領域はグレーで保持し、欠けた模様は生成していません。", "Clipped or unsupported regions remain gray; missing patterns were not generated."], "review_contours": ["部分轮廓边界证据不足或受共同分隔约束，请在原图核对。", "一部の輪郭は根拠不足、または共通分離境界の制約があります。原画像で確認してください。", "Some boundaries have weak evidence or a shared separator constraint; inspect them against the original image."], "runtime": ["加载 Python / WebAssembly 运行时", "Python / WebAssembly を読込中", "Loading Python / WebAssembly Runtime"], "packages": ["加载 NumPy / SciPy / OpenCV / GEOS", "NumPy / SciPy / OpenCV / GEOS を読込中", "Loading NumPy / SciPy / OpenCV / GEOS"], "rectify": ["原图与透视矫正", "原画像の透視補正", "Original Image and Perspective Correction"], "background": ["局部背景场与统一灰度融合", "局所背景場と共通グレーの融合", "Local Background Field and Shared Gray Fusion"], "binaryStage": ["完整图统一二值化", "全体画像の二値化", "Full-Image Binarization"], "contours": ["识别与拟合照片轮廓", "画像輪郭の検出・フィット", "Detecting and Fitting Photo Contours"], "ownership": ["删除重复、嵌套与重叠裁决", "重複・包含の除去と重なり調整", "Duplicate, Nested and Overlap Resolution"], "completeStage": ["处理完成", "処理完了", "Processing Complete"], "downloaded": ["已输出所选结果。", "選択した結果を出力しました。", "Selected result exported."], "noContourAtPoint": ["此处没有可见轮廓。", "この位置に表示中の輪郭はありません。", "No visible contour at this point."], "pipelineProgress": ["{stage} · {percent}% {detail}", "{stage} · {percent}% {detail}", "{stage} · {percent}% {detail}"], "exportBusy": ["正在编码所选导出内容…", "選択した出力をエンコード中…", "Encoding selected export…"]});
  Object.assign(catalog,{"outputDimensions": ["矫正输出尺寸", "補正後の出力サイズ", "Rectified Output Dimensions"], "splitMerged": ["分离粘连主体（距离变换＋分水岭）", "接触した主体を分離（距離変換＋分水嶺）", "Split Touching Bodies (Distance + Watershed)"], "boundingBoxDetail": ["外接框 [{box}] · {count} 个顶点", "外接矩形 [{box}] · 頂点 {count} 個", "Bounding Box [{box}] · {count} vertices"]});
  Object.assign(catalog,{exportSelected:['输出所选结果','選択した結果を出力','Export Selected Result']});
  /* missing-points-v1.1 */
  Object.assign(catalog,{"edgeRefinement": ["边缘亚像素细化", "境界のサブピクセル精密化", "Subpixel Edge Refinement"], "labelSize": ["编号字号（屏幕像素）", "ID 文字サイズ（画面 px）", "ID Size (Screen px)"], "annotated_source_warning": ["此输入可能已含彩色轮廓或处理结果。原图自带的绿色线不属于本次检测，可能没有编号，并会干扰拟合。请优先导入未标注原照；程序不会伪造被标注遮盖的像素。", "入力に描画済み輪郭や処理結果が含まれる可能性があります。元画像の緑線は今回の検出とは別で、ID がなくフィットを妨げることがあります。未注釈の元写真を優先してください。隠れた画素は生成しません。", "This input may already contain drawn contours or processed results. Green lines baked into the source are not current detections, may have no ID and can distort fitting. Prefer the unannotated original photo; hidden pixels are not fabricated."], "findMissing": ["一键定位缺失点", "未検出・欠落候補を一括検索", "Locate Missing Points"], "missingPoints": ["缺失点候选与原图位置", "未検出・欠落候補と元画像座標", "Missing-Point Candidates and Source Positions"], "missingHint": ["红色：图中可见但疑似漏检；紫色：邻域排列提示的疑似缺位，不能直接认定物理缺失。点击候选可放大定位。置信度是算法评分；候选不会自动并入有效轮廓，也不会补画图片。", "赤：画像中に見える未検出候補。紫：周囲の配列が示す欠落候補で、実際の欠落の確定ではありません。クリックで拡大表示します。信頼度はアルゴリズムの評価値です。候補を有効輪郭へ自動追加したり模様を生成したりしません。", "Red: visible but potentially untraced structure. Purple: a gap suggested by neighboring patterns, not confirmed physical absence. Click to zoom to its position. Confidence is an algorithm score. Candidates are never automatically added to valid contours or drawn into image pixels."], "missingReady": ["已定位 {count} 个待核候选；点击列表或“下一候选点”查看原图位置。", "要確認の候補 {count} 件を定位しました。表または「次の候補」で元画像の位置を確認できます。", "Located {count} review candidates. Click a row or Next Candidate to inspect the original-image position."], "missingSummary": ["共 {count} 个候选 · 可见漏检 {visible} 个 · 规则缺位待核 {gaps} 个", "候補 {count} 件 · 可視の未検出 {visible} 件 · 配列上の欠落候補 {gaps} 件", "{count} candidates · {visible} visible/untraced · {gaps} unconfirmed pattern gaps"], "missingKind": ["候选类型", "候補の種類", "Candidate Type"], "confidence": ["置信度", "信頼度", "Confidence"], "minimumConfidence": ["最低置信度", "最小信頼度", "Minimum Confidence"], "allMissing": ["显示全部候选", "すべての候補", "All Candidates"], "visible_untraced": ["可见但疑似漏检", "可視の未検出候補", "Visible / Untraced"], "pattern_gap": ["规则缺位（未确认）", "配列の欠落候補（未確定）", "Pattern Gap (Unconfirmed)"], "nextMissing": ["下一候选点", "次の候補", "Next Candidate"], "showMissingMarkers": ["显示缺失候选标记", "候補マーカーを表示", "Show Candidate Markers"], "missingSelected": ["候选 {id} · {kind} · 原图位置 ({x}, {y}) · 置信度 {confidence}%", "候補 {id} · {kind} · 元画像座標 ({x}, {y}) · 信頼度 {confidence}%", "Candidate {id} · {kind} · Source ({x}, {y}) · Confidence {confidence}%"], "noMissing": ["当前条件下没有可靠的缺失候选。反光、边缘截断或排列不规则时，程序不会强造缺位点。", "現在の条件で信頼できる候補はありません。反射・境界の切断・不規則配列から欠落点を強制生成しません。", "No reliable candidates under the current conditions. Glare, truncated borders and irregular patterns do not justify inventing missing sites."], "missing_insufficient_pattern": ["可靠轮廓不足，暂不能建立缺位邻域。", "信頼できる輪郭が不足し、欠落候補の近傍を構築できません。", "Too few reliable contours to establish a missing-site neighborhood."], "missing_review_only": ["缺位候选仅供复核，不代表确认缺陷。", "候補は確認用であり、欠陥の確定ではありません。", "Missing-site candidates are for review, not confirmed defects."], "visible_structure_not_in_current_contours": ["原照中存在结构响应，但当前有效轮廓未覆盖。", "元写真に構造応答がありますが、現在の輪郭に含まれていません。", "Photo structure is present but is not covered by the current contours."], "photo_and_neighbor_consensus": ["照片结构与多个相邻方向的排列共识一致。", "画像構造と複数方向の近傍配列が一致しています。", "Photo structure agrees with independent neighboring pattern directions."], "expected_position_not_confirmed_missing": ["邻域推测的位置；缺位、反光、遮挡或弱对比度仍需人工区分。", "近傍が予測した位置です。欠落・反射・遮蔽・低コントラストは目視で区別してください。", "A position inferred from its neighborhood; absence, glare, occlusion and weak contrast still require visual distinction."], "findMissingFirst": ["请先点击“一键定位缺失点”。", "先に候補の一括検索を実行してください。", "Run Locate Missing Points first."], "missingJson": ["缺失候选数据 JSON", "候補データ JSON", "Missing Candidate Data JSON"], "missingCsv": ["缺失候选数据 CSV", "候補データ CSV", "Missing Candidate Data CSV"], "pointHint": ["悬停可核对本次轮廓编号；放大后编号更易分辨。", "ポインターを重ねると今回の輪郭 ID を確認できます。拡大すると ID が読みやすくなります。", "Hover to verify the current contour ID. Zoom in to separate dense labels."], "hoverContour": ["本次轮廓 {id} · 原图质心 ({x}, {y})", "今回の輪郭 {id} · 元画像重心 ({x}, {y})", "Current contour {id} · Source centroid ({x}, {y})"], "hoverNoContour": ["位置 ({x}, {y}) 未匹配本次轮廓；原图自带绿线不等于本次检出。", "位置 ({x}, {y}) に今回の輪郭はありません。元画像の緑線は今回の検出とは限りません。", "No current contour at ({x}, {y}); a green line in the source is not necessarily a current detection."], "missingPhoto": ["多尺度照片结构查漏", "多尺度画像構造から未検出を検索", "Scanning Multi-Scale Photo Structure"], "missingGrid": ["邻域排列共识与缺位复核", "近傍配列の合意と欠落候補の確認", "Checking Neighbor Pattern Consensus"], "missingComplete": ["缺失候选定位完成", "候補の定位が完了", "Missing-Point Localization Complete"], "contourPolarityHint": ["亮圆点选择 Bright；白/灰背景的黑圆环选择 Dark。若要保留被图片边缘截断的轮廓，请关闭“排除接触 ROI 边缘的轮廓”；截断部分会保留为待核。", "明るい点は Bright、白・グレー背景の黒い輪郭は Dark を選択します。画像端で切れた輪郭を残すには境界除外をオフにしてください。切断部分は要確認になります。", "Use Bright for light dots and Dark for black rings on a white/gray background. To keep truncated border contours, turn off Border Exclusion; partial boundaries remain for review."]});
  Object.assign(catalog,{
    sizeReady:['矫正尺寸：{width} × {height}（{mp} MP；上限16 MP）。掩膜/标签 {analysisScale}×：{analysisMP} 百万采样像素，至少占用 {minimumRasterMB} MB；完整处理还需额外内存。导出坐标仍对应原图。','補正サイズ：{width} × {height}（{mp} MP、上限16 MP）。マスク・ラベル {analysisScale}×：{analysisMP}百万解析画素、最低 {minimumRasterMB} MB。処理には追加メモリーが必要です。出力座標は原画像のままです。','Rectified size: {width} × {height} ({mp} MP; limit 16 MP). Mask/labels at {analysisScale}×: {analysisMP} million samples, at least {minimumRasterMB} MB; processing needs additional memory. Export coordinates still use the original image.'],
    sizeExceeded:['矫正尺寸为 {width} × {height}（{pixels} 像素，{mp} MP），超过浏览器的 1600 万像素上限。请选择下方推荐尺寸，或手动设置宽高后再点击 Process。原图未被缩小。','補正サイズ {width} × {height}（{pixels}画素、{mp} MP）がブラウザー上限の16 MPを超えています。下の推奨サイズを選ぶか、幅と高さを設定してからProcessを押してください。原画像は縮小されていません。','Rectified size {width} × {height} ({pixels} pixels, {mp} MP) exceeds the 16 MP browser limit. Choose the recommended size below, or set both dimensions, then click Process. The original image has not been resized.'],
    sizeSideExceeded:['矫正尺寸为 {width} × {height}，单边超过 8192 像素上限。请选择推荐尺寸，或手动设置宽高。','補正サイズ {width} × {height} の辺が8192画素の上限を超えています。推奨サイズか手動設定を使用してください。','Rectified size {width} × {height} exceeds the 8192-pixel side limit. Use the recommended size or set both dimensions.'],
    sizeTooSmall:['矫正尺寸 {width} × {height} 太小；每边至少需要 16 像素。请调整 ROI 或输出尺寸。','補正サイズ {width} × {height} が小さすぎます。各辺16画素以上にしてください。','Rectified size {width} × {height} is too small; each side needs at least 16 pixels. Adjust the ROI or output dimensions.'],
    sizePairRequired:['宽度和高度必须同时填写；两项都设为 0 时使用自动尺寸。','幅と高さを両方指定してください。両方0で自動サイズになります。','Set both width and height, or set both to 0 for automatic sizing.'],
    sizeInvalid:['矫正宽高必须为非负整数。','補正後の幅と高さは0以上の整数で指定してください。','Rectified width and height must be nonnegative integers.'],
    analysisScaleInvalid:['分析栅格倍数必须为1、2、3或4；程序不会自动调整。','解析格子倍率は1・2・3・4から選んでください。自動変更はしません。','Choose analysis raster scale 1, 2, 3 or 4; it is never changed automatically.'],
    sizeMemoryNotice:['这是完整分辨率的大图，处理可能耗时较长或超出浏览器可用内存。可显式选择推荐尺寸；程序不会自动缩小图片或降低栅格倍数。','原解像度の大きな画像です。時間がかかる場合や、ブラウザーの利用可能メモリーを超える場合があります。必要なら推奨サイズを明示的に選択してください。画像・格子倍率の自動縮小はしません。','This is a large full-resolution image and may take longer or exceed available browser memory. You may explicitly choose the recommended dimensions; image size and raster scale are never reduced automatically.'],
    applyRecommendedSize:['采用保持比例的 {recommendedWidth} × {recommendedHeight} 处理尺寸（降低分辨率）','縦横比を保つ {recommendedWidth} × {recommendedHeight} を使用（解像度を下げる）','Use proportionate {recommendedWidth} × {recommendedHeight} processing size (lower resolution)'],
    sizeAccepted:['处理尺寸已设为 {width} × {height}。请点击 Process。原图和 ROI 未改变，坐标仍使用原图像素；较低分辨率可能损失细小结构。','処理サイズを {width} × {height} に設定しました。Processを押してください。原画像・ROI・原画像座標は保持されます。小さな構造の精度は低下する場合があります。','Processing size set to {width} × {height}. Click Process. Original pixels, ROI and source-coordinate units are retained; lower resolution can lose fine detail.'],
    pythonValidation:['输入或参数不符合处理要求：{message}','入力またはパラメーターを確認してください：{message}','Check the input or processing parameters: {message}']
  });
  /* joint-fit-v1.2 */
  Object.assign(catalog,{
    boundaryTarget:['目标边界','対象の境界','Boundary Target'],
    jointSearchGap:['联合搜索间隙（矫正像素）','共同探索の間隔（補正画素）','Joint Search Gap (Rectified px)'],
    separationGap:['最终最小间隙（矫正像素）','最終の最小間隔（補正画素）','Final Minimum Gap (Rectified px)'],
    analysisRasterScale:['选择掩膜／标签栅格倍数','選択マスク・ラベルの格子倍率','Mask / Label Analysis Raster Scale'],
    autoScale:['自动拍摄尺度 · 更新背景、尺寸上限与拆分策略','写真スケールを自動判定 · 背景・サイズ上限・分割方式を更新','Auto photographic scale · updates background, size limits and splitting strategy'],
    autoScaleHint:['仅可靠的大尺寸闭合图案触发自动覆盖。启用拆分时，大主体由原图中心驱动拆分。取消勾选可编辑背景、噪声和最大尺寸并恢复常规拆分；原手动输入会保留。','信頼できる大きな閉じた模様がある場合のみ自動設定します。分割が有効な大きな対象は元画像の中心情報で分割します。オフにすると背景・ノイズ・最大サイズを編集でき、通常の分割方式に戻ります。入力値は保持されます。','Only reliable large closed shapes trigger automatic overrides. When splitting is enabled, large bodies use original-photo centers. Turn off to edit background, noise and maximum sizes and restore the standard splitting path; entered values are retained.'],
    autoScalePhotoSplit:['大主体拆分使用原图中心。','大きな対象の分割には元画像の中心情報を使用します。','Large-body splitting uses original-photo centers.'],
    autoScaleApplied:['自动近拍参数：背景半径 {backgroundRadius} 矫正像素；噪声 {noiseRemoval} 矫正像素；最大面积 {maximumArea} 原图像素²；最大宽/高 {maximumWidth}/{maximumHeight} 原图像素。','接写の自動設定：背景半径 {backgroundRadius} 補正画素、ノイズ {noiseRemoval} 補正画素、最大面積 {maximumArea} 元画像画素²、最大幅/高さ {maximumWidth}/{maximumHeight} 元画像画素。','Auto close-up parameters: background radius {backgroundRadius} rectified px; noise {noiseRemoval} rectified px; maximum area {maximumArea} source px²; maximum width/height {maximumWidth}/{maximumHeight} source px.'],
    autoScaleInactive:['自动拍摄尺度未应用；保留原手动参数。取消勾选可编辑被锁定的参数。','写真スケールの自動設定は適用されていません。元の手動値を保持しています。オフにするとロック中の値を編集できます。','Auto photographic scale was not applied; original manual values were retained. Turn off to edit the locked controls.'],
    rasterGridHint:['标签栅格 {scale}×，最终间隙 {gap} 个矫正像素。最终仍须通过真实多边形和 8 邻域标签验收；不修改几何来掩盖接触。','ラベル格子 {scale}×、最終間隔 {gap} 補正画素。確定ポリゴンと8近傍ラベルの検証を必ず行い、接触を隠す形状変更はしません。','Label raster {scale}×, final gap {gap} rectified px. Actual polygon and 8-neighbor label audits still decide acceptance; geometry is not altered to hide contact.'],
    rasterGapWarning:['此栅格倍数与间隙可能产生 8 邻域接触。该间隙下的保守充分倍数为 {minimum}×（当前 {scale}×）。请提高栅格倍数或最终间隙；实际验收失败时不会自动腐蚀轮廓。','この格子倍率と間隔では8近傍で接触する場合があります。この間隔での保守的な十分倍率は {minimum}×（現在 {scale}×）です。倍率または最終間隔を増やしてください。検証失敗を隠す自動収縮はしません。','This raster scale and gap may produce 8-neighbor contact. A conservative sufficient scale at this gap is {minimum}× (current {scale}×). Increase scale or final gap; failed audits never trigger hidden contour erosion.'],
    analysisSizeExceeded:['分析掩膜／标签尺寸为 {width} × {height}（{pixels} 像素），超过 6400 万分析像素上限。请降低分析栅格倍数或明确选择更小的矫正尺寸；图片和栅格倍数均未改变。','解析マスク・ラベルが {width} × {height}（{pixels}画素）となり、6400万解析画素の上限を超えます。格子倍率を下げるか、小さな補正サイズを明示的に選択してください。画像・格子倍率は変更していません。','Analysis mask/labels would be {width} × {height} ({pixels} pixels), above the 64-million-analysis-pixel limit. Reduce analysis raster scale or explicitly choose smaller rectified dimensions; neither image size nor raster scale has been changed.'],
    analysisMaskInfo:['最终多边形选择掩膜：{width} × {height}，分析栅格 {scale}×；矫正平面为 {rectifiedWidth} × {rectifiedHeight}。标签坐标须先换算到矫正平面，再映射原图。','確定ポリゴンの選択マスク：{width} × {height}、解析格子 {scale}×。補正平面：{rectifiedWidth} × {rectifiedHeight}。ラベル座標は補正平面へ変換後、元画像へ写像します。','Final-polygon selection mask: {width} × {height}, analysis raster {scale}×; rectified plane {rectifiedWidth} × {rectifiedHeight}. Label coordinates map through the rectified plane before mapping to the source image.'],
    outerVisibleBoundary:['包含暗环的最外围可见边界','暗いリングを含む最外側の可視境界','Outermost Visible Boundary (Including Dark Rim)'],
    appearanceDefaultBoundary:['根据外观选择边界','外観に基づく境界','Appearance-Based Boundary'],
    jointFit:['启用共同邻域约束拟合','共通の近傍制約でフィット','Joint Neighbor-Constrained Fitting'],
    recoverVisible:['处理时复核可见漏检候选','処理時に可視の未検出候補を再評価','Recheck Visible Misses During Processing'],
    maxRefinementRounds:['最大外层细化轮数','外側の最大反復回数','Maximum Refinement Rounds'],
    diagnostics:['保留浮点阶段供调试导出','診断出力用の浮動小数点段階を保持','Retain Float Stages for Debug Export'],
    jointFitHint:['边界由原图证据、冻结中心和共同邻居分界决定；轮数上限不等于必须执行全部轮次。视觉类别、成像外观与物理角色分别记录；物理角色保持未知。','元画像の根拠・固定中心・共通の近傍境界で外周を選びます。最大回数まで必ず反復するわけではありません。視覚分類・画像外観・物理的役割を別々に記録し、物理的役割は未確定です。','Boundaries use original-image evidence, frozen centers and shared neighbor separators. The maximum is a limit, not a requirement to run every round. Visual class, imaging appearance and physical role are separate; physical role remains unknown.'],
    recoverSelected:['按原图拟合所选可见候选','選択した可視候補を元画像からフィット','Fit Selected Visible Candidate from Photo'],
    recoverAllVisible:['按原图复核筛选后的可见漏检','絞り込んだ可視候補を元画像から一括再評価','Refit Filtered Visible Candidates from Photo'],
    noVisibleRecovery:['请先定位并选择可见漏检候选；未确认的排列缺位不能直接变成对象。','先に可視の未検出候補を検索・選択してください。未確定の配列欠落は対象に変換できません。','Locate or select a visible/untraced candidate first. Unconfirmed pattern gaps cannot be turned into objects.'],
    recoveryRunning:['正在从原始照片重新寻证和拟合…','元写真から根拠を再評価してフィット中…','Rechecking and Fitting from Original Photo…'],
    recoveryComplete:['可见候选复核已完成。请检查实际轮廓、选择掩膜和逐对象 trace；候选不保证全部被接受。','可視候補の再評価が完了しました。実際の輪郭・選択マスク・各対象のトレースを確認してください。全候補の採用は保証されません。','Visible-candidate refitting completed. Inspect the actual contours, accepted mask and object traces; candidates are not guaranteed to be accepted.'],
    candidateBinaryView:['候选二值图（拟合前）','候補の二値画像（フィット前）','Candidate Binary (Pre-Fit)'],
    binaryPng:['候选二值图 PNG（拟合前）','候補の二値画像 PNG（フィット前）','Candidate Binary PNG (Pre-Fit)'],
    acceptedMaskView:['最终轮廓选择掩膜','確定輪郭の選択マスク','Accepted Contour Mask'],
    acceptedMaskPng:['最终轮廓选择掩膜 PNG','確定輪郭の選択マスク PNG','Accepted Contour Mask PNG'],
    debugBundle:['调试包（几何、标签、阶段与溯源）','診断一式（形状・ラベル・段階・出典）','Debug Bundle (Geometry, Labels, Stages and Provenance)'],
    debugExportRunning:['正在打包权威几何与原始类型的阶段数据；uint32 标签使用 NPY…','確定形状と元の型の段階データを梱包中。uint32 ラベルは NPY です…','Packing Authoritative Geometry and Native Stage Types; uint32 Labels Use NPY…'],
    runtimeVersionMismatch:['检测到计算模块版本混用，已在处理前停止。请重新加载完整更新后的应用。详情：{message}','計算モジュールのバージョン混在を検出し、処理前に停止しました。更新済みのアプリ全体を再読み込みしてください。詳細：{message}','Mixed scientific-module versions detected; processing stopped before image computation. Reload the complete updated application. Details: {message}'],
    instanceId:['稳定实例 ID','安定したインスタンス ID','Stable Instance ID'],
    area:['矢量面积（原图 px²）','ベクトル面積（元画像 px²）','Vector Area (Source px²)'],
    rectifiedArea:['矢量面积（矫正 px²）','ベクトル面積（補正 px²）','Vector Area (Rectified px²)'],
    rasterArea:['栅格面积（分析 px²）','ラスタ面積（解析 px²）','Raster Area (Analysis px²)'],
    classColorsHint:['实线颜色按视觉类别区分，橙色表示待核，黄色表示当前选择；颜色不代表物理角色。','実線の色は視覚分類、オレンジは要確認、黄色は選択中を示します。物理的役割は表しません。','Line colors distinguish visual classes; amber means review and yellow means selected. Colors do not represent physical roles.'],
    visualClass:['视觉类别','視覚分類','Visual Class'],
    appearanceMode:['成像外观','画像の外観','Imaging Appearance'],
    physicalRole:['物理角色','物理的役割','Physical Role'],
    unknown:['未知','未確定','Unknown'],
    bright_body:['亮主体','明るい本体','Bright Body'],
    dark_body:['暗色主体','暗い本体','Dark Body'],
    dark_ring:['暗环','暗いリング','Dark Ring'],
    selectedIdentity:['实例 {instanceId} · 类别 {visualClass} · 外观 {appearance} · 物理角色 {role}','インスタンス {instanceId} · 分類 {visualClass} · 外観 {appearance} · 物理的役割 {role}','Instance {instanceId} · Class {visualClass} · Appearance {appearance} · Physical Role {role}'],
    objectTrace:['查看本对象拟合 trace','対象のフィットトレース','Inspect Object Fit Trace'],
    missingHint:['红色是照片中可见但疑似未描出的结构；紫色是未确认的排列缺位。可见候选需经“按原图拟合”及最终几何验收后才可能成为实例；排列缺位保持标记，不补画图案。置信度是算法评分。','赤は写真に見える未検出の可能性がある構造、紫は未確定の配列欠落です。可視候補は元画像から再フィットし、最終形状の検証に通った場合のみインスタンスになります。配列欠落はマーカーのままで模様は生成しません。信頼度は評価値です。','Red marks potentially untraced visible structure; purple marks unconfirmed pattern gaps. Visible candidates become instances only after photo-supported refitting and final geometry checks. Pattern gaps remain markers; no image texture is fabricated. Confidence is an algorithm score.'],
    geometry:['最终权威几何验收','最終の確定形状を検証','Checking Authoritative Final Geometry'],
    centers:['连续响应与一对一中心关联','連続応答と一対一の中心対応','Continuous Responses and One-to-One Center Association'],
    joint:['共同邻居约束边界拟合','共通近傍制約による境界フィット','Joint Neighbor-Constrained Boundary Fitting'],
    jointBoundary:['外边界证据比较与联合暗环搜索','外周の根拠比較と共同リング探索','Outer-Boundary Evidence Comparison and Joint Rim Search'],
    refinement:['同步细化与原图证据比较','同期反復と元画像根拠の比較','Synchronous Refinement and Original-Image Evidence Comparison']
  });
  catalog.raster_sampling_fragmented=[
    '部分精确标签因亚像素细颈呈现多个小岛，仍属于同一实例；没有补桥、侵蚀或移动轮廓。已标记复核，可提高标签采样倍率查看。',
    'サブピクセルの細い接続部により、一部の正確なラベルが複数の小領域に分かれています。同じインスタンスのままで、画素の追加・侵食・輪郭移動はしていません。要確認として表示し、必要に応じてラベルの標本倍率を上げてください。',
    'Some exact label samples have subpixel necks and appear as separate islands of the same instance. No bridges, erosion or contour movement were applied. Flagged contours need review; a finer label sampling scale may help.'
  ];
  Object.assign(catalog,{"pageTitle": ["Panel Lite Image Preprocessor V2.4 · Jet/Drain v3 诊断", "Panel Lite Image Preprocessor V2.4 · Jet/Drain v3 診断", "Panel Lite Image Preprocessor V2.4 · Jet/Drain v3 Diagnostic"], "subtitle": ["图片预处理 V2.2 · Jet/Drain v3 诊断", "画像前処理 V2.2 · Jet/Drain v3 診断", "Image Preprocessor V2.4 · Jet/Drain v3 Diagnostic"], "classifierModel": ["独立类别模型", "独立した種類モデル", "Independent class model"], "classifierOff": ["Off · Classic（关闭分类）", "Off · Classic（分類なし）", "Off · Classic"], "classifierV3": ["Jet / Drain v3 · 诊断候选", "Jet / Drain v3 · 診断候補", "Jet / Drain v3 · Diagnostic candidate"], "classify": ["分类 · 明确运行诊断", "分類 · 診断を明示実行", "Classify · Explicit diagnostic run"], "classifierHint": ["请先处理原图。分类只建议物理类别，不确认对象存在、完整外缘或面积；关闭分类后不再运行模型。", "最初に原画像を処理してください。分類は種類の提案のみで、存在・完全な外周・面積を確認しません。Offでは追加推論を行いません。", "Process the original first. Classification suggests a role only, not existence, a complete outer boundary or area. Off stops further inference."], "classifierUnknown": ["? · 未知", "? · 不明", "? · Unknown"], "classifierDiagnostic": ["分数未经校准，尚无独立准确率证据。Classic 几何和已确认类别保持不变。", "未校正スコアで、独立精度は未検証です。Classic形状と確認済み種類を変更しません。", "Scores are uncalibrated; independent accuracy is not established. Classic geometry and confirmed roles are unchanged."], "classificationRunning": ["正在从原图 RGB 运行 v3 分类，Classic 几何保持不变…", "原RGBからv3分類中です。Classic形状は変更しません…", "Running v3 on original RGB; Classic geometry is unchanged…"], "classificationFailed": ["分类失败，Classic 结果仍保留。{message}", "分類に失敗しました。Classic結果は保持します。{message}", "Classification failed; Classic results are retained. {message}"], "classificationReady": ["当前诊断建议：Jet {Jet} · Drain {Drain} · 未知 {unknown}；不是对象存在或准确率证明。", "診断提案: Jet {Jet}・Drain {Drain}・不明 {unknown}。存在や精度の証明ではありません。", "Diagnostic suggestions: Jet {Jet} · Drain {Drain} · unknown {unknown}. These are not existence or accuracy evidence."], "classificationOffRetained": ["分类已关闭。保留上次真实诊断建议用于审计，类别着色已停用；导出 active=false。", "分類はOffです。前回の実際の診断提案は監査用に保持し、種類の着色は停止します。出力はactive=falseです。", "Classification is Off. The last real diagnostic suggestions remain for audit; role coloring is disabled and exports say active=false."], "classificationWaiting": ["已选择 v3，请点击分类；未自动推理或改变几何。", "v3を選択しました。分類を押してください。推論や形状変更は自動実行しません。", "v3 selected. Click Classify; inference and geometry changes are never automatic."], "classificationOff": ["Classic 默认；分类关闭，模型未自动加载。", "既定はClassicです。分類はOffで、モデルを自動ロードしません。", "Classic is the default. Classification is Off; its model is not loaded automatically."], "classificationProvenance": ["模型 {model} · Worker 请求 {request} · 几何版本 {revision}\n模型 SHA {modelSHA}\n原图 RGB SHA {sourceSHA}", "モデル {model}・Worker要求 {request}・形状版 {revision}\nモデルSHA {modelSHA}\n原RGB SHA {sourceSHA}", "Model {model} · Worker request {request} · geometry revision {revision}\nModel SHA {modelSHA}\nOriginal RGB SHA {sourceSHA}"], "classifierExpectedModel": ["v3 模型 SHA {modelSHA}。阈值0.8、差值0.2；未知不等于背景。", "v3モデルSHA {modelSHA}。しきい値0.8・差0.2。不明は背景ではありません。", "v3 model SHA {modelSHA}. Threshold 0.8 / margin 0.2; unknown is not background."], "classificationStale": ["分类回复已过期，请在当前原图和参数结果上重新分类。", "分類応答が古くなりました。現在の原画像・条件で再分類してください。", "Classifier reply is stale. Classify the current source and parameter result again."], "classificationMismatch": ["分类源图、模型、实例或几何版本不一致；没有应用该回复。", "分類の元画像・モデル・対象・形状版が不一致のため適用しませんでした。", "Classifier source, model, instance or geometry revision mismatch; the reply was not applied."], "classificationSelected": ["已选择 v3 诊断候选，需明确点击分类。", "v3診断候補を選択しました。分類は明示実行してください。", "v3 diagnostic candidate selected. Run classification explicitly."], "classificationDisabled": ["分类已关闭，Classic 几何未改变。历史建议保留并明确标为未启用。", "分類をOffにしました。Classic形状は未変更で、以前の提案を無効表示として保持します。", "Classification disabled; Classic geometry is unchanged. Historical suggestions remain explicitly inactive."], "classificationSelectModel": ["请先选择 v3 诊断模型。", "v3診断モデルを選択してください。", "Select the v3 diagnostic model first."], "classificationComplete": ["v3 诊断分类完成，几何、面积、掩膜和标签图未改变。", "v3診断分類が完了しました。形状・面積・マスク・ラベルは未変更です。", "v3 diagnostic classification complete. Geometry, area, masks and labels are unchanged."], "predictedPhysicalRole": ["诊断类别建议", "診断用の種類提案", "Diagnostic role suggestion"], "classPredictionState": ["预测状态", "提案の状態", "Prediction state"], "classScore": ["未校准分数", "未校正スコア", "Uncalibrated score"], "classActiveSuggestion": ["诊断建议（着色启用）", "診断提案（着色有効）", "Diagnostic suggestion (color on)"], "classLastSuggestion": ["上次诊断建议（Off）", "前回の診断提案（Off）", "Last diagnostic suggestion (Off)"], "not_classified": ["未分类", "未分類", "Not classified"], "abstained": ["弃权 / 未知", "保留・不明", "Abstained / unknown"], "uncalibrated_prediction": ["未校准诊断建议", "未校正の診断提案", "Uncalibrated diagnostic suggestion"], "no_source_context": ["无可靠原图上下文", "元画像の周辺情報なし", "No reliable source context"], "missing_source_geometry": ["缺少源图几何", "元画像の形状なし", "No source geometry"], "physicalRole": ["存储的物理类别", "保存された物理種類", "Stored physical role"], "selectedClassSuggestion": ["诊断建议 {role} · 未校准分数 {score} · {reason}\nactive={active} · 模型 SHA {modelSHA}。不代表已确认类别或对象存在。", "診断提案 {role}・未校正スコア {score}・{reason}\nactive={active}・モデルSHA {modelSHA}。種類や存在の確認ではありません。", "Diagnostic suggestion {role} · uncalibrated score {score} · {reason}\nactive={active} · model SHA {modelSHA}. Not a confirmed class or proof of existence."], "classColorsHint": ["Jet 蓝、Drain 红、未知灰，J/D/? 为显示标签；黄色表示选择，虚线表示待核。visualClass 是独立外观类别，分类不修改存储的物理类别。", "Jetは青、Drainは赤、不明は灰色でJ/D/?を表示します。黄色は選択、破線は要確認です。visualClassは独立した外観分類で、保存された種類を上書きしません。", "Jet blue, Drain red, unknown gray with J/D/? labels; yellow is selection and dashed lines mean review. visualClass is separate appearance information; stored roles are never overwritten."], "classifier": ["从原图运行 Jet/Drain 诊断分类", "原画像からJet/Drain診断分類中", "Jet/Drain diagnostic classification from original RGB"]});
  Object.assign(catalog,{"pageTitle": ["Panel Lite Image Preprocessor V2.4 · 学习增强", "Panel Lite Image Preprocessor V2.4 · 学習拡張", "Panel Lite Image Preprocessor V2.4 · Learning and Review"], "subtitle": ["图像预处理 V2.4 · 学习与复核", "画像前処理 V2.4 · 学習と確認", "Image Preprocessor V2.4 · Learning and Review"], "health": ["V2.4 · 本机浏览器处理 · 图片不上传", "V2.4 · ブラウザー内で処理 · 画像は送信されません", "V2.4 · Processed on your device · No image uploads"], "manual2000": ["J/D 人工矫正新模型 · 2,000步", "J/D 手動修正モデル · 2,000更新", "J/D manual corrections · 2,000 updates"], "trained64": ["J/D 旧学习候选 · 64步（对照）", "J/D 旧学習候補 · 64更新（比較用）", "Previous J/D candidate · 64 updates (comparison)"], "classificationSelected": ["已选择诊断模型，需明确点击分类。", "診断モデルを選択しました。分類は明示実行してください。", "Diagnostic model selected. Run classification explicitly."], "classificationSelectModel": ["请先选择诊断模型。", "診断モデルを選択してください。", "Select a diagnostic model first."], "classificationComplete": ["诊断分类完成，几何、面积、掩膜和标签图未改变。", "診断分類が完了しました。形状・面積・マスク・ラベルは未変更です。", "Diagnostic classification complete. Geometry, area, masks and labels are unchanged."], "classifierExpectedModel": ["模型 SHA {modelSHA}。阈值0.8／差0.2，未知不等于背景。", "モデルSHA {modelSHA}。しきい値0.8・差0.2。不明は背景ではありません。", "Model SHA {modelSHA}. Threshold0.8 / margin0.2; unknown is not background."]});
  Object.assign(catalog,{classificationRunning:['正在从原图 RGB 运行诊断模型，Classic 几何不变。','原画像RGBから診断モデルを実行中。Classic形状は変更しません。','Running the diagnostic model on original RGB; Classic geometry is unchanged…']});
  Object.assign(catalog,{classificationWaiting:['已选择诊断模型，请点击分类；未自动推理。','診断モデルを選択しました。分類を実行してください。','Diagnostic model selected. Click Classify; inference is not automatic.']});
  Object.assign(catalog,{pageTitle:['Panel Lite 图像预处理 V2.4 · CNN与一键分析','Panel Lite 画像前処理 V2.4 · CNN・ワンクリック解析','Panel Lite Image Preprocessor V2.4 · CNN and One-click Analysis'],subtitle:['图像预处理 V2.4 · CNN与一键分析','画像前処理 V2.4 · CNN・ワンクリック解析','Image Preprocessor V2.4 · CNN and One-click Analysis']});
  Object.assign(catalog,{
    reviewSidebar:['复核与选择','確認と選択','Review and selection'],
    reviewPrompt:['点击一键分析后，可在这里选择轮廓并标注。按住 Ctrl 拖动图片。','ワンクリック解析後、ここで輪郭を選択して分類できます。Ctrl＋ドラッグで画像を移動。','Run One-click analysis to select and label contours here. Ctrl + drag moves the image.'],
    imageGestureHint:['Ctrl＋拖动：任意模式下平移图片 · 滚轮：缩放','Ctrl＋ドラッグ：どのモードでも画像を移動 · ホイール：拡大縮小','Ctrl + drag: move the image in any mode · Wheel: zoom'],
    roiHint:['在原图视图拖动四角。顺序为左上、右上、右下、左下。按住 Ctrl 拖动可平移图片，不修改四角；滚轮缩放。','原画像の四隅を左上、右上、右下、左下の順にドラッグ。Ctrl＋ドラッグは四隅を変更せず画像を移動。ホイールで拡大縮小。','Drag the four corners in Original view: top left, top right, bottom right, bottom left. Ctrl + drag pans without changing corners; wheel to zoom.']
  });
  Object.assign(catalog,{
   pageTitle:['Panel Lite 图像预处理 V2.5 · 加密备份与学习','Panel Lite 画像前処理 V2.5 · 暗号化保存と学習','Panel Lite Image Preprocessor V2.5 · Encrypted Backup and Learning'],
   subtitle:['图像预处理 V2.5 · CNN与加密备份','画像前処理 V2.5 · CNN・暗号化保存','Image Preprocessor V2.5 · CNN and Encrypted Backup'],
   health:['V2.5 · 本机处理 · 可选加密备份','V2.5 · 端末内処理 · 任意の暗号化保存','V2.5 · Local processing · Optional encrypted backup'],
   calculationGuide:['计算说明','計算ガイド','Calculation guide']
  });
  Object.assign(catalog,{"pageTitle": ["Panel Lite 图像预处理 V2.6 · 神经网络与轮廓复核", "Panel Lite 画像前処理 V2.6 · ニューラルモデルと輪郭確認", "Panel Lite Image Preprocessor V2.6 · Neural Models and Review"], "subtitle": ["图像预处理 V2.6 · 分类解释与分割候选", "画像前処理 V2.6 · 分類説明・分割候補", "Image Preprocessor V2.6 · Class Explanation and Segmentation"], "health": ["V2.6 · 本机处理 · 可选加密备份", "V2.6 · 端末内処理 · 任意の暗号化保存", "V2.6 · Local processing · Optional encrypted backup"], "res9Transfer": ["J/D 九层残差 · 权重迁移候选", "J/D 9層残差 · 重み移行候補", "J/D Residual 9 · transferred candidate"], "res9TransferNote": ["九层模型继承了已训练的三层模型，新增残差层从恒等变换开始。当前尚未用新标注再训练，初始预测与原模型一致。", "9層モデルは学習済み3層モデルを継承し、追加残差層は恒等変換から開始します。新しい注釈による再学習前のため、初期予測は元モデルと同じです。", "The 9-layer model inherits the trained 3-layer weights with identity residual blocks. It has not yet been retrained on new annotations; initial predictions match the baseline."], "neuralBoundaryLab": ["神经网络轮廓实验", "ニューラル輪郭実験", "Neural boundary lab"]});
  for(const entry of Object.values(catalog))Object.freeze(entry);
  Object.freeze(catalog);
  const legacy={
    '原图透视矫正…':'stageRectify','原始光度置信度与连续背景场…':'stageBackground',
    '低频分离、共享百分位与MAD归一化…':'stageNormalize','多尺度DoG / LoG / 梯度结构保持…':'stageStructure',
    '同坐标Gain/Offset校正与Hann重叠融合…':'stageFuse','完整灰度重建与反光抑制…':'stageReconstruct',
    '反光只抑制；完全过曝或缺失信息保留灰色128。':'reflectionWarning',
    '四角退化，请重新选择。':'degenerateCorners','无效的原始图片尺寸。':'invalidSourceSize',
    '四个ROI角点必须在原图内。':'cornersOutside','ROI不能交叉或凹陷。':'concaveRoi','ROI太小。':'roiTooSmall',
    '矫正尺寸超出范围。':'invalidRectifiedSize','无效的Tile Size或Overlap。':'invalidTile',
    '预处理参数超出范围。':'invalidParams','请选择Bright或Dark。':'invalidPolarity','无效的最终阈值。':'invalidThreshold',
    '请先从原始图片运行Process。':'needProcess','未知图片处理请求。':'invalidTask','图片处理失败。':'processFailed',
    '无效的灰度PNG尺寸或像素长度。':'invalidPng'
  };
  const storageKey='panelLite.interfaceLanguage';
  const defaultKey='panelLite.interfaceLanguage.defaultVersion';
  const defaultVersion='english-primary-v1';
  let language='en';
  try{
    if(localStorage.getItem(defaultKey)===defaultVersion){
      const saved=localStorage.getItem(storageKey);
      if(Object.hasOwn(languages,saved))language=saved;
    }else{
      // Apply the new English default once, then respect explicit language choices.
      localStorage.setItem(storageKey,language);
      localStorage.setItem(defaultKey,defaultVersion);
    }
  }catch(_){/* Storage can be disabled. English remains the default; switching still works. */}
  function t(key,params={}){
    const template=catalog[key]?.[languages[language]]??key;
    return template.replace(/\{(\w+)\}/g,(_,name)=>String(params[name]??'{'+name+'}'));
  }
  function runtime(message){
    const text=String(message??'');
    if(Object.hasOwn(legacy,text))return t(legacy[text]);
    const match=text.match(/^Background Radius：(\d+) px；局部百分位\/MAD窗口半径：(\d+) px。$/);
    return match?t('backgroundWarning',{radius:match[1],localRadius:match[2]}):text;
  }
  function setLanguage(value){
    if(!Object.hasOwn(languages,value))return;
    language=value;
    try{localStorage.setItem(storageKey,value);localStorage.setItem(defaultKey,defaultVersion)}catch(_){/* Optional preference only. */}
  }
  return Object.freeze({t,runtime,setLanguage,getLanguage:()=>language,catalog,languages});
})();
