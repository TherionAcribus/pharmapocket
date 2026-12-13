"use client";

import * as React from "react";
import { useRouter } from "next/navigation";

import { useLoginHref } from "@/lib/authRedirect";
import { useCardDecks } from "@/lib/queries/decks";
import { useMe } from "@/lib/queries/session";
import type { MicroArticleDetail } from "@/lib/types";

import { DeckPickerSheet } from "./reader/DeckPickerSheet";
import { ReaderCard } from "./reader/ReaderCard";
import { ReaderDetailsSheet } from "./reader/ReaderDetailsSheet";
import { ReaderFooter } from "./reader/ReaderFooter";
import { ReaderHeader, type ReaderMessage } from "./reader/ReaderHeader";
import { readReturnToFromSession } from "./reader/readerSession";
import { ReviewEnrollCta } from "./reader/ReviewEnrollCta";
import { useSeeMoreSections } from "./reader/seeMoreSections";
import { useDeckNavigation } from "./reader/useDeckNavigation";
import { useCardActions, useLessonProgressTracking } from "./reader/useReaderCardState";
import { useReaderGestures } from "./reader/useReaderGestures";

const MESSAGE_DURATION_MS = 1800;

/** Un message qui propose un lien doit rester assez longtemps pour être cliqué. */
const ACTIONABLE_MESSAGE_DURATION_MS = 8000;

/**
 * Lecteur d'une fiche.
 *
 * Ce composant n'assemble que les pièces : l'état de lecture, la navigation
 * dans le deck et les panneaux vivent dans `./reader/`.
 */
