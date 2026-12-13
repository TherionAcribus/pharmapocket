"use client";

import Link from "next/link";

import { ExploreTabs } from "@/components/ExploreTabs";
import { FeedClient } from "@/components/FeedClient";
import { FilterSheet } from "@/components/FilterSheet";
import { MobileScaffold } from "@/components/MobileScaffold";
import { Button } from "@/components/ui/button";
import { useMe } from "@/lib/queries/session";
import { useSrsCounts } from "@/lib/queries/srs";
import { availableCount, pluralCards, REVIEW_DEFAULT_SCOPE } from "@/lib/review";

export default function DiscoverClient() {
  const { data: me } = useMe();
  const isLoggedIn = Boolean(me?.email);

  // Même clé de cache que le badge de l'onglet « À revoir » de la barre de
  // navigation : le comptage est déjà en vol pour tout utilisateur connecté,
  // l'afficher ici ne coûte aucune requête supplémentaire.
  const { data: counts } = useSrsCounts({ scope: REVIEW_DEFAULT_SCOPE }, isLoggedIn);
  const dueCount = availableCount(counts);

  return (
    <MobileScaffold
      title="Dose du jour"
      headerRight={<FilterSheet basePath="/discover" />}
      contentClassName="space-y-4"
    >
      <ExploreTabs />

      <div className="grid gap-3">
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
