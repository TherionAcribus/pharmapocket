import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  ACCENT_COLOR_INIT_SCRIPT,
  normalizeHexColor,
  pickReadableForeground,
  pickTextVariant,
} from "./accentColor.ts";
import { contrastRatio as contrastRatioRgb, parseHexColor } from "./colorMath.ts";

/**
 * `pickReadableForeground` décide de la couleur du texte des boutons d'accent,
 * `pickTextVariant` celle des textes accentués sur les surfaces de l'app :
 * ces tests vérifient que le contraste reste le meilleur possible, y compris
 * sur les teintes intermédiaires où l'ancien seuil de luminance fixe (0.5)
 * renvoyait du blanc peu lisible.
 */

const LIGHT_FOREGROUND = "oklch(0.985 0 0)";
const DARK_FOREGROUND = "oklch(0.145 0 0)";

/** Ratio de contraste WCAG entre deux couleurs hex `#RRGGBB`. */
function contrastRatio(hexA: string, hexB: string): number {
  const a = parseHexColor(hexA);
  const b = parseHexColor(hexB);
  assert.ok(a && b, "couleurs de test invalides");
  return contrastRatioRgb(a, b);
}

describe("normalizeHexColor", () => {
  it("accepte le format #RRGGBB et le passe en minuscules", () => {
    assert.equal(normalizeHexColor("#6D5BD0"), "#6d5bd0");
  });

  it("déplie le format court #RGB", () => {
    assert.equal(normalizeHexColor("#f5b"), "#ff55bb");
  });

  it("rejette les entrées invalides", () => {
    for (const value of ["", "  ", "red", "#ff", "#ffff", "6d5bd0", "#rrggbb", "#12345678"]) {
      assert.equal(normalizeHexColor(value), null, JSON.stringify(value));
    }
  });

  it("ignore les espaces autour", () => {
    assert.equal(normalizeHexColor("  #F5B700  "), "#f5b700");
  });
});

describe("pickReadableForeground", () => {
  it("retourne le foreground sombre sur les fonds clairs", () => {
    assert.equal(pickReadableForeground("#ffffff"), DARK_FOREGROUND);
    assert.equal(pickReadableForeground("#f5b700"), DARK_FOREGROUND);
  });

  it("retourne le foreground clair sur les fonds sombres", () => {
    assert.equal(pickReadableForeground("#000000"), LIGHT_FOREGROUND);
    assert.equal(pickReadableForeground("#0a0a0a"), LIGHT_FOREGROUND);
    assert.equal(pickReadableForeground("#5c4b8a"), LIGHT_FOREGROUND);
  });

  it("préfère le noir sur les teintes intermédiaires où le blanc échoue", () => {
    // Régression : avec le seuil de luminance fixe à 0.5, ces couleurs
    // recevaient du texte blanc alors que le noir contraste 3 fois mieux.
    for (const hex of ["#ff7a00", "#00b894", "#888888"]) {
      assert.equal(pickReadableForeground(hex), DARK_FOREGROUND, hex);
    }
  });

  it("choisit toujours le meilleur des deux ratios de contraste", () => {
    const probes = ["#ff7a00", "#00b894", "#888888", "#2d74da", "#d64545", "#e91e63", "#f5b700"];
    for (const hex of probes) {
      const foreground = pickReadableForeground(hex);
      const withLight = contrastRatio(hex, "#ffffff");
      const withDark = contrastRatio(hex, "#000000");
      const expected = withLight >= withDark ? LIGHT_FOREGROUND : DARK_FOREGROUND;
      assert.equal(foreground, expected, hex);
    }
  });

  it("retombe sur le foreground sombre pour une entrée invalide", () => {
    assert.equal(pickReadableForeground("pas-une-couleur"), DARK_FOREGROUND);
    assert.equal(pickReadableForeground(""), DARK_FOREGROUND);
  });
});

