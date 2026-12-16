"use strict";
function renderGuide() {
  PlugI18n.apply();
  const locale = PlugI18n.language();
  document
    .querySelectorAll("[data-guide-locale]")
    .forEach(
      (section) => (section.hidden = section.dataset.guideLocale !== locale),
    );
  document
    .querySelectorAll("[data-tool-link]")
    .forEach((a) => (a.href = "index.html?lang=" + locale));
  document.title = "Panel Plug · " + PlugI18n.T("guide");
}
document.getElementById("language").onchange = (e) =>
  PlugI18n.setLanguage(e.target.value);
document.addEventListener("plug-language-change", renderGuide);
renderGuide();
