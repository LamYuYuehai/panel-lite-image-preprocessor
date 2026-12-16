/* Explicit UI-only catalog. Runtime project data is never translated. */
window.PlugMessages = [];
(function () {
  const add = (source, en, ja, zh = source) =>
    PlugMessages.push([source, zh, ja, en]);
  add("Width / mm", "Width / mm", "幅 / mm", "宽度 / mm");
  add("Height / mm", "Height / mm", "高さ / mm", "高度 / mm");
  add("Diameter / mm", "Diameter / mm", "穴径 / mm", "孔径 / mm");
  add(
    "Pitch X / mm",
    "Horizontal pitch / mm",
    "水平ピッチ / mm",
    "水平孔距 / mm",
  );
  add(
    "Pitch Y / mm",
    "Vertical pitch / mm",
    "垂直ピッチ / mm",
    "垂直孔距 / mm",
  );
  add(
    "Stagger / mm",
    "Stagger offset / mm",
    "千鳥オフセット / mm",
    "千鸟错位 / mm",
  );
  add("Origin X / mm", "Origin X / mm", "原点 X / mm", "原点 X / mm");
  add("Origin Y / mm", "Origin Y / mm", "原点 Y / mm", "原点 Y / mm");
  add("示意厚度 / mm", "Illustrative thickness / mm", "参考厚さ / mm");
  add("Panel Geometry / 孔位", "Panel geometry / holes", "パネル形状・穴配置");
  add(
    "左上角 (0,0)，Y 向下。厚度为",
    "Top-left origin (0,0); Y points down. Thickness is",
    "左上が原点 (0,0)、Y は下向き。厚さは",
  );
  add(
    "Illustrative Thickness",
    "Illustrative Thickness",
    "参考厚さ",
    "示意厚度",
  );
  add(
    "。所有数值使用 mm。",
    ". All dimensions use mm.",
    "です。単位はすべて mm です。",
  );
  add("Plug Inventory / 库存", "Plug inventory", "プラグ在庫");
  add("材料", "Material", "材料");
  add("库存", "Stock", "在庫");
  add("颜色", "Color", "色");
  add("模板", "Template", "テンプレート");
  add("{0}库存", "{0} stock", "{0} の在庫");
  add("{0}颜色", "{0} color", "{0} の色");
  add("已确认", "Confirmed", "確認済み");
  add("暂定", "Provisional", "仮定");
  add(
    "ASSUMED / PROVISIONAL 模板。真实排列、基材轮廓与可裁剪边界须在模板编辑器中核对。仅支持平移，不自动旋转或翻面。",
    "ASSUMED / PROVISIONAL templates. Verify actual coordinates, substrate envelope and cut boundaries in the template editor. Translation only; no rotation or flipping.",
    "仮定のテンプレートです。実際の座標・基材包絡・切断境界をエディターで確認してください。平行移動のみで、回転・反転は行いません。",
  );
  add("Target Open Areas / 图案", "Target open areas", "開放領域のパターン");
  add("Columns", "Columns", "列数", "列数");
  add("Rows", "Rows", "行数", "行数");
  add(
    "Rect width / mm",
    "Rectangle width / mm",
    "矩形の幅 / mm",
    "矩形宽度 / mm",
  );
  add(
    "Rect height / mm",
    "Rectangle height / mm",
    "矩形の高さ / mm",
    "矩形高度 / mm",
  );
  for (const [key, en, ja, zh] of [
    ["left", "Left", "左", "左"],
    ["right", "Right", "右", "右"],
    ["top", "Top", "上", "上"],
    ["bottom", "Bottom", "下", "下"],
  ])
    add(
      key + " margin / mm",
      en + " margin / mm",
      ja + "余白 / mm",
      zh + "边距 / mm",
    );
  add(
    "Horizontal gaps",
    "Horizontal gaps / mm",
    "水平間隔 / mm",
    "水平间距 / mm",
  );
  add("Vertical gaps", "Vertical gaps / mm", "垂直間隔 / mm", "垂直间距 / mm");
  add("Reference / mm", "Reference / mm", "参考寸法 / mm", "参考尺寸 / mm");
  add("62 mm 定义", "Reference meaning", "参考寸法の定義");
  add("未确认 / Other", "Unconfirmed / other", "未確認 / その他");
  add("Rectangle Width", "Rectangle width", "矩形の幅", "矩形宽度");
  add("Rectangle Height", "Rectangle height", "矩形の高さ", "矩形高度");
  add("宽与高", "Width and height", "幅と高さ");
  add(
    "生成阵列 / 检查尺寸链",
    "Generate array / check dimensions",
    "配列生成・寸法連鎖を確認",
  );
  add(
    "已核对图案制造尺寸",
    "Pattern manufacturing dimensions verified",
    "パターンの製造寸法を確認済み",
  );
  add("开放孔判定", "Open-hole rule", "開放穴の判定規則");
  add("任意相交 = OPEN", "Any intersection = OPEN", "交差する穴は開放");
  add("中心在区域内", "Center inside area", "中心が領域内");
  add("整个圆孔在区域内", "Whole hole inside area", "穴全体が領域内");
  add("添加矩形", "Add rectangle", "矩形を追加");
  add("编辑选中", "Edit selection", "選択を編集");
  add("复制", "Duplicate", "複製");
  add("删除", "Delete", "削除");
  add("撤销", "Undo", "元に戻す");
  add(
    "导入 PNG 白色开放图案",
    "Import PNG / white = open",
    "PNG を読み込み / 白は開放",
  );
  add("保存图案模板", "Save pattern template", "パターンを保存");
  add("加载图案模板", "Load pattern template", "パターンを読み込み");
  add(
    "暂定闭合尺寸 60.166667 × 58.666667 mm。62 mm 尚未确认；设为固定边长会显示冲突。拖动矩形后转为自定义图案。",
    "Provisional closed dimensions: 60.166667 × 58.666667 mm. 62 mm is unconfirmed; fixing it as a side length exposes the conflict. Dragging a rectangle creates a custom pattern.",
    "仮の閉合寸法は 60.166667 × 58.666667 mm です。62 mm は未確認で、固定辺長にすると矛盾が表示されます。矩形のドラッグ後は自由配置になります。",
  );
  add(
    "Optimization Settings",
    "Optimization settings",
    "最適化設定",
    "优化设置",
  );
  add("Optimization Mode", "Optimization mode", "最適化モード", "优化模式");
  add("Minimum Cutting", "Minimum Cutting", "切断回数を最小化", "最少裁剪");
  add("Minimum Material", "Minimum Material", "材料消費を最小化", "最少材料");
  add("MINIMUM CUTTING", "MINIMUM CUTTING", "切断回数を最小化", "最少裁剪");
  add("MINIMUM MATERIAL", "MINIMUM MATERIAL", "材料消費を最小化", "最少材料");
  add("Time Limit", "Time limit", "制限時間", "时间限制");
  add("{0} seconds", "{0} seconds", "{0} 秒", "{0} 秒");
  add(
    "允许基材跨越开放区",
    "Allow substrate to bridge open areas",
    "基材が開放領域をまたぐことを許可",
  );
  add(
    "硬约束优先；小案例精确搜索，大面板多次贪心搜索。无最优性证明时不显示 OPTIMAL。",
    "Hard constraints come first. Small cases use exact search; large panels use repeated heuristic scans. OPTIMAL requires a proof.",
    "ハード制約を優先します。小規模は厳密探索、大規模はヒューリスティック探索です。証明のない結果を OPTIMAL と表示しません。",
  );
  add("OPTIMIZE LAYOUT", "OPTIMIZE LAYOUT", "配置を計算", "优化排布");
  add(
    "COMPARE BOTH MODES",
    "COMPARE BOTH MODES",
    "両モードを比較",
    "比较两种模式",
  );
  add(
    "GEOMETRY CONFLICT",
    "GEOMETRY CONFLICT",
    "GEOMETRY CONFLICT · 形状・寸法の矛盾",
    "GEOMETRY CONFLICT · 几何冲突",
  );
  add(
    "{0} · {1} · {2} 孔 · {3} 个开放矩形",
    "{0} · {1} · {2} holes · {3} open rectangles",
    "{0} · {1} · 穴 {2} 個 · 開放矩形 {3} 個",
  );
  add("图案已确认", "Pattern confirmed", "パターン確認済み");
  add(
    "材料模板已确认",
    "Material templates confirmed",
    "材料テンプレート確認済み",
  );
  add("PROVISIONAL PATTERN", "PROVISIONAL PATTERN", "仮のパターン", "暂定图案");
  add(
    "ASSUMED MATERIAL TEMPLATES",
    "ASSUMED MATERIAL TEMPLATES",
    "仮定の材料テンプレート",
    "暂定材料模板",
  );
  add(
    "Ø{0} mm · Pitch {1} / {2} mm · Stagger {3} mm",
    "Ø{0} mm · Pitch {1} / {2} mm · Stagger {3} mm",
    "Ø{0} mm · ピッチ {1} / {2} mm · 千鳥オフセット {3} mm",
    "Ø{0} mm · 孔距 {1} / {2} mm · 千鸟错位 {3} mm",
  );
  add(
    "Panel 二维毫米工程图",
    "Panel 2D engineering drawing in mm",
    "パネル 2D 製図 / mm",
  );
  add(
    "THROUGH-HOLE GEOMETRY · Illustrative thickness {0} mm · 拖动旋转 / Shift 平移",
    "THROUGH-HOLE GEOMETRY · Illustrative thickness {0} mm · Drag to rotate / Shift to pan",
    "貫通穴モデル · 参考厚さ {0} mm · ドラッグで回転 / Shift で移動",
  );
  add(
    "TOP VIEW / TRUE MILLIMETRES",
    "TOP VIEW / TRUE MILLIMETRES",
    "上面図 / 実寸座標 mm",
    "俯视 / 真实毫米坐标",
  );
  add("2D / mm", "2D / mm", "2D / mm", "2D / mm");
  add(
    "矩形 {0} · X {1} Y {2} · {3} × {4} mm · 可拖动或点击“编辑选中”",
    "Rectangle {0} · X {1} Y {2} · {3} × {4} mm · Drag or use Edit selection",
    "矩形 {0} · X {1} Y {2} · {3} × {4} mm · ドラッグまたは「選択を編集」",
  );
  add("· 边界孔", "· Boundary hole", "· 境界穴");
  add(
    "{0} / {1} / {2} · {3} → {4} · {5} · {6} plugs · 本次 {7} cuts · 原条保留 Plug {8}–{9} · 平移 ({10}, {11}) mm",
    "{0} / {1} / {2} · {3} → {4} · {5} · {6} plugs · {7} cuts in this operation · Keep source plugs {8}–{9} · Translation ({10}, {11}) mm",
    "{0} / {1} / {2} · {3} → {4} · {5} · プラグ {6} 個 · 今回の切断 {7} 回 · 元材の {8}–{9} を使用 · 移動 ({10}, {11}) mm",
  );
  for (const [key, en, ja, zh] of [
    ["STEP", "STEP", "手順", "步骤"],
    ["TYPE", "TYPE", "種類", "类型"],
    [
      "ORIGINAL STRIP / PIECE",
      "ORIGINAL STRIP / PIECE",
      "元材 / 片",
      "原条 / 片段",
    ],
    ["START → END", "START → END", "開始 → 終了", "起始 → 结束"],
    ["DIRECTION", "DIRECTION", "方向", "方向"],
    ["PLUGS", "PLUGS", "プラグ数", "Plug 数"],
    ["CUTS / KEEP", "CUTS / KEEP", "切断 / 使用範囲", "裁剪 / 保留区间"],
    ["SOLVER STATUS", "SOLVER STATUS", "求解状態", "求解状态"],
    ["% COVERAGE", "% COVERAGE", "% 充填率", "% 封堵完成率"],
    ["Total holes", "Total holes", "穴の総数", "总孔数"],
    ["Open holes", "Open holes", "開放穴", "开放孔数"],
    ["Required blocked", "Required blocked", "封止対象", "目标封堵孔"],
    ["Successfully blocked", "Successfully blocked", "封止済み", "实际封堵孔"],
    ["Uncovered", "Uncovered", "未封止", "漏堵孔"],
    ["Incorrectly blocked", "Incorrectly blocked", "誤封止", "误堵孔"],
  ])
    add(key, en, ja, zh);
  add(
    "优化后显示原条来源、安装位置与裁剪区间。未确认模板时仅供几何规划。",
    "Optimization produces source-strip IDs, installation positions and cut intervals. Unconfirmed templates are for geometric planning only.",
    "計算後に元材 ID・取付位置・切断範囲を表示します。未確認テンプレートは形状計画専用です。",
  );
  add(
    "MATERIAL USAGE / 原条不重复计数",
    "MATERIAL USAGE / unique source strips",
    "材料使用量 / 元材の重複計数なし",
  );
  add("原条 / 库存", "Raw strips / stock", "元材 / 在庫");
  add("完整使用 / 裁剪条", "Uncut / cut strips", "未切断 / 切断済み");
  add(
    "裁剪片段 / 已装 Plug",
    "Cut pieces / installed plugs",
    "切断片 / 取付済みプラグ",
  );
  add(
    "废弃 / 可回收 Plug",
    "Waste / reusable plugs",
    "廃棄 / 再利用可能プラグ",
  );
  add("剩余完整条", "Remaining full strips", "未使用の元材");
  for (const [key, ja, zh] of [
    ["CUTTING SUMMARY", "切断集計", "裁剪汇总"],
    ["SOLVER DIAGNOSTICS", "求解診断", "求解诊断"],
    ["Total cuts", "総切断回数", "总裁剪次数"],
    ["Cut strips", "切断した元材", "裁剪原条数"],
    ["Consumed strips", "使用した元材", "使用原条数"],
    ["Reusable plugs", "再利用可能プラグ", "可回收 Plug"],
    ["Waste plugs", "廃棄プラグ", "废弃 Plug"],
    ["Installation steps", "取付手順数", "安装步骤数"],
    ["Elapsed", "計算時間", "计算时间"],
    ["Maximal run candidates", "最大連続区間の候補", "最大连续候选数"],
    [
      "Primary coverage + stock constraints",
      "主な充填・在庫制約",
      "主覆盖及库存约束",
    ],
    ["Objective (lexicographic)", "辞書式目的値", "字典序目标值"],
    ["Strip lower bound", "元材数の下界", "原条数量下界"],
    ["Optimality gap", "最適性ギャップ", "最优性差距"],
    ["Not certified", "未証明", "未认证"],
    ["0% (proven)", "0%（証明済み）", "0%（已证明）"],
    ["CUTTING LEDGER", "切断台帳", "裁剪台账"],
    ["SOLUTION COMPARISON", "プランの比較", "方案比较"],
    ["SAVED SOLUTIONS", "保存したプラン", "已保存方案"],
    ["3D MODEL CONTROLS", "3D モデル設定", "3D 模型控制"],
  ])
    add(key, key, ja, zh);
  add("候选扫描完成", "Candidate scan complete", "候補走査が完了");
  add(
    "候选扫描达到时间预算",
    "Candidate scan reached its budget",
    "候補走査の制限時間に到達",
  );
  add(
    "{0}。候选数按最大连续区间计，精确搜索会展开子区间。最优性只针对已建模的平移、线性片段与保守胶囊基材模型。",
    "{0}. Counts refer to maximal contiguous runs; exact search expands subintervals. Any optimality proof applies only to the modeled translations, contiguous pieces and conservative capsule envelopes.",
    "{0}。候補数は最大連続区間の数です。厳密探索では部分区間も展開します。最適性の証明は、平行移動・連続片・保守的なカプセル包絡モデルに限ります。",
  );
  add(
    "缺少理论 Plug：{0}；漏堵：{1}。",
    "Theoretical plug shortfall: {0}; uncovered holes: {1}.",
    "理論上の不足プラグ：{0}、未封止穴：{1}。",
  );
  add(
    "已证明库存容量不足或有孔缺少合法候选。",
    "Insufficient stock capacity or a hole without a legal candidate has been proven.",
    "在庫容量不足、または合法候補のない穴があることを確認しました。",
  );
  add(
    "当前搜索未找到完整覆盖；这不等于已证明无解。可增加时间、库存或允许裁剪。",
    "The current search did not find full coverage; infeasibility is not proven. Increase the time limit or stock, or allow cutting.",
    "今回の探索では完全な充填が見つかりませんでした。解なしの証明ではありません。時間・在庫を増やすか、切断を許可してください。",
  );
  add(
    "余料区间为原条 Plug 编号（含首尾）。损耗单位：Plug slots。裁剪后不能把余料当作新库存。",
    "Leftover intervals use inclusive plug indices on the original strip. Loss is measured in plug slots. Reused leftovers do not consume a new strip.",
    "余材区間は元材のプラグ番号（両端を含む）です。損失単位はプラグスロット。余材の再利用を新規在庫として数えません。",
  );
  add(
    "{0} · {1} cuts · loss {2}",
    "{0} · {1} cuts · loss {2}",
    "{0} · 切断 {1} 回 · 損失 {2}",
    "{0} · {1} 次裁剪 · 损耗 {2}",
  );
  add("余料 {0}", "Leftovers {0}", "余材 {0}");
  add("无", "None", "なし");
  add(
    "{0} · {1} 条 / {2} 剪 / 废料 {3} / 余料 {4} / 步骤 {5} / {6}s",
    "{0} · {1} strips / {2} cuts / waste {3} / reusable {4} / {5} steps / {6}s",
    "{0} · 元材 {1} 本 / 切断 {2} 回 / 廃棄 {3} / 余材 {4} / {5} 手順 / {6} 秒",
  );
  add("Recommended: {0}", "Recommended: {0}", "推奨：{0}", "推荐：{0}");
  add(
    "先通过独立校验，再优先裁剪较少者；裁剪相同时选择原条消耗较少者。{0}",
    "Only independently validated solutions are considered. Fewer cuts wins; ties prefer fewer raw strips. {0}",
    "独立検証に合格した方案から、切断が少ないものを優先します。同数なら元材消費が少ないものを選びます。{0}",
  );
  add("相差", "Difference:", "差：");
  add("次裁剪。", "cutting operations.", "回の切断。");
  add(
    "当前无完整可行方案可推荐。",
    "No fully feasible solution is available for recommendation.",
    "推奨できる完全な実行可能プランはありません。",
  );
  add("保存当前方案", "Save current solution", "現在のプランを保存");
  add(
    "保存的方案随工程 JSON 保留。仅可在几何、模板和库存相同的情况下选用。",
    "Saved solutions are included in project JSON. They can be selected only with identical geometry, templates and stock.",
    "保存したプランは工程 JSON に含まれます。形状・テンプレート・在庫が同じ場合のみ選択できます。",
  );
  add("精细孔网格", "Accurate hole mesh", "穴の精細メッシュ");
  add("基板不透明度 / %", "Board opacity / %", "基板の不透明度 / %");
  add("截面 Y / %", "Y section / %", "Y 断面 / %");
  add(
    "所有小孔为贯穿网格。开放矩形是图案规则，不是板上的矩形切口。侧视厚度为示意值。",
    "Holes have through-hole meshes. Open rectangles define the pattern; they are not rectangular cutouts. Side-view thickness is illustrative.",
    "穴は貫通メッシュです。開放矩形はパターン規則であり、基板の矩形切り抜きではありません。側面の厚さは参考値です。",
  );
  add("EXPORT / 本地生成", "EXPORT / generated locally", "出力 / 端末内で生成");
  add("对比 PDF", "Comparison PDF", "比較 PDF");
  add("打印", "Print", "印刷");
  add(
    "PDF 包含布局、裁剪台账与逐步清单。JSON 保存完整模板及方案。",
    "PDF includes the layout, cutting ledger and step-by-step plan. JSON saves all templates and solutions.",
    "PDF に配置図・切断台帳・取付手順を含みます。JSON はすべてのテンプレートと方案を保存します。",
  );
  add("Worker 失败：", "Worker failed: ", "Worker エラー：");
  add(
    "{0} · 独立校验 {1}",
    "{0} · Independent validation: {1}",
    "{0} · 独立検証：{1}",
  );
  add("通过", "Passed", "合格");
  add("未通过 / 待计算", "Failed / not computed", "不合格 / 未計算");
  add("播放顺序", "Play sequence", "手順を再生");
  add("停止播放", "Stop playback", "再生を停止");
})();
(function () {
  const add = (source, en, ja, zh = source) =>
    PlugMessages.push([source, zh, ja, en]);
  add(
    "{0} / 材料几何模板",
    "{0} / material geometry template",
    "{0} / 材料形状テンプレート",
  );
  add(
    "只允许平移。点必须按可连续裁剪的物理顺序排列。实体模型采用相邻点间的胶囊形连接基材；复杂轮廓须先转为此保守包络并核对。裁剪位置定义为点序列边界，损耗以 Plug 槽计，不声称是毫米锯缝。",
    "Translation only. List points in the physical order of continuous cutting. The substrate is modeled by capsules between consecutive points; verify that this conservatively represents the actual contour. Cuts occur between point indices. Loss uses plug slots, not a claimed millimeter kerf.",
    "平行移動のみです。点を連続切断の物理的な順番に並べてください。基材は隣接点間のカプセル包絡で表し、実形状を安全に表すことを確認してください。切断位置は点列の境界、損失単位はプラグスロットであり、mm の切断幅ではありません。",
  );
  add("Direction", "Direction", "方向", "方向");
  add("Horizontal", "Horizontal", "水平", "水平");
  add("Vertical", "Vertical", "垂直", "垂直");
  add(
    "独立坐标模板 JSON，单位 mm。修改单条数量时必须同步更新点数组；不根据数量推断形状。",
    "Independent coordinate-template JSON in mm. Changing the plug count requires a matching point array; geometry is never inferred from count alone.",
    "独立座標テンプレートの JSON、単位は mm です。個数を変える場合は点配列も更新してください。個数だけから形状を推定しません。",
  );
  add("导入模板 JSON", "Import template JSON", "テンプレート JSON を読み込み");
  add("保存模板", "Save template", "テンプレートを保存");
  add("材料模板 JSON", "Material template JSON", "材料テンプレート JSON");
  add("每条 Plug 数", "Plugs per strip", "元材あたりのプラグ数");
  add("最小片段 / Plug", "Minimum piece / plugs", "最小片長 / プラグ数");
  add(
    "每次裁剪损耗 / Plug",
    "Loss per cut / plugs",
    "切断あたりの損失 / プラグ数",
  );
  add(
    "胶囊基材宽度 / mm",
    "Capsule substrate width / mm",
    "カプセル基材の幅 / mm",
  );
  add("允许在点间裁剪", "Allow cutting between points", "点間の切断を許可");
  add(
    "真实坐标与裁剪顺序已核对",
    "Actual coordinates and cutting order verified",
    "実際の座標・切断順序を確認済み",
  );
  add(
    "胶囊包络符合实际实体轮廓",
    "Capsule envelope matches the physical substrate",
    "カプセル包絡が実際の基材形状に適合",
  );
  add("缺少 points 数组", "Missing points array", "points 配列がありません");
  add(
    "请先在二维图中点击矩形空白处。",
    "Click an empty part of a rectangle in the 2D view first.",
    "先に 2D 図の矩形内の空白部分をクリックしてください。",
  );
  add("开放矩形 {0}", "Open rectangle {0}", "開放矩形 {0}");
  add("应用", "Apply", "適用");
  add(
    "JSON 超过 25 MB 上限",
    "JSON exceeds the 25 MB limit",
    "JSON が 25 MB の上限を超えています",
  );
  add("导入失败：", "Import failed: ", "読み込み失敗：");
  add(
    "不是有效的项目 JSON 或矩形超出上限",
    "Invalid project JSON or too many rectangles",
    "工程 JSON が無効、または矩形数が上限超過です",
  );
  add(
    "无效模板 / 判定规则",
    "Invalid template / classification rule",
    "無効なテンプレート / 判定規則",
  );
  add(
    "请先计算方案。",
    "Compute a solution first.",
    "先にプランを計算してください。",
  );
  add(
    "请先运行 COMPARE BOTH MODES。",
    "Run COMPARE BOTH MODES first.",
    "先に「両モードを比較」を実行してください。",
  );
  add("导出失败：", "Export failed: ", "出力失敗：");
  add(
    "图案模板格式不正确",
    "Invalid pattern template format",
    "パターンテンプレートの形式が不正です",
  );
  add(
    "白色轮廓过于复杂（>1000矩形），请简化图案",
    "White contours are too complex (>1000 rectangles); simplify the pattern",
    "白い輪郭が複雑すぎます（矩形 1000 個超）。パターンを簡略化してください",
  );
  add(
    "PNG 图案映射确认",
    "Confirm PNG pattern mapping",
    "PNG パターンの対応を確認",
  );
  add(
    "白色阈值 ≥235，透明区域忽略。图像将映射到 {0} × {1} mm；按 {2} × {3} 网格采样，识别 {4} 个矩形。此导入为近似轮廓，不能替代制造尺寸。",
    "White threshold ≥235; transparent pixels are ignored. The image maps to {0} × {1} mm, sampled on a {2} × {3} grid, producing {4} rectangles. This is an approximate contour, not manufacturing dimensions.",
    "白のしきい値は 235 以上で、透明部分は無視します。画像を {0} × {1} mm に対応させ、{2} × {3} 格子で標本化し、矩形 {4} 個を生成します。近似輪郭であり、製造寸法の代用にはなりません。",
  );
  add(
    "采用此近似图案",
    "Use this approximate pattern",
    "この近似パターンを使用",
  );
  add("PNG 导入失败：", "PNG import failed: ", "PNG 読み込み失敗：");
  add(
    "CANCELLED · 保留之前已完成的方案",
    "CANCELLED · Previously completed solutions retained",
    "キャンセル済み · 完了した方案は保持されます",
  );
  add(
    "请先完成计算。",
    "Complete a calculation first.",
    "先に計算を完了してください。",
  );
  add("方案名称", "Solution name", "プラン名");
  add(
    "保存方案的几何、模板或库存与当前参数不同，请加载对应工程。",
    "The saved geometry, templates or stock differ from the current inputs. Load the matching project.",
    "保存した形状・テンプレート・在庫が現在の入力と異なります。対応する工程を読み込んでください。",
  );
  add(
    "此设备未提供 WebGL。请使用 2D 工程图。",
    "WebGL is unavailable on this device. Use the 2D engineering view.",
    "この端末では WebGL を利用できません。2D 製図を使用してください。",
  );
  // Model diagnostics are translated only at the UI boundary; identifiers remain unchanged.
  add(
    "Panel {0} 必须为正数",
    "Panel {0} must be positive",
    "Panel {0} は正の値にしてください",
  );
  add(
    "孔位原点 / 错位无效",
    "Invalid hole origin / stagger",
    "穴の原点 / 千鳥オフセットが無効です",
  );
  add(
    "孔径导致孔重叠",
    "Hole diameter causes overlapping holes",
    "穴径によって穴が重なります",
  );
  add(
    "孔位超过本版本 25000 个安全上限",
    "Hole count exceeds the 25,000-hole safety limit",
    "穴数が本版の上限 25,000 個を超えています",
  );
  add(
    "阵列行列数必须为正整数且总数 ≤1000",
    "Array rows and columns must be positive integers; total ≤1000",
    "行列数は正の整数で、総数は 1000 以下にしてください",
  );
  add(
    "矩形尺寸必须为正数",
    "Rectangle dimensions must be positive",
    "矩形寸法は正の値にしてください",
  );
  add(
    "间距数量与阵列行列数不符，或存在负间距",
    "Gap count does not match the array, or a gap is negative",
    "間隔数が配列と一致しないか、負の間隔があります",
  );
  add(
    "水平尺寸链误差 {0} mm",
    "Horizontal dimension-chain error: {0} mm",
    "水平寸法連鎖の誤差：{0} mm",
  );
  add(
    "垂直尺寸链误差 {0} mm",
    "Vertical dimension-chain error: {0} mm",
    "垂直寸法連鎖の誤差：{0} mm",
  );
  add(
    "矩形 {0} 超出 Panel 或尺寸无效",
    "Rectangle {0} is outside the panel or has invalid dimensions",
    "矩形 {0} がパネル外、または寸法が無効です",
  );
  add(
    "矩形 {0} 与 {1} 重叠",
    "Rectangles {0} and {1} overlap",
    "矩形 {0} と {1} が重なっています",
  );
  add(
    "{0} 库存/点数/模板长度无效",
    "{0}: invalid stock, point count or template length",
    "{0}：在庫・点数・テンプレート長が無効です",
  );
  add(
    "{0} 裁剪 / 基材参数无效",
    "{0}: invalid cutting / substrate parameters",
    "{0}：切断 / 基材パラメーターが無効です",
  );
  add(
    "{0} 模板存在无效或重复点",
    "{0}: template contains invalid or duplicate points",
    "{0}：テンプレートに無効・重複した点があります",
  );
  for (const [source, en, ja] of [
    ["生成合法候选", "Generating legal candidates", "合法候補を生成中"],
    ["候选完成", "Candidates generated", "候補生成完了"],
    ["多次扫描改进", "Repeated scan improvement", "反復走査で改善中"],
    ["精确 Branch and Bound", "Exact branch and bound", "厳密分枝限定法"],
    [
      "重复原始材料 ID",
      "Duplicate source-strip ID",
      "元材 ID が重複しています",
    ],
    ["重复片段 ID", "Duplicate piece ID", "片 ID が重複しています"],
    [
      "来源材料类型不一致",
      "Source material types do not match",
      "元材の種類が一致しません",
    ],
    [
      "裁剪损耗越界",
      "Cutting loss exceeds the interval",
      "切断損失が区間を超えています",
    ],
    [
      "存在未使用或丢失的来源台账",
      "Unused or missing source ledger entries",
      "未使用または欠落した元材台帳があります",
    ],
    ["初始布局", "Initial layout", "初期配置"],
    ["当前最佳布局", "Best layout so far", "現在の最良配置"],
  ])
    add(source, en, ja);
  for (const [source, en, ja] of [
    [
      "{0} 非法旋转或翻面",
      "{0}: illegal rotation or flip",
      "{0}：不正な回転・反転",
    ],
    [
      "{0} 模板区间无效",
      "{0}: invalid template interval",
      "{0}：テンプレート区間が無効",
    ],
    [
      "{0} 不允许裁剪",
      "{0}: cutting is not allowed",
      "{0}：切断は許可されていません",
    ],
    [
      "{0} 来源区间重复或损耗冲突",
      "{0}: source interval reused or cutting loss conflicts",
      "{0}：元材区間の重複または損失の矛盾",
    ],
    [
      "{0} 裁剪次数或端点不符",
      "{0}: incorrect cutting count or endpoints",
      "{0}：切断回数・端点が不一致",
    ],
    [
      "{0} Plug 与孔位不匹配",
      "{0}: plugs do not match hole centers",
      "{0}：プラグと穴中心が不一致",
    ],
    [
      "{0} 误堵开放孔",
      "{0}: an open hole is incorrectly blocked",
      "{0}：開放穴を誤って封止",
    ],
    ["{0} 重复封堵", "{0}: duplicate coverage", "{0}：封止が重複"],
    [
      "{0} 覆盖记录与真实几何不一致",
      "{0}: recorded coverage differs from actual geometry",
      "{0}：充填記録が実形状と不一致",
    ],
    [
      "{0} 基材超界或跨越开放区域",
      "{0}: substrate outside the panel or bridging an open area",
      "{0}：基材が範囲外、または開放領域を横断",
    ],
    [
      "{0} 实体材料交叠",
      "{0}: physical substrates overlap",
      "{0}：実体基材が重なっています",
    ],
    ["{0} 库存超限", "{0}: stock limit exceeded", "{0}：在庫上限を超過"],
    [
      "{0} 原条余料 / 裁剪台账不一致",
      "{0}: leftover / cutting ledger mismatch",
      "{0}：元材の余材 / 切断台帳が不一致",
    ],
  ])
    add(source, en, ja);
  // Stable solver codes remain visible alongside their localized meaning.
  for (const [code, ja, zh] of [
    ["FEASIBLE", "実行可能", "可行解"],
    ["OPTIMAL", "最適性を証明済み", "已证明最优"],
    ["APPROXIMATE", "未完全な近似解", "近似或部分解"],
    ["INFEASIBLE", "解なしを証明済み", "已证明无解"],
    ["TIME LIMIT", "時間制限", "达到时间限制"],
    ["NOT SOLVED", "未計算", "未计算"],
    ["READY", "準備完了", "就绪"],
    ["OPEN", "開放", "开放"],
    ["BLOCKED", "封止済み", "已封堵"],
    ["UNCOVERED", "未封止", "未覆盖"],
  ])
    add(code, code, code + " · " + ja, code + " · " + zh);
  add(
    "NOT INSTALLATION READY",
    "NOT INSTALLATION READY",
    "NOT INSTALLATION READY · 取付未承認",
    "NOT INSTALLATION READY · 不可用于现场安装",
  );
  add(
    "NOT INSTALLATION READY · PROVISIONAL MODEL",
    "NOT INSTALLATION READY · PROVISIONAL MODEL",
    "NOT INSTALLATION READY · PROVISIONAL MODEL（仮定）",
    "NOT INSTALLATION READY · PROVISIONAL MODEL（暂定）",
  );
  add(
    "INSTALLATION READY",
    "INSTALLATION READY",
    "INSTALLATION READY · 取付可能",
    "INSTALLATION READY · 可用于安装",
  );
  // Header / static controls / exported report labels.
  for (const [source, en, ja, zh] of [
    ["toolCenter", "← Tool Center", "← ツール一覧", "← 工具中心"],
    [
      "subtitle",
      "LAYOUT OPTIMIZER / ENGINEERING WORKSPACE",
      "配置最適化 / エンジニアリング作業",
      "排布优化 / 工程工作台",
    ],
    ["language", "Language", "言語", "语言"],
    ["openProject", "Open project", "工程を開く", "打开工程"],
    ["saveProject", "Save JSON", "JSON を保存", "保存 JSON"],
    ["help", "Quick help", "クイックヘルプ", "快速说明"],
    ["guide", "Guide", "利用ガイド", "使用说明"],
    ["projectName", "Project name", "工程名", "项目名称"],
    ["local", "LOCAL COMPUTATION", "端末内で計算", "本机计算"],
    ["2d", "2D drawing", "2D 製図", "2D 工程图"],
    ["3d", "3D model", "3D モデル", "3D 实体"],
    ["split", "Split view", "分割表示", "分屏视图"],
    ["compareView", "Compare", "方案比較", "方案对比"],
    ["fit", "Fit", "全体表示", "适配"],
    ["top", "Top", "上面", "俯视"],
    ["side", "Side", "側面", "侧视"],
    ["iso", "Isometric", "等角投影", "等轴测"],
    ["areas", "Open areas", "開放領域", "开放区域"],
    ["bands", "Material bands", "材料帯", "材料带"],
    ["colors", "Material colors", "材料色", "材料颜色"],
    ["dimensions", "Dimensions", "寸法", "尺寸"],
    ["holeIds", "Hole IDs", "穴番号", "孔号"],
    ["stripIds", "Strip IDs", "材料番号", "材料号"],
    ["differences", "Highlight differences", "差分を強調", "突出差异"],
    ["dual3d", "Compare in 3D", "3D で比較", "双方案 3D"],
    [
      "viewHint",
      "True millimeter coordinates · Wheel to zoom · Drag to pan · Click to inspect",
      "実寸座標 mm · ホイールで拡大縮小 · ドラッグで移動 · クリックで確認",
      "真实毫米坐标 · 滚轮缩放 · 拖动平移 · 点击查询",
    ],
    [
      "selectionHint",
      "Click a hole, rectangle or material strip for details.",
      "穴・矩形・材料帯をクリックして詳細を確認します。",
      "点击孔、矩形或材料条查看几何信息。",
    ],
    ["installationPlan", "INSTALLATION PLAN", "取付手順", "安装指导"],
    ["notComputed", " / Not computed", " / 未計算", " / 尚未计算"],
    ["previous", "← Previous", "← 前へ", "← 上一步"],
    ["next", "Next →", "次へ →", "下一步 →"],
    ["showAll", "Show all", "すべて表示", "显示全部"],
    ["cancel", "Cancel", "キャンセル", "取消"],
    [
      "initialStatus",
      "READY · Parametric geometry / unconfirmed templates",
      "準備完了 · パラメトリック形状 / 未確認テンプレート",
      "就绪 · 参数化几何 / 未确认材料模板",
    ],
    [
      "localData",
      "v1.1.0 · Data stays on this device",
      "v1.1.0 · データは端末内に保持",
      "v1.1.0 · 数据保存在本机",
    ],
    ["close", "Close", "閉じる", "关闭"],
    [
      "FINAL INSTALLATION LAYOUT",
      "FINAL INSTALLATION LAYOUT",
      "取付配置図",
      "最终安装排布图",
    ],
    ["INSTALLATION GUIDE", "INSTALLATION GUIDE", "取付ガイド", "安装指导"],
    [
      "SOLUTION COMPARISON REPORT",
      "SOLUTION COMPARISON REPORT",
      "方案比較レポート",
      "方案对比报告",
    ],
  ])
    add(source, en, ja, zh);
  add(" / {0} STEPS", " / {0} STEPS", " / {0} 手順", " / {0} 步骤");
  add(
    "2D / 3D geometry and optimization remain unchanged when switching language.",
    "2D / 3D geometry and optimization remain unchanged when switching language.",
    "言語の切替で 2D / 3D の形状・最適化結果は変わりません。",
    "切换语言不改变 2D/3D 几何或优化结果。",
  );
})();
(function () {
  const add = (source, en, ja, zh = source) =>
    PlugMessages.push([source, zh, ja, en]);
  add(
    "inputParameters",
    "01 / INPUT PARAMETERS",
    "01 / 入力パラメーター",
    "01 / 输入参数",
  );
  add(
    "optimizationResults",
    "02 / OPTIMIZATION RESULTS",
    "02 / 最適化結果",
    "02 / 优化结果",
  );
  add("Quick workflow", "Quick workflow", "クイックガイド", "快速工作流程");
  add(
    "Verify dimensions and actual material templates before installation.",
    "Verify dimensions and actual material templates before installation.",
    "取付前に寸法と実際の材料テンプレートを確認してください。",
    "安装前核对尺寸和真实材料模板。",
  );
  add(
    "Choose an objective, compare both modes, then inspect the independent validation and installation steps.",
    "Choose an objective, compare both modes, then inspect the independent validation and installation steps.",
    "目的を選び、両モードを比較し、独立検証と取付手順を確認してください。",
    "选择优化目标，比较两种模式，并检查独立校验与安装步骤。",
  );
  add(
    "Switching language preserves geometry, stock, solutions and view.",
    "Switching language preserves geometry, stock, solutions and view.",
    "言語を切り替えても形状・在庫・方案・視点を保持します。",
    "切换语言会保留几何、库存、方案和视图。",
  );
  add(
    "Read the complete guide",
    "Read the complete guide",
    "詳しい利用ガイドを読む",
    "阅读完整使用说明",
  );
})();
(function () {
  const add = (source, ja, zh) => PlugMessages.push([source, zh, ja, source]);
  for (const row of [
    ["Project", "工程", "项目"],
    ["Panel", "パネル", "面板"],
    ["Diameter", "穴径", "孔径"],
    ["Holes", "穴数", "孔数"],
    ["Rule", "判定規則", "判定规则"],
    ["Pattern", "パターン", "图案"],
    ["Inventory", "在庫", "库存"],
    ["Coverage", "封止率", "覆盖"],
    ["Usage", "使用量", "用量"],
    ["Cuts", "切断回数", "裁剪次数"],
    ["Status", "状態", "状态"],
    ["Readiness", "取付可否", "安装就绪状态"],
    ["Date", "計算日時", "计算日期"],
    ["Version", "ソフトウェア版", "软件版本"],
    ["Language", "言語", "语言"],
    ["Step", "手順", "步骤"],
    ["Material", "材料", "材料"],
    ["Original Strip", "元材 ID", "原条 ID"],
    ["Piece", "片 ID", "片段 ID"],
    ["Start Hole", "開始穴", "起始孔"],
    ["End Hole", "終了穴", "结束孔"],
    ["Plugs", "プラグ数", "Plug 数"],
    ["Cut before piece", "片の前で切断", "片段前裁剪"],
    ["Cut after piece", "片の後で切断", "片段后裁剪"],
    [
      "Template Start (1-based)",
      "テンプレート開始番号 (1-based)",
      "模板起始编号（从1计）",
    ],
    ["Template End", "テンプレート終了番号", "模板结束编号"],
    ["X translation mm", "X 移動 mm", "X 平移 mm"],
    ["Y translation mm", "Y 移動 mm", "Y 平移 mm"],
    ["Covered Hole IDs", "封止する穴番号", "覆盖孔位编号"],
    ["Page", "ページ", "页"],
    ["Stock", "在庫", "库存"],
    ["Used", "使用元材", "已用原条"],
    ["Uncut", "未切断", "完整使用"],
    ["Remaining", "残在庫", "剩余库存"],
    ["Loss", "損失", "损耗"],
    ["Leftovers", "余材", "余料"],
    ["Keep", "使用範囲", "保留区间"],
    [
      "Fit to page, not 1:1; dimensions govern.",
      "用紙に合わせて縮尺変更。1:1 ではなく、寸法値を優先。",
      "按页面缩放，非1:1；以标注尺寸为准。",
    ],
    [
      "Cut indices refer to source-strip plugs; loss uses plug slots.",
      "切断番号は元材のプラグ番号、損失単位はプラグスロットです。",
      "裁剪编号对应原条 Plug；损耗单位为 Plug 槽。",
    ],
    ["intersection", "円と矩形の交差で開放", "圆孔与矩形任意相交"],
    ["center", "中心が領域内なら開放", "孔中心位于开放区"],
    ["whole", "穴全体が領域内なら開放", "全孔位于开放区"],
  ])
    add(...row);
})();
PlugMessages.push([
  "openTool",
  "打开优化器",
  "最適化ツールを開く",
  "Open optimizer",
]);

PlugMessages.push(
  ["x / mm", "X / mm", "X / mm", "X / mm"],
  ["y / mm", "Y / mm", "Y / mm", "Y / mm"],
  ["width / mm", "宽度 / mm", "幅 / mm", "Width / mm"],
  ["height / mm", "高度 / mm", "高さ / mm", "Height / mm"],
);
