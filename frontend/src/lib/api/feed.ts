import { apiGet, buildQuery } from "@/lib/api/client";
import type { PaginatedMicroArticleListItemList } from "@/lib/types";

export type FeedQuery = {
  cursor?: string | null;
  q?: string | null;
  tags?: string[];
  taxonomy?: "pharmacologie" | "maladies" | "classes" | "theme" | "medicament";
  node?: number | null;
  scope?: "exact" | "subtree";
};

export async function fetchFeed(query: FeedQuery): Promise<PaginatedMicroArticleListItemList> {
  const tagsValue = query.tags?.length ? query.tags.join(",") : undefined;

  return apiGet<PaginatedMicroArticleListItemList>(
    `/api/v1/content/microarticles/${buildQuery({
      cursor: query.cursor ?? undefined,
      q: query.q ?? undefined,
      tags: tagsValue,
      taxonomy: query.taxonomy,
      node: query.node != null ? String(query.node) : undefined,
      scope: query.scope,
    })}`
  );
}

