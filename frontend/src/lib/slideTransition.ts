/**
 * Préférence « transition glisser » du lecteur, stockée côté navigateur.
 *
 * Vit dans `lib/` — comme `theme.ts` et `accentColor.ts` — parce qu'elle est
 * lue par le lecteur mais écrite depuis la page des préférences : aucun des
 * deux écrans ne devrait dépendre de l'implémentation de l'autre.
 */

export const SLIDE_TRANSITION_STORAGE_KEY = "pp_reader_slide_transition";

/** Activée par défaut : seule une valeur explicitement fausse la désactive. */
export function readSlideTransitionPreferenceFromStorage() {
  if (typeof window === "undefined") return true;
  try {
    const v = window.localStorage.getItem(SLIDE_TRANSITION_STORAGE_KEY);
    if (v == null) return true;
    return v === "1" || v === "true";
  } catch {
    // `localStorage` indisponible (navigation privée, politique navigateur) :
    // on retombe sur le défaut, comme pour `theme.ts` et `accentColor.ts`.
    return true;
  }
}

export function writeSlideTransitionPreferenceToStorage(next: boolean) {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(SLIDE_TRANSITION_STORAGE_KEY, next ? "1" : "0");
  } catch {
    // ignore
  }
}
