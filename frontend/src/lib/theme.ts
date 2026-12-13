export const THEME_STORAGE_KEY = "pp_theme";

export type ThemeMode = "light" | "dark" | "system";

function hasWindow() {
  return typeof window !== "undefined";
}

/** `null` = absent ou invalide, ce qui veut dire « système ». */
export function getStoredTheme(): "light" | "dark" | null {
  if (!hasWindow()) return null;
  // try/catch comme dans `accentColor.ts` : en navigation privée ou sous
  // certaines politiques navigateur, la lecture lève — et ces fonctions sont
  // appelées depuis des providers montés à la racine.
  try {
    const v = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (v === "light" || v === "dark") return v;
    return null;
  } catch {
    return null;
  }
}

export function setStoredTheme(mode: ThemeMode) {
  if (!hasWindow()) return;
  try {
    if (mode === "system") {
      window.localStorage.removeItem(THEME_STORAGE_KEY);
      return;
    }
    window.localStorage.setItem(THEME_STORAGE_KEY, mode);
  } catch {
    // ignore
  }
}

export function resolveTheme(mode: ThemeMode): "light" | "dark" {
  if (mode !== "system") return mode;
  if (!hasWindow()) return "light";
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function applyThemeToDocument(mode: ThemeMode) {
  if (!hasWindow()) return;
  document.documentElement.classList.toggle("dark", resolveTheme(mode) === "dark");
}
