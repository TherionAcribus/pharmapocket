"use client";

import {
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import {
  adminCreateTaxonomyNode,
  adminImportCards,
  adminMicroArticleSearch,
  adminPackBulkAdd,
  adminPackRemoveCard,
  adminPackReorder,
  adminUploadImage,
  createAdminPack,
  createAdminThumbOverride,
  deleteAdminPack,
  deleteAdminThumbOverride,
  fetchAdminPack,
  fetchAdminPacks,
  fetchAdminThumbOverrides,
  patchAdminPack,
  patchAdminThumbOverride,
  type AdminThumbOverride,
} from "@/lib/api/admin";
import { queryKeys, type Taxonomy } from "@/lib/queries/keys";

// -----------------------------------------------------------------------------
// Admin
// -----------------------------------------------------------------------------

export function useAdminPacks(enabled = true) {
  return useQuery({ queryKey: queryKeys.adminPacks, queryFn: fetchAdminPacks, enabled });
}

export function useAdminPack(packId: number, enabled = true) {
  return useQuery({
    queryKey: queryKeys.adminPack(packId),
    queryFn: () => fetchAdminPack(packId),
    enabled: enabled && Number.isFinite(packId),
  });
}

function invalidateAdminPack(queryClient: QueryClient, packId?: number) {
  void queryClient.invalidateQueries({ queryKey: queryKeys.adminPacks });
  void queryClient.invalidateQueries({ queryKey: queryKeys.officialPacks });
  if (packId != null) {
    void queryClient.invalidateQueries({ queryKey: queryKeys.adminPack(packId) });
  }
}

/**
 * Import de fiches. Seul un lot *publié* change ce que voit le feed : un
 * brouillon ou un dry-run n'invalide rien.
 */
export function useImportCards() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: adminImportCards,
    onSuccess: (report) => {
      if (report.ok && !report.dry_run && report.published) {
        void queryClient.invalidateQueries({ queryKey: ["feed"] });
      }
    },
  });
}

/** Création d'une catégorie : l'arbre injecté dans le prompt doit suivre. */
export function useCreateTaxonomyNode() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: adminCreateTaxonomyNode,
    onSuccess: (node) => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.taxonomyTree(node.taxonomy as Taxonomy),
      });
    },
  });
}

export function useCreateAdminPack() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createAdminPack,
    onSuccess: () => invalidateAdminPack(queryClient),
  });
}

export function usePatchAdminPack() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      packId,
      input,
    }: {
      packId: number;
      input: Parameters<typeof patchAdminPack>[1];
    }) => patchAdminPack(packId, input),
    onSuccess: (_data, { packId }) => invalidateAdminPack(queryClient, packId),
  });
}

export function useDeleteAdminPack() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (packId: number) => deleteAdminPack(packId),
    onSuccess: (_data, packId) => invalidateAdminPack(queryClient, packId),
  });
}

export function useAdminPackBulkAdd() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      packId,
      input,
    }: {
      packId: number;
      input: Parameters<typeof adminPackBulkAdd>[1];
    }) => adminPackBulkAdd(packId, input),
    onSuccess: (_data, { packId }) => invalidateAdminPack(queryClient, packId),
  });
}

export function useAdminPackRemoveCard() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ packId, cardId }: { packId: number; cardId: number }) =>
      adminPackRemoveCard(packId, cardId),
    onSuccess: (_data, { packId }) => invalidateAdminPack(queryClient, packId),
  });
}

export function useAdminPackReorder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ packId, cardIds }: { packId: number; cardIds: number[] }) =>
      adminPackReorder(packId, cardIds),
    onSuccess: (_data, { packId }) => invalidateAdminPack(queryClient, packId),
  });
}

export function useAdminUploadImage() {
  return useMutation({ mutationFn: adminUploadImage });
}

export function useAdminMicroArticleSearch() {
  // Recherche déclenchée à la demande, avec des critères composites : une
  // mutation exprime mieux ce « lance la requête maintenant » qu'un `useQuery`.
  return useMutation({ mutationFn: adminMicroArticleSearch });
}

export function useAdminThumbOverrides(enabled = true) {
  return useQuery<AdminThumbOverride[]>({
    queryKey: queryKeys.adminThumbOverrides,
    queryFn: fetchAdminThumbOverrides,
    enabled,
  });
}

function invalidateThumbOverrides(queryClient: QueryClient) {
  void queryClient.invalidateQueries({ queryKey: queryKeys.adminThumbOverrides });
  void queryClient.invalidateQueries({ queryKey: queryKeys.thumbOverrides });
}

export function useCreateAdminThumbOverride() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createAdminThumbOverride,
    onSuccess: () => invalidateThumbOverrides(queryClient),
  });
}

export function usePatchAdminThumbOverride() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      pathologySlug,
      input,
    }: {
      pathologySlug: string;
      input: Parameters<typeof patchAdminThumbOverride>[1];
    }) => patchAdminThumbOverride(pathologySlug, input),
    onSuccess: () => invalidateThumbOverrides(queryClient),
  });
}

export function useDeleteAdminThumbOverride() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (pathologySlug: string) => deleteAdminThumbOverride(pathologySlug),
    onSuccess: () => invalidateThumbOverrides(queryClient),
  });
}
