"use client";

import {
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import {
  deleteAccount,
  fetchAccount,
  fetchMe,
  fetchPreferences,
  patchAccount,
  patchPreferences,
} from "@/lib/api/auth";
import { isApiError } from "@/lib/api/client";
import { queryKeys } from "@/lib/queries/keys";
import type { AccountSummary, CurrentUser, UserPreferences } from "@/lib/types";

// -----------------------------------------------------------------------------
// Session
// -----------------------------------------------------------------------------

/**
 * `null` = visiteur anonyme. L'API répond 401 dans ce cas, ce qui est un état
 * normal et non une erreur : on l'aplatit ici pour que toutes les pages
 * puissent écrire `const { data: me } = useMe()`.
 */
export function useMe() {
  return useQuery<CurrentUser | null>({
    queryKey: queryKeys.me,
    queryFn: async () => {
      try {
        return await fetchMe();
      } catch (e) {
        if (isApiError(e) && (e.status === 401 || e.status === 403)) return null;
        throw e;
      }
    },
    staleTime: 5 * 60_000,
    // Seule query à réactiver ce refetch, désarmé globalement dans
    // `makeQueryClient` : une session peut être fermée ailleurs (autre onglet,
    // expiration, déconnexion serveur) sans que cet onglet en soit informé, et
    // il continuerait alors d'afficher un utilisateur connecté. Revenir sur
    // l'onglet est justement le moment où l'écart devient visible. Le refetch
    // reste soumis au `staleTime` ci-dessus : un aller-retour rapide entre
    // onglets ne déclenche rien.
    refetchOnWindowFocus: true,
  });
}

/** Après login/logout, tout le cache dépend d'une autre identité. */
export async function resetSessionCache(queryClient: QueryClient): Promise<void> {
  queryClient.clear();
  await queryClient.invalidateQueries({ queryKey: queryKeys.me });
}

export function useAccount() {
  return useQuery<AccountSummary | null>({
    queryKey: queryKeys.account,
    queryFn: async () => {
      try {
        return await fetchAccount();
      } catch (e) {
        if (isApiError(e) && (e.status === 401 || e.status === 403)) return null;
        throw e;
      }
    },
  });
}

export function usePatchAccount() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: patchAccount,
    onSuccess: (account) => {
      queryClient.setQueryData(queryKeys.account, account);
      void queryClient.invalidateQueries({ queryKey: queryKeys.me });
    },
  });
}

export function useDeleteAccount() {
  return useMutation({ mutationFn: deleteAccount });
}

export function usePreferences(enabled = true) {
  return useQuery<UserPreferences>({
    queryKey: queryKeys.preferences,
    queryFn: fetchPreferences,
    enabled,
  });
}

export function usePatchPreferences() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: patchPreferences,
    onSuccess: (prefs) => {
      queryClient.setQueryData(queryKeys.preferences, prefs);
      // `/me/` expose les mêmes champs de redirection — c'est le modèle de
      // lecture des décisions d'après-login et de la page d'accueil (voir
      // `MeView`) : la réponse du PATCH y est répercutée immédiatement. Une
      // simple invalidation laisserait l'ancienne valeur dans le cache le
      // temps du refetch — assez longtemps pour rediriger vers l'ancienne
      // cible un utilisateur qui vient de la changer. La réponse est
      // exhaustive et écrite dans la même transaction, le cache reste exact
      // sans requête supplémentaire.
      queryClient.setQueryData<CurrentUser | null>(queryKeys.me, (me) =>
        me
          ? {
              ...me,
              landing_redirect_enabled: prefs.landing_redirect_enabled,
              landing_redirect_target: prefs.landing_redirect_target,
            }
          : me
      );
      // Le plafond de nouvelles cartes change ce que les compteurs annoncent.
      void queryClient.invalidateQueries({ queryKey: ["srs-counts"] });
    },
  });
}
