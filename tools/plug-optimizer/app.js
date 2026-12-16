"use strict";
const alert = (message) => window.alert(PlugI18n.message(message));
const E = PanelEngineFactory(),
  X = PanelExports,
  $ = (id) => document.getElementById(id),
  esc = X.esc;
let project = E.defaults();
project.archives = [];
project.rects = E.arrayRects(project.pattern);
let inspection = null,
  lastProgress = null;
let hh = [],
  current = null,
  view = "2d",
  selected = null,
  only = null,
  rectSelected = null,
  worker = null,
  workerURL = null,
  queue = [],
  busy = false,
  three = [],
  zoomBox = null,
  animation = null,
  undo = [],
  snapshots = [],
  dragState = null;
const num = (x) =>
  Number(x)
    .toFixed(3)
    .replace(/\.?0+$/, "");
function field(label, path, value, step = "any") {
  return H`<label class="field">${T(label)}<input type="number" step="${step}" data-path="${path}" value="${value}"></label>`;
}
function check(label, path, value) {
  return H`<label class="field">${T(label)}<input type="checkbox" data-path="${path}" ${value ? "checked" : ""}></label>`;
}
function forms() {
  const p = project,
    a = p.panel,
    t = p.pattern;
  const geometry = [
    ["Width / mm", "width"],
    ["Height / mm", "height"],
    ["Diameter / mm", "diameter"],
    ["Pitch X / mm", "pitchX"],
    ["Pitch Y / mm", "pitchY"],
    ["Stagger / mm", "stagger"],
    ["Origin X / mm", "x0"],
    ["Origin Y / mm", "y0"],
    [T("示意厚度 / mm"), "thickness"],
  ]
    .map(([l, k]) => field(l, "panel." + k, a[k]))
    .join("");
  $("forms").innerHTML =
    H`<details open><summary>Panel Geometry / 孔位</summary>${geometry}<div class="hint">左上角 (0,0)，Y 向下。厚度为 <b>Illustrative Thickness</b>。所有数值使用 mm。</div></details><details open><summary>Plug Inventory / 库存</summary><table class="inventory"><tr><th>材料</th><th>库存</th><th>颜色</th><th>模板</th></tr>${p.materials.map((m, i) => H`<tr><td>${m.id}</td><td><input aria-label="${m.id}库存" type="number" min="0" step="1" data-path="materials.${i}.stock" value="${m.stock}"></td><td><input aria-label="${m.id}颜色" type="color" data-path="materials.${i}.color" value="${m.color}"></td><td><button data-template="${i}">${m.confirmed ? T("已确认") : T("暂定")}</button></td></tr>`).join("")}</table><p class="hint warn">ASSUMED / PROVISIONAL 模板。真实排列、基材轮廓与可裁剪边界须在模板编辑器中核对。仅支持平移，不自动旋转或翻面。</p></details><details open><summary>Target Open Areas / 图案</summary>${field("Columns", "pattern.cols", t.cols, 1)}${field("Rows", "pattern.rows", t.rows, 1)}${field("Rect width / mm", "pattern.width", t.width)}${field("Rect height / mm", "pattern.height", t.height)}${["left", "right", "top", "bottom"].map((k) => field(k + " margin / mm", "pattern." + k, t[k])).join("")}<label class="field">Horizontal gaps<input data-array="gapsX" value="${t.gapsX.join(",")}"></label><label class="field">Vertical gaps<input data-array="gapsY" value="${t.gapsY.join(",")}"></label>${field("Reference / mm", "pattern.reference", t.reference)}<label class="field">62 mm 定义<select id="referenceRole"><option value="other" ${t.referenceRole === "other" ? "selected" : ""}>未确认 / Other</option><option value="width" ${t.referenceRole === "width" ? "selected" : ""}>Rectangle Width</option><option value="height" ${t.referenceRole === "height" ? "selected" : ""}>Rectangle Height</option><option value="both" ${t.referenceRole === "both" ? "selected" : ""}>宽与高</option></select></label><button class="secondary" id="generate">生成阵列 / 检查尺寸链</button>${check(T("已核对图案制造尺寸"), "pattern.confirmed", t.confirmed)}<label class="field">开放孔判定<select id="rule"><option value="intersection">任意相交 = OPEN</option><option value="center">中心在区域内</option><option value="whole">整个圆孔在区域内</option></select></label><div class="row"><button id="addRect">添加矩形</button><button id="editRect">编辑选中</button></div><div class="row"><button id="duplicateRect">复制</button><button id="deleteRect">删除</button><button id="undo">撤销</button></div><button class="secondary" id="importPng">导入 PNG 白色开放图案</button><button class="secondary" id="savePattern">保存图案模板</button><button class="secondary" id="loadPattern">加载图案模板</button><p class="hint">暂定闭合尺寸 60.166667 × 58.666667 mm。62 mm 尚未确认；设为固定边长会显示冲突。拖动矩形后转为自定义图案。</p></details><details open><summary>Optimization Settings</summary><label class="field">Optimization Mode<select data-path="settings.mode"><option value="cutting">Minimum Cutting</option><option value="material">Minimum Material</option></select></label><label class="field">Time Limit<select data-path="settings.seconds">${[10, 30, 60, 120].map((v) => H`<option value="${v}" ${p.settings.seconds === v ? "selected" : ""}>${v} seconds</option>`).join("")}</select></label>${check(T("允许基材跨越开放区"), "settings.allowBridge", p.settings.allowBridge)}<p class="hint">硬约束优先；小案例精确搜索，大面板多次贪心搜索。无最优性证明时不显示 OPTIMAL。</p><button class="primary" id="optimize">OPTIMIZE LAYOUT</button><button class="secondary" id="compare">COMPARE BOTH MODES</button></details>`;
  $("rule").value = p.rule;
  document.querySelector('[data-path="settings.mode"]').value = p.settings.mode;
  $("projectName").value = p.name;
}
function remember() {
  undo.push(E.clone(project));
  if (undo.length > 30) undo.shift();
}
function invalidate() {
  current = null;
  project.solutions = [];
  selected = null;
  only = null;
  stopAnimation();
}
function refresh() {
  const issues = E.geometryIssues(project);
  if (issues.some((s) => /必须为正数|安全上限|原点|行列数/.test(s))) {
    hh = [];
  } else hh = E.holes(project);
  $("notice").innerHTML = issues.length
    ? H`<b>GEOMETRY CONFLICT</b> · ${issues.map((x) => esc(T(x))).join(" · ")}`
    : T`${project.pattern.confirmed ? T("图案已确认") : T("PROVISIONAL PATTERN")} · ${project.materials.every((m) => m.confirmed && m.contourConfirmed) ? T("材料模板已确认") : T("ASSUMED MATERIAL TEMPLATES")} · ${hh.length} 孔 · ${project.rects.length} 个开放矩形`;
  $("legend").innerHTML = project.materials
    .map(
      (m) =>
        esc(m.id) +
        ' <i style="background:' +
        m.color +
        PlugI18n.html('"></i>'),
    )
    .join(" ");
  renderViews();
  renderResults();
  renderPlan();
  $("projectName").value = project.name;
}
function assignment(r) {
  const map = new Map();
  for (const piece of r?.pieces || [])
    for (const h of piece.holes) map.set(h, piece);
  return map;
}
function dimension(x1, y1, x2, y2, label, vertical = false) {
  const off = vertical ? -7 : 7,
    tx = (x1 + x2) / 2 + (vertical ? off : 0),
    ty = (y1 + y2) / 2 + (vertical ? 0 : -3);
  return H`<g stroke="#526c64" stroke-width=".45" fill="none"><path d="M${x1},${y1} L${x2},${y2}" marker-start="url(#arrow)" marker-end="url(#arrow)"/></g><text x="${tx}" y="${ty}" fill="#304d44" text-anchor="middle" font-size="4" ${vertical ? T`transform="rotate(-90 ${tx} ${ty})"` : ""}>${esc(label)} mm</text>`;
}
function svgBody(r, exporting = false) {
  const a = project.panel,
    as = assignment(r),
    other = assignment(project.solutions.find((x) => x !== r)),
    toggle = (id) => (exporting ? true : $(id).checked);
  let out = H`<defs><marker id="arrow" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M10 0L0 5L10 10" fill="none" stroke="#526c64" stroke-width="1.4"/></marker></defs><rect x="0" y="0" width="${a.width}" height="${a.height}" fill="#bad9b4" stroke="#4e7060" stroke-width=".8"/>`;
  if (toggle("showAreas"))
    for (const rect of project.rects)
      out += H`<rect class="rect" data-rect="${esc(rect.id)}" x="${rect.x}" y="${rect.y}" width="${rect.width}" height="${rect.height}" fill="#fff" stroke="${rect.id === rectSelected ? "#e99a38" : "#a9c0ac"}" stroke-width="${rect.id === rectSelected ? 1.2 : 0.3}"/>`;
  for (const piece of r?.pieces || []) {
    if (only && piece.id !== only && !exporting) continue;
    const mat = project.materials[piece.mi],
      pts = piece.holes.map((i) => hh[i]),
      color = toggle("showColors") ? mat.color : "#657d76",
      highlight = !exporting && piece.id === selected;
    const path = pts.map((h, i) => T`${i ? "L" : "M"}${h.x},${h.y}`).join(" ");
    if (toggle("showBands"))
      out += H`<path class="piece" data-piece="${piece.id}" d="${path}" stroke="${color}" stroke-width="${mat.substrateWidth}" stroke-linecap="round" stroke-linejoin="round" opacity="${highlight ? 0.85 : 0.33}" fill="none"/>`;
    if (highlight)
      out += H`<path d="${path}" stroke="#142b37" stroke-width="${mat.substrateWidth + 1.8}" fill="none" opacity=".55" pointer-events="none"/>`;
    if (toggle("showIds") && pts.length) {
      let h = pts[Math.floor(pts.length / 2)];
      out += H`<text x="${h.x + 2}" y="${h.y - 2}" font-size="2.8" fill="#233d37" data-piece="${piece.id}">${esc(piece.source)}/${piece.id}</text>`;
    }
    if (piece.cuts) {
      for (const h of [
        piece.cutBefore ? pts[0] : null,
        piece.cutAfter ? pts.at(-1) : null,
      ].filter(Boolean))
        out += H`<path d="M${h.x - 2},${h.y - 2}l4 4m0 -4l-4 4" stroke="#263d3e" stroke-width=".6" pointer-events="none"/>`;
    }
  }
  for (const h of hh) {
    const piece = as.get(h.index),
      visible = !only || piece?.id === only || exporting;
    let color = h.open
      ? "#fff"
      : piece && visible
        ? toggle("showColors")
          ? project.materials[piece.mi].color
          : "#657d76"
        : "#a26bc2";
    let diff =
      $("showDiff").checked &&
      project.solutions.length > 1 &&
      (piece?.material !== other.get(h.index)?.material ||
        piece?.dx !== other.get(h.index)?.dx ||
        piece?.dy !== other.get(h.index)?.dy ||
        piece?.a !== other.get(h.index)?.a);
    out += H`<circle class="hole" data-hole="${h.index}" cx="${h.x}" cy="${h.y}" r="${h.diameter / 2}" fill="${color}" stroke="${diff ? "#111" : h.boundary ? "#e59b35" : "#45604e"}" stroke-width="${diff ? 0.85 : 0.2}"/>`;
    if (!exporting && $("showHoleIds").checked)
      out += H`<text x="${h.x + 1.6}" y="${h.y}" font-size="1.7" fill="#314c40" pointer-events="none">${h.id}</text>`;
  }
  if (toggle("showDims")) {
    out +=
      H`<g stroke="#526c64" stroke-width=".35"><path d="M0 0V-23M${a.width} 0V-23M0 0H-23M0 ${a.height}H-23"/></g>` +
      dimension(0, -18, a.width, -18, num(a.width)) +
      dimension(-18, 0, -18, a.height, num(a.height), true);
    const t = project.pattern;
    if (project.rects.length) {
      const r = project.rects[0],
        maxX = Math.max(...project.rects.map((r) => r.x + r.width)),
        maxY = Math.max(...project.rects.map((r) => r.y + r.height));
      out +=
        dimension(0, r.y - 7, r.x, r.y - 7, num(r.x)) +
        dimension(maxX, r.y - 7, a.width, r.y - 7, num(a.width - maxX)) +
        dimension(a.width + 10, 0, a.width + 10, r.y, num(r.y), true) +
        dimension(
          a.width + 10,
          maxY,
          a.width + 10,
          a.height,
          num(a.height - maxY),
          true,
        ) +
        dimension(
          r.x,
          r.y + r.height + 5,
          r.x + r.width,
          r.y + r.height + 5,
          num(r.width),
        ) +
        dimension(r.x - 5, r.y, r.x - 5, r.y + r.height, num(r.height), true);
      if (!project.customPattern) {
        let x = t.left + t.width;
        for (let i = 0; i < t.gapsX.length; i++) {
          out += dimension(
            x,
            t.top - 10,
            x + t.gapsX[i],
            t.top - 10,
            num(t.gapsX[i]),
          );
          x += t.gapsX[i] + t.width;
        }
        let y = t.top + t.height;
        for (let i = 0; i < t.gapsY.length; i++) {
          out += dimension(
            t.left - 9,
            y,
            t.left - 9,
            y + t.gapsY[i],
            num(t.gapsY[i]),
            true,
          );
          y += t.gapsY[i] + t.height;
        }
      }
    }
    out += H`<text x="0" y="${a.height + 15}" font-size="4" fill="#304c42">Ø${a.diameter} mm · Pitch ${a.pitchX} / ${a.pitchY} mm · Stagger ${a.stagger} mm</text>`;
    const pair = hh.find((h) => h.col === 0 && h.row === 1),
      first = hh.find((h) => h.col === 0 && h.row === 0),
      next = hh.find((h) => h.col === 1 && h.row === 0);
    if (first && pair)
      out += dimension(
        first.x + 4,
        first.y,
        first.x + 4,
        pair.y,
        num(pair.y - first.y),
        true,
      );
    if (first && next)
      out += dimension(
        first.x,
        first.y + 20,
        next.x,
        first.y + 20,
        num(next.x - first.x),
      );
  }
  return out;
}
function renderViews() {
  const cameraStates = three.map((r) => r.getState?.());
  for (const r of three) r.dispose();
  three = [];
  const left = $("leftView"),
    right = $("rightView");
  left.replaceChildren();
  right.replaceChildren();
  right.style.display = ["compare", "split"].includes(view) ? "block" : "none";
  left.style.width = ["compare", "split"].includes(view) ? "50%" : "100%";
  right.style.width = "50%";
  const box = zoomBox || [
    -40,
    -36,
    project.panel.width + 80,
    project.panel.height + 70,
  ];
  function draw2(host, r, caption) {
    host.innerHTML = H`<svg xmlns="http://www.w3.org/2000/svg" viewBox="${box.join(" ")}" aria-label="Panel 二维毫米工程图">${svgBody(r)}</svg><div class="caption">${esc(caption)}</div>`;
    bindSVG(host, r);
  }
  function draw3(host, r) {
    three.push(
      createPanel3D(host, project, hh, r, {
        selected,
        only,
        cameraState: cameraStates[three.length],
        accurate: !!$("accurate3d")?.checked,
        section: Number($("section3d")?.value ?? 100) / 100,
        opacity: Number($("opacity3d")?.value ?? 100) / 100,
        areas: $("showAreas").checked,
        materials: $("showBands").checked,
        colors: $("showColors").checked,
        onPick: (h) => {
          if (r && r !== current) {
            current = r;
            renderResults();
            renderPlan();
          }
          showHole(h);
        },
      }),
    );
    const c = document.createElement("div");
    c.className = "caption";
    c.textContent = T`THROUGH-HOLE GEOMETRY · Illustrative thickness ${project.panel.thickness} mm · 拖动旋转 / Shift 平移`;
    host.append(c);
  }
  if (view === "3d") draw3(left, current);
  else if (view === "split") {
    draw2(left, current, T("2D / mm"));
    draw3(right, current);
  } else if (view === "compare") {
    if ($("compare3d").checked) {
      draw3(left, project.solutions[0] || current);
      draw3(right, project.solutions[1] || null);
    } else {
      draw2(left, project.solutions[0] || current, T("MINIMUM CUTTING"));
      draw2(right, project.solutions[1] || null, T("MINIMUM MATERIAL"));
    }
  } else draw2(left, current, T("TOP VIEW / TRUE MILLIMETRES"));
  document
    .querySelectorAll("[data-view]")
    .forEach((b) => b.classList.toggle("active", b.dataset.view === view));
}
function viewPoint(svg, e) {
  return new DOMPoint(e.clientX, e.clientY).matrixTransform(
    svg.getScreenCTM().inverse(),
  );
}
function bindSVG(host, result) {
  const svg = host.querySelector("svg");
  svg.addEventListener(
    "wheel",
    (e) => {
      e.preventDefault();
      const v = svg.viewBox.baseVal,
        pt = viewPoint(svg, e),
        s = Math.exp(e.deltaY * 0.001);
      if (v.width * s < 15 || v.width * s > 10000) return;
      zoomBox = [
        pt.x + (v.x - pt.x) * s,
        pt.y + (v.y - pt.y) * s,
        v.width * s,
        v.height * s,
      ];
      syncBox();
    },
    { passive: false },
  );
  svg.onpointerdown = (e) => {
    if (e.button !== 0) return;
    const pt = viewPoint(svg, e),
      rect = e.target.dataset.rect;
    dragState = {
      pt,
      x: e.clientX,
      y: e.clientY,
      box: [
        svg.viewBox.baseVal.x,
        svg.viewBox.baseVal.y,
        svg.viewBox.baseVal.width,
        svg.viewBox.baseVal.height,
      ],
      rect: rect && !busy ? project.rects.find((r) => r.id === rect) : null,
      moved: false,
    };
    if (dragState.rect) {
      dragState.original = { ...dragState.rect };
      rectSelected = rect;
    }
    svg.setPointerCapture(e.pointerId);
  };
  svg.onpointermove = (e) => {
    if (!dragState) return;
    let dx = e.clientX - dragState.x,
      dy = e.clientY - dragState.y;
    if (Math.hypot(dx, dy) < 3 && !dragState.moved) return;
    if (!dragState.moved && dragState.rect) remember();
    dragState.moved = true;
    const scale = dragState.box[2] / svg.getBoundingClientRect().width;
    if (dragState.rect) {
      const location = viewPoint(svg, e);
      dragState.rect.x = dragState.original.x + location.x - dragState.pt.x;
      dragState.rect.y = dragState.original.y + location.y - dragState.pt.y;
      const node = svg.querySelector(
        T`[data-rect="${CSS.escape(dragState.rect.id)}"]`,
      );
      node?.setAttribute("x", dragState.rect.x);
      node?.setAttribute("y", dragState.rect.y);
    } else {
      const now = viewPoint(svg, e);
      zoomBox = [
        dragState.box[0] - (now.x - dragState.pt.x),
        dragState.box[1] - (now.y - dragState.pt.y),
        dragState.box[2],
        dragState.box[3],
      ];
      syncBox();
      dragState.pt = viewPoint(svg, e);
      dragState.box = zoomBox.slice();
    }
  };
  svg.onpointerup = (e) => {
    const d = dragState;
    dragState = null;
    if (d?.moved && d.rect) {
      project.customPattern = true;
      project.pattern.confirmed = false;
      invalidate();
      refresh();
      return;
    }
    if (d?.moved) return;
    const target = document.elementFromPoint(e.clientX, e.clientY);
    if (
      (target?.dataset.hole !== undefined || target?.dataset.piece) &&
      result &&
      result !== current
    ) {
      current = result;
      renderResults();
      renderPlan();
    }
    if (target?.dataset.hole !== undefined) showHole(hh[+target.dataset.hole]);
    else if (target?.dataset.piece) {
      if (result !== current && result) {
        current = result;
        renderResults();
        renderPlan();
      }
      selectPiece(target.dataset.piece);
    } else if (d?.rect) {
      rectSelected = d.rect.id;
      $("selection").textContent =
        T`矩形 ${d.rect.id} · X ${num(d.rect.x)} Y ${num(d.rect.y)} · ${num(d.rect.width)} × ${num(d.rect.height)} mm · 可拖动或点击“编辑选中”`;
    }
  };
}
function syncBox() {
  document
    .querySelectorAll(".viewport svg")
    .forEach((svg) => svg.setAttribute("viewBox", zoomBox.join(" ")));
}
function showHole(h) {
  if (!h) return;
  inspection = h.index;
  const piece = assignment(current).get(h.index);
  $("selection").textContent =
    T`${h.id} · (${num(h.x)}, ${num(h.y)}) mm · Ø${h.diameter} · ${T(h.open ? "OPEN" : piece ? "BLOCKED" : "UNCOVERED")}${h.boundary ? T(" · 边界孔") : ""}${piece ? T` · ${piece.material} / ${piece.source} / ${piece.id}` : ""}`;
  if (piece) selectPiece(piece.id, false);
}
function selectPiece(id, details = true) {
  selected = id;
  if (details) inspection = null;
  const piece = current?.pieces.find((x) => x.id === id);
  if (!piece) return;
  if (details)
    $("selection").textContent =
      T`${piece.material} / ${piece.source} / ${piece.id} · ${hh[piece.holes[0]].id} → ${hh[piece.holes.at(-1)].id} · ${T(project.materials[piece.mi].direction)} · ${piece.holes.length} plugs · 本次 ${piece.cuts} cuts · 原条保留 Plug ${piece.a + 1}–${piece.b} · 平移 (${num(piece.dx)}, ${num(piece.dy)}) mm`;
  renderViews();
  document
    .querySelectorAll("#plan tr[data-piece]")
    .forEach((r) => r.classList.toggle("selected", r.dataset.piece === id));
  document
    .querySelector(T`#plan tr[data-piece="${id}"]`)
    ?.scrollIntoView({ block: "nearest" });
}
function sortedPieces() {
  return [...(current?.pieces || [])].sort(
    (a, b) => a.mi - b.mi || a.id.localeCompare(b.id),
  );
}
function renderPlan() {
  const pieces = sortedPieces();
  $("planCount").textContent = T` / ${pieces.length} STEPS`;
  $("plan").innerHTML = pieces.length
    ? H`<table class="data"><thead><tr><th>STEP</th><th>TYPE</th><th>ORIGINAL STRIP / PIECE</th><th>START → END</th><th>DIRECTION</th><th>PLUGS</th><th>CUTS / KEEP</th></tr></thead><tbody>${pieces.map((x, i) => H`<tr data-piece="${x.id}"><td class="stepbadge">${String(i + 1).padStart(3, "0")}</td><td style="color:${project.materials[x.mi].color}">${x.material}</td><td>${x.source} / ${x.id}</td><td>${hh[x.holes[0]].id} → ${hh[x.holes.at(-1)].id}</td><td>${T(project.materials[x.mi].direction)}</td><td>${x.holes.length}</td><td>${x.cuts} / ${x.a + 1}–${x.b}</td></tr>`).join("")}</tbody></table>`
    : PlugI18n.html(
        '<p class="hint" style="padding:20px">优化后显示原条来源、安装位置与裁剪区间。未确认模板时仅供几何规划。</p>',
      );
}
function constraintSignature() {
  return JSON.stringify({
    panel: project.panel,
    rects: project.rects,
    pattern: project.pattern,
    materials: project.materials,
    rule: project.rule,
    allowBridge: project.settings.allowBridge,
  });
}
function stat(k, v, cls = "") {
  return H`<div class="stat"><span>${esc(T(k))}</span><b class="${cls}">${esc(T(v))}</b></div>`;
}
function renderResults() {
  const r = current,
    v = r?.validation,
    total = hh.length,
    open = hh.filter((h) => h.open).length,
    covered = v?.covered || 0,
    required = total - open;
  let html = H`<div class="resultblock"><h3>SOLVER STATUS</h3><span class="pill">${esc(T(r?.status || "NOT SOLVED"))}</span><p class="hint ${r?.ready ? "good" : "warn"}">${esc(T(r?.label || "NOT INSTALLATION READY · PROVISIONAL MODEL"))}</p><div class="bigstat">${required ? ((covered / required) * 100).toFixed(1) : "0"}<small> % COVERAGE</small></div><div class="bar"><div style="width:${required ? (covered / required) * 100 : 0}%"></div></div>${stat("Total holes", total)}${stat("Open holes", open)}${stat("Required blocked", required)}${stat("Successfully blocked", covered)}${stat("Uncovered", v?.missing.length ?? required)}${stat("Incorrectly blocked", v?.incorrect ?? 0)}</div>`;
  if (r?.metrics) {
    html += H`<div class="resultblock"><h3>MATERIAL USAGE / 原条不重复计数</h3>${project.materials
      .map((m, mi) => {
        const sources = r.sources.filter((s) => s.mi === mi),
          pieces = r.pieces.filter((x) => x.mi === mi),
          installed = pieces.reduce((n, x) => n + x.holes.length, 0),
          reusable = sources.reduce(
            (n, s) =>
              n +
              s.free
                .filter(([a, b]) => b - a >= m.minPiece)
                .reduce((n, [a, b]) => n + b - a, 0),
            0,
          ),
          waste = sources.reduce(
            (n, s) =>
              n +
              s.loss +
              s.free
                .filter(([a, b]) => b - a < m.minPiece)
                .reduce((n, [a, b]) => n + b - a, 0),
            0,
          );
        return H`<div style="border-left:3px solid ${m.color};padding-left:9px;margin:10px 0">${stat(m.id + T(" 原条 / 库存"), sources.length + " / " + m.stock)}${stat(T("完整使用 / 裁剪条"), sources.filter((s) => !s.cuts).length + " / " + sources.filter((s) => s.cuts).length)}${stat(T("裁剪片段 / 已装 Plug"), pieces.filter((x) => sources.find((s) => s.id === x.source)?.cuts).length + " / " + installed)}${stat(T("废弃 / 可回收 Plug"), waste + " / " + reusable)}${stat(T("剩余完整条"), m.stock - sources.length)}</div>`;
      })
      .join(
        "",
      )}</div><div class="resultblock"><h3>CUTTING SUMMARY</h3>${stat("Total cuts", r.metrics.cuts)}${stat("Cut strips", r.metrics.cutStrips)}${stat("Consumed strips", r.metrics.strips)}${stat("Reusable plugs", r.metrics.leftover)}${stat("Waste plugs", r.metrics.waste)}${stat("Installation steps", r.metrics.steps)}</div><div class="resultblock"><h3>SOLVER DIAGNOSTICS</h3>${stat("Elapsed", r.elapsed.toFixed(3) + " s")}${stat("Maximal run candidates", r.candidates)}${stat("Primary coverage + stock constraints", r.constraints)}${stat("Objective (lexicographic)", r.objective.join(" / "))}${stat("Strip lower bound", r.lowerBound.strips)}${stat("Optimality gap", r.gap === 0 ? "0% (proven)" : "Not certified")}<p class="hint">${r.candidateComplete ? T("候选扫描完成") : T("候选扫描达到时间预算")}。候选数按最大连续区间计，精确搜索会展开子区间。最优性只针对已建模的平移、线性片段与保守胶囊基材模型。</p></div>`;
    if (!v.valid)
      html += H`<div class="resultblock error"><h3>NOT INSTALLATION READY</h3><p>缺少理论 Plug：${r.capacityShortfall}；漏堵：${v.missing.length}。</p><p class="hint">${v.missing.slice(0, 18).map(esc).join(", ")}${v.missing.length > 18 ? " …" : ""}</p>${v.errors.map((x) => H`<p>${esc(T(x))}</p>`).join("")}<p class="hint">${r.status === "INFEASIBLE" ? T("已证明库存容量不足或有孔缺少合法候选。") : T("当前搜索未找到完整覆盖；这不等于已证明无解。可增加时间、库存或允许裁剪。")}</p></div>`;
    html += H`<div class="resultblock"><h3>CUTTING LEDGER</h3><p class="hint">余料区间为原条 Plug 编号（含首尾）。损耗单位：Plug slots。裁剪后不能把余料当作新库存。</p>${r.sources.map((s) => H`<div class="hint">${esc(s.id)} · ${s.cuts} cuts · loss ${s.loss}<br>余料 ${s.free.map(([a, b]) => T`${a + 1}–${b}`).join(", ") || T("无")}</div>`).join("")}</div>`;
  }
  if (project.solutions.length) {
    const good = project.solutions.filter((x) => x.validation.valid),
      recommended = [...good].sort(
        (a, b) =>
          a.metrics.cuts - b.metrics.cuts ||
          a.metrics.strips - b.metrics.strips,
      )[0];
    html += H`<div class="resultblock"><h3>SOLUTION COMPARISON</h3>${project.solutions.map((x, i) => H`<button class="secondary" data-solution="${i}">${x.mode === "cutting" ? T("Minimum Cutting") : T("Minimum Material")}${x === current ? " ✓" : ""}</button><p class="hint">${T(x.status)} · ${x.metrics.strips} 条 / ${x.metrics.cuts} 剪 / 废料 ${x.metrics.waste} / 余料 ${x.metrics.leftover} / 步骤 ${x.metrics.steps} / ${x.elapsed.toFixed(2)}s</p>`).join("")}${recommended ? H`<p class="good">Recommended: ${recommended.mode === "cutting" ? T("Minimum Cutting") : T("Minimum Material")}</p><p class="hint">先通过独立校验，再优先裁剪较少者；裁剪相同时选择原条消耗较少者。${good.length === 2 ? T("相差 ") + Math.abs(good[0].metrics.cuts - good[1].metrics.cuts) + T(" 次裁剪。") : ""}</p>` : PlugI18n.html('<p class="warn">当前无完整可行方案可推荐。</p>')}</div>`;
  }
  html += H`<div class="resultblock"><h3>SAVED SOLUTIONS</h3><button class="secondary" id="archiveSolution">保存当前方案</button>${(project.archives || []).map((a, i) => H`<button class="secondary" data-archive="${i}">${esc(a.name)}</button>`).join("")}<p class="hint">保存的方案随工程 JSON 保留。仅可在几何、模板和库存相同的情况下选用。</p></div><div class="resultblock"><h3>3D MODEL CONTROLS</h3><label class="field">精细孔网格<input id="accurate3d" type="checkbox"></label><label class="field">基板不透明度 / %<input id="opacity3d" type="range" min="10" max="100" value="100"></label><label class="field">截面 Y / %<input id="section3d" type="range" min="5" max="100" value="100"></label><p class="hint">所有小孔为贯穿网格。开放矩形是图案规则，不是板上的矩形切口。侧视厚度为示意值。</p></div><div class="resultblock"><h3>EXPORT / 本地生成</h3><div class="exports">${["SVG", "PNG", "PDF", "CSV"].map((x) => H`<button data-export="${x}">${x}</button>`).join("")}<button id="comparisonPdf">对比 PDF</button><button id="print">打印</button></div><p class="hint">PDF 包含布局、裁剪台账与逐步清单。JSON 保存完整模板及方案。</p></div>`;
  $("resultBody").innerHTML = html;
}
function setBusy(value) {
  busy = value;
  $("cancel").disabled = !value;
  $("inputs")
    .querySelectorAll("input,select,button")
    .forEach((el) => (el.disabled = value));
  $("load").disabled = value;
  $("projectName").disabled = value;
}
function launch(mode) {
  const p = E.clone(project);
  p.settings.mode = mode;
  const source = `const E=(${PanelEngineFactory.toString()})();onmessage=e=>{try{postMessage({type:'result',data:E.solve(e.data,d=>postMessage({type:'progress',data:d}))});}catch(error){postMessage({type:'error',message:error.stack||String(error)});}}`;
  workerURL = URL.createObjectURL(
    new Blob([source], { type: "text/javascript" }),
  );
  worker = new Worker(workerURL);
  worker.onmessage = (e) => {
    const d = e.data;
    if (d.type === "progress") {
      lastProgress = { mode, data: d.data };
      $("progressText").textContent =
        T`${T(mode === "cutting" ? "Minimum Cutting" : "Minimum Material")} · ${T(d.data.phase)} · ${d.data.covered ?? d.data.candidates ?? d.data.translations ?? d.data.nodes ?? ""}`;
      $("progress").value = Math.min(95, $("progress").value + 1);
    } else if (d.type === "result") {
      finishWorker();
      const r = d.data;
      if (r.status === "GEOMETRY CONFLICT") {
        alert(r.issues.join("\n"));
        done();
        return;
      }
      r.validation = E.validate(project, r);
      r.ready = r.ready && r.validation.valid;
      project.solutions.push(r);
      current = r;
      refresh();
      if (queue.length) launch(queue.shift());
      else {
        if (project.solutions.length === 2) {
          view = "compare";
          const valid = project.solutions.filter((x) => x.validation.valid);
          current =
            valid.sort(
              (a, b) =>
                a.metrics.cuts - b.metrics.cuts ||
                a.metrics.strips - b.metrics.strips,
            )[0] || r;
        }
        done();
        refresh();
      }
    } else {
      finishWorker();
      done();
      alert(d.message);
    }
  };
  worker.onerror = (e) => {
    finishWorker();
    done();
    alert(T("Worker 失败：") + e.message);
  };
  worker.postMessage(p);
}
function finishWorker() {
  worker?.terminate();
  worker = null;
  if (workerURL) URL.revokeObjectURL(workerURL);
  workerURL = null;
}
function done() {
  setBusy(false);
  $("progress").value = 100;
  $("progressText").textContent =
    T`${T(current?.status || "READY")} · 独立校验 ${current?.validation.valid ? T("通过") : T("未通过 / 待计算")}`;
}
function start(both) {
  if (busy) return;
  const issues = E.geometryIssues(project);
  if (issues.length) {
    alert("GEOMETRY CONFLICT\n" + issues.join("\n"));
    return;
  }
  stopAnimation();
  project.solutions = [];
  current = null;
  queue = both ? ["material"] : [];
  setBusy(true);
  $("progress").value = 0;
  launch(both ? "cutting" : project.settings.mode);
}
function stopAnimation() {
  if (animation) clearInterval(animation);
  animation = null;
  $("animate").textContent = T("播放顺序");
}
function dialog(html) {
  $("dialogBody").innerHTML = html;
  $("dialog").showModal();
}
function templateEditor(i) {
  const m = project.materials[i];
  dialog(
    H`<h2>${m.id} / 材料几何模板</h2><p class="hint">只允许平移。点必须按可连续裁剪的物理顺序排列。实体模型采用相邻点间的胶囊形连接基材；复杂轮廓须先转为此保守包络并核对。裁剪位置定义为点序列边界，损耗以 Plug 槽计，不声称是毫米锯缝。</p><label class="field">Direction<select id="tplDirection"><option value="Horizontal">Horizontal</option><option value="Vertical">Vertical</option></select></label>${field(T("每条 Plug 数"), "template.count", m.count, 1)}${field(T("最小片段 / Plug"), "template.minPiece", m.minPiece, 1)}${field(T("每次裁剪损耗 / Plug"), "template.loss", m.loss, 1)}${field(T("胶囊基材宽度 / mm"), "template.substrateWidth", m.substrateWidth)}${check(T("允许在点间裁剪"), "template.allowCut", m.allowCut)}${check(T("真实坐标与裁剪顺序已核对"), "template.confirmed", m.confirmed)}${check(T("胶囊包络符合实际实体轮廓"), "template.contourConfirmed", m.contourConfirmed)}<p class="hint">独立坐标模板 JSON，单位 mm。修改单条数量时必须同步更新点数组；不根据数量推断形状。</p><textarea id="templatePoints" aria-label="材料模板 JSON">${esc(JSON.stringify(m.points, null, 2))}</textarea><button id="importTemplate">导入模板 JSON</button><button id="applyTemplate">保存模板</button><p id="templateError" class="error"></p>`,
  );
  $("tplDirection").value = m.direction;
  const draft = E.clone(m);
  $("dialogBody").onchange = (e) => {
    const path = e.target.dataset.path;
    if (path?.startsWith("template."))
      draft[path.split(".")[1]] =
        e.target.type === "checkbox"
          ? e.target.checked
          : Number(e.target.value);
  };
  $("importTemplate").onclick = () =>
    readJSONFile((data) => {
      const obj = Array.isArray(data) ? { points: data } : data;
      if (!Array.isArray(obj.points)) throw Error(T("缺少 points 数组"));
      $("templatePoints").value = JSON.stringify(obj.points, null, 2);
    });
  $("applyTemplate").onclick = () => {
    try {
      draft.direction = $("tplDirection").value;
      draft.points = JSON.parse($("templatePoints").value);
      const next = E.clone(project);
      next.materials[i] = draft;
      const problems = E.geometryIssues(next).filter((x) =>
        x.includes(draft.id),
      );
      if (problems.length) throw Error(problems.join("\n"));
      remember();
      project.materials[i] = draft;
      invalidate();
      forms();
      refresh();
      $("dialog").close();
    } catch (e) {
      $("templateError").textContent = PlugI18n.message(e.message);
    }
  };
}
function editRect() {
  const r = project.rects.find((x) => x.id === rectSelected);
  if (!r) {
    alert(T("请先在二维图中点击矩形空白处。"));
    return;
  }
  dialog(
    H`<h2>开放矩形 ${esc(r.id)}</h2>${["x", "y", "width", "height"].map((k) => field(k + " / mm", "rect." + k, r[k])).join("")}<button id="applyRect">应用</button>`,
  );
  $("applyRect").onclick = () => {
    remember();
    $("dialogBody")
      .querySelectorAll("input[data-path]")
      .forEach((x) => (r[x.dataset.path.split(".")[1]] = Number(x.value)));
    project.customPattern = true;
    project.pattern.confirmed = false;
    invalidate();
    refresh();
    $("dialog").close();
  };
}
function readJSONFile(callback) {
  const input = document.createElement("input");
  input.type = "file";
  input.accept = ".json";
  input.onchange = async () => {
    try {
      const file = input.files[0];
      if (!file) return;
      if (file.size > 25e6) throw Error(T("JSON 超过 25 MB 上限"));
      callback(JSON.parse(await file.text()));
    } catch (e) {
      alert(T("导入失败：") + e.message);
    }
  };
  input.click();
}
function loadProject(data) {
  if (
    !data.panel ||
    !data.pattern ||
    !Array.isArray(data.materials) ||
    data.materials.length !== 4 ||
    !Array.isArray(data.rects) ||
    data.rects.length > 1000
  )
    throw Error(T("不是有效的项目 JSON 或矩形超出上限"));
  const next = E.clone(data);
  if (
    !next.settings ||
    !["intersection", "center", "whole"].includes(next.rule) ||
    next.materials.some(
      (m, i) =>
        m.id !== ["2H", "1H", "2V", "1V"][i] ||
        !Array.isArray(m.points) ||
        !/^#[0-9a-fA-F]{6}$/.test(m.color),
    )
  )
    throw Error(T("无效模板 / 判定规则"));
  const issues = E.geometryIssues(next);
  if (issues.some((x) => /安全上限|必须为正数|无效|行列数/.test(x)))
    throw Error(issues.join("\n"));
  next.settings.seconds = [10, 30, 60, 120].includes(next.settings.seconds)
    ? next.settings.seconds
    : 10;
  next.settings.exactLimit = 18;
  next.solutions = (next.solutions || []).slice(0, 6);
  for (const r of next.solutions) {
    r.validation = E.validate(next, r);
    r.metrics = E.metrics(next, r);
    r.objective = E.objective(next, r, r.mode);
    r.ready =
      r.validation.valid &&
      next.pattern.confirmed &&
      next.materials.every((m) => m.confirmed && m.contourConfirmed);
    r.label = r.ready
      ? "INSTALLATION READY"
      : "NOT INSTALLATION READY · PROVISIONAL MODEL";
  }
  remember();
  project = next;
  current = project.solutions[0] || null;
  zoomBox = null;
  forms();
  refresh();
}
async function exportFile(type, comparison = false) {
  try {
    const r = current;
    if (!r && ["PDF", "CSV"].includes(type)) {
      alert(T("请先计算方案。"));
      return;
    }
    const body = X.svg(project, r, svgBody(r, true)),
      base =
        r?.mode === "material"
          ? "Minimum_Material_Layout"
          : "Minimum_Cutting_Layout";
    if (type === "SVG") X.download(base + ".svg", body, "image/svg+xml");
    if (type === "PNG") X.download(base + ".png", (await X.raster(body)).blob);
    if (type === "CSV")
      X.download(base + ".csv", X.csv(project, r, hh), "text/csv");
    if (type === "PDF") {
      const reports = comparison ? project.solutions : [r];
      if (comparison && reports.length < 2) {
        alert(T("请先运行 COMPARE BOTH MODES。"));
        return;
      }
      X.download(
        comparison ? "Solution_Comparison.pdf" : base + ".pdf",
        await X.pdf(
          project,
          reports,
          reports.map((x) => X.svg(project, x, svgBody(x, true))),
          comparison,
        ),
      );
    }
  } catch (e) {
    alert(T("导出失败：") + e.message);
  }
}
$("forms").addEventListener("change", (e) => {
  const el = e.target;
  if (busy) return;
  if (el.dataset.path) {
    remember();
    const parts = el.dataset.path.split(".");
    let obj = project;
    for (const key of parts.slice(0, -1)) obj = obj[key];
    obj[parts.at(-1)] =
      el.type === "checkbox"
        ? el.checked
        : el.type === "number" || parts.at(-1) === "seconds"
          ? Number(el.value)
          : el.value;
    if (parts[0] === "pattern" && parts[1] !== "confirmed")
      project.pattern.confirmed = false;
    invalidate();
    if (parts[0] === "pattern" && !project.customPattern)
      project.rects = E.arrayRects(project.pattern);
    refresh();
  } else if (el.dataset.array) {
    remember();
    project.pattern[el.dataset.array] = el.value.split(",").map(Number);
    project.pattern.confirmed = false;
    invalidate();
    if (!project.customPattern) project.rects = E.arrayRects(project.pattern);
    refresh();
  } else if (el.id === "rule") {
    remember();
    project.rule = el.value;
    invalidate();
    refresh();
  } else if (el.id === "referenceRole") {
    remember();
    project.pattern.referenceRole = el.value;
    if (["width", "both"].includes(el.value))
      project.pattern.width = project.pattern.reference;
    if (["height", "both"].includes(el.value))
      project.pattern.height = project.pattern.reference;
    project.pattern.confirmed = false;
    project.customPattern = false;
    project.rects = E.arrayRects(project.pattern);
    invalidate();
    forms();
    refresh();
  }
});
$("forms").addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.template !== undefined) {
    templateEditor(+b.dataset.template);
    return;
  }
  const id = b.id;
  if (id === "optimize") start(false);
  if (id === "compare") start(true);
  if (id === "generate") {
    remember();
    project.customPattern = false;
    project.pattern.confirmed = false;
    project.rects = E.arrayRects(project.pattern);
    invalidate();
    forms();
    refresh();
  }
  if (id === "addRect") {
    remember();
    const rid = "CUSTOM-" + Date.now();
    project.rects.push({ id: rid, x: 20, y: 20, width: 40, height: 40 });
    rectSelected = rid;
    project.customPattern = true;
    project.pattern.confirmed = false;
    invalidate();
    refresh();
  }
  if (id === "editRect") editRect();
  if (id === "duplicateRect") {
    const r = project.rects.find((x) => x.id === rectSelected);
    if (r) {
      remember();
      const n = { ...r, id: "COPY-" + Date.now(), x: r.x + 5, y: r.y + 5 };
      project.rects.push(n);
      rectSelected = n.id;
      project.customPattern = true;
      project.pattern.confirmed = false;
      invalidate();
      refresh();
    }
  }
  if (id === "deleteRect") {
    remember();
    project.rects = project.rects.filter((r) => r.id !== rectSelected);
    project.customPattern = true;
    project.pattern.confirmed = false;
    invalidate();
    refresh();
  }
  if (id === "undo" && undo.length) {
    project = undo.pop();
    current = project.solutions[0] || null;
    forms();
    refresh();
  }
  if (id === "savePattern")
    X.download(
      "Open_Area_Pattern.json",
      JSON.stringify(
        {
          pattern: project.pattern,
          rects: project.rects,
          customPattern: project.customPattern,
        },
        null,
        2,
      ),
      "application/json",
    );
  if (id === "loadPattern")
    readJSONFile((d) => {
      if (!d.pattern || !Array.isArray(d.rects) || d.rects.length > 1000)
        throw Error(T("图案模板格式不正确"));
      remember();
      project.pattern = d.pattern;
      project.pattern.confirmed = false;
      project.rects = d.rects;
      project.customPattern = !!d.customPattern;
      invalidate();
      forms();
      refresh();
    });
  if (id === "importPng") $("pngInput").click();
});
$("pngInput").onchange = async () => {
  const file = $("pngInput").files[0];
  if (!file) return;
  try {
    const image = await createImageBitmap(file);
    const max = 128,
      scale = Math.min(max / image.width, max / image.height),
      w = Math.max(1, Math.round(image.width * scale)),
      h = Math.max(1, Math.round(image.height * scale));
    const c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    const ctx = c.getContext("2d");
    ctx.drawImage(image, 0, 0, w, h);
    const data = ctx.getImageData(0, 0, w, h).data,
      rects = [],
      active = new Map();
    for (let y = 0; y < h; y++) {
      const next = new Map();
      let x = 0;
      while (x < w) {
        const isWhite = (k) => {
          const z = (y * w + k) * 4;
          return (
            data[z + 3] > 127 &&
            Math.min(data[z], data[z + 1], data[z + 2]) >= 235
          );
        };
        while (x < w && !isWhite(x)) x++;
        if (x === w) break;
        const a = x;
        while (x < w && isWhite(x)) x++;
        let key = a + ":" + x,
          old = active.get(key);
        if (old) {
          old.ph++;
          next.set(key, old);
        } else {
          const r = { px: a, py: y, pw: x - a, ph: 1 };
          rects.push(r);
          next.set(key, r);
        }
      }
      active.clear();
      for (const [k, v] of next) active.set(k, v);
    }
    if (rects.length > 1000)
      throw Error(T("白色轮廓过于复杂（>1000矩形），请简化图案"));
    const out = rects.map((r, i) => ({
      id: "PNG-" + i,
      x: (r.px / w) * project.panel.width,
      y: (r.py / h) * project.panel.height,
      width: (r.pw / w) * project.panel.width,
      height: (r.ph / h) * project.panel.height,
    }));
    dialog(
      H`<h2>PNG 图案映射确认</h2><p>白色阈值 ≥235，透明区域忽略。图像将映射到 ${project.panel.width} × ${project.panel.height} mm；按 ${w} × ${h} 网格采样，识别 ${out.length} 个矩形。此导入为近似轮廓，不能替代制造尺寸。</p><button id="acceptPng">采用此近似图案</button>`,
    );
    $("acceptPng").onclick = () => {
      remember();
      project.rects = out;
      project.customPattern = true;
      project.pattern.confirmed = false;
      invalidate();
      forms();
      refresh();
      $("dialog").close();
    };
    image.close();
  } catch (e) {
    alert(T("PNG 导入失败：") + e.message);
  } finally {
    $("pngInput").value = "";
  }
};
$("projectName").onchange = (e) => {
  project.name = e.target.value;
};
$("save").onclick = () =>
  X.download(
    "Panel_Plug_Project.json",
    JSON.stringify(project, null, 2),
    "application/json",
  );
