"use client";

import Link from "next/link";

import { MobileScaffold } from "@/components/MobileScaffold";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useLoginHref } from "@/lib/authRedirect";
import { useMe } from "@/lib/queries/session";
import { useSrsRetention } from "@/lib/queries/srs";
import type { RetentionReport } from "@/lib/types";

function pct(rate: number | null): string {
  if (rate == null) return "—";
  return `${Math.round(rate * 100)} %`;
}

/** « 1 jour », « 7 jours », puis « 1 mois »… — les paliers hauts sont
 *  exacts en mois (30/60/120/240), pas besoin d'arrondi approximatif. */
function intervalLabel(days: number | null): string {
  if (days == null) return "?";
  if (days === 1) return "1 jour";
  if (days < 30) return `${days} jours`;
  const months = days / 30;
  return months === 1 ? "1 mois" : `${months} mois`;
}

function Bar({ ratio }: { ratio: number }) {
  return (
    <div className="h-1.5 w-16 rounded-full bg-muted" aria-hidden="true">
      <div
        className="h-full rounded-full bg-primary"
        style={{ width: `${Math.min(100, Math.round(ratio * 100))}%` }}
      />
    </div>
  );
}

function ReportBody({ report }: { report: RetentionReport }) {
  if (report.true_tests === 0 && report.introduction_total === 0) {
    return (
      <div className="text-sm text-muted-foreground">
        Rien à mesurer pour l’instant : la rétention se calcule sur les revues, elle
        apparaîtra après tes premières sessions.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="rounded-xl border bg-card p-4">
        <div className="flex items-end gap-3">
          <div className="text-4xl font-semibold leading-none tabular-nums">
            {pct(report.retention_rate)}
          </div>
          <div className="pb-0.5 text-sm text-muted-foreground">de rétention</div>
        </div>
        <div className="mt-2 text-xs text-muted-foreground">
          {report.true_tests > 0 ? (
            <>
              {report.remembered} retenues · {report.forgotten} oubliées sur{" "}
              {report.true_tests} vrais tests
              {report.retention_rate_30d != null ? (
                <> — {pct(report.retention_rate_30d)} sur les 30 derniers jours</>
              ) : null}
            </>
          ) : (
            "Pas encore de vrai test : seules des introductions ou des revues en avance ont eu lieu."
          )}
        </div>
        <div className="mt-2 text-xs text-muted-foreground">
          Les « vrais tests » excluent les premières revues et les revues en avance : ce
          sont elles seules qui mesurent la mémoire après un vrai intervalle.
        </div>
      </div>

      {report.by_level.length > 0 ? (
        <div className="rounded-xl border bg-card p-4">
          <div className="text-sm font-semibold">Rétention par intervalle</div>
          <div className="mt-1 text-xs text-muted-foreground">
            Plus l’intervalle est long, plus le test est exigeant — c’est ici que se
            vérifie l’échelle de révision.
          </div>
          <div className="mt-3 space-y-2">
            {report.by_level.map((row) => (
              <div key={row.level} className="flex items-center gap-3">
                <div className="w-16 shrink-0 text-xs text-muted-foreground">
                  {intervalLabel(row.interval_days)}
                </div>
                <Bar ratio={row.rate ?? 0} />
                <div className="text-xs tabular-nums">
                  {pct(row.rate)}
                  <span className="text-muted-foreground"> ({row.tests} tests)</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : null}

      {report.introduction_total > 0 ? (
        <div className="rounded-xl border bg-card p-4">
          <div className="text-sm font-semibold">Premières revues</div>
          <div className="mt-1 text-sm text-muted-foreground">
            {pct(report.introduction_rate)} de réussite à la toute première revue (
            {report.introduction_total} cartes) — la difficulté initiale du contenu,
            pas la mémoire.
          </div>
        </div>
      ) : null}

      {report.levels_distribution.length > 0 ? (
        <div className="rounded-xl border bg-card p-4">
          <div className="text-sm font-semibold">Ton vivier</div>
          <div className="mt-1 text-xs text-muted-foreground">
            Répartition actuelle des cartes en révision, par niveau atteint.
          </div>
          <div className="mt-3 space-y-2">
            {report.levels_distribution.map((row) => {
              const max = Math.max(...report.levels_distribution.map((r) => r.cards));
              return (
                <div key={row.level} className="flex items-center gap-3">
                  <div className="w-16 shrink-0 text-xs text-muted-foreground">
                    {intervalLabel(row.interval_days)}
                  </div>
                  <Bar ratio={row.cards / max} />
                  <div className="text-xs tabular-nums">{row.cards}</div>
                </div>
              );
            })}
          </div>
        </div>
      ) : null}
    </div>
  );
}

/**
 * Statistiques de rétention : la lecture du journal des revues. L'écran est
 * personnel ; les comptes staff y voient en plus la vue agrégée tous
 * utilisateurs, qui sert au calibrage de l'échelle Leitner.
 */
export default function StatsPage() {
  const { data: me, isPending: mePending } = useMe();
  const isLoggedIn = Boolean(me?.email);
  const loginHref = useLoginHref();

  const { data: report, isPending: reportPending } = useSrsRetention("user", isLoggedIn);
  const { data: aggregate } = useSrsRetention("all", isLoggedIn && Boolean(me?.is_staff));

  const isPending = mePending || (isLoggedIn && reportPending);

  return (
    <MobileScaffold title="Statistiques" contentClassName="space-y-4">
      {isPending ? (
        <div aria-busy="true" className="grid gap-2">
          <span className="sr-only">Chargement…</span>
          <Skeleton className="h-28 w-full rounded-xl" />
          <Skeleton className="h-28 w-full rounded-xl" />
        </div>
      ) : !isLoggedIn ? (
        <div className="rounded-xl border bg-card p-4">
          <div className="text-sm font-semibold">Connecte-toi</div>
          <div className="mt-1 text-sm text-muted-foreground">
            La rétention se calcule sur tes revues : elle demande un compte.
          </div>
          <div className="mt-3">
            <Button asChild className="w-full">
              <Link href={loginHref}>Se connecter</Link>
            </Button>
          </div>
        </div>
      ) : (
        <>
          {report ? <ReportBody report={report} /> : null}

          {aggregate ? (
            <div className="space-y-4">
              <div className="flex items-center gap-2 pt-2">
                <div className="text-sm font-semibold">Tous utilisateurs</div>
                <div className="text-xs text-muted-foreground">(staff — calibrage)</div>
              </div>
              <ReportBody report={aggregate} />
            </div>
          ) : null}
        </>
      )}
    </MobileScaffold>
  );
}
