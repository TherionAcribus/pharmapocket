import type { OfficialPackSummary } from "@/lib/types";

export type InProgressPack = OfficialPackSummary & {
  progress: NonNullable<OfficialPackSummary["progress"]>;
};

/**
 * Lecture commencée et pas terminée — y compris un pack fini puis enrichi de
 * nouvelles cartes : son pourcentage retombe sous 100 et il redevient une
 * lecture en cours. Partagé entre /resume (qui les liste) et /start (qui
 * n'affiche l'entrée « Reprendre » que s'il en existe une).
 */
export function isPackInProgress(pack: OfficialPackSummary): pack is InProgressPack {
  const progress = pack.progress;
  return Boolean(progress && progress.cards_seen_count > 0 && progress.progress_pct < 100);
}
