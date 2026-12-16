/* Panel Plug Layout Optimizer — offline computation core. No dependencies. */
function PanelEngineFactory() {
  "use strict";
  const VERSION = "1.1.0",
    EPS = 1e-6;
  const clone = (x) => JSON.parse(JSON.stringify(x));
  const key = (x, y) => `${Math.round(x * 1e5)},${Math.round(y * 1e5)}`;
  function defaults() {
    const specs = [
      ["2H", 143, 44, "#e65353", "Horizontal"],
      ["1H", 72, 27, "#4389ed", "Horizontal"],
      ["2V", 83, 54, "#23a376", "Vertical"],
      ["1V", 42, 51, "#ed9a34", "Vertical"],
    ];
    return {
      version: VERSION,
      name: "Panel Plug Layout Optimization - Case 001",
      panel: {
        width: 590,
        height: 595,
        diameter: 2.5,
        pitchX: 7,
        pitchY: 12.12,
        stagger: 6.06,
        x0: 3.5,
        y0: 3.5,
        thickness: 1,
      },
      pattern: {
        rows: 6,
        cols: 6,
        width: 361 / 6,
        height: 352 / 6,
        gapsX: [13, 23, 13, 23, 13],
        gapsY: [23, 13, 23, 13, 23],
        left: 72,
        right: 72,
        top: 74,
        bottom: 74,
        reference: 62,
        referenceRole: "other",
        confirmed: false,
      },
      rects: [],
      rule: "intersection",
      materials: specs.map(([id, count, stock, color, direction]) => ({
        id,
        count,
        stock,
        color,
        direction,
        confirmed: false,
        contourConfirmed: false,
        allowCut: true,
        minPiece: 1,
        loss: 0,
        substrateWidth: 2.5,
        points: Array.from({ length: count }, (_, k) =>
          id === "2H"
            ? {
                x: 7 * Math.floor(k / 2),
                y: (k % 2) * 12.12 + (Math.floor(k / 2) % 2) * 6.06,
              }
            : id === "1H"
              ? { x: 7 * k, y: (k % 2) * 6.06 }
              : id === "2V"
                ? {
                    x: (k % 2) * 7,
                    y: Math.floor(k / 2) * 12.12 + (k % 2) * 6.06,
                  }
                : { x: 0, y: k * 12.12 },
        ),
      })),
      settings: {
        mode: "cutting",
        seconds: 10,
        allowBridge: false,
        exactLimit: 18,
      },
      solutions: [],
    };
  }
  function arrayRects(p) {
    if (
      !Number.isInteger(p.rows) ||
      !Number.isInteger(p.cols) ||
      p.rows < 1 ||
      p.cols < 1 ||
      p.rows * p.cols > 1000
    )
      return [];
    let out = [],
      y = p.top;
    for (let r = 0; r < p.rows; r++) {
      let x = p.left;
      for (let c = 0; c < p.cols; c++) {
        out.push({
          id: `R${r + 1}-${c + 1}`,
          x,
          y,
          width: p.width,
          height: p.height,
        });
        x += p.width + (p.gapsX[c] || 0);
      }
      y += p.height + (p.gapsY[r] || 0);
    }
    return out;
  }
  function geometryIssues(p) {
    const a = p.panel,
      t = p.pattern,
      out = [];
    for (const n of [
      "width",
      "height",
      "diameter",
      "pitchX",
      "pitchY",
      "thickness",
    ])
      if (!Number.isFinite(a[n]) || a[n] <= 0)
        out.push(`Panel ${n} 必须为正数`);
    if (
      !Number.isFinite(a.x0) ||
      !Number.isFinite(a.y0) ||
      Math.abs(a.x0) > 1e6 ||
      Math.abs(a.y0) > 1e6 ||
      !Number.isFinite(a.stagger) ||
      a.stagger < 0
    )
      out.push("孔位原点 / 错位无效");
    if (
      a.diameter > Math.min(a.pitchX, a.pitchY) ||
      Math.hypot(
        a.pitchX,
        Math.min(a.stagger, Math.abs(a.pitchY - a.stagger)),
      ) < a.diameter
    )
      out.push("孔径导致孔重叠");
    if (((a.width / a.pitchX) * a.height) / a.pitchY > 25000)
      out.push("孔位超过本版本 25000 个安全上限");
    if (
      !Number.isInteger(t.rows) ||
      !Number.isInteger(t.cols) ||
      t.rows < 1 ||
      t.cols < 1 ||
      t.rows * t.cols > 1000
    )
      out.push("阵列行列数必须为正整数且总数 ≤1000");
    if (t.width <= 0 || t.height <= 0) out.push("矩形尺寸必须为正数");
    if (
      t.gapsX.length !== t.cols - 1 ||
      t.gapsY.length !== t.rows - 1 ||
      [...t.gapsX, ...t.gapsY].some((x) => !Number.isFinite(x) || x < 0)
    )
      out.push("间距数量与阵列行列数不符，或存在负间距");
    if (!p.customPattern) {
      let dx =
          t.left +
          t.right +
          t.cols * t.width +
          t.gapsX.reduce((a, b) => a + b, 0) -
          a.width,
        dy =
          t.top +
          t.bottom +
          t.rows * t.height +
          t.gapsY.reduce((a, b) => a + b, 0) -
          a.height;
      if (Math.abs(dx) > EPS) out.push(`水平尺寸链误差 ${dx.toFixed(6)} mm`);
      if (Math.abs(dy) > EPS) out.push(`垂直尺寸链误差 ${dy.toFixed(6)} mm`);
    }
    const rr = p.rects;
    for (let i = 0; i < rr.length; i++) {
      let r = rr[i];
      if (
        ![r.x, r.y, r.width, r.height].every(Number.isFinite) ||
        r.width <= 0 ||
        r.height <= 0 ||
        r.x < 0 ||
        r.y < 0 ||
        r.x + r.width > a.width + EPS ||
        r.y + r.height > a.height + EPS
      )
        out.push(`矩形 ${r.id} 超出 Panel 或尺寸无效`);
      for (let j = 0; j < i; j++) {
        let s = rr[j];
        if (
          r.x < s.x + s.width - EPS &&
          r.x + r.width > s.x + EPS &&
          r.y < s.y + s.height - EPS &&
          r.y + r.height > s.y + EPS
        )
          out.push(`矩形 ${r.id} 与 ${s.id} 重叠`);
      }
    }
    for (const m of p.materials) {
      if (
        !Number.isInteger(m.stock) ||
        m.stock < 0 ||
        !Number.isInteger(m.count) ||
        m.count < 1 ||
        m.count > 500 ||
        m.points.length !== m.count
      )
        out.push(`${m.id} 库存/点数/模板长度无效`);
      if (
        !Number.isInteger(m.loss) ||
        m.loss < 0 ||
        !Number.isInteger(m.minPiece) ||
        m.minPiece < 1 ||
        !Number.isFinite(m.substrateWidth) ||
        m.substrateWidth < a.diameter
      )
        out.push(`${m.id} 裁剪 / 基材参数无效`);
      const seen = new Set();
      for (const q of m.points) {
        if (
          !Number.isFinite(q.x) ||
          !Number.isFinite(q.y) ||
          seen.has(key(q.x, q.y))
        )
          out.push(`${m.id} 模板存在无效或重复点`);
        seen.add(key(q.x, q.y));
      }
    }
    return [...new Set(out)];
  }
  function rectHit(h, r, rule) {
    const rad = h.diameter / 2,
      cx = Math.max(r.x, Math.min(h.x, r.x + r.width)),
      cy = Math.max(r.y, Math.min(h.y, r.y + r.height));
    if (rule === "center")
      return (
        h.x >= r.x - EPS &&
        h.x <= r.x + r.width + EPS &&
        h.y >= r.y - EPS &&
        h.y <= r.y + r.height + EPS
      );
    if (rule === "whole")
      return (
        h.x - rad >= r.x - EPS &&
        h.x + rad <= r.x + r.width + EPS &&
        h.y - rad >= r.y - EPS &&
        h.y + rad <= r.y + r.height + EPS
      );
    return (cx - h.x) ** 2 + (cy - h.y) ** 2 <= rad * rad + EPS;
  }
  function holes(p) {
    const a = p.panel,
      out = [],
      rad = a.diameter / 2;
    let i = Math.max(0, Math.ceil((rad - a.x0) / a.pitchX - EPS));
    for (
      let x = a.x0 + i * a.pitchX;
      x <= a.width - rad + EPS;
      x = a.x0 + ++i * a.pitchX
    ) {
      if (x < rad - EPS) continue;
      let offset = i % 2 ? a.stagger : 0,
        j = Math.max(0, Math.ceil((rad - a.y0 - offset) / a.pitchY - EPS));
      for (
        let y = a.y0 + offset + j * a.pitchY;
        y <= a.height - rad + EPS;
        y = a.y0 + offset + ++j * a.pitchY
      ) {
        if (y < rad - EPS) continue;
        const h = {
          id: `C${String(i + 1).padStart(2, "0")}-R${String(j + 1).padStart(2, "0")}`,
          index: out.length,
          col: i,
          row: j,
          x,
          y,
          diameter: a.diameter,
        };
        h.open = p.rects.some((r) => rectHit(h, r, p.rule));
        h.boundary = p.rects.some(
          (r) => rectHit(h, r, "intersection") && !rectHit(h, r, "whole"),
        );
        out.push(h);
      }
    }
    return out;
  }
  // Conservative capsule-vs-rectangle test; never accepts a substrate crossing an open area.
  function segmentRect(a, b, r, pad) {
    let lo = 0,
      hi = 1;
    for (const [v, d, min, max] of [
      [a.x, b.x - a.x, r.x - pad, r.x + r.width + pad],
      [a.y, b.y - a.y, r.y - pad, r.y + r.height + pad],
    ]) {
      if (Math.abs(d) < EPS) {
        if (v < min - EPS || v > max + EPS) return false;
      } else {
        let t = (min - v) / d,
          u = (max - v) / d;
        if (t > u) [t, u] = [u, t];
        lo = Math.max(lo, t);
        hi = Math.min(hi, u);
        if (lo > hi + EPS) return false;
      }
    }
    return true;
  }
  function capsuleRect(a, b, r, rad) {
    if (segmentRect(a, b, r, 0)) return true;
    const distRect = (q) => {
      let x = Math.max(r.x, Math.min(q.x, r.x + r.width)),
        y = Math.max(r.y, Math.min(q.y, r.y + r.height));
      return (q.x - x) ** 2 + (q.y - y) ** 2;
    };
    let best = Math.min(distRect(a), distRect(b));
    const dx = b.x - a.x,
      dy = b.y - a.y,
      l = dx * dx + dy * dy;
    for (const [x, y] of [
      [r.x, r.y],
      [r.x + r.width, r.y],
      [r.x, r.y + r.height],
      [r.x + r.width, r.y + r.height],
    ]) {
      const t = l
        ? Math.max(0, Math.min(1, ((x - a.x) * dx + (y - a.y) * dy) / l))
        : 0;
      best = Math.min(best, (x - a.x - t * dx) ** 2 + (y - a.y - t * dy) ** 2);
    }
    return best <= rad * rad + EPS;
  }
  function contourOK(p, m, points) {
    const rad = m.substrateWidth / 2;
    for (const a of points)
      if (
        a.x - rad < -EPS ||
        a.y - rad < -EPS ||
        a.x + rad > p.panel.width + EPS ||
        a.y + rad > p.panel.height + EPS
      )
        return false;
    if (p.settings.allowBridge) return true;
    for (let i = 0; i < points.length; i++) {
      const a = points[i],
        b = points[Math.max(0, i - 1)];
      if (p.rects.some((r) => capsuleRect(a, b, r, rad))) return false;
    }
    return true;
  }
  function phaseCount(points, reduce) {
    if (!reduce) return points.length;
    for (let t = 1; t <= Math.min(8, points.length - 1); t++) {
      let dx = points[t].x - points[0].x,
        dy = points[t].y - points[0].y;
      if (
        points
          .slice(t)
          .every(
            (q, j) =>
              Math.abs(q.x - points[j].x - dx) < EPS &&
              Math.abs(q.y - points[j].y - dy) < EPS,
          )
      )
        return t;
    }
    return points.length;
  }
  function candidates(p, hh, deadline, progress = () => {}) {
    const reducePhases =
        hh.filter((h) => !h.open).length > p.settings.exactLimit,
      lookup = new Map(hh.map((h) => [key(h.x, h.y), h])),
      out = [],
      byHole = hh.map(() => []);
    let complete = true;
    for (let mi = 0; mi < p.materials.length; mi++) {
      const m = p.materials[mi];
      if (!m.stock) continue;
      const legalPoint = hh.map((h) => !h.open && contourOK(p, m, [h])),
        edgeCache = new Map();
      const offsets = new Set();
      for (const h of hh) {
        if (h.open) continue;
        for (const q of m.points.slice(0, phaseCount(m.points, reducePhases)))
          offsets.add(key(h.x - q.x, h.y - q.y));
      }
      let n = 0;
      for (const k of offsets) {
        if (++n % 256 === 0) {
          if (Date.now() > deadline) {
            complete = false;
            break;
          }
          progress({ phase: "生成合法候选", material: m.id, translations: n });
        }
        const [ix, iy] = k.split(",").map(Number),
          dx = ix / 1e5,
          dy = iy / 1e5;
        let run = [],
          start = 0;
        const flush = () => {
          if (
            run.length >= m.minPiece &&
            (m.allowCut || run.length === m.count)
          ) {
            const c = {
              id: out.length,
              mi,
              start,
              end: start + run.length,
              dx,
              dy,
              holes: run.slice(),
            };
            out.push(c);
            for (const h of run) byHole[h].push(c.id);
          }
          run = [];
        };
        for (let j = 0; j < m.points.length; j++) {
          const q = m.points[j],
            pt = { x: q.x + dx, y: q.y + dy },
            h = lookup.get(key(pt.x, pt.y));
          const good = h && legalPoint[h.index];
          if (!good) {
            flush();
            continue;
          }
          if (run.length) {
            const prev = m.points[j - 1],
              edge = run[run.length - 1] + ":" + h.index;
            let legal = edgeCache.get(edge);
            if (legal === undefined) {
              legal = contourOK(p, m, [{ x: prev.x + dx, y: prev.y + dy }, pt]);
              edgeCache.set(edge, legal);
            }
            if (!legal) flush();
          }
          if (!run.length) start = j;
          run.push(h.index);
        }
        flush();
      }
      progress({ phase: "候选完成", material: m.id, candidates: out.length });
      if (!complete) break;
    }
    return { list: out, byHole, complete };
  }
  function segDistance(a, b, c, d) {
    const point = (p, u, v) => {
      const dx = v.x - u.x,
        dy = v.y - u.y,
        len = dx * dx + dy * dy,
        t = len
          ? Math.max(
              0,
              Math.min(1, ((p.x - u.x) * dx + (p.y - u.y) * dy) / len),
            )
          : 0;
      return (p.x - u.x - t * dx) ** 2 + (p.y - u.y - t * dy) ** 2;
    };
    const ux = b.x - a.x,
      uy = b.y - a.y,
      vx = d.x - c.x,
      vy = d.y - c.y,
      den = ux * vy - uy * vx;
    if (Math.abs(den) > EPS) {
      const wx = c.x - a.x,
        wy = c.y - a.y,
        t = (wx * vy - wy * vx) / den,
        u = (wx * uy - wy * ux) / den;
      if (t >= 0 && t <= 1 && u >= 0 && u <= 1) return 0;
    }
    return Math.min(
      point(a, c, d),
      point(b, c, d),
      point(c, a, b),
      point(d, a, b),
    );
  }
  function cells(a, b, r) {
    const out = [];
    for (
      let x = Math.floor((Math.min(a.x, b.x) - r) / 20);
      x <= Math.floor((Math.max(a.x, b.x) + r) / 20);
      x++
    )
      for (
        let y = Math.floor((Math.min(a.y, b.y) - r) / 20);
        y <= Math.floor((Math.max(a.y, b.y) + r) / 20);
        y++
      )
        out.push(x + ":" + y);
    return out;
  }
  function contourSegments(points, r) {
    return points.map((b, i) => ({ a: points[Math.max(0, i - 1)], b, r }));
  }
  function conflicts(grid, segs) {
    for (const seg of segs) {
      const seen = new Set();
      for (const cell of cells(seg.a, seg.b, seg.r))
        for (const other of grid[cell] || []) {
          if (seen.has(other)) continue;
          seen.add(other);
          if (
            segDistance(seg.a, seg.b, other.a, other.b) <
            (seg.r + other.r) ** 2 - EPS
          )
            return true;
        }
    }
    return false;
  }
  function insertSegments(grid, segs) {
    for (const seg of segs)
      for (const cell of cells(seg.a, seg.b, seg.r))
        (grid[cell] ??= []).push(seg);
  }
  function sourceOptions(p, s, c, a, b) {
    const m = p.materials[c.mi],
      opts = [],
      len = b - a;
    const pts = m.points
      .slice(a, b)
      .map((q) => ({ x: q.x + c.dx, y: q.y + c.dy }));
    if (conflicts(s._grid || {}, contourSegments(pts, m.substrateWidth / 2)))
      return opts;
    function match(k) {
      if (k + len > m.count) return false;
      const dx = m.points[a].x - m.points[k].x,
        dy = m.points[a].y - m.points[k].y;
      for (let i = 1; i < len; i++)
        if (
          Math.abs(m.points[a + i].x - m.points[k + i].x - dx) > EPS ||
          Math.abs(m.points[a + i].y - m.points[k + i].y - dy) > EPS
        )
          return false;
      return true;
    }
    function interval(si, ii, l, r, fresh) {
      for (let k = l; k + len <= r; k++) {
        if (!match(k)) continue;
        let end = k + len,
          cuts = +(k > l) + +(end < r);
        if (!m.allowCut && cuts) continue;
        if ((k > l && k - l < m.loss) || (end < r && r - end < m.loss))
          continue;
        opts.push({
          si,
          ii,
          l,
          r,
          cuts,
          fresh,
          a: k,
          b: end,
          dx: c.dx + m.points[a].x - m.points[k].x,
          dy: c.dy + m.points[a].y - m.points[k].y,
        });
        if (!p._exact) break;
      }
    }
    for (let si = 0; si < s.sources.length; si++) {
      const src = s.sources[si];
      if (src.mi !== c.mi) continue;
      for (let ii = 0; ii < src.free.length; ii++)
        interval(si, ii, ...src.free[ii], false);
    }
    if (s.sources.filter((x) => x.mi === c.mi).length < m.stock)
      interval(s.sources.length, 0, 0, m.count, true);
    return opts;
  }
  function apply(p, s, c, a, b, opt) {
    const m = p.materials[c.mi];
    if (opt.fresh) {
      const num = s.sources.filter((x) => x.mi === c.mi).length + 1;
      s.sources.push({
        mi: c.mi,
        id: `${m.id}-${String(num).padStart(3, "0")}`,
        free: [[0, m.count]],
        cuts: 0,
        loss: 0,
      });
    }
    const ids = c.holes.slice(a - c.start, b - c.start);
    a = opt.a;
    b = opt.b;
    const src = s.sources[opt.si],
      before = a > opt.l,
      after = b < opt.r,
      free = [];
    if (before && a - m.loss > opt.l) free.push([opt.l, a - m.loss]);
    if (after && b + m.loss < opt.r) free.push([b + m.loss, opt.r]);
    src.free.splice(opt.ii, 1, ...free);
    src.cuts += opt.cuts;
    src.loss += m.loss * opt.cuts;
    for (const h of ids) s.cover[h] = 1;
    insertSegments(
      (s._grid ??= {}),
      contourSegments(
        m.points.slice(a, b).map((q) => ({ x: q.x + opt.dx, y: q.y + opt.dy })),
        m.substrateWidth / 2,
      ),
    );
    s.pieces.push({
      id: `P${String(s.pieces.length + 1).padStart(4, "0")}`,
      mi: c.mi,
      material: m.id,
      source: src.id,
      a,
      b,
      dx: opt.dx,
      dy: opt.dy,
      holes: ids,
      cuts: opt.cuts,
      cutBefore: before,
      cutAfter: after,
    });
  }
  function metrics(p, s) {
    let cuts = 0,
      waste = 0,
      leftover = 0,
      cutStrips = 0;
    for (const src of s.sources) {
      const m = p.materials[src.mi];
      cuts += src.cuts;
      if (src.cuts) cutStrips++;
      waste += src.loss;
      for (const [a, b] of src.free) {
        if (b - a >= m.minPiece) leftover += b - a;
        else waste += b - a;
      }
    }
    return {
      cuts,
      waste,
      leftover,
      cutStrips,
      strips: s.sources.length,
      steps: s.pieces.length,
      installed: s.pieces.reduce((a, b) => a + b.holes.length, 0),
    };
  }
  function objective(p, s, mode) {
    let m = metrics(p, s);
    return mode === "material"
      ? [m.waste, m.strips, m.cuts, m.steps]
      : [m.cuts, m.cutStrips, m.waste, m.strips, m.steps];
  }
  function lex(a, b) {
    for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i] - b[i];
    return 0;
  }
  function empty(hh) {
    return { sources: [], pieces: [], cover: Array(hh.length).fill(0) };
  }
  function repair(p, hh, s, deadline) {
    for (const h of hh) {
      if (h.open || s.cover[h.index]) continue;
      if (Date.now() > deadline) break;
      let best = null,
        score = null;
      for (let mi = 0; mi < p.materials.length; mi++) {
        const m = p.materials[mi];
        if (
          m.minPiece !== 1 ||
          (!m.allowCut && m.count !== 1) ||
          !contourOK(p, m, [h])
        )
          continue;
        const c = {
          mi,
          start: 0,
          end: 1,
          dx: h.x - m.points[0].x,
          dy: h.y - m.points[0].y,
          holes: [h.index],
        };
        for (const opt of sourceOptions(p, s, c, 0, 1)) {
          const q = [+opt.fresh, opt.cuts, m.loss];
          if (!score || lex(q, score) < 0) {
            score = q;
            best = { c, opt };
          }
        }
      }
      if (best) apply(p, s, best.c, 0, 1, best.opt);
    }
    return s;
  }
  function seed(p, hh, cc, deadline) {
    const s = empty(hh),
      list = [...cc.list].sort((a, b) => {
        if (p.settings.mode === "cutting") {
          const au = +(a.holes.length === p.materials[a.mi].count),
            bu = +(b.holes.length === p.materials[b.mi].count);
          if (au !== bu) return bu - au;
        }
        return b.holes.length - a.holes.length || a.mi - b.mi;
      });
    for (const c of list) {
      if (Date.now() > deadline) break;
      if (c.holes.some((h) => s.cover[h])) continue;
      const opts = sourceOptions(p, s, c, c.start, c.end);
      opts.sort((a, b) =>
        p.settings.mode === "material"
          ? Number(a.fresh) - Number(b.fresh) || a.cuts - b.cuts
          : a.cuts - b.cuts || Number(a.fresh) - Number(b.fresh),
      );
      if (opts.length) apply(p, s, c, c.start, c.end, opts[0]);
    }
    return s;
  }
  function greedy(p, hh, cc, deadline, trial, progress) {
    const s = empty(hh),
      priority = trial % 3;
    const list = [...cc.list].sort((a, b) => {
      const am = p.materials[a.mi],
        bm = p.materials[b.mi],
        fullA = +(a.holes.length === am.count),
        fullB = +(b.holes.length === bm.count);
      if (p.settings.mode === "cutting" && fullA !== fullB)
        return fullB - fullA;
      if (priority === 1 && a.mi !== b.mi)
        return ((a.mi + 2) % 4) - ((b.mi + 2) % 4);
      if (priority === 2) {
        const ay = hh[a.holes[0]].y,
          by = hh[b.holes[0]].y;
        if (Math.abs(ay - by) > p.panel.pitchY) return ay - by;
      }
      return b.holes.length - a.holes.length || a.mi - b.mi;
    });
    let count = 0;
    for (const c of list) {
      if (++count % 128 === 0 && Date.now() > deadline) break;
      const m = p.materials[c.mi];
      let a = c.start;
      while (a < c.end) {
        while (a < c.end && s.cover[c.holes[a - c.start]]) a++;
        if (a === c.end) break;
        let b = a + 1;
        while (b < c.end && !s.cover[c.holes[b - c.start]]) b++;
        const ranges = [[a, b]];
        if (p.settings.mode === "material")
          for (const src of s.sources) {
            if (src.mi === c.mi)
              for (const [l, r] of src.free) {
                const len = Math.min(b - a, r - l);
                if (len >= m.minPiece && len < b - a) ranges.push([a, a + len]);
              }
          }
        let best = null,
          bscore = null;
        for (const [aa, bb] of ranges) {
          if (bb - aa < m.minPiece) continue;
          for (const opt of sourceOptions(p, s, c, aa, bb)) {
            const gain = bb - aa,
              score =
                p.settings.mode === "material"
                  ? [
                      +opt.fresh,
                      m.loss * opt.cuts,
                      opt.fresh ? m.count : 0,
                      -gain,
                      opt.cuts,
                    ]
                  : [
                      opt.cuts === 0 ? 0 : 1,
                      opt.cuts / gain,
                      -gain,
                      +opt.fresh,
                    ];
            if (!bscore || lex(score, bscore) < 0) {
              best = { aa, bb, opt };
              bscore = score;
            }
          }
        }
        if (best) {
          apply(p, s, c, best.aa, best.bb, best.opt);
          a = best.bb;
        } else a = b;
      }
      if (count % 2000 === 0)
        progress({
          phase: "多次扫描改进",
          trial: trial + 1,
          covered: metrics(p, s).installed,
        });
    }
    return repair(p, hh, s, deadline);
  }
  function exact(p, hh, cc, deadline, progress) {
    p._exact = true;
    const expanded = [];
    for (const c of cc.list) {
      const m = p.materials[c.mi];
      for (let a = c.start; a < c.end; a++)
        for (let b = a + m.minPiece; b <= c.end; b++) {
          if (!m.allowCut && (a !== 0 || b !== m.count)) continue;
          expanded.push({
            ...c,
            start: a,
            end: b,
            holes: c.holes.slice(a - c.start, b - c.start),
          });
        }
    }
    const bh = hh.map(() => []);
    for (const c of expanded) for (const h of c.holes) bh[h].push(c);
    let best = null,
      nodes = 0,
      timed = false;
    function dfs(s) {
      if (++nodes % 128 === 0) {
        if (Date.now() > deadline) {
          timed = true;
          return;
        }
        progress({ phase: "精确 Branch and Bound", nodes });
      }
      let target = -1,
        choices = null;
      for (const h of hh) {
        if (h.open || s.cover[h.index]) continue;
        const v = bh[h.index].filter((c) => c.holes.every((k) => !s.cover[k]));
        if (!choices || v.length < choices.length) {
          target = h.index;
          choices = v;
        }
        if (!v.length) return;
      }
      if (target === -1) {
        if (
          !best ||
          lex(
            objective(p, s, p.settings.mode),
            objective(p, best, p.settings.mode),
          ) < 0
        )
          best = clone(s);
        return;
      }
      if (best) {
        const cur = objective(p, s, p.settings.mode),
          win = objective(p, best, p.settings.mode);
        if (p.settings.mode === "cutting" && cur[0] > win[0]) return;
        if (p.settings.mode === "material" && cur[0] > win[0]) return;
      }
      choices.sort((a, b) => b.holes.length - a.holes.length);
      for (const c of choices) {
        for (const opt of sourceOptions(p, s, c, c.start, c.end)) {
          const next = clone(s);
          apply(p, next, c, c.start, c.end, opt);
          dfs(next);
          if (timed) return;
        }
      }
    }
    dfs(empty(hh));
    delete p._exact;
    return { best, nodes, timed };
  }
  function validate(p, result) {
    const pieceIds = new Set(),
      occupied = {},
      errors = geometryIssues(p),
      hh = holes(p),
      lookup = new Map(hh.map((h) => [key(h.x, h.y), h])),
      seen = new Map(),
      sources = new Map(),
      srcRecord = new Map((result.sources || []).map((s) => [s.id, s]));
    if (srcRecord.size !== (result.sources || []).length)
      errors.push("重复原始材料 ID");
    for (const piece of result.pieces || []) {
      if (pieceIds.has(piece.id)) errors.push("重复片段 ID");
      pieceIds.add(piece.id);
      const m = p.materials[piece.mi];
      if (piece.rotation || piece.flip || piece.flipped)
        errors.push(`${piece.id} 非法旋转或翻面`);
      if (
        !m ||
        piece.material !== m.id ||
        !Number.isInteger(piece.a) ||
        !Number.isInteger(piece.b) ||
        piece.a < 0 ||
        piece.b > m.count ||
        piece.b - piece.a < m.minPiece
      ) {
        errors.push(`${piece.id} 模板区间无效`);
        continue;
      }
      if (!m.allowCut && (piece.a !== 0 || piece.b !== m.count))
        errors.push(`${piece.id} 不允许裁剪`);
      let src = sources.get(piece.source);
      if (!src) {
        src = {
          mi: piece.mi,
          free: [[0, m.count]],
          cuts: 0,
          loss: 0,
          used: new Set(),
        };
        sources.set(piece.source, src);
      }
      if (src.mi !== piece.mi) errors.push("来源材料类型不一致");
      let fi = src.free.findIndex(([a, b]) => piece.a >= a && piece.b <= b);
      if (fi < 0) errors.push(`${piece.id} 来源区间重复或损耗冲突`);
      else {
        let [a, b] = src.free[fi],
          cuts = +(piece.a > a) + +(piece.b < b),
          free = [];
        if (piece.a > a) {
          if (piece.a - a < m.loss) errors.push("裁剪损耗越界");
          if (piece.a - m.loss > a) free.push([a, piece.a - m.loss]);
        }
        if (piece.b < b) {
          if (b - piece.b < m.loss) errors.push("裁剪损耗越界");
          if (piece.b + m.loss < b) free.push([piece.b + m.loss, b]);
        }
        src.free.splice(fi, 1, ...free);
        src.cuts += cuts;
        src.loss += cuts * m.loss;
        if (
          cuts !== piece.cuts ||
          piece.cutBefore !== piece.a > a ||
          piece.cutAfter !== piece.b < b
        )
          errors.push(`${piece.id} 裁剪次数或端点不符`);
      }
      const pts = [],
        ids = [];
      for (let i = piece.a; i < piece.b; i++) {
        const q = m.points[i],
          pt = { x: q.x + piece.dx, y: q.y + piece.dy },
          h = lookup.get(key(pt.x, pt.y));
        pts.push(pt);
        if (!h) {
          errors.push(`${piece.id} Plug 与孔位不匹配`);
          continue;
        }
        ids.push(h.index);
        if (h.open) errors.push(`${h.id} 误堵开放孔`);
        if (seen.has(h.index)) errors.push(`${h.id} 重复封堵`);
        seen.set(h.index, piece.id);
      }
      if (JSON.stringify(ids) !== JSON.stringify(piece.holes))
        errors.push(`${piece.id} 覆盖记录与真实几何不一致`);
      if (!contourOK(p, m, pts))
        errors.push(`${piece.id} 基材超界或跨越开放区域`);
      const segs = contourSegments(pts, m.substrateWidth / 2);
      if (conflicts(occupied, segs)) errors.push(`${piece.id} 实体材料交叠`);
      insertSegments(occupied, segs);
    }
    for (let i = 0; i < p.materials.length; i++)
      if (
        [...sources.values()].filter((s) => s.mi === i).length >
        p.materials[i].stock
      )
        errors.push(`${p.materials[i].id} 库存超限`);
    for (const [id, s] of sources) {
      const r = srcRecord.get(id);
      if (
        !r ||
        r.mi !== s.mi ||
        r.cuts !== s.cuts ||
        r.loss !== s.loss ||
        JSON.stringify(r.free) !== JSON.stringify(s.free)
      )
        errors.push(`${id} 原条余料 / 裁剪台账不一致`);
    }
    if (srcRecord.size !== sources.size)
      errors.push("存在未使用或丢失的来源台账");
    let open = hh.filter((h) => h.open).length,
      missing = hh
        .filter((h) => !h.open && !seen.has(h.index))
        .map((h) => h.id),
      incorrect = hh.filter((h) => h.open && seen.has(h.index)).length;
    return {
      valid: !errors.length && missing.length === 0,
      errors: [...new Set(errors)],
      total: hh.length,
      open,
      required: hh.length - open,
      covered: hh.filter((h) => !h.open && seen.has(h.index)).length,
      missing,
      incorrect,
    };
  }
  function solve(p, progress = () => {}) {
    const begin = Date.now(),
      deadline = begin + p.settings.seconds * 1000,
      issues = geometryIssues(p);
    if (issues.length)
      return {
        status: "GEOMETRY CONFLICT",
        issues,
        pieces: [],
        sources: [],
        elapsed: 0,
      };
    const hh = holes(p),
      needed = hh.filter((h) => !h.open).length,
      capacity = p.materials.reduce((n, m) => n + m.stock * m.count, 0);
    let cc = candidates(p, hh, begin + (deadline - begin) * 0.45, progress),
      best = empty(hh),
      proof = false,
      status = "APPROXIMATE",
      nodes = 0;
    const impossible =
      capacity < needed ||
      (cc.complete && hh.some((h) => !h.open && !cc.byHole[h.index].length));
    if (needed <= p.settings.exactLimit && cc.complete && !impossible) {
      const ex = exact(p, hh, cc, deadline, progress);
      nodes = ex.nodes;
      if (ex.best) best = ex.best;
      proof = !ex.timed;
      status = ex.timed ? "TIME LIMIT" : ex.best ? "OPTIMAL" : "INFEASIBLE";
    } else {
      best = repair(p, hh, seed(p, hh, cc, deadline), deadline);
      progress({
        phase: "初始布局",
        covered: metrics(p, best).installed,
        required: needed,
      });
      for (let trial = 0; trial < 8 && Date.now() < deadline; trial++) {
        let s = greedy(p, hh, cc, deadline, trial, progress),
          n = metrics(p, s).installed,
          b = metrics(p, best).installed;
        if (
          n > b ||
          (n === b &&
            lex(
              objective(p, s, p.settings.mode),
              objective(p, best, p.settings.mode),
            ) < 0)
        )
          best = s;
        progress({
          phase: "当前最佳布局",
          trial: trial + 1,
          covered: metrics(p, best).installed,
          required: needed,
        });
      }
      status = impossible
        ? "INFEASIBLE"
        : Date.now() >= deadline
          ? "TIME LIMIT"
          : metrics(p, best).installed === needed
            ? "FEASIBLE"
            : "APPROXIMATE";
      proof = impossible;
    }
    const result = {
      ...best,
      mode: p.settings.mode,
      status,
      proven: proof,
      candidateComplete: cc.complete,
      candidateModel:
        hh.length > p.settings.exactLimit
          ? "periodic-phase candidates (heuristic)"
          : "all translations",
      candidates: cc.list.length,
      constraints: needed + p.materials.length,
      elapsed: (Date.now() - begin) / 1000,
      nodes,
      date: new Date().toISOString(),
      version: VERSION,
      capacityShortfall: Math.max(0, needed - capacity),
      objective: objective(p, best, p.settings.mode),
      metrics: metrics(p, best),
      lowerBound: {
        strips: Math.ceil(
          needed / Math.max(1, ...p.materials.map((m) => m.count)),
        ),
        cuts: 0,
      },
      gap: status === "OPTIMAL" ? 0 : null,
    };
    delete result.cover;
    delete result._grid;
    result.validation = validate(p, result);
    result.ready =
      result.validation.valid &&
      p.pattern.confirmed &&
      p.materials.every((m) => m.confirmed && m.contourConfirmed);
    result.label = result.ready
      ? "INSTALLATION READY"
      : "NOT INSTALLATION READY · PROVISIONAL MODEL";
    if (!result.validation.valid)
      result.label =
        "NOT INSTALLATION READY" +
        (p.pattern.confirmed &&
        p.materials.every((m) => m.confirmed && m.contourConfirmed)
          ? ""
          : " · PROVISIONAL MODEL");
    return result;
  }
  return {
    VERSION,
    defaults,
    arrayRects,
    geometryIssues,
    holes,
    rectHit,
    contourOK,
    candidates,
    solve,
    validate,
    metrics,
    objective,
    key,
    clone,
  };
}
if (typeof module !== "undefined") module.exports = PanelEngineFactory();
if (typeof window !== "undefined")
  window.PanelEngineFactory = PanelEngineFactory;
