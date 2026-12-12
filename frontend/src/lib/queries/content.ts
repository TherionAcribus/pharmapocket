"use client";

import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import {
  fetchLanding,
  fetchMicroArticleReadStates,
  saveMicroArticle,
  unsaveMicroArticle,
} from "@/lib/api/content";
import { fetchFeed, type FeedQuery } from "@/lib/api/feed";
import { fetchTags, fetchTaxonomyTree } from "@/lib/api/taxonomies";
import { cursorFromUrl, invalidateDecks, queryKeys, type Taxonomy } from "@/lib/queries/keys";
import { thumbOverridesQueryOptions } from "@/lib/thumbOverridesQuery";
import type { PaginatedMicroArticleListItemList } from "@/lib/types";

// -----------------------------------------------------------------------------
// Contenu public
// -----------------------------------------------------------------------------

export function useLanding() {
  return useQuery({ queryKey: queryKeys.landing, queryFn: fetchLanding });
}

/**
 * Clé, fonction de lecture et fraîcheur viennent du descripteur partagé : le
 * layout serveur sème ce même cache au chargement (voir `QueryProvider`), ce
 * qui n'a de sens que si les deux côtés désignent exactement la même entrée.
 */
export function useThumbOverridesQuery() {
  return useQuery(thumbOverridesQueryOptions);
}

export function useTaxonomyTree(taxonomy: Taxonomy, enabled = true) {
  return useQuery({
    queryKey: queryKeys.taxonomyTree(taxonomy),
    queryFn: () => fetchTaxonomyTree(taxonomy),
    staleTime: 10 * 60_000,
    enabled,
  });
}

export function useTags(q?: string, limit = 200) {
  return useQuery({
    queryKey: queryKeys.tags(q, limit),
    queryFn: () => fetchTags(q, limit),
    staleTime: 5 * 60_000,
  });
}

export function useFeed(query: FeedQuery) {
  return useInfiniteQuery<PaginatedMicroArticleListItemList>({
    queryKey: queryKeys.feed(query),
    queryFn: ({ pageParam }) =>
      fetchFeed({
        ...query,
        cursor: (pageParam as string | null) ?? null,
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => cursorFromUrl(lastPage.next),
  });
}

export function useReadStates(slugs: string[], enabled: boolean) {
  return useQuery({
    queryKey: queryKeys.readStates(slugs),
    queryFn: () => fetchMicroArticleReadStates(slugs),
    enabled: enabled && slugs.length > 0,
  });
}

/**
 * L'état « sauvegardée » d'une fiche vient du détail (`is_saved`), pas d'une
 * requête dédiée : l'appelant est donc seul maître de son affichage optimiste.
 * Sauvegarder écrit dans le deck par défaut, d'où l'invalidation des decks.
 */
export function useToggleSaved() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ slug, saved }: { slug: string; saved: boolean }) => {
      if (saved) await saveMicroArticle(slug);
      else await unsaveMicroArticle(slug);
      return { slug, saved };
    },
    onSuccess: () => invalidateDecks(queryClient),
  });
}
