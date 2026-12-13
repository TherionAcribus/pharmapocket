import {
  contrastRatio,
  hslToRgb,
  parseHexColor,
  rgbToHexString,
  rgbToHsl,
  type Rgb,
} from "./colorMath.ts";

export const ACCENT_COLOR_STORAGE_KEY = "pp_accent_color";

const WHITE: Rgb = [255, 255, 255];
const BLACK: Rgb = [0, 0, 0];

/**
 * Surface la plus claire du mode sombre sur laquelle un texte d'accent peut
 * être posé : `--accent`/`--muted` vaut `oklch(0.269 0 0)` ≈ rgb(64, 64, 64).
 * C'est elle qui plafonne le contraste, pas le fond de page (bien plus sombre).
 */
const DARK_SURFACE: Rgb = [64, 64, 64];

/** Contraste minimal visé pour un texte d'accent sur ces surfaces (WCAG AA). */
const TEXT_CONTRAST_TARGET = 4.5;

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

export function pickReadableForeground(backgroundHex: string) {
  const normalized = normalizeHexColor(backgroundHex);
  const rgb = normalized ? parseHexColor(normalized) : null;
  if (!rgb) return "oklch(0.145 0 0)";

  // Ni l'un ni l'autre n'est garanti lisible : on compare les deux ratios WCAG
  // et on garde le meilleur. Un seuil de luminance fixe (0.5 ici avant)
  // renvoyait du blanc sur des teintes intermédiaires (orange, vert moyen) où
  // le noir passe trois fois mieux — le point de bascule réel est ≈ 0.18.
  return contrastRatio(rgb, WHITE) > contrastRatio(rgb, BLACK)
    ? "oklch(0.985 0 0)"
    : "oklch(0.145 0 0)";
}

/**
 * Variante de l'accent utilisable comme couleur de texte.
 *
 * L'accent brut est pensé pour les fonds de boutons : rien ne garantit sa
 * lisibilité en texte sur les surfaces de l'app — un accent clair comme
 * `#f5b700` descend à 1.8:1 sur fond blanc. On décale donc la luminosité HSL
 * par pas de 1%, teinte et saturation préservées, jusqu'au contraste AA —
 * mesuré sur la couleur arrondie telle qu'elle sera rendue — en restant au
 * plus près de la couleur choisie. En clair on assombrit (référence : blanc),
 * en sombre on éclaircit (référence : la surface `--accent`, la plus claire
 * du mode sombre).
 */
export function pickTextVariant(colorHex: string, mode: "light" | "dark"): string | null {
  const normalized = normalizeHexColor(colorHex);
  const rgb = normalized ? parseHexColor(normalized) : null;
  if (!rgb) return null;

  const surface = mode === "light" ? WHITE : DARK_SURFACE;
  if (contrastRatio(rgb, surface) >= TEXT_CONTRAST_TARGET) return normalized;

  const [h, s, l0] = rgbToHsl(rgb);
  const direction = mode === "light" ? -0.01 : 0.01;
  for (let step = 1; step <= 100; step += 1) {
    const l = Math.min(1, Math.max(0, l0 + direction * step));
    const candidate = hslToRgb([h, s, l]);
    if (contrastRatio(candidate, surface) >= TEXT_CONTRAST_TARGET) {
      return rgbToHexString(candidate);
    }
    if (l === 0 || l === 1) break;
  }
  // Noir et blanc passent toujours sur ces surfaces : le repli est théorique.
  return mode === "light" ? "#000000" : "#ffffff";
}

// Tout accès à `localStorage` est enfermé dans un try/catch : en navigation
// privée ou sous certaines politiques navigateur, la simple lecture lève une
// exception — et le provider qui appelle ces fonctions est monté à la racine,
// donc sans protection l'application entière tomberait pour une préférence
// de confort.
export function getStoredAccentColor() {
  if (!hasWindow()) return null;
  try {
    const v = window.localStorage.getItem(ACCENT_COLOR_STORAGE_KEY);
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
    window.localStorage.setItem(ACCENT_COLOR_STORAGE_KEY, normalized);
  } catch {
    // ignore
  }
}

export function clearStoredAccentColor() {
  if (!hasWindow()) return;
  try {
    window.localStorage.removeItem(ACCENT_COLOR_STORAGE_KEY);
  } catch {
    // ignore
  }
}

