import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { evaluateThumbContrast } from "./thumbContrast.ts";
import { DOMAIN_VISUALS, resolveVisualCode } from "./thumbPalette.ts";

/**
 * La palette par défaut doit passer le même contrôle de contraste que celui
 * imposé aux overrides saisis dans l'admin : ce serait incohérent d'y refuser
 * une couleur que l'application affiche d'elle-même. Plusieurs fonds ont déjà
 * dû être assombris pour ça (cardio, gastro, rhumato…) — ce test interdit de
 * les ré-éclaircir par mégarde.
 */

describe("palette des domaines", () => {
  it("passe le contraste WCAG pour chaque domaine", () => {
    for (const [domain, visual] of Object.entries(DOMAIN_VISUALS)) {
      const result = evaluateThumbContrast(visual.bg, visual.accent);
      assert.ok(result, domain);
      assert.ok(
        result.passes,
        `${domain} (${visual.bg}) : label ${result.labelRatio.toFixed(2)}:1, icône ${result.iconRatio.toFixed(2)}:1`
      );
    }
  });

  it("couvre tous les domaines attendus", () => {
    assert.deepEqual(Object.keys(DOMAIN_VISUALS).sort(), [
      "cardio",
      "dermato",
      "endocrino",
      "gastro",
      "infectio",
      "neuro",
      "onco",
      "ophtalmo",
      "other",
      "pneumo",
      "rhumato",
      "urogyneco",
    ]);
  });
});

describe("resolveVisualCode", () => {
  it("utilise la palette du domaine de la pathologie", () => {
    const visual = resolveVisualCode({ slug: "hta", domain: "cardio" });
    assert.equal(visual.bg, DOMAIN_VISUALS.cardio.bg);
    assert.equal(visual.accent, DOMAIN_VISUALS.cardio.accent);
    assert.ok(DOMAIN_VISUALS.cardio.patterns.includes(visual.pattern));
  });

  it("est insensible à la casse du domaine", () => {
    assert.equal(resolveVisualCode({ slug: "hta", domain: "Cardio" }).bg, DOMAIN_VISUALS.cardio.bg);
  });

  it("retombe sur la palette `other` sans domaine connu", () => {
    assert.equal(resolveVisualCode({ slug: "x", domain: "inconnu" }).bg, DOMAIN_VISUALS.other.bg);
    assert.equal(resolveVisualCode({ slug: "x" }).bg, DOMAIN_VISUALS.other.bg);
    assert.equal(resolveVisualCode(null).bg, DOMAIN_VISUALS.other.bg);
  });

  it("ne confond pas un domaine nommé comme une clé de prototype", () => {
    assert.equal(resolveVisualCode({ slug: "x", domain: "constructor" }).bg, DOMAIN_VISUALS.other.bg);
  });

  it("est déterministe pour un même slug", () => {
    const first = resolveVisualCode({ slug: "zona", domain: "infectio" });
    const second = resolveVisualCode({ slug: "zona", domain: "infectio" });
    assert.deepEqual(first, second);
  });
});
