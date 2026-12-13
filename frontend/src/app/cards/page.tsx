"use client";

import * as React from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { Plus } from "lucide-react";

import { LoginCta } from "@/components/LoginCta";
import { MobileScaffold } from "@/components/MobileScaffold";
import { MicroCard } from "@/components/MicroCard";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useCreateDeck,
  useDeckCards,
  useDecks,
  useDeleteDeck,
  usePatchDeck,
  useRemoveCardsFromDeck,
} from "@/lib/queries/decks";
import { useMe } from "@/lib/queries/session";

function toErrorMessage(e: unknown): string {
  return e instanceof Error ? e.message : "Erreur";
}

export default function CardsPage() {
  const { data: me, isPending: mePending } = useMe();
  const isLoggedIn = Boolean(me);

  const { data: decks = [], isPending: decksPending, error: decksError } = useDecks(isLoggedIn);

  const [selectedDeckId, setSelectedDeckId] = React.useState<number | null>(null);

  // La sélection suit la liste : deck par défaut au premier chargement, et
  // repli automatique quand le deck sélectionné disparaît (suppression).
  React.useEffect(() => {
    if (!decks.length) {
      setSelectedDeckId(null);
      return;
    }
    setSelectedDeckId((prev) => {
      if (prev != null && decks.some((d) => d.id === prev)) return prev;
      const fallback = decks.find((d) => d.is_default) ?? decks[0];
      return fallback ? fallback.id : null;
    });
  }, [decks]);

  const {
    data: deckCards,
    isPending: cardsPending,
    error: cardsError,
  } = useDeckCards(isLoggedIn ? selectedDeckId : null);

  const items = React.useMemo(() => deckCards?.results ?? [], [deckCards]);

  const createDeckMutation = useCreateDeck();
  const patchDeckMutation = usePatchDeck();
  const deleteDeckMutation = useDeleteDeck();
  const removeCardsMutation = useRemoveCardsFromDeck();

  const [actionError, setActionError] = React.useState<string | null>(null);
  const [newDeckName, setNewDeckName] = React.useState<string>("");
  const [newDeckOpen, setNewDeckOpen] = React.useState(false);

  const [selectMode, setSelectMode] = React.useState(false);
  const [selectedCardIds, setSelectedCardIds] = React.useState<number[]>([]);

  const [renameOpen, setRenameOpen] = React.useState(false);
  const [renameValue, setRenameValue] = React.useState("");
  const [deleteOpen, setDeleteOpen] = React.useState(false);
  const [removeOpen, setRemoveOpen] = React.useState(false);

  const loading =
    mePending || (isLoggedIn && (decksPending || (selectedDeckId != null && cardsPending)));

  const isCreatingDeck = createDeckMutation.isPending;
  const deckActionLoading =
    patchDeckMutation.isPending || deleteDeckMutation.isPending || removeCardsMutation.isPending;

  const error = actionError ?? (decksError || cardsError ? "Erreur lors du chargement." : null);

  const deckSlugs = React.useMemo(() => items.map((i) => i.slug), [items]);

  const selectedDeck = React.useMemo(
    () => (selectedDeckId ? decks.find((d) => d.id === selectedDeckId) ?? null : null),
    [decks, selectedDeckId]
  );

  const selectedCardIdsSet = React.useMemo(() => new Set(selectedCardIds), [selectedCardIds]);

  React.useEffect(() => {
    setSelectedCardIds([]);
    setSelectMode(false);
    setRenameOpen(false);
    setDeleteOpen(false);
    setRemoveOpen(false);
  }, [selectedDeckId]);

  const onCreateDeck = async () => {
    const name = newDeckName.trim();
    if (!name || isCreatingDeck) return;
    setActionError(null);
    try {
      const created = await createDeckMutation.mutateAsync(name);
      setSelectedDeckId(created.id);
      setNewDeckName("");
      setNewDeckOpen(false);
    } catch (e) {
      setActionError(toErrorMessage(e));
    }
  };

  const onRenameSelectedDeck = () => {
    if (!selectedDeck) return;
    setRenameValue(selectedDeck.name);
    setRenameOpen(true);
  };

  const onConfirmRenameSelectedDeck = async () => {
    if (!selectedDeck || deckActionLoading) return;
    const nextName = renameValue.trim();
    if (!nextName) return;

    setActionError(null);
    try {
      await patchDeckMutation.mutateAsync({ deckId: selectedDeck.id, input: { name: nextName } });
      setRenameOpen(false);
    } catch (e) {
      setActionError(toErrorMessage(e));
    }
  };

  const onDeleteSelectedDeck = () => {
    if (!selectedDeck || selectedDeck.is_default) return;
    setDeleteOpen(true);
  };

  const onConfirmDeleteSelectedDeck = async () => {
    if (!selectedDeck || selectedDeck.is_default || deckActionLoading) return;

    setActionError(null);
    try {
      await deleteDeckMutation.mutateAsync(selectedDeck.id);
      // La liste rechargée fera retomber la sélection sur le deck par défaut.
      setSelectedDeckId(null);
      setDeleteOpen(false);
    } catch (e) {
      setActionError(toErrorMessage(e));
    }
  };

  const onToggleSelectedCard = (cardId: number, next: boolean) => {
    setSelectedCardIds((prev) => {
      const has = prev.includes(cardId);
      if (next && !has) return [...prev, cardId];
      if (!next && has) return prev.filter((id) => id !== cardId);
      return prev;
    });
  };

  const onRemoveSelectedCards = () => {
    if (!selectedDeckId || !selectedCardIds.length) return;
    setRemoveOpen(true);
  };

  const onConfirmRemoveSelectedCards = async () => {
    if (!selectedDeckId || !selectedCardIds.length || deckActionLoading) return;

    setActionError(null);
    try {
      await removeCardsMutation.mutateAsync({
        deckId: selectedDeckId,
        cardIds: selectedCardIds,
      });
      setSelectedCardIds([]);
      setRemoveOpen(false);
    } catch (e) {
      setActionError(toErrorMessage(e));
    }
  };

  return (
    <MobileScaffold title="Mes cartes">
      {loading ? (
        <div aria-busy="true" className="space-y-4">
          <span className="sr-only">Chargement…</span>

          <div className="rounded-xl border bg-card p-4">
            <Skeleton className="h-4 w-16" />
            <div className="mt-3 flex flex-wrap gap-2">
              <Skeleton className="h-8 w-20 rounded-md" />
              <Skeleton className="h-8 w-20 rounded-md" />
              <Skeleton className="h-8 w-20 rounded-md" />
            </div>
          </div>

          <div className="space-y-3">
            {Array.from({ length: 2 }).map((_, index) => (
              <div key={index} className="rounded-xl border bg-card p-4">
                <div className="flex items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <Skeleton className="h-4 w-2/3" />
                    <Skeleton className="mt-2 h-3 w-full" />
                    <Skeleton className="mt-1.5 h-3 w-4/5" />
                    <Skeleton className="mt-3 h-5 w-16 rounded-full" />
                  </div>
                  <Skeleton className="size-16 shrink-0 rounded-lg" />
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : !isLoggedIn ? (
        <LoginCta>Connecte-toi pour voir tes cartes sauvegardées.</LoginCta>
      ) : error ? (
        <div role="alert" className="rounded-xl border border-destructive/30 bg-destructive/5 p-4 text-sm text-destructive">{error}</div>
      ) : (
        <div className="space-y-4">
          <div className="rounded-xl border bg-card p-4">
            <div className="text-sm font-semibold">Decks</div>
            <div className="mt-3 flex flex-wrap gap-2">
              {decks.map((d) => (
                <Button
                  key={d.id}
                  type="button"
                  size="sm"
                  variant={selectedDeckId === d.id ? "default" : "outline"}
                  onClick={() => setSelectedDeckId(d.id)}
                >
                  {d.name}{d.source_pack_id ? " (Pack)" : ""} ({d.cards_count})
                </Button>
              ))}
            </div>

            <Separator className="my-4" />

            {newDeckOpen ? (
              <div className="flex gap-2">
                <Input
                  value={newDeckName}
                  onChange={(e) => setNewDeckName(e.target.value)}
                  placeholder="Nouveau deck…"
                  autoFocus
                />
                <Button type="button" onClick={() => void onCreateDeck()} disabled={isCreatingDeck}>
                  Créer
                </Button>
              </div>
            ) : (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setNewDeckOpen(true)}
              >
                <Plus />
                Nouveau deck
              </Button>
            )}
          </div>

          <div className="rounded-xl border bg-card p-4">
            <div className="flex flex-wrap items-center gap-2">
              <div className="text-sm font-semibold flex-1 min-w-0">
                {selectedDeck ? selectedDeck.name : "Deck"}
              </div>

              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => onRenameSelectedDeck()}
                disabled={!selectedDeck || deckActionLoading}
              >
                Renommer
              </Button>

              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => onDeleteSelectedDeck()}
                disabled={!selectedDeck || selectedDeck.is_default || deckActionLoading}
              >
                Supprimer
              </Button>
            </div>

            <Separator className="my-4" />

            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                size="sm"
                variant={selectMode ? "default" : "outline"}
                onClick={() => {
                  setSelectMode((v) => {
                    const next = !v;
                    if (!next) setSelectedCardIds([]);
                    return next;
                  });
                }}
                disabled={!items.length}
              >
                {selectMode ? "Annuler" : "Sélectionner"}
              </Button>

              {selectMode ? (
                <>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setSelectedCardIds((prev) => {
                        if (prev.length === items.length) return [];
                        return items.map((i) => i.id);
                      });
                    }}
                    disabled={!items.length}
                  >
                    Tout
                  </Button>

                  <Button
                    type="button"
                    size="sm"
                    onClick={() => onRemoveSelectedCards()}
                    disabled={!selectedCardIds.length || deckActionLoading}
                  >
                    Retirer ({selectedCardIds.length})
                  </Button>
                </>
              ) : null}
            </div>
          </div>

          <DialogPrimitive.Root open={renameOpen} onOpenChange={setRenameOpen}>
            <DialogPrimitive.Portal>
              <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-foreground/50" />
              <DialogPrimitive.Content className="fixed left-1/2 top-1/2 z-50 w-[calc(100vw-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-xl border bg-background p-4 shadow-lg">
                <DialogPrimitive.Title className="text-base font-semibold">
                  Renommer le deck
                </DialogPrimitive.Title>
                <div className="mt-3 space-y-3">
                  <Input
                    value={renameValue}
                    onChange={(e) => setRenameValue(e.target.value)}
                    placeholder="Nom du deck…"
                    autoFocus
                    onKeyDown={(e) => {
                      if (e.key === "Enter") void onConfirmRenameSelectedDeck();
                    }}
                  />
                  <div className="flex justify-end gap-2">
                    <DialogPrimitive.Close asChild>
                      <Button type="button" variant="outline" disabled={deckActionLoading}>
                        Annuler
                      </Button>
                    </DialogPrimitive.Close>
                    <Button
                      type="button"
                      onClick={() => void onConfirmRenameSelectedDeck()}
                      disabled={deckActionLoading || !renameValue.trim()}
                    >
                      Enregistrer
                    </Button>
                  </div>
                </div>
              </DialogPrimitive.Content>
            </DialogPrimitive.Portal>
          </DialogPrimitive.Root>

          <DialogPrimitive.Root open={deleteOpen} onOpenChange={setDeleteOpen}>
            <DialogPrimitive.Portal>
              <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-foreground/50" />
              <DialogPrimitive.Content className="fixed left-1/2 top-1/2 z-50 w-[calc(100vw-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-xl border bg-background p-4 shadow-lg">
                <DialogPrimitive.Title className="text-base font-semibold">
                  Supprimer le deck
                </DialogPrimitive.Title>
                <div className="mt-2 text-sm text-muted-foreground">
                  {selectedDeck ? `Supprimer le deck "${selectedDeck.name}" ?` : "Supprimer ce deck ?"}
                </div>
                <div className="mt-4 flex justify-end gap-2">
                  <DialogPrimitive.Close asChild>
                    <Button type="button" variant="outline" disabled={deckActionLoading}>
                      Annuler
                    </Button>
                  </DialogPrimitive.Close>
                  <Button
                    type="button"
                    variant="destructive"
                    onClick={() => void onConfirmDeleteSelectedDeck()}
                    disabled={deckActionLoading || !selectedDeck || selectedDeck.is_default}
                  >
                    Supprimer
                  </Button>
                </div>
              </DialogPrimitive.Content>
            </DialogPrimitive.Portal>
          </DialogPrimitive.Root>

          <DialogPrimitive.Root open={removeOpen} onOpenChange={setRemoveOpen}>
            <DialogPrimitive.Portal>
              <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-foreground/50" />
              <DialogPrimitive.Content className="fixed left-1/2 top-1/2 z-50 w-[calc(100vw-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-xl border bg-background p-4 shadow-lg">
                <DialogPrimitive.Title className="text-base font-semibold">
                  Retirer des cartes
                </DialogPrimitive.Title>
                <div className="mt-2 text-sm text-muted-foreground">
                  Retirer {selectedCardIds.length} carte(s) du deck {selectedDeck ? `"${selectedDeck.name}"` : "sélectionné"} ?
                </div>
                <div className="mt-4 flex justify-end gap-2">
                  <DialogPrimitive.Close asChild>
                    <Button type="button" variant="outline" disabled={deckActionLoading}>
                      Annuler
                    </Button>
                  </DialogPrimitive.Close>
                  <Button
                    type="button"
                    onClick={() => void onConfirmRemoveSelectedCards()}
                    disabled={deckActionLoading || !selectedCardIds.length}
                  >
                    Retirer
                  </Button>
                </div>
              </DialogPrimitive.Content>
            </DialogPrimitive.Portal>
          </DialogPrimitive.Root>

          {items.length ? (
            <div className="space-y-3">
              {items.map((item, index) => (
                <MicroCard
                  key={item.id}
                  item={item}
                  deckSlugs={selectMode ? undefined : deckSlugs}
                  deckIndex={selectMode ? undefined : index}
                  selectMode={selectMode}
                  selected={selectedCardIdsSet.has(item.id)}
                  onSelectedChange={(next) => onToggleSelectedCard(item.id, next)}
                />
              ))}
            </div>
          ) : (
            <div className="rounded-xl border bg-card p-4 text-sm text-muted-foreground">
              Aucune carte dans ce deck.
            </div>
          )}
        </div>
      )}
    </MobileScaffold>
  );
}
