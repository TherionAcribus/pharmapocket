"use client";

import Link from "next/link";

import { Button } from "@/components/ui/button";

/**
 * Écran d'erreur racine : une exception non rattrapée dans une page ne doit
 * pas laisser l'utilisateur sans issue. Volontairement sans dépendance (pas
 * de scaffold, pas de requête) : l'erreur peut venir de n'importe laquelle.
 */
export default function GlobalError({ reset }: { error: Error; reset: () => void }) {
  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-sm rounded-xl border bg-card p-4 space-y-3 text-center">
        <div className="text-sm font-semibold">Une erreur est survenue</div>
        <p className="text-sm text-muted-foreground">
          Quelque chose n&apos;a pas fonctionné comme prévu. Vous pouvez réessayer ou
          revenir à l&apos;accueil.
        </p>
        <div className="flex flex-wrap items-center justify-center gap-2">
          <Button type="button" onClick={() => reset()}>
            Réessayer
          </Button>
          <Button asChild variant="outline">
            <Link href="/">Retour à l&apos;accueil</Link>
          </Button>
        </div>
      </div>
    </div>
  );
}
