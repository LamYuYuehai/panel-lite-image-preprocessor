const assert = require("node:assert/strict"),
  fs = require("node:fs"),
  vm = require("node:vm");
const E = require("./engine");
let p = E.defaults();
p.panel = {
  width: 28,
  height: 7,
  diameter: 2.5,
  pitchX: 7,
  pitchY: 12.12,
  stagger: 0,
  x0: 3.5,
  y0: 3.5,
  thickness: 1,
};
p.rects = [{ id: "gap", x: 9, y: 0, width: 3, height: 7 }];
p.customPattern = true;
p.settings.seconds = 2;
p.materials.forEach((m, i) => {
  m.stock = i ? 0 : 1;
  m.count = 6;
  m.points = Array.from({ length: 6 }, (_, x) => ({ x: x * 7, y: 0 }));
  m.loss = 1;
});
let r = E.solve(p);
assert(r.validation.valid);
assert(r.metrics.waste > 0);
assert.equal(r.metrics.installed + r.metrics.waste + r.metrics.leftover, 6);
assert(r.pieces.every((x) => x.cutBefore || x.cutAfter || x.cuts === 0));
console.log("PASS kerf slots, cut endpoints and conservation");
let bad = E.clone(r);
bad.pieces[0].cutBefore = !bad.pieces[0].cutBefore;
assert(!E.validate(p, bad).valid);
p.materials[0].minPiece = 3;
assert.equal(E.solve(p).status, "INFEASIBLE");
console.log("PASS minimum usable fragment and endpoint tamper validation");
const context = { window: {}, PanelEngineFactory: () => E };
vm.runInNewContext(
  fs.readFileSync(require("node:path").join(__dirname, "exports.js"), "utf8"),
  context,
);
const X = context.window.PanelExports;
const svg = X.svg(p, r, "");
assert(svg.includes('mm"'));
assert(svg.includes("PROVISIONAL"));
assert(svg.includes("metadata"));
const csv = X.csv(p, r, E.holes(p));
assert(csv.includes("Original Strip"));
assert(csv.includes("Cut before piece"));
assert(csv.includes("# Pattern"));
assert(csv.includes("Software") || csv.includes("Version"));
console.log("PASS SVG dimensions / metadata and CSV cutting ledger");
// Independent four-hole crossing: no duplicate plugs, but connecting substrates cross.
let cross = E.defaults();
cross.panel = {
  width: 14,
  height: 14,
  diameter: 2.5,
  pitchX: 7,
  pitchY: 7,
  stagger: 0,
  x0: 3.5,
  y0: 3.5,
  thickness: 1,
};
cross.rects = [];
cross.customPattern = true;
cross.materials.forEach((m, i) => {
  m.stock = i < 2 ? 1 : 0;
  m.count = 2;
  m.points =
    i === 1
      ? [
          { x: 0, y: 7 },
          { x: 7, y: 0 },
        ]
      : [
          { x: 0, y: 0 },
          { x: 7, y: 7 },
        ];
});
const cr = {
  pieces: [
    {
      id: "a",
      mi: 0,
      material: "2H",
      source: "A",
      a: 0,
      b: 2,
      dx: 3.5,
      dy: 3.5,
      holes: [0, 3],
      cuts: 0,
      cutBefore: false,
      cutAfter: false,
    },
    {
      id: "b",
      mi: 1,
      material: "1H",
      source: "B",
      a: 0,
      b: 2,
      dx: 3.5,
      dy: 3.5,
      holes: [1, 2],
      cuts: 0,
      cutBefore: false,
      cutAfter: false,
    },
  ],
  sources: [
    { id: "A", mi: 0, cuts: 0, loss: 0, free: [] },
    { id: "B", mi: 1, cuts: 0, loss: 0, free: [] },
  ],
};
assert(E.validate(cross, cr).errors.some((x) => x.includes("实体材料交叠")));
cr.pieces[0].rotation = 90;
assert(E.validate(cross, cr).errors.some((x) => x.includes("非法旋转")));
console.log(
  "PASS geometric substrate crossing and explicit rotation rejection",
);