$("load").onclick = () => readJSONFile(loadProject);
$("closeDialog").onclick = () => $("dialog").close();
$("help").onclick = () =>
  dialog(
    H`<h2>Quick workflow</h2><p>Verify dimensions and actual material templates before installation.</p><p>Choose an objective, compare both modes, then inspect the independent validation and installation steps.</p><p>Switching language preserves geometry, stock, solutions and view.</p><p><a href="guide.html" target="_blank" rel="noopener">Read the complete guide</a></p>`,
  );
$("cancel").onclick = () => {
  finishWorker();
  queue = [];
  done();
  $("progressText").textContent = T("CANCELLED · 保留之前已完成的方案");
};
document.querySelectorAll("[data-view]").forEach(
  (b) =>
    (b.onclick = () => {
      view = b.dataset.view;
      renderViews();
    }),
);
for (const id of [
  "showAreas",
  "showBands",
  "showColors",
  "showDims",
  "showHoleIds",
  "showIds",
  "showDiff",
  "compare3d",
])
  $(id).onchange = renderViews;
$("fit").onclick = () => {
  zoomBox = null;
  renderViews();
};
for (const id of ["top", "side", "iso"])
  $(id).onclick = () => {
    if (!three.length) {
      view = "3d";
      renderViews();
    }
    three.forEach((r) => r.setView(id));
  };