export default function ReaderClient({ data }: { data: MicroArticleDetail }) {
  const router = useRouter();

  const { data: me } = useMe();
  const isLoggedIn = Boolean(me?.email);

  const returnTo = React.useMemo(() => readReturnToFromSession(), []);

  const [openDetails, setOpenDetails] = React.useState(false);
  const [deckPickerOpen, setDeckPickerOpen] = React.useState(false);
  // La préférence de taille de texte vit dans le localStorage, donc côté
  // client seulement : on la lit après montage pour ne pas faire diverger
  // le rendu serveur.
  const [largeText, setLargeText] = React.useState(false);
  const [message, setMessage] = React.useState<ReaderMessage | null>(null);

  React.useEffect(() => {
    if (window.localStorage.getItem("pp_reader_large_text") === "1") {
      setLargeText(true);
    }
  }, []);

  const toggleLargeText = React.useCallback(() => {
    setLargeText((v) => {
      const next = !v;
      window.localStorage.setItem("pp_reader_large_text", next ? "1" : "0");
      return next;
    });
  }, []);

  const loginHref = useLoginHref();

  // Sans cette ref, le minuteur d'un message déjà affiché effacerait le suivant
  // avant l'heure — de quoi escamoter un lien de connexion à peine apparu.
  const messageTimerRef = React.useRef<number | null>(null);
  React.useEffect(
    () => () => {
      if (messageTimerRef.current !== null) window.clearTimeout(messageTimerRef.current);
    },
    []
  );

  const showReaderMessage = React.useCallback((next: ReaderMessage) => {
    if (messageTimerRef.current !== null) window.clearTimeout(messageTimerRef.current);
    setMessage(next);
    messageTimerRef.current = window.setTimeout(
      () => setMessage(null),
      next.action ? ACTIONABLE_MESSAGE_DURATION_MS : MESSAGE_DURATION_MS
    );
  }, []);

  const showMessage = React.useCallback(
    (text: string) => showReaderMessage({ text }),
    [showReaderMessage]
  );

  /** Action réservée aux comptes : le message porte le lien de connexion. */
  const showLoginPrompt = React.useCallback(
    (text: string) =>
      showReaderMessage({ text, action: { label: "Se connecter", href: loginHref } }),
    [loginHref, showReaderMessage]
  );

  useLessonProgressTracking(data.id, isLoggedIn);

  const sections = useSeeMoreSections(data);
  const { saved, isRead, toggleSaved, toggleRead } = useCardActions({
    data,
    isLoggedIn,
    showMessage,
    showLoginPrompt,
  });

  // Pont lecture → révision : la question ne se pose que pour une fiche lue
  // et pas déjà sauvegardée — inutile d'interroger l'appartenance sinon.
  const { data: cardDecks } = useCardDecks(data.id, isLoggedIn && isRead && !saved);
  const inAnyDeck = Boolean(cardDecks?.some((d) => d.is_member));
  // `!saved` n'est pas redondant avec `!inAnyDeck` : une fois sauvegardée, la
  // requête d'appartenance est désactivée et sa donnée n'est plus rafraîchie
  // lors de l'invalidation — le cache dirait encore « aucun deck ».
  const showEnrollCta = isLoggedIn && isRead && !saved && cardDecks != null && !inAnyDeck;

  const [addingToReview, setAddingToReview] = React.useState(false);
  const onAddToReview = React.useCallback(() => {
    if (addingToReview) return;
    setAddingToReview(true);
    // Optimiste, cohérent avec l'étoile : si le serveur refuse, le message
    // d'erreur de `toggleSaved` remplace celui-ci.
    showMessage("Carte ajoutée à tes cartes à revoir.");
    void toggleSaved("button").finally(() => setAddingToReview(false));
  }, [addingToReview, showMessage, toggleSaved]);

  const { deck, positionText, goRelative, cardMotion } = useDeckNavigation({
    slug: data.slug,
    cardId: data.id,
    isLoggedIn,
  });

  const openDeckPicker = React.useCallback(() => {
    if (!isLoggedIn) {
      showLoginPrompt("Connecte-toi pour ranger cette carte dans un deck.");
      return;
    }
    setDeckPickerOpen(true);
  }, [isLoggedIn, showLoginPrompt]);

  const gestures = useReaderGestures({
    enabled: !deckPickerOpen && !openDetails,
    hasDetails: sections.hasDetails,
    onOpenDetails: () => setOpenDetails(true),
    onDoubleTap: () => void toggleSaved("double_tap"),
    onSwipeHorizontal: goRelative,
  });

  React.useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpenDetails(false);
        return;
      }
      if (openDetails) return;
      if (e.key === "ArrowLeft") {
        e.preventDefault();
        goRelative(-1);
      }
      if (e.key === "ArrowRight") {
        e.preventDefault();
        goRelative(+1);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [openDetails, goRelative]);

  const onBack = () => {
    if (returnTo) {
      router.push(returnTo);
      return;
    }
    try {
      router.back();
    } catch {
      router.push("/discover");
    }
  };

  return (
    <div
      className="min-h-dvh bg-background"
      onTouchStart={gestures.onTouchStart}
      onTouchEnd={gestures.onTouchEnd}
    >
      <ReaderHeader
        isLoggedIn={isLoggedIn}
        saved={saved}
        isRead={isRead}
        message={message}
        onBack={onBack}
        onToggleTextSize={toggleLargeText}
        onToggleSaved={() => void toggleSaved("button")}
        onToggleRead={toggleRead}
        onOpenDeckPicker={openDeckPicker}
      />

      <main className="mx-auto w-full max-w-3xl px-4 py-6">
        <div className={largeText ? "space-y-3 text-[1.05rem]" : "space-y-3"}>
          <ReaderCard
            data={data}
            sections={sections}
            largeText={largeText}
            motion={cardMotion}
            onOpenDetails={() => setOpenDetails(true)}
          />

          {showEnrollCta ? <ReviewEnrollCta adding={addingToReview} onAdd={onAddToReview} /> : null}
        </div>
      </main>

      <ReaderFooter
        positionText={positionText}
        hasDeck={Boolean(deck?.slugs?.length)}
        onPrev={() => goRelative(-1)}
        onNext={() => goRelative(+1)}
      />

      <ReaderDetailsSheet
        open={openDetails}
        onOpenChange={setOpenDetails}
        data={data}
        sections={sections}
      />

      <DeckPickerSheet
        open={deckPickerOpen}
        onOpenChange={setDeckPickerOpen}
        cardId={data.id}
        enabled={isLoggedIn}
        onError={showMessage}
      />
    </div>
  );
}
