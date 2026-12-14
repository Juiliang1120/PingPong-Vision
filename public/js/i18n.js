import { labels } from "./zh-tw.js";
// The Mac package uses a Vision-only preference, independent of tournament settings.
// UI text in variable messages can include a third argument for Traditional Chinese.
// Every screen string is written as L("한국어", "English") beside its use; test/i18n.test.js fails on a
// Korean string that is not the first half of such a pair. A switch reloads the page, so strings built
// once at load (module constants, the camera screen's DOM) are always in the chosen language.
const mac = globalThis.document?.documentElement?.dataset?.edition === "mac";
export const LANG_KEY = mac ? "ppv.mac.lang" : "pp-lang";
export const LANGS = ["ko", "en", "zh-TW"];

function stored() {
  try {
    return globalThis.localStorage?.getItem(LANG_KEY) ?? null;
  } catch {
    return null;
  }
}

const pref = stored();
export const LANG = LANGS.includes(pref) ? pref : mac ? "zh-TW" : "ko";
export const ZH = LANG === "zh-TW";
export const EN = LANG === "en";
export const L = (ko, en, zh) => ZH ? (zh ?? labels[en] ?? en) : EN ? en : ko;
// Intl locale for dates and numbers on screen.
export const LOCALE = ZH ? "zh-TW" : EN ? "en-US" : "ko-KR";

// Store the choice and reload so every screen is drawn again in it. Returns false when nothing changes.
export function setLang(lang) {
  if (!LANGS.includes(lang) || lang === LANG) return false;
  localStorage.setItem(LANG_KEY, lang);
  location.reload();
  return true;
}

// Both halves, for a line another device may show or read in its own language (a score call-out goes
// from this camera to the viewer screen that took the sound): { ko, en }; pick() takes this screen's half.
export const both = (ko, en, zh) => ZH ? { ko, en, zh: zh ?? labels[en] ?? en } : { ko, en };
export const pick = (pair) => (ZH ? pair.zh ?? labels[pair.en] ?? pair.en : EN ? pair.en : pair.ko);

// Server error bodies carry both languages: { error: Korean, en: English }; old servers send Korean only.
export const errorText = (body, fallback) => ZH ? labels[body?.en] ?? fallback : (EN && body?.en) || body?.error || fallback;

if (globalThis.document) document.documentElement.lang = LANG;