$("plan").onclick = (e) => {
  const row = e.target.closest("[data-piece]");
  if (row) selectPiece(row.dataset.piece);
};
$("results").onclick = (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.solution !== undefined) {
    current = project.solutions[+b.dataset.solution];
    selected = null;
    only = null;
    refresh();
  }
  if (b.id === "archiveSolution") {
    if (!current) {
      alert(T("请先完成计算。"));
      return;
    }
    const name = prompt(
      T("方案名称"),
      current.mode + " / " + (project.archives?.length || 0),
    );
    if (name) {
      (project.archives ??= []).push({
        name,
        signature: constraintSignature(),
        result: E.clone(current),
      });
      project.archives = project.archives.slice(-20);
      renderResults();
    }
  }
  if (b.dataset.archive !== undefined) {
    const a = project.archives[+b.dataset.archive];
    if (a.signature !== constraintSignature()) {
      alert(T("保存方案的几何、模板或库存与当前参数不同，请加载对应工程。"));
      return;
    }
    current = E.clone(a.result);
    current.validation = E.validate(project, current);
    current.metrics = E.metrics(project, current);
    current.ready =
      current.validation.valid &&
      project.pattern.confirmed &&
      project.materials.every((m) => m.confirmed && m.contourConfirmed);
    current.label = current.ready
      ? "INSTALLATION READY"
      : "NOT INSTALLATION READY · PROVISIONAL MODEL";
    view = "2d";
    refresh();
  }
  if (b.dataset.export) exportFile(b.dataset.export);
  if (b.id === "comparisonPdf") exportFile("PDF", true);
  if (b.id === "print") {
    const w = window.open("", "_blank");
    if (w) {
      w.document.write(
        H`<html><head><title>${esc(project.name)}</title><style>body{margin:0}svg{width:100%;height:auto}@page{size:A4;margin:10mm}</style></head><body>${X.svg(project, current, svgBody(current, true))}</body></html>`,
      );
      w.document.close();
      w.onload = () => w.print();
    }
  }
};
$("results").onchange = (e) => {
  if (["accurate3d", "section3d", "opacity3d"].includes(e.target.id))
    renderViews();
};
function moveStep(delta) {
  const pieces = sortedPieces();
  if (!pieces.length) return;
  let i = pieces.findIndex((x) => x.id === selected);
  i = Math.max(0, Math.min(pieces.length - 1, i + delta));
  selectPiece(pieces[i].id);
}
$("prev").onclick = () => moveStep(-1);
$("next").onclick = () => moveStep(1);
$("all").onclick = () => {
  selected = null;
  only = null;
  stopAnimation();
  renderViews();
};
$("animate").onclick = () => {
  if (animation) {
    stopAnimation();
    return;
  }
  const pieces = sortedPieces();
  if (!pieces.length) return;
  let i = 0;
  $("animate").textContent = T("停止播放");
  animation = setInterval(() => {
    if (i >= pieces.length) {
      stopAnimation();
      only = null;
      renderViews();
      return;
    }
    only = pieces[i].id;
    selectPiece(pieces[i++].id);
  }, 650);
};
document.getElementById("language").onchange = (e) =>
  PlugI18n.setLanguage(e.target.value);
