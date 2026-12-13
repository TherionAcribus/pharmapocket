import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { availableCount, newCardsBacklog } from "./review.ts";
import type { SrsCounts } from "@/lib/types";

/**
 * Le reliquat de nouvelles cartes se déduit des compteurs annoncés par
 * l'API : ces tests verrouillent la dérivation, faute de quoi un « 0 à revoir »
 * cacherait sans explication des dizaines de cartes en attente.
 */

function counts(partial: Partial<SrsCounts>): SrsCounts {
  return { due: 0, new: 0, later: 0, total: 0, ...partial };
}

describe("newCardsBacklog", () => {
  it("vaut zéro quand toutes les nouvelles cartes sont servables", () => {
    assert.equal(newCardsBacklog(counts({ total: 12, new: 10, later: 2 })), 0);
  });

  it("compte les nouvelles cartes que le quota du jour retient", () => {
    // 30 cartes dans la sélection : 2 dues, 8 plus tard, 10 nouvelles
    // servables aujourd'hui — les 10 autres attendent demain.
    assert.equal(newCardsBacklog(counts({ total: 30, due: 2, later: 8, new: 10 })), 10);
  });

  it("ne descend jamais sous zéro, même avec des compteurs incohérents", () => {
    assert.equal(newCardsBacklog(counts({ total: 3, due: 2, later: 2, new: 1 })), 0);
  });

  it("vaut zéro sans compteurs", () => {
    assert.equal(newCardsBacklog(undefined), 0);
    assert.equal(newCardsBacklog(null), 0);
  });
});

describe("availableCount", () => {
  it("reste la somme des dues et des nouvelles servables", () => {
    assert.equal(availableCount(counts({ due: 3, new: 4 })), 7);
  });
});
