"use client";

import { PATTERN_OPTIONS, type PatternName } from "@/components/thumbPatterns";

import { ThumbPreview } from "./ThumbPreview";

export const PATTERN_LABELS: Record<PatternName, string> = {
  waves: "Vagues",
  chevrons: "Chevrons",
  dots: "Points",
  vlines: "Lignes verticales",
  diagonals: "Diagonales",
  grid: "Grille",
  crosshatch: "Hachures croisées",
  rings: "Anneaux",
  pluses: "Croix",
  triangles: "Triangles",
};

export function PatternPicker({
  name,
  value,
  bg,
  accent,
  disabled,
  onChange,
}: {
  name: string;
  value: PatternName;
  bg: string;
  accent: string;
  disabled?: boolean;
  onChange: (pattern: PatternName) => void;
}) {
  return (
    <fieldset className="rounded-lg border bg-background p-3" disabled={disabled}>
      <legend className="px-1 text-xs font-semibold text-muted-foreground">Motif</legend>
      <div className="grid grid-cols-5 gap-2 sm:grid-cols-10">
        {PATTERN_OPTIONS.map((pattern) => {
          const label = PATTERN_LABELS[pattern];
          return (
            <label key={pattern} className="cursor-pointer" title={label}>
              <input
                type="radio"
                name={name}
                value={pattern}
                checked={value === pattern}
                onChange={() => onChange(pattern)}
                className="peer sr-only"
              />
              <span className="block rounded-lg p-1 transition hover:bg-accent peer-checked:bg-primary/10 peer-checked:ring-2 peer-checked:ring-primary peer-focus-visible:ring-2 peer-focus-visible:ring-ring peer-disabled:cursor-not-allowed peer-disabled:opacity-60">
                <ThumbPreview
                  bg={bg}
                  accent={accent}
                  pattern={pattern}
                  className="h-11 w-full rounded-md sm:h-12"
                />
                <span className="sr-only">{label}</span>
              </span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