document.addEventListener("plug-language-change", () => {
  const scrolls = [
      $("inputs").scrollTop,
      $("results").scrollTop,
      $("plan").scrollTop,
    ],
    opened = [...$("forms").querySelectorAll("details")].map((d) => d.open),
    controls = Object.fromEntries(
      ["accurate3d", "section3d", "opacity3d"].map((id) => [
        id,
        $(id)?.type === "checkbox" ? $(id).checked : $(id)?.value,
      ]),
    );
  forms();
  refresh();
  [...$("forms").querySelectorAll("details")].forEach(
    (d, i) => (d.open = opened[i]),
  );
  for (const [id, value] of Object.entries(controls)) {
    if ($(id)) {
      if ($(id).type === "checkbox") $(id).checked = value;
      else $(id).value = value;
    }
  }
  renderViews();
  setBusy(busy);
  if (inspection !== null) showHole(hh[inspection]);
  else if (selected) selectPiece(selected);
  else $("selection").textContent = T("selectionHint");
  $("animate").textContent = T(animation ? "停止播放" : "播放顺序");
  $("inputs").scrollTop = scrolls[0];
  $("results").scrollTop = scrolls[1];
  $("plan").scrollTop = scrolls[2];
  if (busy && lastProgress)
    $("progressText").textContent =
      T(
        lastProgress.mode === "cutting"
          ? "Minimum Cutting"
          : "Minimum Material",
      ) +
      " · " +
      T(lastProgress.data.phase);
  else
    $("progressText").textContent = current
      ? T(current.status)
      : T("initialStatus");
});
PlugI18n.apply();
$("animate").textContent = T("播放顺序");
window.addEventListener("beforeunload", () => {
  finishWorker();
  for (const r of three) r.dispose();
});
forms();
refresh();
