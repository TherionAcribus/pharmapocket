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

/** Seuls ces champs de `/preferences/` sont dénormalisés dans `/me/` (voir `MeView`). */
type LandingPatch = Partial<
  Pick<CurrentUser, "landing_redirect_enabled" | "landing_redirect_target">
>;

function landingPatchOf(patch: Partial<UserPreferences>): LandingPatch {
  const out: LandingPatch = {};
  if (patch.landing_redirect_enabled !== undefined) {
    out.landing_redirect_enabled = patch.landing_redirect_enabled;
  }
  if (patch.landing_redirect_target !== undefined) {
    out.landing_redirect_target = patch.landing_redirect_target;
  }
  return out;
}

export function usePatchPreferences() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: patchPreferences,
    // Mise à jour optimiste : les réglages semblent instantanés. Le retour
    // arrière est limité aux champs modifiés par CET appel — la synchro de la
    // couleur d'accent étant debouncée, deux mutations peuvent se chevaucher,
    // et restaurer l'objet complet effacerait la mise à jour de l'autre.
    onMutate: async (patch) => {
      // Sans annulation, un refetch en vol (notamment `me`, relancé au retour
      // de focus) réécrirait l'état d'avant mutation par-dessus l'optimiste.
      await Promise.all([
        queryClient.cancelQueries({ queryKey: queryKeys.preferences }),
        queryClient.cancelQueries({ queryKey: queryKeys.me }),
      ]);

      const keys = Object.keys(patch) as (keyof UserPreferences)[];
      const previousPreferences = queryClient.getQueryData<UserPreferences>(queryKeys.preferences);
      const previousMe = queryClient.getQueryData<CurrentUser | null>(queryKeys.me);

      // `accent_color` est exclu de l'optimiste : c'est la seule préférence
      // dont l'interface ne lit pas le cache — la couleur est appliquée au
      // DOM et au `localStorage` dès la saisie, la synchro serveur est une
      // persistance en arrière-plan. Lui appliquer l'optimiste ne rendrait
      // rien de plus rapide, et son retour arrière reverrouillerait le cache
      // sur la valeur serveur — que `AccentColorProvider` imposerait alors au
      // `localStorage`, effaçant visuellement le choix de l'utilisateur là
      // où un simple échec réseau devrait le laisser intact.
      const optimisticKeys = keys.filter((key) => key !== "accent_color");
      const optimisticPatch = Object.fromEntries(
        optimisticKeys.map((key) => [key, patch[key]])
      ) as Partial<UserPreferences>;

      const rollbackPreferences =
        previousPreferences &&
        (Object.fromEntries(optimisticKeys.map((key) => [key, previousPreferences[key]])) as Partial<UserPreferences>);

      if (previousPreferences && optimisticKeys.length) {
        queryClient.setQueryData<UserPreferences>(queryKeys.preferences, {
          ...previousPreferences,
          ...optimisticPatch,
        });
      }

      const rollbackMe: LandingPatch = {};
      const landingPatch = landingPatchOf(patch);
      if (previousMe) {
        if (landingPatch.landing_redirect_enabled !== undefined) {
          rollbackMe.landing_redirect_enabled = previousMe.landing_redirect_enabled;
        }
        if (landingPatch.landing_redirect_target !== undefined) {
          rollbackMe.landing_redirect_target = previousMe.landing_redirect_target;
        }
        queryClient.setQueryData<CurrentUser | null>(queryKeys.me, {
          ...previousMe,
          ...landingPatch,
        });
      }

      return { rollbackPreferences, rollbackMe };
    },
    onError: (_error, _patch, context) => {
      if (!context) return;
      if (context.rollbackPreferences) {
        queryClient.setQueryData<UserPreferences>(queryKeys.preferences, (current) =>
          current ? { ...current, ...context.rollbackPreferences } : current
        );
      }
      queryClient.setQueryData<CurrentUser | null>(queryKeys.me, (current) =>
        current ? { ...current, ...context.rollbackMe } : current
      );
    },
    onSuccess: (prefs) => {
      queryClient.setQueryData(queryKeys.preferences, prefs);
      // `/me/` expose les mêmes champs de redirection — c'est le modèle de
      // lecture des décisions d'après-login et de la page d'accueil (voir
      // `MeView`) : la réponse du PATCH y est répercutée immédiatement. La
      // réponse est exhaustive et écrite dans la même transaction : elle
      // confirme ou corrige la mise à jour optimiste, sans requête
      // supplémentaire.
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
