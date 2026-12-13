"use client";

import * as React from "react";
import Link from "next/link";

import { ExploreTabs } from "@/components/ExploreTabs";
import { MobileScaffold } from "@/components/MobileScaffold";
import { Skeleton } from "@/components/ui/skeleton";
import { mediaUrl } from "@/lib/mediaUrl";
import { useOfficialPacks } from "@/lib/queries/decks";

export default function PacksPage() {
  const { data: packs = [], isPending, error } = useOfficialPacks();

  return (
    <MobileScaffold title="Packs" contentClassName="space-y-4">
      <ExploreTabs />

      {error ? (
        <div className="rounded-md border bg-destructive/5 p-2 text-sm text-destructive">
          {error.message}
        </div>
      ) : null}

      {isPending ? (
        <div aria-busy="true" className="grid gap-2">
          <span className="sr-only">Chargement…</span>
          {Array.from({ length: 3 }).map((_, index) => (
            <div key={index} className="rounded-xl border bg-card p-4">
              <div className="flex items-start gap-3">
                <Skeleton className="size-16 shrink-0 rounded-lg" />
                <div className="min-w-0 flex-1">
                  <Skeleton className="h-4 w-1/2" />
                  <Skeleton className="mt-2 h-3 w-3/4" />
                  <Skeleton className="mt-2 h-2 w-1/3" />
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : !packs.length ? (
        <div className="rounded-xl border bg-card p-4 text-sm text-muted-foreground">
          Aucun pack publié pour le moment.
        </div>
      ) : (
        <div className="grid gap-2">
          {packs.map((p) => {
            const src = mediaUrl(p.cover_image_url);
            return (
              <Link
                key={p.id}
                href={`/packs/${p.id}`}
                className="rounded-xl border bg-card p-4 hover:bg-accent transition-colors"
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
                    {p.description ? (
                      <div className="mt-1 text-sm text-muted-foreground line-clamp-2">{p.description}</div>
                    ) : null}
                    <div className="mt-2 text-xs text-muted-foreground">
                      {p.cards_count} carte(s)
                      {p.estimated_minutes != null ? ` · ${p.estimated_minutes} min` : ""}
                      {p.difficulty ? ` · ${p.difficulty}` : ""}
                    </div>
                    {p.progress ? (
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
                    ) : null}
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