describe("pickTextVariant", () => {
  it("laisse intacte une couleur déjà lisible", () => {
    assert.equal(pickTextVariant("#1a1a1a", "light"), "#1a1a1a");
    assert.equal(pickTextVariant("#f0f0f0", "dark"), "#f0f0f0");
  });

  it("assombrit les accents trop clairs pour le mode clair, sans changer la teinte", () => {
    for (const hex of ["#f5b700", "#ff7a00", "#00b894"]) {
      const variant = pickTextVariant(hex, "light");
      assert.ok(variant, hex);
      assert.notEqual(variant, hex, `${hex} devrait être corrigé`);
      assert.ok(contrastRatio(variant, "#ffffff") >= 4.5, `${variant} vs blanc`);
      // La correction assombrit mais garde la couleur dominante d'origine.
      const rgb = parseHexColor(variant)!;
      const original = parseHexColor(hex)!;
      const dominant = original.indexOf(Math.max(...original));
      assert.equal(rgb[dominant], Math.max(...rgb), `${hex} : teinte dominante perdue`);
    }
  });

  it("éclaircit les accents trop sombres pour le mode sombre", () => {
    for (const hex of ["#0a0a0a", "#1a2a6a"]) {
      const variant = pickTextVariant(hex, "dark");
      assert.ok(variant, hex);
      assert.notEqual(variant, hex, `${hex} devrait être corrigé`);
      assert.ok(contrastRatio(variant, "#404040") >= 4.5, `${variant} vs surface sombre`);
    }
  });

  it("ne corrige jamais plus que nécessaire", () => {
    // `#ff0000` est à 4.0:1 sur blanc : une petite réduction de luminosité
    // suffit, la variante doit rester un rouge franc et pas virer au noir.
    const variant = pickTextVariant("#ff0000", "light");
    assert.ok(variant);
    const rgb = parseHexColor(variant)!;
    assert.ok(rgb[0] > 150, `rouge trop dénaturé : ${variant}`);
    assert.ok(contrastRatio(variant, "#ffffff") >= 4.5);
    assert.ok(contrastRatio(variant, "#ffffff") < 6, `${variant} corrigé au-delà du nécessaire`);
  });

  it("rejette les entrées invalides", () => {
    assert.equal(pickTextVariant("pas-une-couleur", "light"), null);
    assert.equal(pickTextVariant("", "dark"), null);
  });
});

/**
 * Le script inline du `<head>` est sérialisé hors du bundle et ne peut pas
 * importer le module : ces tests le rejouent avec un DOM simulé pour garantir
 * qu'il prend exactement les mêmes décisions que la logique hydratée — sinon
 * l'interface changerait de couleur au chargement de React.
 */
function runInitScript(stored: string | null): Record<string, string> {
  const props: Record<string, string> = {};
  const style = {
    setProperty: (name: string, value: string) => {
      props[name] = value;
    },
    removeProperty: (name: string) => {
      delete props[name];
    },
  };
  const fakeDocument = { documentElement: { style } };
  const fakeLocalStorage = { getItem: () => stored };
  // Les variables libres du script (`localStorage`, `document`) se résolvent
  // sur les paramètres de la fonction construite ici.
  const runner = new Function("localStorage", "document", ACCENT_COLOR_INIT_SCRIPT);
  runner(fakeLocalStorage, fakeDocument);
  return props;
}

describe("script inline d'initialisation", () => {
  it("pose les mêmes couleurs que la logique du module", () => {
    const probes = [
      "#ff7a00",
      "#00b894",
      "#2d74da",
      "#f5b700",
      "#0a0a0a",
      "#888888",
      "#ff0000",
      "#000000",
      "#ffffff",
    ];
    for (const hex of probes) {
      const props = runInitScript(hex);
      assert.equal(props["--primary"], hex, hex);
      assert.equal(props["--ring"], hex, hex);
      assert.equal(props["--primary-foreground"], pickReadableForeground(hex), hex);
      assert.equal(props["--primary-text-light"], pickTextVariant(hex, "light"), `${hex} light`);
      assert.equal(props["--primary-text-dark"], pickTextVariant(hex, "dark"), `${hex} dark`);
    }
  });

  it("normalise les formats court et majuscule comme le module", () => {
    assert.equal(runInitScript("#F5B")["--primary"], "#ff55bb");
    assert.equal(runInitScript("#F5B700")["--primary"], "#f5b700");
  });

  it("ne touche à rien sans préférence stockée ou avec une valeur invalide", () => {
    for (const stored of [null, "", "rouge", "#ff", "#12345678"]) {
      assert.deepEqual(runInitScript(stored), {}, JSON.stringify(stored));
    }
  });
});
