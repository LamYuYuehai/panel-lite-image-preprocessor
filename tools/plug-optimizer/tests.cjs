const assert = require("node:assert/strict");
const E = require("./engine");
let passed = 0;
function test(name, fn) {
  fn();
  passed++;
  console.log("PASS", name);
}
function small(n = 4, capacity = 4, stock = 1) {
  let p = E.defaults();
  p.panel = {
    width: n * 7,
    height: 7,
    diameter: 2.5,
    pitchX: 7,
    pitchY: 12.12,
    stagger: 0,
    x0: 3.5,
    y0: 3.5,
    thickness: 1,
  };
  p.rects = [];
  p.customPattern = true;
  p.pattern.confirmed = true;
  p.settings.seconds = 2;
  p.materials.forEach((m, i) => {
    m.stock = i === 0 ? stock : 0;
    m.points = Array.from({ length: capacity }, (_, k) => ({ x: k * 7, y: 0 }));
    m.count = capacity;
    m.minPiece = 1;
    m.substrateWidth = 2.5;
  });
  return p;
}
test("Staggered millimeter coordinates and exact count", () => {
  const p = E.defaults();
  p.rects = E.arrayRects(p.pattern);
  const h = E.holes(p);
  assert.equal(h.length, 4116);
  assert.equal(h[0].x, 3.5);
  assert.equal(h[1].y - h[0].y, 12.12);
  const b = h.find((x) => x.col === 1);
  assert.equal(b.x - h[0].x, 7);
  assert.ok(Math.abs(b.y - h[0].y - 6.06) < 1e-9);
  assert.equal(h[0].diameter, 2.5);
  assert(
    h.every(
      (x) => x.x >= 1.25 && x.y >= 1.25 && x.x <= 588.75 && x.y <= 593.75,
    ),
  );
  p.panel.width = 581;
  assert.notEqual(E.holes(p).length, h.length);
});
test("Conservative circle intersection, corner and selectable rules", () => {
  const r = { x: 5, y: 5, width: 10, height: 10 };
  assert(E.rectHit({ x: 4, y: 10, diameter: 2.5 }, r, "intersection"));
  assert(!E.rectHit({ x: 4, y: 10, diameter: 2.5 }, r, "center"));
  assert(!E.rectHit({ x: 4, y: 4, diameter: 2.5 }, r, "intersection"));
  assert(!E.rectHit({ x: 5.5, y: 10, diameter: 2.5 }, r, "whole"));
  assert(E.rectHit({ x: 7, y: 7, diameter: 2.5 }, r, "whole"));
});
test("Default provisional dimension chain closes, 62mm conflicts", () => {
  let p = E.defaults();
  p.rects = E.arrayRects(p.pattern);
  assert.equal(p.rects.length, 36);
  assert.deepEqual(E.geometryIssues(p), []);
  assert.ok(Math.abs(p.rects.at(-1).x + p.pattern.width - 518) < 1e-6);
  p.pattern.width = 62;
  p.rects = E.arrayRects(p.pattern);
  assert(E.geometryIssues(p).some((s) => s.includes("11.000000")));
});
test("Small exact case agrees with independent exhaustive partition enumeration", () => {
  for (let n = 1; n <= 7; n++)
    for (let cap = 1; cap <= 4; cap++) {
      const p = small(n, cap, 8);
      let best = null;
      function dfs(left, used, cuts) {
        if (!left) {
          let q = [cuts, used];
          if (!best || q[0] < best[0] || (q[0] === best[0] && q[1] < best[1]))
            best = q;
          return;
        }
        for (let k = 1; k <= Math.min(cap, left); k++)
          dfs(left - k, used + 1, cuts + (k < cap ? 1 : 0));
      }
      dfs(n, 0, 0);
      const r = E.solve(p);
      assert.equal(r.status, "OPTIMAL");
      assert.equal(r.validation.valid, true);
      assert.equal(r.metrics.cuts, best[0]);
      assert.equal(r.metrics.strips, best[1]);
    }
});
test("Kerf loss and reused pieces share one original strip", () => {
  let p = small(4, 6, 1);
  p.rects = [{ id: "gap", x: 9, y: 0, width: 3, height: 7 }];
  const r = E.solve(p);
  assert.equal(r.validation.valid, true);
  assert.equal(r.sources.length, 1);
  assert(r.pieces.length > 1);
  assert.equal(new Set(r.pieces.map((x) => x.source)).size, 1);
  let m = r.metrics;
  assert.equal(m.installed + m.leftover + m.waste, p.materials[0].count);
});
test("Independent verifier rejects duplicates, rotations, inventory and source ledger tampering", () => {
  let p = small(),
    r = E.solve(p);
  let bad = E.clone(r);
  bad.pieces.push({ ...bad.pieces[0], id: "duplicate" });
  assert(!E.validate(p, bad).valid);
  bad = E.clone(r);
  bad.pieces[0].dy = 1;
  assert(!E.validate(p, bad).valid);
  bad = E.clone(r);
  bad.sources[0].cuts++;
  assert(!E.validate(p, bad).valid);
  p.materials[0].stock = 0;
  assert(!E.validate(p, r).valid);
});
test("No illegal direction, open area crossing, or substrate overlap", () => {
  let p = small(3, 3, 2);
  p.rects = [{ id: "open", x: 9, y: 0, width: 3, height: 7 }];
  const h = E.holes(p);
  assert(!E.contourOK(p, p.materials[0], [h[0], h[2]]));
  let r = E.solve(p);
  assert(r.validation.valid);
  let bad = E.clone(r);
  bad.pieces[0].dx += 3;
  assert(!E.validate(p, bad).valid);
  p.materials[0].allowCut = false;
  assert.equal(E.solve(p).status, "INFEASIBLE");
});
test("Case C insufficient inventory is proven INFEASIBLE", () => {
  let p = small(6, 2, 1),
    r = E.solve(p);
  assert.equal(r.status, "INFEASIBLE");
  assert.equal(r.capacityShortfall, 4);
  assert(!r.ready);
  assert.equal(r.validation.missing.length, 4);
});
test("JSON roundtrip recomputes independent validation", () => {
  const p = small();
  p.solutions = [E.solve(p)];
  const back = JSON.parse(JSON.stringify(p));
  assert(E.validate(back, back.solutions[0]).valid);
  assert.deepEqual(E.holes(back), E.holes(p));
});
test("Installation readiness requires all geometry and template confirmations", () => {
  let p = small();
  let r = E.solve(p);
  assert(!r.ready);
  p.materials.forEach((m) => {
    m.confirmed = true;
    m.contourConfirmed = true;
  });
  assert(E.solve(p).ready);
  p.pattern.confirmed = false;
  assert(!E.solve(p).ready);
});
for (const scenario of ["A", "B"])
  for (const mode of ["cutting", "material"])
    test(`Benchmark ${scenario} / ${mode}`, () => {
      let p = E.defaults();
      p.rects = scenario === "B" ? E.arrayRects(p.pattern) : [];
      p.customPattern = scenario === "A";
      p.settings.mode = mode;
      p.settings.seconds = 3;
      let r = E.solve(p);
      assert(r.validation.valid, JSON.stringify(r.validation));
      assert.equal(
        r.validation.open + r.validation.required,
        r.validation.total,
      );
      assert.equal(r.validation.incorrect, 0);
      assert.equal(r.validation.missing.length, 0);
      assert.equal(
        r.metrics.installed + r.metrics.waste + r.metrics.leftover,
        r.sources.reduce((n, s) => n + p.materials[s.mi].count, 0),
      );
      for (let mi = 0; mi < 4; mi++)
        assert(
          r.sources.filter((s) => s.mi === mi).length <= p.materials[mi].stock,
        );
      assert.notEqual(r.status, "OPTIMAL");
      console.log(" ", r.status, r.metrics);
    });
console.log(`\n${passed} test groups passed.`);
