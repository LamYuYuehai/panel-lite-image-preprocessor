/* Native WebGL renderer: batched through-hole mesh, no CDN or external runtime. */
window.createPanel3D = function (host, p, hh, result, opts = {}) {
  const canvas = document.createElement("canvas");
  host.replaceChildren(canvas);
  const gl = canvas.getContext("webgl", {
    antialias: true,
    preserveDrawingBuffer: true,
  });
  if (!gl) {
    host.textContent = T("此设备未提供 WebGL。请使用 2D 工程图。");
    return { dispose() {}, setView() {} };
  }
  const vertex = `attribute vec3 aPosition;attribute vec3 aNormal;attribute vec4 aColor;uniform vec2 uAngle;uniform vec2 uSize;uniform vec2 uPan;uniform float uZoom;varying vec4 vColor;vec3 turn(vec3 p){float a=uAngle.x,b=uAngle.y;vec3 q=vec3(cos(a)*p.x-sin(a)*p.y,sin(a)*p.x+cos(a)*p.y,p.z);return vec3(q.x,cos(b)*q.y-sin(b)*q.z,sin(b)*q.y+cos(b)*q.z);}void main(){vec3 q=turn(aPosition);gl_Position=vec4((q.xy*uZoom+uPan)/uSize*2.0,-q.z/2500.0,1.0);vec3 n=normalize(turn(aNormal));float light=.52+.48*abs(dot(n,normalize(vec3(-.3,.4,1.))));vColor=vec4(aColor.rgb*light,aColor.a);}`;
  const fragment = `precision mediump float;varying vec4 vColor;uniform float uOpacity;void main(){gl_FragColor=vec4(vColor.rgb,vColor.a*uOpacity);}`;
  function shader(type, code) {
    const s = gl.createShader(type);
    gl.shaderSource(s, code);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS))
      throw Error(gl.getShaderInfoLog(s));
    return s;
  }
  const program = gl.createProgram();
  gl.attachShader(program, shader(gl.VERTEX_SHADER, vertex));
  gl.attachShader(program, shader(gl.FRAGMENT_SHADER, fragment));
  gl.linkProgram(program);
  gl.useProgram(program);
  const buffers = [];
  const hex = (c) => [
    parseInt(c.slice(1, 3), 16) / 255,
    parseInt(c.slice(3, 5), 16) / 255,
    parseInt(c.slice(5, 7), 16) / 255,
    1,
  ];
  let verts = [],
    normals = [],
    colors = [];
  const W = p.panel.width,
    H = p.panel.height,
    T = p.panel.thickness || 1;
  function tri(a, b, c, n, color) {
    for (const v of [a, b, c]) {
      verts.push(v[0] - W / 2, H / 2 - v[1], v[2]);
      normals.push(...n);
      colors.push(...color);
    }
  }
  function quad(a, b, c, d, n, color) {
    tri(a, b, c, n, color);
    tri(a, c, d, n, color);
  }
  const board = [0.57, 0.75, 0.65, 1],
    side = [0.4, 0.58, 0.5, 1],
    columns = new Map();
  for (const h of hh) {
    if (!columns.has(h.col)) columns.set(h.col, []);
    columns.get(h.col).push(h);
  }
  const cols = [...columns.values()];
  let maxY = H * (opts.section ?? 1);
  for (let ci = 0; ci < cols.length; ci++) {
    const col = cols[ci];
    for (let j = 0; j < col.length; j++) {
      const h = col[j];
      if (h.y > maxY) continue;
      const x1 = ci ? (cols[ci - 1][0].x + h.x) / 2 : 0,
        x2 = ci < cols.length - 1 ? (cols[ci + 1][0].x + h.x) / 2 : W,
        y1 = j ? (col[j - 1].y + h.y) / 2 : 0,
        y2 = Math.min(maxY, j < col.length - 1 ? (col[j + 1].y + h.y) / 2 : H);
      if (y2 <= y1) continue;
      const angles = Array.from(
        { length: opts.accurate ? 24 : 12 },
        (_, i) => (i * Math.PI * 2) / (opts.accurate ? 24 : 12),
      );
      for (const [x, y] of [
        [x1, y1],
        [x2, y1],
        [x2, y2],
        [x1, y2],
      ])
        angles.push(
          (Math.atan2(y - h.y, x - h.x) + 2 * Math.PI) % (2 * Math.PI),
        );
      angles.sort((a, b) => a - b);
      const rad = h.diameter / 2;
      for (let k = 0; k < angles.length; k++) {
        const a = angles[k],
          b = angles[(k + 1) % angles.length];
        function pair(t) {
          const dx = Math.cos(t),
            dy = Math.sin(t);
          let r = Math.min(
            dx > 1e-9
              ? (x2 - h.x) / dx
              : dx < -1e-9
                ? (x1 - h.x) / dx
                : Infinity,
            dy > 1e-9
              ? (y2 - h.y) / dy
              : dy < -1e-9
                ? (y1 - h.y) / dy
                : Infinity,
          );
          return {
            outer: [h.x + r * dx, h.y + r * dy, 0],
            inner: [h.x + rad * dx, h.y + rad * dy, 0],
          };
        }
        const A = pair(a),
          B = pair(b),
          down = (v) => [v[0], v[1], -T];
        quad(A.outer, B.outer, B.inner, A.inner, [0, 0, 1], board);
        quad(
          down(A.outer),
          down(A.inner),
          down(B.inner),
          down(B.outer),
          [0, 0, -1],
          board,
        );
        quad(
          A.inner,
          B.inner,
          down(B.inner),
          down(A.inner),
          [-Math.cos(a), Math.sin(a), 0],
          side,
        );
      }
    }
  }
  for (const [a, b] of [
    [
      [0, 0],
      [W, 0],
    ],
    [
      [W, 0],
      [W, maxY],
    ],
    [
      [W, maxY],
      [0, maxY],
    ],
    [
      [0, maxY],
      [0, 0],
    ],
  ])
    quad([...a, 0], [...b, 0], [...b, -T], [...a, -T], [0, 1, 0], side);
  function upload() {
    const batch = { count: verts.length / 3 };
    for (const [name, data, size] of [
      ["aPosition", verts, 3],
      ["aNormal", normals, 3],
      ["aColor", colors, 4],
    ]) {
      let b = gl.createBuffer();
      buffers.push(b);
      gl.bindBuffer(gl.ARRAY_BUFFER, b);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW);
      batch[name] = { b, size };
    }
    verts = [];
    normals = [];
    colors = [];
    return batch;
  }
  if (opts.areas !== false)
    for (const r of p.rects) {
      const col = [0.97, 0.99, 0.97, 1],
        z = 0.02,
        t = 0.5;
      for (const [a, b] of [
        [
          [r.x, r.y],
          [r.x + r.width, r.y],
        ],
        [
          [r.x + r.width, r.y],
          [r.x + r.width, r.y + r.height],
        ],
        [
          [r.x + r.width, r.y + r.height],
          [r.x, r.y + r.height],
        ],
        [
          [r.x, r.y + r.height],
          [r.x, r.y],
        ],
      ]) {
        const len = Math.hypot(b[0] - a[0], b[1] - a[1]),
          dx = (-(b[1] - a[1]) / len) * t,
          dy = ((b[0] - a[0]) / len) * t;
        quad(
          [a[0] + dx, a[1] + dy, z],
          [b[0] + dx, b[1] + dy, z],
          [b[0] - dx, b[1] - dy, z],
          [a[0] - dx, a[1] - dy, z],
          [0, 0, 1],
          col,
        );
      }
    }
  const base = upload();
  if (opts.materials !== false && result) {
    for (const piece of result.pieces) {
      if (opts.only && piece.id !== opts.only) continue;
      const mat = p.materials[piece.mi],
        color = hex(opts.colors === false ? "#708a84" : mat.color);
      if (opts.selected === piece.id) {
        color[0] = 1;
        color[1] = 0.86;
        color[2] = 0.2;
      }
      for (const idx of piece.holes) {
        const h = hh[idx];
        if (!h || h.y > maxY) continue;
        const r = h.diameter * 0.48;
        for (let i = 0; i < 10; i++) {
          const a = (i * Math.PI) / 5,
            b = ((i + 1) * Math.PI) / 5,
            A = [h.x + r * Math.cos(a), h.y + r * Math.sin(a), 1.6],
            B = [h.x + r * Math.cos(b), h.y + r * Math.sin(b), 1.6];
          tri([h.x, h.y, 1.6], A, B, [0, 0, 1], color);
          quad(
            A,
            B,
            [B[0], B[1], -T - 0.5],
            [A[0], A[1], -T - 0.5],
            [Math.cos(a), -Math.sin(a), 0],
            color,
          );
        }
      }
      for (let i = 1; i < piece.holes.length; i++) {
        const a = hh[piece.holes[i - 1]],
          b = hh[piece.holes[i]];
        if (a.y > maxY || b.y > maxY) continue;
        const dx = b.x - a.x,
          dy = b.y - a.y,
          len = Math.hypot(dx, dy),
          rx = ((-dy / len) * mat.substrateWidth) / 2,
          ry = ((dx / len) * mat.substrateWidth) / 2;
        quad(
          [a.x + rx, a.y + ry, 1],
          [b.x + rx, b.y + ry, 1],
          [b.x - rx, b.y - ry, 1],
          [a.x - rx, a.y - ry, 1],
          [0, 0, 1],
          color,
        );
      }
    }
  }
  const plugs = upload();
  let yaw = opts.cameraState?.yaw ?? -0.4,
    pitch = opts.cameraState?.pitch ?? 0.75,
    zoom = opts.cameraState?.zoom ?? 0.9,
    pan = opts.cameraState?.pan?.slice() || [0, 0],
    drag = null,
    disposed = false;
  const loc = Object.fromEntries(
    ["uAngle", "uSize", "uPan", "uZoom", "uOpacity"].map((n) => [
      n,
      gl.getUniformLocation(program, n),
    ]),
  );
  function draw() {
    if (disposed) return;
    const dpr = Math.min(devicePixelRatio, 2),
      w = Math.max(1, host.clientWidth),
      h = Math.max(1, host.clientHeight);
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clearColor(0.89, 0.93, 0.92, 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    gl.uniform2f(loc.uAngle, yaw, pitch);
    gl.uniform2f(loc.uSize, w, h);
    gl.uniform2f(loc.uPan, ...pan);
    gl.uniform1f(loc.uZoom, Math.min(w / (W + 100), h / (H + 100)) * zoom);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    for (const batch of [base, plugs]) {
      gl.uniform1f(loc.uOpacity, batch === base ? (opts.opacity ?? 1) : 1);
      for (const name of ["aPosition", "aNormal", "aColor"]) {
        let a = gl.getAttribLocation(program, name),
          b = batch[name];
        gl.bindBuffer(gl.ARRAY_BUFFER, b.b);
        gl.vertexAttribPointer(a, b.size, gl.FLOAT, false, 0, 0);
        gl.enableVertexAttribArray(a);
      }
      gl.drawArrays(gl.TRIANGLES, 0, batch.count);
    }
  }
  canvas.onpointerdown = (e) => {
    drag = {
      x: e.clientX,
      y: e.clientY,
      yaw,
      pitch,
      pan: pan.slice(),
      shift: e.shiftKey || e.button === 2,
    };
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointermove = (e) => {
    if (!drag) return;
    if (drag.shift)
      pan = [
        drag.pan[0] + e.clientX - drag.x,
        drag.pan[1] - e.clientY + drag.y,
      ];
    else {
      yaw = drag.yaw + (e.clientX - drag.x) * 0.008;
      pitch = drag.pitch + (e.clientY - drag.y) * 0.008;
    }
    draw();
  };
  canvas.onpointerup = (e) => {
    if (
      drag &&
      Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 4 &&
      opts.onPick
    ) {
      const w = host.clientWidth,
        h = host.clientHeight,
        s = Math.min(w / (W + 100), h / (H + 100)) * zoom;
      let best = null,
        dist = 12;
      for (const hole of hh) {
        let x = hole.x - W / 2,
          y = H / 2 - hole.y,
          xx = Math.cos(yaw) * x - Math.sin(yaw) * y,
          yy = (Math.sin(yaw) * x + Math.cos(yaw) * y) * Math.cos(pitch),
          sx = w / 2 + xx * s + pan[0],
          sy = h / 2 - yy * s - pan[1],
          d = Math.hypot(e.offsetX - sx, e.offsetY - sy);
        if (d < dist) {
          best = hole;
          dist = d;
        }
      }
      if (best) opts.onPick(best);
    }
    drag = null;
  };
  canvas.oncontextmenu = (e) => e.preventDefault();
  canvas.onwheel = (e) => {
    e.preventDefault();
    zoom = Math.max(0.15, Math.min(12, zoom * Math.exp(-e.deltaY * 0.001)));
    draw();
  };
  const ro = new ResizeObserver(draw);
  ro.observe(host);
  draw();
  return {
    getState() {
      return { yaw, pitch, zoom, pan: pan.slice() };
    },
    setView(v) {
      if (v === "top") {
        yaw = 0;
        pitch = 0;
      } else if (v === "side") {
        yaw = 0;
        pitch = Math.PI / 2 - 0.025;
      } else {
        yaw = -0.4;
        pitch = 0.75;
      }
      zoom = 0.9;
      pan = [0, 0];
      draw();
    },
    dispose() {
      disposed = true;
      ro.disconnect();
      for (const b of buffers) gl.deleteBuffer(b);
      gl.deleteProgram(program);
      gl.getExtension("WEBGL_lose_context")?.loseContext();
    },
  };
};
