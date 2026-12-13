"use client";

import * as React from "react";
import Link from "next/link";
import { ChevronDown as ChevronDownIcon, Flame as FlameIcon, SlidersHorizontal as SlidersIcon } from "lucide-react";

import { LoginCta } from "@/components/LoginCta";
import { RichText } from "@/components/RichText";
import { MobileScaffold } from "@/components/MobileScaffold";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { useDecks } from "@/lib/queries/decks";
import { useMe } from "@/lib/queries/session";
import { useRateSrsCard, useSrsCounts, useSrsNext, useSrsStreak } from "@/lib/queries/srs";
import {
  availableCount,
  newCardsBacklog,
  pluralCards,
  pluralize,
  REVIEW_DEFAULT_ONLY_DUE,
  REVIEW_DEFAULT_SCOPE,
} from "@/lib/review";
import {
  initialReviewSession,
  rateCard as rateSessionCard,
  skipCard as skipSessionCard,
  type ReviewSessionState,
} from "@/lib/reviewSession";
import type { SrsNextQuery, SrsScope } from "@/lib/api/srs";
import type { SrsNext, SrsRating, SrsStreak } from "@/lib/types";

/**
 * Réglages d'une session. Regroupés en un seul état parce qu'ils changent
 * ensemble et qu'ils invalident tous la session en cours.
 */
type Filters = {
  scope: SrsScope;
  deckId: number | null;
  onlyDue: boolean;
};

/** Carte servie par la file. La file de rejeu en garde une copie locale. */
type ReviewCard = NonNullable<SrsNext["card"]>;

const freshSession = (): ReviewSessionState<ReviewCard> => initialReviewSession();

const DEFAULT_FILTERS: Filters = {
  scope: REVIEW_DEFAULT_SCOPE,
  deckId: null,
  onlyDue: REVIEW_DEFAULT_ONLY_DUE,
};

/**
 * La série de jours, en une ligne. Cachée tant qu'elle est nulle — afficher
 * « 0 jour de suite » serait une punition sans information. La flamme ne
 * s'allume que quand la revue du jour est faite : c'est l'objectif du jour,
 * pas un ornement.
 */
function StreakLine({ streak, className }: { streak: SrsStreak; className?: string }) {
  if (!streak.current) return null;
  return (
    <div className={cn("flex items-center gap-1.5 text-xs text-muted-foreground", className)}>
      <FlameIcon
        className={cn("size-3.5 shrink-0", streak.today_done ? "fill-orange-500 text-orange-500" : "")}
      />
      <span>
        {streak.current} {pluralize(streak.current, "jour")} de suite
        {streak.today_done ? " · revue du jour faite" : " — une revue aujourd’hui pour la continuer"}
      </span>
    </div>
  );
}

