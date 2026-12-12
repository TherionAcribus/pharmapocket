import type { VisualCode } from "@/components/GeneratedThumb";
import type { PatternName } from "@/components/thumbPatterns";
import type { TaxonomyNode } from "@/lib/types";

export type AdminRow = {
  id: number;
  pathology_slug: string;
  bg: string;
  accent: string;
  pattern: PatternName;
  updated_at?: string;
};

export type MaladieChoice = {
  id: number;
  slug: string;
  name: string;
  path: string;
  domain?: string;
};

export type CoverageItem = {
  key: string;
  pathology: MaladieChoice | null;
  override: AdminRow | null;
  visual: VisualCode;
};

export function toErrorMessage(e: unknown): string {
  if (e instanceof Error) return e.message;
  return String(e);
}

/** Approximation du `slugify` de Django, pour comparer une saisie libre aux slugs de la taxonomie. */
export function slugifyLoose(value: string): string {
  return value
    .trim()
    .toLowerCase()
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

export function normalizeHexForColorInput(value: string): string {
  const v = value.trim();
  if (/^#[0-9a-fA-F]{6}$/.test(v)) return v;
  return "#000000";
}

export function flattenNodes(nodes: TaxonomyNode[], prefix: string[] = []): MaladieChoice[] {
  const out: MaladieChoice[] = [];
  for (const n of nodes) {
    const nextPrefix = [...prefix, n.name];
    out.push({
      id: n.id,
      slug: n.slug,
      name: n.name,
      path: nextPrefix.join(" / "),
      domain: n.domain,
    });
    if (n.children?.length) out.push(...flattenNodes(n.children, nextPrefix));
  }
  return out;
}