const ACCENT_VARS = [
  "--primary",
  "--primary-foreground",
  "--primary-text-light",
  "--primary-text-dark",
  "--ring",
];

export function applyAccentColorToDocument(colorHex: string | null) {
  if (!hasWindow()) return;
  const root = document.documentElement;

  if (!colorHex) {
    for (const v of ACCENT_VARS) root.style.removeProperty(v);
    return;
  }

  const normalized = normalizeHexColor(colorHex);
  if (!normalized) return;

  root.style.setProperty("--primary", normalized);
  root.style.setProperty("--ring", normalized);
  root.style.setProperty("--primary-foreground", pickReadableForeground(normalized));
  root.style.setProperty("--primary-text-light", pickTextVariant(normalized, "light"));
  root.style.setProperty("--primary-text-dark", pickTextVariant(normalized, "dark"));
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
 * `pickReadableForeground` et `pickTextVariant` — si l'une évolue, l'autre
 * doit suivre.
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
    const luminanceOf = function (rgb: number[]) {
      return 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2]);
    };
    const ratio = function (a: number[], b: number[]) {
      const la = luminanceOf(a);
      const lb = luminanceOf(b);
      return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
    };
    const rgb = [
      parseInt(hex.slice(0, 2), 16),
      parseInt(hex.slice(2, 4), 16),
      parseInt(hex.slice(4, 6), 16),
    ];

    const foreground =
      ratio(rgb, [255, 255, 255]) > ratio(rgb, [0, 0, 0])
        ? "oklch(0.985 0 0)"
        : "oklch(0.145 0 0)";

    const textVariant = function (mode: string) {
      const surface = mode === "light" ? [255, 255, 255] : [64, 64, 64];
      if (ratio(rgb, surface) >= 4.5) return color;

      const rn = rgb[0] / 255;
      const gn = rgb[1] / 255;
      const bn = rgb[2] / 255;
      const max = Math.max(rn, gn, bn);
      const min = Math.min(rn, gn, bn);
      const l0 = (max + min) / 2;
      const delta = max - min;
      const sat = !delta ? 0 : l0 > 0.5 ? delta / (2 - max - min) : delta / (max + min);
      let hue = 0;
      if (delta) {
        if (max === rn) hue = (gn - bn) / delta + (gn < bn ? 6 : 0);
        else if (max === gn) hue = (bn - rn) / delta + 2;
        else hue = (rn - gn) / delta + 4;
        hue /= 6;
      }

      const toRgb = function (hh: number, ss: number, ll: number) {
        if (!ss) {
          const val = Math.round(ll * 255);
          return [val, val, val];
        }
        const q = ll < 0.5 ? ll * (1 + ss) : ll + ss - ll * ss;
        const p = 2 * ll - q;
        const chan = function (t: number) {
          let tn = t;
          if (tn < 0) tn += 1;
          if (tn > 1) tn -= 1;
          if (tn < 1 / 6) return p + (q - p) * 6 * tn;
          if (tn < 1 / 2) return q;
          if (tn < 2 / 3) return p + (q - p) * (2 / 3 - tn) * 6;
          return p;
        };
        return [
          Math.round(chan(hh + 1 / 3) * 255),
          Math.round(chan(hh) * 255),
          Math.round(chan(hh - 1 / 3) * 255),
        ];
      };
      const toHex = function (c: number[]) {
        return (
          "#" +
          c
            .map(function (x) {
              return Math.max(0, Math.min(255, Math.round(x))).toString(16).padStart(2, "0");
            })
            .join("")
        );
      };

      const direction = mode === "light" ? -0.01 : 0.01;
      for (let step = 1; step <= 100; step += 1) {
        const l = Math.min(1, Math.max(0, l0 + direction * step));
        const candidate = toRgb(hue, sat, l);
        if (ratio(candidate, surface) >= 4.5) return toHex(candidate);
        if (l === 0 || l === 1) break;
      }
      return mode === "light" ? "#000000" : "#ffffff";
    };

    const style = document.documentElement.style;
    style.setProperty("--primary", color);
    style.setProperty("--ring", color);
    style.setProperty("--primary-foreground", foreground);
    style.setProperty("--primary-text-light", textVariant("light"));
    style.setProperty("--primary-text-dark", textVariant("dark"));
  } catch {
    // `localStorage` indisponible : l'accent reste celui par défaut.
  }
}

export const ACCENT_COLOR_INIT_SCRIPT = "(" + accentColorInitInline.toString() + ")();";
