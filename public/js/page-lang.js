// The page language before any module runs, from the device setting pp-lang (the tournament app and
// the camera share it). A classic script, not inline: the pages' Content-Security-Policy allows only
// scripts from this origin. An element with data-en (the title, the description, an iframe's title)
// takes its English text from that attribute.
(function () {
  var mac = document.documentElement.dataset.edition === "mac";
  var lang = mac ? "zh-TW" : "ko";
  try {
    lang = localStorage.getItem(mac ? "ppv.mac.lang" : "pp-lang") || lang;
  } catch (e) {}
  document.documentElement.lang = lang;
  if (lang === "zh-TW") {
    document.documentElement.translate = false;
    var desc = document.querySelector('meta[name="description"]');
    if (desc) desc.content = "本機桌球分析，查看球路、雙方姿態、回合與落點。";
    if (document.querySelector("title[data-en]")) document.title = "PINGPONG VISION · 回放";
    return;
  }
  if (lang !== "en") return;
  document.querySelectorAll("[data-en]").forEach(function (el) {
    if (el.tagName === "TITLE") document.title = el.dataset.en;
    else if (el.hasAttribute("content")) el.setAttribute("content", el.dataset.en);
    else el.setAttribute("title", el.dataset.en);
  });
})();
