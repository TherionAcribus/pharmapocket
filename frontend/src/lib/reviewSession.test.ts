import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { initialReviewSession, rateCard, skipCard } from "./reviewSession.ts";

/**
 * Verrouille le contrat de la session de révision, et en particulier la règle
 * qui a motivé l'extraction : une carte rejouée n'est jamais repostée au
 * serveur, sinon son niveau remonterait dans la foulée de l'oubli et la
 * sanction Leitner ne coûterait rien.
 */

type Card = { id: number };

const cardA: Card = { id: 1 };
const cardB: Card = { id: 2 };
const cardC: Card = { id: 3 };

describe("rateCard — carte servie par le serveur", () => {
  it("poste la note au serveur", () => {
    const session = initialReviewSession<Card>();
    const outcome = rateCard(session, cardA, "know", cardA);
    assert.equal(outcome.postToServer, true);
  });

  it("« À revoir » met la carte dans la file de rejeu", () => {
    const session = initialReviewSession<Card>();
    const outcome = rateCard(session, cardA, "again", cardA);
    assert.deepEqual(outcome.state.replay, [cardA]);
  });

  it("« Je sais » et « Moyen » ne remplissent pas le rejeu", () => {
    const session = initialReviewSession<Card>();
    for (const rating of ["know", "medium"] as const) {
      const outcome = rateCard(session, cardA, rating, cardA);
      assert.deepEqual(outcome.state.replay, []);
    }
  });

  it("compte la revue et la note", () => {
    const session = initialReviewSession<Card>();
    const outcome = rateCard(session, cardA, "medium", cardA);
    assert.equal(outcome.state.sessionCount, 1);
    assert.deepEqual(outcome.state.ratingCounts, { know: 0, medium: 1, again: 0 });
  });

  it("la carte notée rejoint les exclusions de session, une seule fois", () => {
    // Sans cela, le mode « Tout » resservirait en boucle des cartes dont la
    // note ne change plus rien — un carrousel sans fin.
    let session = initialReviewSession<Card>();
    session = rateCard(session, cardA, "know", cardA).state;
    session = rateCard(session, cardB, "medium", cardB).state;
    assert.deepEqual(session.rated, [cardA.id, cardB.id]);
    // Re-noter une carte déjà exclue ne duplique pas l'exclusion.
    session = rateCard(session, cardA, "know", cardA).state;
    assert.deepEqual(session.rated, [cardA.id, cardB.id]);
  });
});

describe("rateCard — carte rejouée (file serveur épuisée)", () => {
  /** Session où cardA a déjà été notée « À revoir » et attend dans le rejeu. */
  function sessionWithReplay() {
    const session = initialReviewSession<Card>();
    return rateCard(session, cardA, "again", cardA).state;
  }

  it("n'est jamais repostée au serveur, quelle que soit la note", () => {
    const session = sessionWithReplay();
    for (const rating of ["know", "medium", "again"] as const) {
      const outcome = rateCard(session, cardA, rating, null);
      assert.equal(outcome.postToServer, false, `note « ${rating} » repostée`);
    }
  });

  it("une carte différente de celle servie n'est pas postée non plus", () => {
    // Garde-fou contre un `Boolean(serverCard)` trop large côté page : c'est
    // l'identité de la carte qui décide, pas la seule existence d'une carte
    // serveur.
    const session = sessionWithReplay();
    const outcome = rateCard(session, cardA, "know", cardB);
    assert.equal(outcome.postToServer, false);
  });

  it("réussie au rejeu, elle sort de la file", () => {
    const session = sessionWithReplay();
    const outcome = rateCard(session, cardA, "know", null);
    assert.deepEqual(outcome.state.replay, []);
  });

  it("ratée au rejeu, elle repart en fin de file sans doublon", () => {
    let session = sessionWithReplay();
    session = rateCard(session, cardB, "again", cardB).state;
    // replay = [cardA, cardB] ; cardA est active et ratée à nouveau.
    const outcome = rateCard(session, cardA, "again", null);
    assert.deepEqual(outcome.state.replay, [cardB, cardA]);
  });

  it("le rejeu se vide dans l'ordre d'entrée", () => {
    let session = initialReviewSession<Card>();
    session = rateCard(session, cardA, "again", cardA).state;
    session = rateCard(session, cardB, "again", cardB).state;
    session = rateCard(session, cardC, "again", cardC).state;
    assert.deepEqual(session.replay, [cardA, cardB, cardC]);
    session = rateCard(session, cardA, "know", null).state;
    assert.deepEqual(session.replay, [cardB, cardC]);
  });
});

describe("skipCard", () => {
  it("une carte serveur rejoint les exclusions, une seule fois", () => {
    let session = initialReviewSession<Card>();
    session = skipCard(session, cardA, cardA);
    session = skipCard(session, cardA, cardA);
    assert.deepEqual(session.skipped, [cardA.id]);
    assert.deepEqual(session.replay, []);
  });

  it("une carte rejouée repart en fin de file locale, sans exclusion", () => {
    let session = initialReviewSession<Card>();
    session = rateCard(session, cardA, "again", cardA).state;
    session = rateCard(session, cardB, "again", cardB).state;
    // replay = [cardA, cardB] ; on passe cardA.
    session = skipCard(session, cardA, null);
    assert.deepEqual(session.replay, [cardB, cardA]);
    assert.deepEqual(session.skipped, []);
  });

  it("passer n'est jamais une note : les compteurs ne bougent pas", () => {
    let session = initialReviewSession<Card>();
    session = skipCard(session, cardA, cardA);
    assert.equal(session.sessionCount, 0);
    assert.deepEqual(session.ratingCounts, { know: 0, medium: 0, again: 0 });
  });
});
