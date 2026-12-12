"use client";

import {
  evaluateThumbContrast,
  WCAG_AA_NORMAL_TEXT_RATIO,
  WCAG_NON_TEXT_RATIO,
} from "@/lib/thumbContrast";
import { cn } from "@/lib/utils";

export function ContrastNotice({ bg, accent }: { bg: string; accent: string }) {
  const result = evaluateThumbContrast(bg, accent);

  if (!result) {
    return (
      <div
        className="rounded-md border border-destructive/40 bg-destructive/5 p-2 text-xs text-destructive"
        role="status"
      >
        Contraste impossible à vérifier : saisissez deux couleurs hexadécimales au format #RRGGBB.
      </div>
    );
  }

  return (
    <div
      className={cn(
        "rounded-md border p-2 text-xs",
        result.passes
          ? "border-emerald-600/30 bg-emerald-600/5 text-emerald-800 dark:text-emerald-300"
          : "border-destructive/40 bg-destructive/5 text-destructive"
      )}
      role="status"
    >
      <div className="font-semibold">
        {result.passes ? "Contraste WCAG suffisant" : "Contraste WCAG insuffisant"}
      </div>
      <div>
        Label blanc : {result.labelRatio.toFixed(2)}:1 (minimum {WCAG_AA_NORMAL_TEXT_RATIO}:1) · Icône blanche :{" "}
        {result.iconRatio.toFixed(2)}:1 (minimum {WCAG_NON_TEXT_RATIO}:1).
      </div>
      {!result.passes ? <div className="mt-1">Choisissez un fond plus sombre pour préserver la lisibilité.</div> : null}
    </div>
  );
}