export default function ReviewPage() {
  const { data: me, isPending: loadingUser } = useMe();
  const isLoggedIn = Boolean(me);

  const { data: decks = [], isPending: loadingDecks } = useDecks(isLoggedIn);

  const [filters, setFilters] = React.useState<Filters>(DEFAULT_FILTERS);
  const { scope, deckId, onlyDue } = filters;

  React.useEffect(() => {
    if (!decks.length) return;
    // Pré-sélection silencieuse : elle ne fait que garnir l'option « Un deck »,
    // qui n'est pas le choix par défaut, donc elle n'interrompt aucune session.
    setFilters((prev) => {
      if (prev.deckId != null && decks.some((d) => d.id === prev.deckId)) return prev;
      const fallback = decks.find((d) => d.is_default) ?? decks[0];
      return fallback ? { ...prev, deckId: fallback.id } : prev;
    });
  }, [decks]);

  const [revealed, setRevealed] = React.useState(false);
  // File de rejeu, exclusions et compteurs : la machine à états vit dans
  // `lib/reviewSession.ts`, où les tests la verrouillent — la page ne fait que
  // brancher ses transitions sur les requêtes.
  const [session, setSession] = React.useState<ReviewSessionState<ReviewCard>>(freshSession);
  const [started, setStarted] = React.useState(false);
  const [optionsOpen, setOptionsOpen] = React.useState(false);
  const [scopeError, setScopeError] = React.useState<string | null>(null);

  const srsQuery = React.useMemo<SrsNextQuery>(
    () => ({
      scope,
      deck_id: scope === "deck" ? deckId : undefined,
      only_due: onlyDue,
      // Passées ou déjà notées dans la session : dans les deux cas, le serveur
      // ne doit pas les resservir — en mode « Tout », il le ferait sans fin.
      exclude_ids: [...new Set([...session.skipped, ...session.rated])],
    }),
    [deckId, onlyDue, scope, session.skipped, session.rated]
  );

  // La session ne démarre jamais toute seule : `started` n'est vrai qu'après un
  // clic sur « Démarrer », et retombe dès qu'un filtre change.
  const {
    data: current,
    isFetching: loadingCard,
    error: queryError,
  } = useSrsNext(srsQuery, isLoggedIn && started);

  const rateMutation = useRateSrsCard();

  const countsEnabled = isLoggedIn && (scope !== "deck" || deckId != null);
  const { data: counts, isPending: loadingCounts } = useSrsCounts(
    { scope, deck_id: scope === "deck" ? deckId : undefined },
    countsEnabled
  );
  const { data: streak } = useSrsStreak(isLoggedIn);

  const available = availableCount(counts);
  const laterCount = counts?.later ?? 0;
  const backlog = newCardsBacklog(counts);
  const totalCount = counts?.total ?? 0;
  // Ce que la file peut servir avec les réglages courants : en mode « tout »,
  // les échéances futures rentrent aussi dans la session.
  const queueCount = onlyDue ? available : totalCount;
  // Ce que la session va encore servir, et non ce que la file contient. En
  // mode « dues », les cartes notées sortent d'elles-mêmes des compteurs
  // refetchés : seules les passées sont à retrancher. En mode « tout », les
  // compteurs ne bougent pas en notant : passées et notées sont à retrancher.
  // Le rejeu s'ajoute dans les deux modes — ces cartes seront resservies.
  const remaining =
    (onlyDue
      ? Math.max(0, queueCount - session.skipped.length)
      : Math.max(0, queueCount - session.skipped.length - session.rated.length)) +
    session.replay.length;

  const requestError = queryError ?? rateMutation.error;
  const error = scopeError ?? requestError?.message ?? null;

  const serverCard = current?.card ?? null;
  // La file locale ne prend le relais qu'une fois le serveur à sec : une carte
  // ratée revient en fin de session, pas juste après.
  const activeCard = serverCard ?? session.replay[0] ?? null;

  const resetSession = () => {
    setStarted(false);
    setRevealed(false);
    setSession(freshSession());
    setScopeError(null);
  };

  /** Sortir d'une session pour régler : les réglages doivent être visibles. */
  const backToOptions = () => {
    resetSession();
    setOptionsOpen(true);
  };

  /** Change un réglage : la session en cours ne décrit plus ce que l'on révise. */
  const updateFilters = (patch: Partial<Filters>) => {
    setFilters((prev) => ({ ...prev, ...patch }));
    resetSession();
  };

  /** `patch` sert aux raccourcis qui démarrent *et* changent un réglage. */
  const startSession = (patch?: Partial<Filters>) => {
    if (!isLoggedIn) return;
    const next = { ...filters, ...patch };
    if (next.scope === "deck" && next.deckId == null) {
      setScopeError("Choisis un deck.");
      return;
    }
    if (patch) setFilters(next);
    setScopeError(null);
    setRevealed(false);
    setSession(freshSession());
    setStarted(true);
  };

  const busy = loadingCard || rateMutation.isPending;

  const skipCard = () => {
    if (!activeCard || busy) return;
    setRevealed(false);
    setSession((prev) => skipSessionCard(prev, activeCard, serverCard));
  };

  const onRate = async (rating: SrsRating) => {
    if (!activeCard || busy) return;
    const card = activeCard;
    const applyLocal = () => {
      setRevealed(false);
      setSession((prev) => rateSessionCard(prev, card, rating, serverCard).state);
    };
    // Une carte du rejeu n'est pas repostée au serveur (voir reviewSession.ts) :
    // la transition est purement locale et ne peut donc pas échouer.
    if (!serverCard) {
      applyLocal();
      return;
    }
    try {
      await rateMutation.mutateAsync({ card_id: card.id, rating });
      applyLocal();
    } catch {
      // `rateMutation.error` alimente déjà le bandeau d'erreur.
    }
  };

  // Raccourcis clavier de la session : Entrée/Espace révèle, puis 1/2/3 note
  // dans l'ordre visuel des boutons. On ignore tout ce qui vient d'un élément
  // interactif (un bouton déjà focus, par exemple, réagit lui-même à Espace)
  // ou accompagné d'un modificateur, pour ne pas voler les raccourcis du
  // navigateur.
  React.useEffect(() => {
    if (!started || !activeCard) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const target = e.target as HTMLElement | null;
      if (target?.closest("button, a, input, textarea, select, [contenteditable]")) return;
      if (!revealed) {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault(); // Espace scrollerait la page sinon.
          setRevealed(true);
        }
        return;
      }
      if (busy) return;
      const rating: SrsRating | null =
        e.key === "1" ? "know" : e.key === "2" ? "medium" : e.key === "3" ? "again" : null;
      if (rating) {
        e.preventDefault();
        void onRate(rating);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  const deckName = decks.find((d) => d.id === deckId)?.name;
  const scopeLabel =
    scope === "all_cards"
      ? "Toutes les cartes"
      : scope === "deck"
        ? deckName
          ? `Deck « ${deckName} »`
          : "Un deck"
        : "Tous mes decks";
  const filtersLabel = `${scopeLabel} · ${onlyDue ? "à revoir aujourd'hui" : "tout, échéances comprises"}`;

  const optionsPanel = (
    <div className="space-y-4 pt-2">
      <div>
        <div className="text-sm font-semibold">Source</div>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button
            type="button"
            size="sm"
            variant={scope === "all_decks" ? "default" : "outline"}
            onClick={() => updateFilters({ scope: "all_decks" })}
          >
            Tous mes decks
          </Button>
          <Button
            type="button"
            size="sm"
            variant={scope === "deck" ? "default" : "outline"}
            onClick={() => updateFilters({ scope: "deck" })}
          >
            Un deck
          </Button>
          <Button
            type="button"
            size="sm"
            variant={scope === "all_cards" ? "default" : "outline"}
            onClick={() => updateFilters({ scope: "all_cards" })}
          >
            Toutes les cartes
          </Button>
        </div>
      </div>

      {scope === "deck" ? (
        <div>
          <div className="text-sm font-semibold">Deck</div>
          <div className="mt-3 flex flex-wrap gap-2">
            {loadingDecks ? (
              <div className="text-sm text-muted-foreground">Chargement…</div>
            ) : decks.length ? (
              decks.map((d) => (
                <Button
                  key={d.id}
                  type="button"
                  size="sm"
                  variant={deckId === d.id ? "default" : "outline"}
                  onClick={() => updateFilters({ deckId: d.id })}
                >
                  {d.name}
                </Button>
              ))
            ) : (
              <div className="text-sm text-muted-foreground">Aucun deck.</div>
            )}
          </div>
        </div>
      ) : null}

      <div>
        <div className="text-sm font-semibold">Cartes</div>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button
            type="button"
            size="sm"
            variant={onlyDue ? "default" : "outline"}
            onClick={() => updateFilters({ onlyDue: true })}
          >
            À revoir (dues)
          </Button>
          <Button
            type="button"
            size="sm"
            variant={!onlyDue ? "default" : "outline"}
            onClick={() => updateFilters({ onlyDue: false })}
          >
            Tout (incl. à venir)
          </Button>
        </div>
      </div>
    </div>
  );

  const optionsToggle = (
    <button
      type="button"
      className="flex w-full items-center gap-2 text-left text-sm text-muted-foreground hover:text-foreground"
      onClick={() => setOptionsOpen((v) => !v)}
      aria-expanded={optionsOpen}
      aria-controls="review-options"
    >
      <SlidersIcon className="size-4 shrink-0" />
      <span className="min-w-0 flex-1 truncate">Options · {filtersLabel}</span>
      <ChevronDownIcon
        className={cn("size-4 shrink-0 transition-transform", optionsOpen ? "rotate-180" : "")}
      />
    </button>
  );

  // Écran de démarrage : le compteur d'abord, le bouton ensuite, les réglages
  // repliés — la promesse « révise 5 minutes » ne doit coûter qu'un clic.
  const startPanel = (
    <div className="rounded-xl border bg-card p-4">
      <div className="flex items-end gap-3">
        <div className="text-4xl font-semibold leading-none tabular-nums">
          {loadingCounts && !counts ? "—" : queueCount}
        </div>
        <div className="pb-0.5 text-sm text-muted-foreground">
          {onlyDue
            ? "à revoir maintenant"
            : `${pluralize(queueCount, "carte")} dans cette sélection`}
        </div>
      </div>

      {counts ? (
        <div className="mt-2 text-xs text-muted-foreground">
          {counts.due} {pluralize(counts.due, "due")} · {counts.new}{" "}
          {pluralize(counts.new, "nouvelle")} · {laterCount} plus tard
          {backlog > 0 ? ` · ${backlog} ${pluralize(backlog, "nouvelle")} en réserve` : ""}
        </div>
      ) : null}

      {streak ? <StreakLine streak={streak} className="mt-2" /> : null}

      <div className="mt-2 text-xs text-muted-foreground">
        <Link href="/stats" className="underline underline-offset-2">
          Voir tes statistiques de rétention
        </Link>
      </div>

      <Button
        type="button"
        className="mt-4 h-11 w-full text-base"
        onClick={() => startSession()}
        disabled={busy}
      >
        Démarrer
      </Button>

      {onlyDue && counts && available === 0 ? (
        <div className="mt-3 space-y-2">
          <div className="text-sm text-muted-foreground">
            {totalCount === 0
              ? "Aucune carte dans cette sélection."
              : "Rien à revoir pour l'instant — reviens plus tard."}
          </div>
          {backlog > 0 ? (
            <div className="text-sm text-muted-foreground">
              Ton quota de nouvelles cartes du jour est atteint : {backlog}{" "}
              {pluralize(backlog, "nouvelle")} en réserve pour demain. Ce rythme se règle
              dans{" "}
              <Link href="/account/preferences" className="underline underline-offset-2">
                les préférences
              </Link>
              .
            </div>
          ) : null}
          {laterCount > 0 ? (
            <Button
              type="button"
              variant="outline"
              className="w-full"
              onClick={() => startSession({ onlyDue: false })}
            >
              Réviser en avance ({pluralCards(laterCount)})
            </Button>
          ) : null}
          {totalCount === 0 ? (
            <Button asChild type="button" variant="outline" className="w-full">
              <Link href="/packs">Ajouter des cartes</Link>
            </Button>
          ) : null}
        </div>
      ) : null}

      <Separator className="my-4" />

      {optionsToggle}
      {optionsOpen ? <div id="review-options">{optionsPanel}</div> : null}
    </div>
  );

  const sessionPanel = (
    <div className="rounded-xl border bg-card p-4">
      <div className="flex flex-wrap items-center gap-2">
        <div className="text-sm font-semibold">Session</div>
        <Badge variant="secondary">
          {session.sessionCount} {pluralize(session.sessionCount, "revue")}
        </Badge>
        {counts ? (
          <Badge variant="outline">
            {remaining} {pluralize(remaining, "restante")}
          </Badge>
        ) : null}
        {session.replay.length ? (
          <Badge variant="outline">{session.replay.length} à rejouer</Badge>
        ) : null}
        <div className="flex-1" />
        <Button type="button" size="sm" variant="ghost" onClick={backToOptions}>
          Options
        </Button>
      </div>

      <Separator className="my-4" />

      {busy && !activeCard ? (
        // Aucune carte à montrer : seul le chargement reste. Quand une carte
        // est déjà affichée, on la garde visible (estompée) pendant la
        // requête suivante plutôt que de faire clignoter l'écran.
        <div aria-busy="true">
          <span className="sr-only">Chargement…</span>
          <Skeleton className="h-6 w-2/3" />
          <Skeleton className="mt-3 h-24 w-full rounded-xl" />
        </div>
      ) : !activeCard ? (
        <div className="space-y-3">
          {session.sessionCount > 0 ? (
            <div>
              <div className="text-sm font-semibold">Session terminée</div>
              <div className="mt-1 text-sm text-muted-foreground">
                {session.sessionCount} {pluralize(session.sessionCount, "carte")}{" "}
                {pluralize(session.sessionCount, "revue")}
              </div>
              {session.ratingCounts.know + session.ratingCounts.medium + session.ratingCounts.again >
              0 ? (
                <div className="mt-1 space-y-0.5 text-sm text-muted-foreground">
                  {session.ratingCounts.know ? <div>Je sais : {session.ratingCounts.know}</div> : null}
                  {session.ratingCounts.medium ? <div>Moyen : {session.ratingCounts.medium}</div> : null}
                  {session.ratingCounts.again ? <div>À revoir : {session.ratingCounts.again}</div> : null}
                </div>
              ) : null}
              {streak ? <StreakLine streak={streak} className="mt-2" /> : null}
            </div>
          ) : (
            <div className="text-sm text-muted-foreground">
              Aucune carte disponible pour ce filtre.
            </div>
          )}
          <Button type="button" variant="outline" onClick={backToOptions}>
            Changer les options
          </Button>
        </div>
      ) : (
        <div className={cn("space-y-4 transition-opacity", busy ? "opacity-60" : "")}>
          <div>
            <div className="text-xs text-muted-foreground">Question</div>
            <div className="mt-1 text-lg font-semibold leading-snug">{activeCard.title}</div>
          </div>

          <div className={cn("rounded-xl border p-4", revealed ? "bg-muted/40" : "")}>
            {!revealed ? (
              <Button type="button" className="w-full" onClick={() => setRevealed(true)}>
                Révéler
              </Button>
            ) : (
              <div className="space-y-3">
                <div className="text-xs text-muted-foreground">Réponse</div>
                <RichText
                  html={activeCard.answer_express}
                  className="prose prose-zinc max-w-none dark:prose-invert"
                />

                {activeCard.key_points?.length ? (
                  <div className="flex flex-wrap gap-1">
                    {activeCard.key_points.slice(0, 3).map((p) => (
                      <Badge key={p} variant="secondary" className="max-w-full truncate">
                        {p}
                      </Badge>
                    ))}
                  </div>
                ) : null}

                <div className="grid grid-cols-3 gap-2">
                  <Button
                    type="button"
                    className="h-11"
                    onClick={() => void onRate("know")}
                    disabled={busy}
                  >
                    Je sais
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    className="h-11"
                    onClick={() => void onRate("medium")}
                    disabled={busy}
                  >
                    Moyen
                  </Button>
                  <Button
                    type="button"
                    variant="destructive"
                    className="h-11"
                    onClick={() => void onRate("again")}
                    disabled={busy}
                  >
                    À revoir
                  </Button>
                </div>
                <div className="text-xs text-muted-foreground">
                  Raccourcis : Entrée pour révéler, puis 1 · 2 · 3 pour noter
                </div>
              </div>
            )}
          </div>

          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" onClick={skipCard} disabled={busy}>
              Passer
            </Button>
            <Button asChild type="button" variant="outline">
              <Link href={`/micro/${encodeURIComponent(activeCard.slug)}`}>Ouvrir</Link>
            </Button>
          </div>
        </div>
      )}
    </div>
  );

  return (
    <MobileScaffold title="À revoir">
      {loadingUser ? (
        <div aria-busy="true" className="rounded-xl border bg-card p-4">
          <span className="sr-only">Chargement…</span>
          <Skeleton className="h-10 w-16" />
          <Skeleton className="mt-2 h-3 w-40" />
          <Skeleton className="mt-4 h-11 w-full" />
        </div>
      ) : !isLoggedIn ? (
        <LoginCta>Connecte-toi pour lancer une session de révision.</LoginCta>
      ) : (
        <div className="space-y-4">
          {started ? sessionPanel : startPanel}

          {error ? (
            <div role="alert" className="rounded-xl border border-destructive/30 bg-destructive/5 p-4 text-sm text-destructive">{error}</div>
          ) : null}
        </div>
      )}
    </MobileScaffold>
  );
}
