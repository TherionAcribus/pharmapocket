import { contrastRatio, parseHexColor, type Rgb } from "./colorMath.ts";

export const THUMB_PATTERN_OPACITY = 0.1;
export const THUMB_DARKEN_OVERLAY_ALPHA = 0.06;
export const THUMB_ICON_FOREGROUND_ALPHA = 0.92;
export const THUMB_LABEL_FOREGROUND_ALPHA = 0.96;

export const WCAG_AA_NORMAL_TEXT_RATIO = 4.5;
export const WCAG_NON_TEXT_RATIO = 3;

export type ThumbContrastResult = {
  iconRatio: number;
  labelRatio: number;
  passes: boolean;
};

const BLACK: Rgb = [0, 0, 0];
const WHITE: Rgb = [255, 255, 255];

function composite(foreground: Rgb, background: Rgb, alpha: number): Rgb {
  return [
    foreground[0] * alpha + background[0] * (1 - alpha),
    foreground[1] * alpha + background[1] * (1 - alpha),
    foreground[2] * alpha + background[2] * (1 - alpha),
  ];
}

/**
 * Calcule le pire contraste réellement rendu, sur le fond uni comme sous un
 * trait du motif. Le voile noir du SVG et les deux opacités de blanc sont
 * rejoués dans le même ordre que dans `GeneratedThumb`.
 */
export function evaluateThumbContrast(bg: string, accent: string): ThumbContrastResult | null {
  const background = parseHexColor(bg);
  const patternColor = parseHexColor(accent);
  if (!background || !patternColor) return null;

  const backgrounds: Rgb[] = [
    background,
    composite(patternColor, background, THUMB_PATTERN_OPACITY),
  ];

  let iconRatio = Number.POSITIVE_INFINITY;
  let labelRatio = Number.POSITIVE_INFINITY;

  for (const candidate of backgrounds) {
    const renderedBackground = composite(BLACK, candidate, THUMB_DARKEN_OVERLAY_ALPHA);
    const renderedIcon = composite(WHITE, renderedBackground, THUMB_ICON_FOREGROUND_ALPHA);
    const renderedLabel = composite(WHITE, renderedBackground, THUMB_LABEL_FOREGROUND_ALPHA);
    iconRatio = Math.min(iconRatio, contrastRatio(renderedIcon, renderedBackground));
    labelRatio = Math.min(labelRatio, contrastRatio(renderedLabel, renderedBackground));
  }

  return {
    iconRatio,
    labelRatio,
    passes: iconRatio >= WCAG_NON_TEXT_RATIO && labelRatio >= WCAG_AA_NORMAL_TEXT_RATIO,
  };
}
