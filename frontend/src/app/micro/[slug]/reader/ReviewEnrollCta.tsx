"use client";

import * as React from "react";
import { Clock as ClockIcon } from "lucide-react";

import { Button } from "@/components/ui/button";

type ReviewEnrollCtaProps = {
  adding: boolean;
  onAdd: () => void;
};

/**
 * Pont lecture → révision, proposé au moment où la fiche vient d'être lue.
 *
 * Sauvegarder une fiche l'inscrit en révision (deck par défaut), mais rien ne
 * le dit ni ne le propose au moment où l'intention de retenir est maximale :
 * la fin de lecture. Cette bannière comble le trou — un tap et la fiche entre
 * dans la file, sans passer par l'étoile dont le rôle n'est pas explicite.
 *
 * Elle ne s'affiche que si la fiche n'est dans aucun deck (sinon elle y est
 * déjà, donc déjà en révision) et disparaît dès l'ajout confirmé.
 */
export function ReviewEnrollCta({ adding, onAdd }: ReviewEnrollCtaProps) {
  return (
    <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-2xl border border-dashed bg-card/60 px-4 py-3">
      <ClockIcon className="size-4 shrink-0 text-muted-foreground" />
      <p className="min-w-0 flex-1 text-sm text-muted-foreground">
        Fiche terminée — la retrouver dans tes cartes à revoir pour t’en souvenir ?
      </p>
      <Button type="button" size="sm" variant="secondary" disabled={adding} onClick={onAdd}>
        Ajouter à mes révisions
      </Button>
    </div>
  );
}
