"use client";

import { ThumbPatternOverlay, type PatternName } from "@/components/thumbPatterns";
import { THUMB_DARKEN_OVERLAY_ALPHA } from "@/lib/thumbContrast";
import { cn } from "@/lib/utils";

export function ThumbPreview({
  bg,
  accent,
  pattern,
  className,
}: {
  bg: string;
  accent: string;
  pattern: PatternName;
  className?: string;
}) {
  return (
    <div className={cn("relative h-16 w-16 shrink-0 overflow-hidden rounded-lg border bg-muted", className)}>
      <svg viewBox="0 0 64 64" className="absolute inset-0 h-full w-full" xmlns="http://www.w3.org/2000/svg">
        <rect x="0" y="0" width="64" height="64" fill={bg} />
        <ThumbPatternOverlay pattern={pattern} accent={accent} />
        <rect x="0" y="0" width="64" height="64" fill="#000" opacity={THUMB_DARKEN_OVERLAY_ALPHA} />
      </svg>
    </div>
  );
}
