"use client";

import * as React from "react";
import Link from "next/link";

import { MobileScaffold } from "@/components/MobileScaffold";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useLoginHref } from "@/lib/authRedirect";
import { mediaUrl } from "@/lib/mediaUrl";
import { type InProgressPack, isPackInProgress } from "@/lib/packs";
import { useOfficialPacks } from "@/lib/queries/decks";
import { useMe } from "@/lib/queries/session";

function byRecencyDesc(a: InProgressPack, b: InProgressPack): number {
  const ta = a.progress.last_seen_at ? Date.parse(a.progress.last_seen_at) : 0;
  const tb = b.progress.last_seen_at ? Date.parse(b.progress.last_seen_at) : 0;
  return tb - ta;
}

function lastSeenLabel(lastSeenAt: string | null): string | null {
  if (!lastSeenAt) return null;
  const then = Date.parse(lastSeenAt);
  if (Number.isNaN(then)) return null;
  const days = Math.floor((Date.now() - then) / 86_400_000);
  if (days <= 0) return "aujourd’hui";
  if (days === 1) return "hier";
  return `il y a ${days} j`;
}

/**
 * Reprise de lecture : les packs commencés et pas terminés, du plus récent au
 * plus ancien.
 *
 * Chaque ligne mène à la page du pack — c'est elle qui connaît la position
 * exacte de reprise (`last_card_id`, session du lecteur) via son bouton
 * « Continuer » ; dupliquer ce calcul ici voudrait dire charger le détail de
 * chaque pack pour une ligne de plus.
 */
export default function ResumePage() {
  // Sans `mePending`, les packs (souvent déjà en cache) arrivent avant
  // l'identité et un utilisateur connecté verrait « Connecte-toi » le temps
  // d'une requête.
  const { data: me, isPending: mePending } = useMe();
  const isLoggedIn = Boolean(me?.email);
  const loginHref = useLoginHref();

  const { data: packs = [], isPending: packsPending } = useOfficialPacks();
  const isPending = mePending || packsPending;

  const inProgress = React.useMemo(
    () => packs.filter(isPackInProgress).sort(byRecencyDesc),
    [packs]
  );

  return (
    <MobileScaffold title="Reprendre" contentClassName="space-y-4">
      {isPending ? (
        <div aria-busy="true" className="grid gap-2">
          <span className="sr-only">Chargement…</span>
          {Array.from({ length: 2 }).map((_, index) => (
            <div key={index} className="rounded-xl border bg-card p-4">
              <div className="flex items-start gap-3">
                <Skeleton className="size-16 shrink-0 rounded-lg" />
                <div className="min-w-0 flex-1">
                  <Skeleton className="h-4 w-1/2" />
                  <Skeleton className="mt-2 h-2 w-full" />
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : !isLoggedIn ? (
        <div className="rounded-xl border bg-card p-4">
          <div className="text-sm text-muted-foreground">
            Les lectures en cours sont rattachées à ton compte : connecte-toi pour les retrouver.
          </div>
          <Button asChild variant="secondary" className="mt-3 w-full">
            <Link href={loginHref}>Se connecter</Link>
          </Button>
        </div>
      ) : !inProgress.length ? (
        <div className="rounded-xl border bg-card p-4">
          <div className="text-sm text-muted-foreground">
            Aucune lecture en cours. Les packs commencés apparaîtront ici, avec leur progression.
          </div>
          <Button asChild variant="secondary" className="mt-3 w-full">
            <Link href="/packs">Parcourir les packs</Link>
          </Button>
        </div>
      ) : (
        <div className="grid gap-2">
          {inProgress.map((p) => {
            const src = mediaUrl(p.cover_image_url);
            const seenLabel = lastSeenLabel(p.progress.last_seen_at);
            return (
              <Link
                key={p.id}
                href={`/packs/${p.id}`}
                className="rounded-xl border bg-card p-4 transition-colors hover:bg-accent"
              >
                <div className="flex items-start gap-3">
                  <div className="h-16 w-16 shrink-0 overflow-hidden rounded-lg bg-muted">
                    {src ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img src={src} alt="" className="h-full w-full object-cover" />
                    ) : null}
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="text-base font-semibold leading-snug line-clamp-2">{p.name}</div>
                    <div className="mt-1 text-xs text-muted-foreground">
                      {p.progress.cards_seen_count}/{p.cards_count} cartes vues
                      {seenLabel ? ` · ${seenLabel}` : ""}
                    </div>
                    <div className="mt-2 flex items-center gap-2">
                      <div
                        className="h-1.5 flex-1 rounded-full bg-muted"
                        role="progressbar"
                        aria-valuenow={p.progress.progress_pct}
                        aria-valuemin={0}
                        aria-valuemax={100}
                      >
                        <div
                          className="h-full rounded-full bg-primary"
                          style={{ width: `${p.progress.progress_pct}%` }}
                        />
                      </div>
                      <div className="text-xs text-muted-foreground">{p.progress.progress_pct}%</div>
                    </div>
                  </div>
                </div>
              </Link>
            );
          })}
        </div>
      )}
    </MobileScaffold>
  );
}
