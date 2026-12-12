"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  bulkAddCardsToDeck,
  copyOfficialPackToUserDeck,
  createDeck,
  deleteDeck,
  fetchCardDecks,
  fetchDeckCards,
  fetchDecks,
  fetchOfficialPackDetail,
  fetchOfficialPacks,
  patchDeck,
  removeCardFromDeck,
  startOfficialPack,
  updateCardDecks,
  updateOfficialPackProgress,
} from "@/lib/api/decks";
import { invalidateDecks, queryKeys } from "@/lib/queries/keys";

// -----------------------------------------------------------------------------
// Decks utilisateur
// -----------------------------------------------------------------------------

export function useDecks(enabled = true) {
  return useQuery({
    queryKey: queryKeys.decks,
    queryFn: fetchDecks,
    enabled,
  });
}

export function useDeckCards(deckId: number | null, search?: string) {
  return useQuery({
    queryKey: queryKeys.deckCards(deckId ?? -1, search),
    queryFn: () => fetchDeckCards(deckId as number, search),
    enabled: deckId != null,
  });
}

export function useCardDecks(cardId: number, enabled: boolean) {
  return useQuery({
    queryKey: queryKeys.cardDecks(cardId),
    queryFn: () => fetchCardDecks(cardId),
    enabled,
  });
}

export function useCreateDeck() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => createDeck(name),
    onSuccess: () => invalidateDecks(queryClient),
  });
}

export function usePatchDeck() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ deckId, input }: { deckId: number; input: { name?: string; sort_order?: number } }) =>
      patchDeck(deckId, input),
    onSuccess: () => invalidateDecks(queryClient),
  });
}

export function useDeleteDeck() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (deckId: number) => deleteDeck(deckId),
    onSuccess: () => invalidateDecks(queryClient),
  });
}

export function useRemoveCardsFromDeck() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ deckId, cardIds }: { deckId: number; cardIds: number[] }) => {
      await Promise.all(cardIds.map((id) => removeCardFromDeck(deckId, id)));
    },
    onSuccess: () => invalidateDecks(queryClient),
  });
}

export function useBulkAddCardsToDeck() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ deckId, cardIds }: { deckId: number; cardIds: number[] }) =>
      bulkAddCardsToDeck(deckId, cardIds),
    onSuccess: () => invalidateDecks(queryClient),
  });
}

export function useUpdateCardDecks() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ cardId, deckIds }: { cardId: number; deckIds: number[] }) =>
      updateCardDecks(cardId, deckIds),
    onSuccess: () => invalidateDecks(queryClient),
  });
}

// -----------------------------------------------------------------------------
// Packs officiels
// -----------------------------------------------------------------------------

export function useOfficialPacks() {
  return useQuery({ queryKey: queryKeys.officialPacks, queryFn: fetchOfficialPacks });
}

export function useOfficialPack(packId: number) {
  return useQuery({
    queryKey: queryKeys.officialPack(packId),
    queryFn: () => fetchOfficialPackDetail(packId),
    enabled: Number.isFinite(packId),
  });
}

export function useStartOfficialPack() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (packId: number) => startOfficialPack(packId),
    onSuccess: (_data, packId) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.officialPack(packId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.officialPacks });
    },
  });
}

export function useUpdateOfficialPackProgress() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      deckId,
      input,
    }: {
      deckId: number;
      input: Parameters<typeof updateOfficialPackProgress>[1];
    }) => updateOfficialPackProgress(deckId, input),
    onSuccess: (_data, { deckId }) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.officialPack(deckId) });
    },
  });
}

export function useCopyOfficialPackToUserDeck() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (packId: number) => copyOfficialPackToUserDeck(packId),
    onSuccess: () => invalidateDecks(queryClient),
  });
}
