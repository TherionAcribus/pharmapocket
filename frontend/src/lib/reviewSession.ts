/**
 * Machine à états d'une session de révision, sans aucune dépendance à React.
 *
 * La page `/review` ne fait que brancher ce module sur ses états et ses
 * requêtes : toutes les décisions — quelles cartes passent dans la file de
 * rejeu, quand une note doit être postée au serveur, ce que « Passer » veut
 * dire — sont prises ici, où `node --test` peut les verrouiller.
 *
 * La règle qui justifie ce module : une carte rejouée n'est jamais repostée.
 * Son échec initial est déjà enregistré côté serveur (niveau abaissé, échéance
 * repoussée) ; renvoyer la note du rejeu referait monter la carte dans la
 * foulée et l'oubli ne coûterait rien. Le rejeu ne sert qu'à refaire passer
 * la carte sous les yeux, sans toucher à l'état SRS.
 */

import type { SrsRating } from "@/lib/types";

export type RatingCounts = Record<SrsRating, number>;

/**
 * État local d'une session. `skipped` et `replay` ne valent que pour la
 * session en cours : rien n'est écrit côté serveur pour une carte passée, et
 * le rejeu ne modifie pas non plus l'état SRS.
 */
export type ReviewSessionState<C extends { id: number }> = {
  /** Ids des cartes passées, exclus de la file serveur jusqu'à la fin de session. */
  skipped: number[];
  /**
   * Ids des cartes serveur déjà notées dans la session. En mode « Tout », la
   * file serveur ne se vide jamais d'elle-même (les échéances futures restent
   * servables) : sans cette exclusion, la session resservirait les mêmes
   * cartes en boucle. En mode « dues » elle est redondante — une carte notée
   * n'est plus due — mais sans effet, ce qui la rend sûre dans les deux modes.
   */
  rated: number[];
  /** Cartes notées « À revoir », reproposées une fois la file serveur épuisée. */
  replay: C[];
  sessionCount: number;
  ratingCounts: RatingCounts;
};

export function initialReviewSession<C extends { id: number }>(): ReviewSessionState<C> {
  return {
    skipped: [],
    rated: [],
    replay: [],
    sessionCount: 0,
    ratingCounts: { know: 0, medium: 0, again: 0 },
  };
}

/**
 * La carte active vient de la file serveur si — et seulement si — le serveur
 * vient de la servir. Sans ce test sur l'id, une carte du rejeu serait
 * considérée comme serveur dès qu'une requête en vol finit par aboutir.
 */
function isServedByServer<C extends { id: number }>(card: C, serverCard: C | null): boolean {
  return serverCard != null && serverCard.id === card.id;
}

export type RateOutcome<C extends { id: number }> = {
  state: ReviewSessionState<C>;
  /**
   * `true` quand la note doit être postée au serveur. Pour une carte du
   * serveur, l'état retourné ne doit être commité qu'une fois le post réussi :
   * en cas d'échec réseau, la carte reste affichée et l'utilisateur peut
   * réessayer — compter la note à l'avance la ferait disparaître du replay.
   */
  postToServer: boolean;
};

/**
 * Note la carte active.
 *
 * Transition locale, identique quelle que soit la provenance de la carte :
 * « À revoir » la remet en fin de file de rejeu, toute autre note l'en retire
 * — y compris quand on rattrape une carte déjà rejouée. Le filtrage préalable
 * garantit qu'une carte n'apparaît jamais deux fois dans le replay.
 */
export function rateCard<C extends { id: number }>(
  session: ReviewSessionState<C>,
  card: C,
  rating: SrsRating,
  serverCard: C | null
): RateOutcome<C> {
  const rest = session.replay.filter((c) => c.id !== card.id);
  const ratingCounts = { ...session.ratingCounts };
  ratingCounts[rating] += 1;
  const served = isServedByServer(card, serverCard);
  return {
    postToServer: served,
    state: {
      ...session,
      rated:
        served && !session.rated.includes(card.id) ? [...session.rated, card.id] : session.rated,
      replay: rating === "again" ? [...rest, card] : rest,
      sessionCount: session.sessionCount + 1,
      ratingCounts,
    },
  };
}

/**
 * Passe la carte active.
 *
 * Pour une carte serveur : l'ordre de la file étant déterministe, seule
 * l'exclusion (`exclude_ids` de la requête suivante) empêche le serveur de la
 * redonner aussitôt — rien n'est écrit, elle reviendra à la session suivante.
 * Pour une carte du rejeu : elle repart simplement en fin de file locale.
 */
export function skipCard<C extends { id: number }>(
  session: ReviewSessionState<C>,
  card: C,
  serverCard: C | null
): ReviewSessionState<C> {
  if (!isServedByServer(card, serverCard)) {
    return {
      ...session,
      replay: [...session.replay.filter((c) => c.id !== card.id), card],
    };
  }
  if (session.skipped.includes(card.id)) return session;
  return { ...session, skipped: [...session.skipped, card.id] };
}
