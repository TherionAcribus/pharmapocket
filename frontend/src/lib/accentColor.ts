const STORAGE_KEY = "pp_accent_color";

function hasWindow() {
  return typeof window !== "undefined";
}

export function normalizeHexColor(value: string) {
  const v = value.trim();
  if (!v) return null;
  if (!v.startsWith("#")) return null;
  const hex = v.slice(1);
  if (/^[0-9a-fA-F]{3}$/.test(hex)) {
    return (
      "#" +
      hex
        .split("")
        .map((c) => c + c)
        .join("")
    ).toLowerCase();
  }
  if (/^[0-9a-fA-F]{6}$/.test(hex)) return ("#" + hex).toLowerCase();
  return null;
}

function hexToRgb(hex: string) {
  const normalized = normalizeHexColor(hex);
  if (!normalized) return null;
  const raw = normalized.slice(1);
  const r = parseInt(raw.slice(0, 2), 16);
  const g = parseInt(raw.slice(2, 4), 16);
  const b = parseInt(raw.slice(4, 6), 16);
  return { r, g, b };
}

function srgbToLinear(c: number) {
  const s = c / 255;
  return s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
}

export function pickReadableForeground(backgroundHex: string) {
  const rgb = hexToRgb(backgroundHex);
  if (!rgb) return "oklch(0.145 0 0)";

  const R = srgbToLinear(rgb.r);
  const G = srgbToLinear(rgb.g);
  const B = srgbToLinear(rgb.b);
  const luminance = 0.2126 * R + 0.7152 * G + 0.0722 * B;

  // Ni l'un ni l'autre n'est garanti lisible : on compare les deux ratios WCAG
  // et on garde le meilleur. Un seuil de luminance fixe (0.5 ici avant)
  // renvoie du blanc sur des teintes intermédiaires (orange, vert moyen) où
  // le noir passe trois fois mieux — le point de bascule réel est ≈ 0.18.
  const ratioWithLight = 1.05 / (luminance + 0.05);
  const ratioWithDark = (luminance + 0.05) / 0.05;

  return ratioWithLight > ratioWithDark ? "oklch(0.985 0 0)" : "oklch(0.145 0 0)";
}

// Tout accès à `localStorage` est enfermé dans un try/catch : en navigation
// privée ou sous certaines politiques navigateur, la simple lecture lève une
// exception — et le provider qui appelle ces fonctions est monté à la racine,
// donc sans protection l'application entière tomberait pour une préférence
// de confort.
export function getStoredAccentColor() {
  if (!hasWindow()) return null;
  try {
    const v = window.localStorage.getItem(STORAGE_KEY);
    if (!v) return null;
    return normalizeHexColor(v);
  } catch {
    return null;
  }
}

export function setStoredAccentColor(colorHex: string) {
  const normalized = normalizeHexColor(colorHex);
  if (!normalized) return;
  if (!hasWindow()) return;
  try {
    window.localStorage.setItem(STORAGE_KEY, normalized);
  } catch {
    // ignore
  }
}

export function clearStoredAccentColor() {
  if (!hasWindow()) return;
  try {
    window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    // ignore
  }
}

export function applyAccentColorToDocument(colorHex: string | null) {
  if (!hasWindow()) return;
  const root = document.documentElement;

  const varsToSet = ["--primary", "--primary-foreground", "--ring", "--sidebar-primary", "--sidebar-ring"];

  if (!colorHex) {
    for (const v of varsToSet) root.style.removeProperty(v);
    return;
  }

  const normalized = normalizeHexColor(colorHex);
  if (!normalized) return;

  root.style.setProperty("--primary", normalized);
  root.style.setProperty("--ring", normalized);
  root.style.setProperty("--sidebar-primary", normalized);
  root.style.setProperty("--sidebar-ring", normalized);
  root.style.setProperty("--primary-foreground", pickReadableForeground(normalized));
}

/**
 * Copie autonome de `applyAccentColorToDocument`, sérialisée dans le script
 * inline du `<head>` (voir `layout.tsx`) pour appliquer l'accent avant le
 * premier rendu — sans elle, la page s'affiche d'abord en noir et blanc puis
 * change de couleur une fois React hydraté.
 *
 * Tout ce dont le code a besoin doit vivre dans le corps de cette fonction :
 * c'est le seul texte embarqué dans le HTML, sans aucun accès au reste du
 * module, et elle s'exécute telle quelle, hors bundle. `accentColor.test.ts`
 * rejoue le script et vérifie que ses décisions restent alignées sur
 * `pickReadableForeground` — si l'une évolue, l'autre doit suivre.
 */
function accentColorInitInline() {
  try {
    const raw = localStorage.getItem("pp_accent_color");
    if (!raw) return;
    const v = raw.trim();
    let hex = v.charAt(0) === "#" ? v.slice(1) : "";
    if (/^[0-9a-fA-F]{3}$/.test(hex)) {
      hex = hex
        .split("")
        .map(function (c) {
          return c + c;
        })
        .join("");
    }
    if (!/^[0-9a-fA-F]{6}$/.test(hex)) return;
    const color = ("#" + hex).toLowerCase();

    const lin = function (c: number) {
      const s = c / 255;
      return s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    };
    const luminance =
      0.2126 * lin(parseInt(hex.slice(0, 2), 16)) +
      0.7152 * lin(parseInt(hex.slice(2, 4), 16)) +
      0.0722 * lin(parseInt(hex.slice(4, 6), 16));
    const foreground =
      1.05 / (luminance + 0.05) > (luminance + 0.05) / 0.05
        ? "oklch(0.985 0 0)"
        : "oklch(0.145 0 0)";

    const style = document.documentElement.style;
    style.setProperty("--primary", color);
    style.setProperty("--ring", color);
    style.setProperty("--sidebar-primary", color);
    style.setProperty("--sidebar-ring", color);
    style.setProperty("--primary-foreground", foreground);
  } catch {
    // `localStorage` indisponible : l'accent reste celui par défaut.
  }
}

export const ACCENT_COLOR_INIT_SCRIPT = "(" + accentColorInitInline.toString() + ")();";
