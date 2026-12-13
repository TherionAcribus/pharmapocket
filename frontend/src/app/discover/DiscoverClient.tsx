"use client";

import Link from "next/link";

import { ExploreTabs } from "@/components/ExploreTabs";
import { FeedClient } from "@/components/FeedClient";
import { FilterSheet } from "@/components/FilterSheet";
import { MobileScaffold } from "@/components/MobileScaffold";
import { Button } from "@/components/ui/button";
import { useMe } from "@/lib/queries/session";
import { useDailyDose, useSrsCounts } from "@/lib/queries/srs";
import { availableCount, pluralCards, REVIEW_DEFAULT_SCOPE } from "@/lib/review";

export default function DiscoverClient() {
  const { data: me } = useMe();
  const isLoggedIn = Boolean(me?.email);

  // Même clé de cache que le badge de l'onglet « À revoir » de la barre de
  // navigation : le comptage est déjà en vol pour tout utilisateur connecté,
  // l'afficher ici ne coûte aucune requête supplémentaire.
  const { data: counts } = useSrsCounts({ scope: REVIEW_DEFAULT_SCOPE }, isLoggedIn);
  const dueCount = availableCount(counts);

  // La dose repose sur le journal serveur : sans compte, rien à afficher —
  // la carte disparaît plutôt que de promettre un suivi impossible.
  const { data: dose } = useDailyDose(isLoggedIn);
  const doseDone = dose?.done ?? 0;
  const doseTarget = dose?.target ?? 5;
  const dosePct = Math.min(100, Math.round((doseDone / doseTarget) * 100));
  const doseReached = doseDone >= doseTarget;

  return (
    <MobileScaffold
      title="Dose du jour"
      headerRight={<FilterSheet basePath="/discover" />}
      contentClassName="space-y-4"
    >
      <ExploreTabs />

      <div className="grid gap-3">
        {isLoggedIn ? (
          <div className="rounded-xl border bg-card p-4">
            <div className="text-sm font-semibold">Dose du jour</div>
            <div className="mt-1 text-sm text-muted-foreground">
              {dose == null
                ? "Chargement de ta dose…"
                : doseReached
                  ? "Dose atteinte — belle journée de lecture."
                  : `${doseDone}/${doseTarget} ${doseTarget > 1 ? "cartes" : "carte"} lues aujourd’hui.`}
            </div>
            {dose != null ? (
              <div
                className="mt-3 h-1.5 rounded-full bg-muted"
                role="progressbar"
                aria-valuenow={dosePct}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div
                  className="h-full rounded-full bg-primary transition-all"
                  style={{ width: `${dosePct}%` }}
                />
              </div>
            ) : null}
          </div>
        ) : null}

        <div className="rounded-xl border bg-card p-4">
          <div className="text-sm font-semibold">À revoir</div>
          <div className="mt-1 text-sm text-muted-foreground">
            {!isLoggedIn
              ? "Les cartes dues pour ta révision."
              : counts == null
                ? "Chargement des cartes dues…"
                : dueCount > 0
                  ? `${pluralCards(dueCount)} à revoir maintenant.`
                  : "Rien à revoir pour l’instant : les cartes reviendront à leur échéance."}
          </div>
          <div className="mt-3">
            <Button asChild variant={dueCount > 0 ? "default" : "secondary"} className="w-full">
              <Link href="/review">Démarrer une session</Link>
            </Button>
          </div>
        </div>
      </div>

      <div className="space-y-3">
        <div className="text-sm font-semibold">Nouveautés</div>
        <FeedClient basePath="/discover" embedded />
      </div>
    </MobileScaffold>
  );
}
