const fs = require("node:fs"),
  vm = require("node:vm"),
  assert = require("node:assert/strict"),
  path = require("node:path");
function setup(search = "", blocked = false) {
  const stored = new Map(),
    context = {
      URLSearchParams,
      location: { search, protocol: "https:" },
      localStorage: {
        getItem: (k) => {
          if (blocked) throw Error("blocked");
          return stored.get(k);
        },
        setItem: (k, v) => {
          if (blocked) throw Error("blocked");
          stored.set(k, v);
        },
      },
      document: {
        documentElement: {},
        querySelectorAll: () => [],
        getElementById: () => null,
        dispatchEvent() {},
      },
      CustomEvent: class {},
    };
  context.window = context;
  vm.createContext(context);
  for (const f of ["messages.js", "i18n.js"])
    vm.runInContext(
      fs.readFileSync(
        path.join(__dirname, "../tools/plug-optimizer", f),
        "utf8",
      ),
      context,
    );
  return context;
}
const c = setup(),
  I = c.PlugI18n;
assert.equal(I.language(), "en");
for (const row of c.PlugMessages) {
  assert.equal(row.length, 4);
  for (const text of row) assert.equal(typeof text, "string");
  const placeholders = (s) => (s.match(/\{\d+\}/g) || []).sort().join(",");
  for (let col = 1; col < 4; col++)
    assert.equal(
      placeholders(row[col]),
      placeholders(row[0]),
      "Placeholders: " + row[0],
    );
}
console.log(
  "PASS complete three-language catalog and matching interpolation tokens",
);
function strings(parts) {
  return Object.assign(parts, { raw: [...parts] });
}
for (const lang of ["en", "ja", "zh"]) {
  I.setLanguage(lang);
  assert.equal(
    I.H(strings(["<b>", "</b>"]), "库存 <User> {1}"),
    "<b>库存 <User> {1}</b>",
  );
  assert.equal(I.T(strings(["ID: ", ""]), "应用・試作"), "ID: 应用・試作");
}
I.setLanguage("en");
assert.equal(I.H(strings(["<b>库存</b>"])), "<b>Stock</b>");
assert(I.T("水平尺寸链误差 11.000000 mm").includes("11.000000"));
console.log(
  "PASS UI text localization keeps runtime user text and engineering numbers untouched",
);
I.setLanguage("__proto__");
assert.equal(I.language(), "en");
I.setLanguage("constructor");
assert.equal(I.language(), "en");
assert.equal(setup("?lang=constructor").PlugI18n.language(), "en");
assert.equal(setup("?lang=ja", true).PlugI18n.language(), "ja");
console.log(
  "PASS invalid locale rejection and deep links with preference storage blocked",
);
