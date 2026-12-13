/**
 * Couche TanStack Query au-dessus des modules `lib/api/*`.
 *
 * Les pages ne font plus de `useState`/`useEffect` pour charger : elles
 * consomment ces hooks, qui mutualisent cache, dédoublonnage et invalidation.
 * `lib/api/*` reste la seule couche qui connaît les URLs et le transport.
 */

import { type QueryClient } from "@tanstack/react-query";

import type { FeedQuery } from "@/lib/api/feed";
import type { SrsCountsQuery, SrsNextQuery } from "@/lib/api/srs";
import type { TaxonomyName } from "@/lib/api/taxonomies";
import { thumbOverridesQueryKey } from "@/lib/thumbOverridesQuery";

export type Taxonomy = TaxonomyName;

// -----------------------------------------------------------------------------
// Clés de cache
// -----------------------------------------------------------------------------

export const queryKeys = {
  me: ["me"] as const,
  account: ["account"] as const,
  preferences: ["preferences"] as const,
  landing: ["landing"] as const,
  thumbOverrides: thumbOverridesQueryKey,

  decks: ["decks"] as const,
  deckCards: (deckId: number, search?: string) =>
    ["deck-cards", deckId, search?.trim() || ""] as const,
  cardDecks: (cardId: number) => ["card-decks", cardId] as const,

  officialPacks: ["official-packs"] as const,
  officialPack: (packId: number) => ["official-pack", packId] as const,

  feed: (query: FeedQuery) => ["feed", normalizeFeedQuery(query)] as const,
  readStates: (slugs: string[]) => ["read-states", [...slugs].sort().join(",")] as const,

  taxonomyTree: (taxonomy: Taxonomy) => ["taxonomy-tree", taxonomy] as const,
  tags: (q: string | undefined, limit: number) => ["tags", q?.trim() || "", limit] as const,

  srsNext: (query: SrsNextQuery) => ["srs-next", query] as const,
  srsStreak: ["srs-streak"] as const,
  dailyDose: ["daily-dose"] as const,
  srsRetention: (scope: "user" | "all") => ["srs-retention", scope] as const,
  srsCounts: (query: SrsCountsQuery) =>
    [
      "srs-counts",
      query.scope,
      query.deck_id ?? "",
      query.deck_ids?.length ? [...query.deck_ids].sort().join(",") : "",
    ] as const,

  adminPacks: ["admin", "packs"] as const,
  adminPack: (packId: number) => ["admin", "pack", packId] as const,
  adminThumbOverrides: ["admin", "thumb-overrides"] as const,
};

/**
 * Deux objets `FeedQuery` équivalents doivent produire la même clé : on fige
 * l'ordre des champs et on gomme `undefined` / `null` / tableau vide.
 */
function normalizeFeedQuery(query: FeedQuery) {
  return {
    q: query.q?.trim() || "",
    tags: query.tags?.length ? [...query.tags].sort().join(",") : "",
    taxonomy: query.taxonomy ?? "",
    node: query.node ?? "",
    scope: query.scope ?? "",
  };
}

export function cursorFromUrl(nextUrl: string | null | undefined): string | null {
  if (!nextUrl) return null;
  try {
    return new URL(nextUrl).searchParams.get("cursor");
  } catch {
    // L'API peut renvoyer une URL relative.
    try {
      return new URL(nextUrl, "http://localhost").searchParams.get("cursor");
    } catch {
      return null;
    }
  }
}

/** Toute écriture sur les decks change à la fois la liste et son contenu. */
export function invalidateDecks(queryClient: QueryClient) {
  void queryClient.invalidateQueries({ queryKey: queryKeys.decks });
  void queryClient.invalidateQueries({ queryKey: ["deck-cards"] });
  void queryClient.invalidateQueries({ queryKey: ["card-decks"] });
}
