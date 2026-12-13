"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  fetchDailyDose,
  fetchSrsRetention,
  fetchSrsCounts,
  fetchSrsNext,
  fetchSrsStreak,
  postSrsReview,
  type SrsCountsQuery,
  type SrsNextQuery,
} from "@/lib/api/srs";
import { queryKeys } from "@/lib/queries/keys";
import type { DailyDose, RetentionReport, SrsCounts, SrsNext, SrsStreak } from "@/lib/types";

// -----------------------------------------------------------------------------
// Révision (SRS)
// -----------------------------------------------------------------------------

/**
 * `enabled` est piloté par la page : la session ne démarre que sur action
 * explicite de l'utilisateur, jamais au montage.
 *
 * `staleTime: 0` / `gcTime: 0` : « la carte suivante » n'a aucun sens en cache,
 * chaque demande doit interroger le serveur.
 */
export function useSrsNext(query: SrsNextQuery, enabled: boolean) {
  return useQuery<SrsNext>({
    queryKey: queryKeys.srsNext(query),
    queryFn: () => fetchSrsNext(query),
    enabled,
    staleTime: 0,
    gcTime: 0,
  });
}

/**
 * Nombre de cartes disponibles pour un scope. Sert le badge de l'onglet « À
 * revoir » et l'écran de démarrage : c'est un ordre de grandeur, pas la carte
 * courante, d'où un `staleTime` généreux — chaque notation l'invalide.
 */
export function useSrsCounts(query: SrsCountsQuery, enabled = true) {
  return useQuery<SrsCounts>({
    queryKey: queryKeys.srsCounts(query),
    queryFn: () => fetchSrsCounts(query),
    enabled,
    staleTime: 60_000,
  });
}

/**
 * Série de jours de révision. Pas de `staleTime` : la série change à chaque
 * revue et la mutation l'invalide — autant ne servir que du frais.
 */
export function useSrsStreak(enabled = true) {
  return useQuery<SrsStreak>({
    queryKey: queryKeys.srsStreak,
    queryFn: fetchSrsStreak,
    enabled,
    staleTime: 60_000,
  });
}

/**
 * Objectif quotidien de lecture. Pas de cache : la lecture est écrite en
 * local puis synchronisée en tâche de fond (~1,5 s après), si bien qu'au
 * retour sur `/discover` la donnée serveur est déjà fraîche — autant toujours
 * recharger que coupler le sync à la couche requêtes.
 */
export function useDailyDose(enabled = true) {
  return useQuery<DailyDose>({
    queryKey: queryKeys.dailyDose,
    queryFn: fetchDailyDose,
    enabled,
    staleTime: 0,
  });
}

/**
 * Statistiques de rétention : écran dédié consulté occasionnellement, pas
 * badge en vol permanent — un `staleTime` franc suffit, chaque notation
 * invalide de toute façon la clé `user` (voir `useRateSrsCard`).
 */
export function useSrsRetention(scope: "user" | "all" = "user", enabled = true) {
  return useQuery<RetentionReport>({
    queryKey: queryKeys.srsRetention(scope),
    queryFn: () => fetchSrsRetention(scope),
    enabled,
    staleTime: 60_000,
  });
}

/**
 * `POST /srs/review/` répond l'état de la carte *qu'on vient de noter*, pas la
 * suivante — la poser en cache sous `srs-next` resservait donc éternellement la
 * même carte. Seul le serveur peut désigner la suivante, puisque lui seul sait
 * quelle échéance la note vient d'écrire : on redemande la file.
 *
 * L'invalidation de `srs-next` est attendue (et non lancée en arrière-plan) :
 * la mutation reste ainsi « en cours » jusqu'à ce que la carte suivante soit
 * là, ce qui laisse la page sur « Chargement… » au lieu de réafficher un
 * instant la carte notée.
 */
export function useRateSrsCard() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: postSrsReview,
    onSuccess: async () => {
      // Une note repousse l'échéance : tous les compteurs, tous scopes
      // confondus, viennent de changer — et la série de jours avec.
      void queryClient.invalidateQueries({ queryKey: ["srs-counts"] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.srsStreak });
      // Chaque note est une mesure de rétention de plus.
      void queryClient.invalidateQueries({ queryKey: ["srs-retention"] });
      await queryClient.invalidateQueries({ queryKey: ["srs-next"] });
    },
  });
}
