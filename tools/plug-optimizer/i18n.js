/* UI templates are translated before inserting runtime values. Never traverses project text. */
window.PlugI18n = (() => {
  const columns = { zh: 1, ja: 2, en: 3 },
    exact = new Map(),
    patterns = [],
    cache = new WeakMap(),
    htmlCache = new Map(),
    missing = new Set();
  const normalize = (s) => s.trim().replace(/\s+/g, " "),
    escapeRE = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  for (const row of PlugMessages) {
    const k = normalize(row[0]);
    exact.set(k, row);
    if (/\{\d+\}/.test(k)) {
      const parts = k.split(/(\{\d+\})/g),
        names = [];
      patterns.push({
        re: new RegExp(
          "^" +
            parts
              .map((x) =>
                /^\{\d+\}$/.test(x)
                  ? (names.push(x), "([\\s\\S]*?)")
                  : escapeRE(x),
              )
              .join("") +
            "$",
        ),
        names,
        row,
      });
    }
  }
  let lang = "en",
    requested,
    saved;
  try {
    requested = new URLSearchParams(location.search).get("lang");
  } catch {}
  try {
    saved = localStorage.getItem("lam-panel-language");
  } catch {}
  if (Object.hasOwn(columns, requested)) lang = requested;
  else if (Object.hasOwn(columns, saved)) lang = saved;
  try {
    localStorage.setItem("lam-panel-language", lang);
    localStorage.setItem(
      "lam-panel-language.defaultVersion",
      "english-primary-v2",
    );
  } catch {}
  function translate(source, patternOnly = false) {
    if (typeof source !== "string") return source;
    const key = normalize(source);
    let row = exact.get(key),
      result;
    if (row) result = row[columns[lang]];
    else if (!patternOnly) {
      for (const p of patterns) {
        const match = key.match(p.re);
        if (match) {
          const vals = Object.fromEntries(
            p.names.map((n, i) => [n, match[i + 1]]),
          );
          result = p.row[columns[lang]].replace(
            /\{\d+\}/g,
            (n) => vals[n] ?? n,
          );
          break;
        }
      }
    }
    if (result === undefined) {
      if (/[\u3400-\u9fff]/.test(key) && lang === "en") missing.add(key);
      return source;
    }
    return (
      (source.match(/^\s*/)?.[0] || "") +
      result +
      (source.match(/\s*$/)?.[0] || "")
    );
  }
  function localizeSkeleton(s) {
    const ids = [],
      names = new Map();
    const local = s.replace(/\{(\d+)\}/g, (token, id) => {
      if (!names.has(id)) {
        names.set(id, ids.length);
        ids.push(id);
      }
      return "{" + names.get(id) + "}";
    });
    return translate(local, true).replace(/\{(\d+)\}/g, (token, id) =>
      ids[+id] !== undefined ? "{" + ids[+id] + "}" : token,
    );
  }
  function compileHTML(s) {
    return s
      .replace(/>([^<>]+)</g, (_, text) => ">" + localizeSkeleton(text) + "<")
      .replace(
        /aria-label="([^"]+)"/g,
        (_, text) => 'aria-label="' + localizeSkeleton(text) + '"',
      );
  }
  function tag(strings, values, html) {
    let stored = cache.get(strings);
    if (!stored) {
      stored = new Map();
      cache.set(strings, stored);
    }
    const id = lang + (html ? "H" : "T");
    let source = stored.get(id);
    if (source === undefined) {
      source = strings
        .map((s, i) => s + (i < values.length ? "{" + i + "}" : ""))
        .join("");
      source = html ? compileHTML(source) : localizeSkeleton(source);
      stored.set(id, source);
    }
    return source.replace(/\{(\d+)\}/g, (token, i) =>
      i < values.length ? String(values[i] ?? "") : token,
    );
  }
  function T(source, ...values) {
    return Array.isArray(source) && Object.hasOwn(source, "raw")
      ? tag(source, values, false)
      : translate(source);
  }
  function H(strings, ...values) {
    return tag(strings, values, true);
  }
  function html(source) {
    const k = lang + "\0" + source;
    if (!htmlCache.has(k)) htmlCache.set(k, compileHTML(source));
    return htmlCache.get(k);
  }
  function message(source) {
    return String(source)
      .split("\n")
      .map((x) => T(x))
      .join("\n");
  }
  function apply(root = document) {
    document.documentElement.lang = { zh: "zh-CN", ja: "ja", en: "en" }[lang];
    root
      .querySelectorAll("[data-ui]")
      .forEach((e) => (e.textContent = T(e.dataset.ui)));
    root
      .querySelectorAll("[data-ui-aria]")
      .forEach((e) => e.setAttribute("aria-label", T(e.dataset.uiAria)));
    if (location.protocol === "file:")
      root.querySelectorAll("a.back-hub").forEach((a) => {
        a.href = "guide.html";
        a.textContent = T("guide");
      });
    const select = document.getElementById("language");
    if (select) select.value = lang;
  }
  function setLanguage(next) {
    if (!Object.hasOwn(columns, next)) return;
    lang = next;
    try {
      localStorage.setItem("lam-panel-language", lang);
      localStorage.setItem(
        "lam-panel-language.defaultVersion",
        "english-primary-v2",
      );
      localStorage.setItem(
        "panelLite.interfaceLanguage",
        { zh: "zh-CN", ja: "ja", en: "en" }[lang],
      );
      localStorage.setItem(
        "panelLite.interfaceLanguage.defaultVersion",
        "english-primary-v1",
      );
      localStorage.setItem("panel-studio-language", lang);
      localStorage.setItem(
        "panel-studio-language.defaultVersion",
        "english-primary-v2",
      );
    } catch {}
    apply();
    document.dispatchEvent(new CustomEvent("plug-language-change"));
  }
  return {
    T,
    H,
    html,
    message,
    apply,
    setLanguage,
    language: () => lang,
    missing,
  };
})();
const T = PlugI18n.T,
  H = PlugI18n.H;
