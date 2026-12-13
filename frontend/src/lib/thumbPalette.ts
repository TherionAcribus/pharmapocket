import type { PatternName } from "@/components/thumbPatterns";
import type { CategoryPayload } from "@/lib/types";

export type VisualCode = {
  bg: string;
  accent: string;
  pattern: PatternName;
};

function hashString(input: string): number {
  let h = 5381;
  for (let i = 0; i < input.length; i += 1) {
    h = (h * 33) ^ input.charCodeAt(i);
  }
  return h >>> 0;
}

/**
 * Domaines thérapeutiques, alignés sur `CategoryMaladies.Domain` côté backend.
 *
 * Le domaine n'est plus deviné à partir du slug : il est porté par l'arbre de
 * taxonomie « maladies » et sérialisé dans `CategoryPayload.domain` (héritage
 * depuis les ancêtres inclus). Une catégorie sans domaine retombe sur `other`.
 */
export type Domain =
  | "infectio"
  | "cardio"
  | "endocrino"
  | "neuro"
  | "pneumo"
  | "gastro"
  | "dermato"
  | "rhumato"
  | "urogyneco"
  | "onco"
  | "ophtalmo"
  | "other";

type DomainVisual = Omit<VisualCode, "pattern"> & { patterns: PatternName[] };

// Les fonds sont plafonnés en luminosité : le label blanc des vignettes doit
// passer le contraste WCAG AA (4.5:1) mesuré par `evaluateThumbContrast`,
// motif compris. `lib/thumbPalette.test.ts` en garantit le respect — ne pas
// éclaircir un fond sans y faire passer la palette entière.
const DOMAIN_VISUALS: Record<Domain, DomainVisual> = {
  infectio: { bg: "#6D5BD0", accent: "#D7D2FF", patterns: ["waves", "chevrons", "grid"] },
  cardio: { bg: "#D13030", accent: "#FFD0D0", patterns: ["vlines", "diagonals", "crosshatch"] },
  endocrino: { bg: "#246ACE", accent: "#CFE3FF", patterns: ["dots", "rings", "triangles"] },
  neuro: { bg: "#9B45A8", accent: "#F2D2F7", patterns: ["waves", "rings", "pluses"] },
  pneumo: { bg: "#147687", accent: "#C8ECF2", patterns: ["chevrons", "waves", "vlines"] },
  gastro: { bg: "#A5571A", accent: "#FFDCC0", patterns: ["diagonals", "crosshatch", "dots"] },
  dermato: { bg: "#C13B6C", accent: "#FFD2E1", patterns: ["dots", "triangles", "pluses"] },
  rhumato: { bg: "#5A7322", accent: "#E2F0BE", patterns: ["crosshatch", "grid", "diagonals"] },
  urogyneco: { bg: "#14795F", accent: "#C6EEDD", patterns: ["rings", "waves", "grid"] },
  onco: { bg: "#5C4B8A", accent: "#DCD5F0", patterns: ["triangles", "chevrons", "crosshatch"] },
  ophtalmo: { bg: "#3B6EA5", accent: "#D5E5F5", patterns: ["rings", "dots", "grid"] },
  other: { bg: "#444B59", accent: "#DDE1EA", patterns: ["diagonals", "dots", "pluses", "grid"] },
};

export { DOMAIN_VISUALS };

export function normalizeDomain(value: string | null | undefined): Domain {
  const v = (value ?? "").trim().toLowerCase();
  // `hasOwn` et pas `in` : `in` remonte la chaîne de prototypes, donc un domaine
  // nommé "constructor" ou "toString" passerait pour une clé valide.
  return Object.hasOwn(DOMAIN_VISUALS, v) ? (v as Domain) : "other";
}

/**
 * Le domaine choisit la palette ; le slug ne sert plus qu'à varier le motif de
 * façon déterministe entre deux pathologies d'un même domaine.
 *
 * Le seed est le slug de la **seule** pathologie principale (voir
 * `pickPrincipalPathology`), pas la liste entière : ajouter une catégorie
 * secondaire à une carte ne doit pas repeindre sa vignette.
 */
export function resolveVisualCode(
  pathology?: Pick<CategoryPayload, "slug" | "domain"> | null
): VisualCode {
  const slug = (pathology?.slug ?? "").toLowerCase();
  const base = DOMAIN_VISUALS[normalizeDomain(pathology?.domain)];

  const seed = hashString(slug || "other");
  const pattern = base.patterns[seed % base.patterns.length];
  return { bg: base.bg, accent: base.accent, pattern };
}
