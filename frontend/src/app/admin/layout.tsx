"use client";

import type { ReactNode } from "react";

import { useStaffGuard } from "@/lib/staffGuard";

/**
 * Garde staff centralisée de toutes les pages `/admin` : tant que la session
 * n'est pas tranchée, on n'affiche qu'un état d'attente neutre (le layout ne
 * connaît pas les titres de page, donc pas de `MobileScaffold`) ; un non-staff
 * est en cours de redirection et ne voit rien. Les pages ne sont montées que
 * pour un staff confirmé, ce qui rend inutile le `enabled` qu'elles passaient
 * à leurs requêtes admin.
 */
export default function AdminLayout({ children }: { children: ReactNode }) {
  const { checking, isStaff } = useStaffGuard();

  if (checking) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="text-sm text-muted-foreground">Vérification…</div>
      </div>
    );
  }

  if (!isStaff) return null;

  return <>{children}</>;
}
