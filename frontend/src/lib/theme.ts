const STORAGE_KEY = "pp_theme";

export type ThemeMode = "light" | "dark" | "system";

function hasWindow() {
  return typeof window !== "undefined";
}

/** `null` = absent ou invalide, ce qui veut dire « système ». */
export function getStoredTheme(): "light" | "dark" | null {
  if (!hasWindow()) return null;
  const v = window.localStorage.getItem(STORAGE_KEY);
  if (v === "light" || v === "dark") return v;
  return null;
}

export function setStoredTheme(mode: ThemeMode) {
  if (!hasWindow()) return;
  if (mode === "system") {
    window.localStorage.removeItem(STORAGE_KEY);
    return;
  }
  window.localStorage.setItem(STORAGE_KEY, mode);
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
