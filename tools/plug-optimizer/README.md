# Panel Plug Layout Optimizer · v1.1.0

[Open online](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/plug-optimizer/) · [English guide](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/plug-optimizer/guide.html?lang=en) · [日本語ガイド](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/plug-optimizer/guide.html?lang=ja) · [中文说明](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/plug-optimizer/guide.html?lang=zh)

## English

Stock-aware panel plugging with exact millimeter geometry, minimum-cutting / minimum-material comparison, 2D engineering drawings, batched native WebGL through-hole meshes, source-strip and reusable-fragment ledgers, installation steps, project JSON and local SVG/PNG/CSV/PDF export. English is the default; Japanese and Chinese are available at the top right. Switching language preserves parameters, results, IDs, selection and view; user-entered names and coordinates are never translated.

All project calculations and exports run on your device. The hosted site serves static files; the optimizer does not upload images, templates or projects. Only language preference is stored automatically. Save JSON before closing or refreshing. No account, Python service, external CDN or runtime installation is required. The standalone offline ZIP can be extracted and opened directly in current Edge.

**PROVISIONAL MODEL, not an installation-approved sample.** Actual material templates, the hole origin, substrate envelope and target manufacturing dimensions must be verified. Default 6×6 dimensions close at 60.1666667×58.6666667 mm; 62 mm produces +11 mm horizontally or +20 mm vertically. The application reports the conflict without changing inputs. The 1 mm thickness is illustrative.

Small problems (≤18 target holes) use exhaustive branch and bound. Large problems use repeated heuristic scans with periodic candidate reduction, stock accounting, leftover reuse and geometric collision checks. FEASIBLE does not prove global optimality. Independent validation recomputes geometry, coverage, source intervals, cuts and stock. INSTALLATION READY additionally requires confirmation of the pattern, four actual templates and capsule substrate envelopes. Arbitrary substrate outlines and physical mm kerf are unsupported; cutting loss uses plug slots. Details and limitations are in the three-language guide.

SVG retains vector millimeter geometry; CSV/JSON retain engineering data. Multilingual PDF pages embed raster images for reliable CJK and project-name rendering without external fonts; PDF is A4 fitted, not a 1:1 cutting template. PNG import is an approximate ≤128×128 white-region sampling, not a manufacturing measurement.

## 日本語

実寸 mm の穴配置、在庫制約、切断回数・材料消費の比較、2D 製図、貫通穴の 3D、元材・余材台帳、取付手順、JSON 保存、SVG/PNG/CSV/PDF 出力に対応します。既定は英語で、右上から日本語・中国語を選択できます。言語を変えても入力・結果・ID・選択・視点を保持し、工程名や座標は変更しません。

計算と出力はブラウザー内で行い、画像・テンプレート・工程はアップロードしません。自動保存は言語設定のみです。再読み込み前に JSON を保存してください。アカウント、Python、外部 CDN は不要です。単独 ZIP は展開後、現行 Edge で index.html を開けばオフラインで使用できます。

**既定値は仮のモデルで、現場の取付承認図ではありません。** 実際のテンプレート、穴原点、基材包絡、製造寸法を確認してください。仮の 6×6 寸法は60.1666667×58.6666667 mmで閉合します。62 mmに固定すると水平+11 mm、垂直+20 mmの矛盾を表示し、勝手に修正しません。厚さ1 mmは参考値です。

18穴以下は厳密探索、大規模問題は反復ヒューリスティックです。FEASIBLEは全体最適の証明ではありません。独立検証とパターン・全4材料・包絡の確認後のみINSTALLATION READYとします。任意の複雑外形、実際のmm切断幅は未対応で、損失単位はプラグスロットです。

多言語PDFはCJK表示のため画像を埋め込み、A4に合わせるため1:1型紙ではありません。ベクトル・機械可読データにはSVG/CSV/JSONを使用してください。PNG読み込みは近似であり製造寸法の代用ではありません。詳しくは上の日本語ガイドを参照してください。

## 中文

支持真实毫米孔位、库存约束、最少裁剪/最少材料比较、二维工程图、贯穿孔三维模型、原条与余料追踪、安装步骤、JSON保存及SVG/PNG/CSV/PDF导出。默认英语，右上角可切换日语或中文；切换保留参数、结果、编号、选中步骤和视图，不翻译项目名或坐标。

计算和导出都在浏览器内进行，不上传图片、模板或工程。仅自动保存语言偏好，刷新前请保存JSON。无需账号、Python、计算服务器或外部CDN；独立离线ZIP解压后用当前Edge打开index.html即可使用。

**默认结果为PROVISIONAL MODEL，不是现场施工批准方案。** 真实模板、孔位原点、基材包络和制造尺寸必须确认。暂定6×6矩形为60.1666667×58.6666667 mm；固定62 mm会导致水平多11 mm或垂直多20 mm，工具报告冲突而不自动改尺寸。1 mm厚度仅为示意。

不超过18个目标孔采用精确分枝定界，大问题采用多次启发式扫描与余料复用。FEASIBLE不表示全局最优。独立校验重新核对几何、覆盖、库存、来源区间和裁剪；只有再确认图案、四种实际模板及胶囊基材包络才显示INSTALLATION READY。暂不支持任意复杂基材及实际毫米锯缝，损耗以Plug槽数计。

多语PDF页面采用内嵌图像以保留中日文和用户名称，按A4缩放，非1:1裁剪纸样；矢量或机器可读数据请使用SVG/CSV/JSON。PNG导入是近似图案，不能替代制造尺寸。完整说明见上方中文指南。

## Files and validation

- `engine.js`: unchanged computation model from v1.0.0; only the software version changes.
- `messages.js`, `i18n.js`: explicit three-language UI catalog; template text is translated before runtime values are inserted, never by scanning user data.
- `app.js`, `styles.css`, `index.html`: engineering workspace and state-preserving language switching.
- `view3d.js`: native WebGL through-hole geometry; camera state survives rerendering.
- `exports.js`: local multilingual reports; `guide.html`/`guide.js`: three-language instructions.
- `example-project.json`, `templates/`: explicitly provisional sample data.
- `tests.cjs`, `extra-tests.cjs`: 18 calculation/export test groups, runnable with Node.
- Repository `scripts/test-plug-optimizer.cjs`: browser regression for languages, state, exports and Tool Center integration (Playwright + Edge required for development only).

From the repository root: `node tools/plug-optimizer/tests.cjs` and `node tools/plug-optimizer/extra-tests.cjs`. The application itself requires none of these development dependencies.
