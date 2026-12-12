import Link from "next/link";

import { Button } from "@/components/ui/button";

/** Écran 404 racine, dans le même esprit que l'écran d'erreur. */
export default function NotFound() {
  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-sm rounded-xl border bg-card p-4 space-y-3 text-center">
        <div className="text-sm font-semibold">Page introuvable</div>
        <p className="text-sm text-muted-foreground">
          La page demandée n&apos;existe pas ou a été déplacée.
        </p>
        <div className="flex flex-wrap items-center justify-center gap-2">
          <Button asChild variant="outline">
            <Link href="/">Retour à l&apos;accueil</Link>
          </Button>
        </div>
      </div>
    </div>
  );
}
