"use client";

import { Check as CheckIcon } from "lucide-react";

import { MobileScaffold } from "@/components/MobileScaffold";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  applyAccentColorToDocument,
  clearStoredAccentColor,
  getStoredAccentColor,
  normalizeHexColor,
  pickReadableForeground,
  setStoredAccentColor,
} from "@/lib/accentColor";
import type { LandingRedirectTarget, UserPreferences } from "@/lib/api/auth";
import { applyThemeToDocument, getStoredTheme, setStoredTheme, type ThemeMode } from "@/lib/theme";
import { cn } from "@/lib/utils";
import { useMe, usePatchPreferences, usePreferences } from "@/lib/queries/session";
import * as React from "react";

const SLIDE_TRANSITION_STORAGE_KEY = "pp_reader_slide_transition";

const ACCENT_COLOR_PRESETS = [
  { id: "vert", label: "Vert", hex: "#008247" },
  { id: "bleu", label: "Bleu", hex: "#006fd6" },
  { id: "violet", label: "Violet", hex: "#7c3aed" },
  { id: "rose", label: "Rose", hex: "#be185d" },
  { id: "orange", label: "Orange", hex: "#c2410c" },
  { id: "sarcelle", label: "Sarcelle", hex: "#0f766e" },
] as const;

function readSlideTransitionPreferenceFromStorage() {
  if (typeof window === "undefined") return true;
  try {
    const v = window.localStorage.getItem(SLIDE_TRANSITION_STORAGE_KEY);
    if (v == null) return true;
    return v === "1" || v === "true";
  } catch {
    return true;
  }
}

function writeSlideTransitionPreferenceToStorage(next: boolean) {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(SLIDE_TRANSITION_STORAGE_KEY, next ? "1" : "0");
  } catch {
    // ignore
  }
}

export default function PreferencesPage() {
  const [hex, setHex] = React.useState(() => getStoredAccentColor() ?? "");
  const [themeMode, setThemeMode] = React.useState<ThemeMode>(() => getStoredTheme() ?? "system");
  const { data: me } = useMe();
  const isLoggedIn = Boolean(me);
  const [slideTransitionEnabled, setSlideTransitionEnabled] = React.useState<boolean>(() =>
    readSlideTransitionPreferenceFromStorage()
  );

  const {
    data: preferences,
    isPending: preferencesPending,
    isError: preferencesLoadError,
    refetch: refetchPreferences,
  } = usePreferences(isLoggedIn);
  const patchPreferencesMutation = usePatchPreferences();
  const { mutate: patchPreferences } = patchPreferencesMutation;

  const landingRedirectEnabled = Boolean(preferences?.landing_redirect_enabled);
  const landingRedirectTarget: LandingRedirectTarget = preferences?.landing_redirect_target ?? "start";
  const preferencesLoading = isLoggedIn && preferencesPending;
  const preferencesSaving = patchPreferencesMutation.isPending;
  const preferencesSaveError = patchPreferencesMutation.isError;

  const onSetHex = (next: string) => {
    setHex(next);
    setStoredAccentColor(next);
    applyAccentColorToDocument(next);
  };

  const onReset = () => {
    setHex("");
    clearStoredAccentColor();
    applyAccentColorToDocument(null);
    // Chaîne vide = réinitialisation explicite : elle s'effacera sur les
    // autres appareils à leur prochaine connexion (voir AccentColorProvider).
    if (isLoggedIn) patchPreferences({ accent_color: "" });
  };

  React.useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key !== SLIDE_TRANSITION_STORAGE_KEY) return;
      setSlideTransitionEnabled(readSlideTransitionPreferenceFromStorage());
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  React.useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key !== "pp_theme") return;
      setThemeMode(getStoredTheme() ?? "system");
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  // La première réponse du serveur peut corriger la couleur locale (voir
  // `AccentColorProvider`) : le champ suit alors la valeur effective. Une
  // seule fois — ensuite le champ appartient à la saisie de l'utilisateur.
  const accentServerSyncDoneRef = React.useRef(false);
  React.useEffect(() => {
    if (!isLoggedIn || !preferences || accentServerSyncDoneRef.current) return;
    accentServerSyncDoneRef.current = true;
    if (preferences.accent_color != null) {
      setHex(normalizeHexColor(preferences.accent_color) ?? "");
    }
  }, [isLoggedIn, preferences]);

  // Synchronisation serveur de la couleur, debouncée : le sélecteur de couleur
  // émet en continu pendant le glisser. Seules les valeurs complètes et
  // valides partent — une frappe intermédiaire (« #f ») ne doit rien écrire,
  // et l'effacement passe par le bouton Réinitialiser. La comparaison avec la
  // valeur du compte évite les aller-retours redondants : la réponse du PATCH
  // réécrit le cache et clôt la séquence.
  React.useEffect(() => {
    if (!isLoggedIn || !preferences) return;
    const normalized = normalizeHexColor(hex);
    if (!normalized) return;
    const server = preferences.accent_color ? normalizeHexColor(preferences.accent_color) : null;
    if (normalized === server) return;
    const timeout = window.setTimeout(() => {
      patchPreferences({ accent_color: normalized });
    }, 600);
    return () => window.clearTimeout(timeout);
  }, [hex, isLoggedIn, preferences, patchPreferences]);

  const onSetThemeMode = (mode: ThemeMode) => {
    setThemeMode(mode);
    setStoredTheme(mode);
    applyThemeToDocument(mode);
  };

  const onSetSlideTransitionEnabled = (next: boolean) => {
    setSlideTransitionEnabled(next);
    writeSlideTransitionPreferenceToStorage(next);
  };

  const saveLandingRedirect = (input: Partial<{ enabled: boolean; target: LandingRedirectTarget }>) => {
    if (!isLoggedIn || preferencesLoading || preferencesSaving) return;
    // PATCH partiel : seul le champ modifié part. Compléter avec la valeur
    // courante — lue dans des préférences pas encore chargées, donc repliée
    // sur les défauts — écrasait l'autre réglage : cocher la case pendant le
    // chargement renvoyait la cible à « start ».
    // La réponse de l'API réécrit le cache : pas d'état local à resynchroniser.
    const patch: Partial<UserPreferences> = {};
    if (typeof input.enabled === "boolean") patch.landing_redirect_enabled = input.enabled;
    if (input.target) patch.landing_redirect_target = input.target;
    if (!Object.keys(patch).length) return;
    patchPreferencesMutation.mutate(patch);
  };

  const newCardsPerDay = preferences?.srs_new_cards_per_day ?? 10;
  const saveNewCardsPerDay = (value: number) => {
    if (!isLoggedIn || preferencesLoading || preferencesSaving) return;
    patchPreferencesMutation.mutate({ srs_new_cards_per_day: value });
  };

  const doseCardsPerDay = preferences?.dose_cards_per_day ?? 5;
  const saveDoseCardsPerDay = (value: number) => {
    if (!isLoggedIn || preferencesLoading || preferencesSaving) return;
    patchPreferencesMutation.mutate({ dose_cards_per_day: value });
  };

  // Valeurs proposées, auxquelles on joint la valeur courante si elle a été
  // fixée autrement (la liste reste alors fidèle au réglage en place).
  const newCardsPresets = [...new Set([5, 10, 20, 50, newCardsPerDay])].sort((a, b) => a - b);
  const dosePresets = [...new Set([3, 5, 10, 20, doseCardsPerDay])].sort((a, b) => a - b);

  return (
    <MobileScaffold title="Préférences">
      <div className="space-y-3">
        {isLoggedIn && preferencesLoadError ? (
          <div
            role="alert"
            className="flex items-center justify-between gap-3 rounded-xl border border-destructive/30 bg-destructive/5 p-4 text-sm text-destructive"
          >
            <span>Impossible de charger tes préférences.</span>
            <Button type="button" variant="outline" size="sm" onClick={() => refetchPreferences()}>
              Réessayer
            </Button>
          </div>
        ) : null}

        {isLoggedIn && preferencesSaveError ? (
          <div
            role="alert"
            className="rounded-xl border border-destructive/30 bg-destructive/5 p-4 text-sm text-destructive"
          >
            L’enregistrement a échoué. Vérifie ta connexion, puis réessaie.
          </div>
        ) : null}

        <div className="rounded-xl border bg-card p-4">
          <div className="text-sm font-medium">Thème</div>
          <div className="mt-1 text-sm text-muted-foreground">
            Clair, sombre, ou aligné sur ton appareil.
          </div>

          <div className="mt-4 flex gap-2">
            {(
              [
                ["system", "Système"],
                ["light", "Clair"],
                ["dark", "Sombre"],
              ] as const
            ).map(([mode, label]) => (
              <Button
                key={mode}
                type="button"
                variant={themeMode === mode ? "default" : "outline"}
                onClick={() => onSetThemeMode(mode)}
              >
                {label}
              </Button>
            ))}
          </div>
        </div>

        <div className="rounded-xl border bg-card p-4">
          <div className="text-sm font-medium">Couleur d’accent</div>
          <div className="mt-1 text-sm text-muted-foreground">
            Appliquée aux boutons et éléments d’interface (pas aux textes).
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-2">
            {ACCENT_COLOR_PRESETS.map((preset) => {
              const selected = hex === preset.hex;
              return (
                <button
                  key={preset.id}
                  type="button"
                  aria-label={`${preset.label} — Couleur d’accent`}
                  aria-pressed={selected}
                  className="flex size-9 shrink-0 items-center justify-center rounded-full border transition-transform hover:scale-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                  style={{
                    backgroundColor: preset.hex,
                    color: pickReadableForeground(preset.hex),
                  }}
                  onClick={() => onSetHex(preset.hex)}
                >
                  {selected ? <CheckIcon className="size-4" aria-hidden="true" /> : null}
                </button>
              );
            })}

            <Button type="button" variant="outline" size="sm" onClick={onReset}>
              Par défaut
            </Button>
          </div>
        </div>

        <div className="rounded-xl border bg-card p-4">
          <div className="text-sm font-medium">Aperçu</div>
          <div className="mt-3 flex gap-2">
            <Button type="button">Bouton</Button>
            <Button type="button" variant="outline">
              Outline
            </Button>
          </div>
        </div>

        {isLoggedIn ? (
          <div className="rounded-xl border bg-card p-4">
            <div className="text-sm font-medium">Lecture</div>
            <div className="mt-1 text-sm text-muted-foreground">
              Animation lors du passage à la carte suivante / précédente.
            </div>

            {/* Le `<label>` renvoie le clic vers la case : une seule cible
                interactive, annoncée une seule fois par les lecteurs d'écran —
                l'ancienne structure imbriquait deux `<button>`. */}
            <label
              htmlFor="slide-transition-enabled"
              className="mt-4 flex w-full cursor-pointer items-center gap-3 rounded-lg border bg-background px-3 py-3 text-left"
            >
              <Checkbox
                id="slide-transition-enabled"
                checked={slideTransitionEnabled}
                onCheckedChange={(v) => onSetSlideTransitionEnabled(Boolean(v))}
              />
              <div className="min-w-0 flex-1">
                <div className="text-sm font-medium">Transition “glisser” entre les cartes</div>
                <div className="mt-0.5 text-xs text-muted-foreground">Activée par défaut</div>
              </div>
            </label>
          </div>
        ) : null}

        {isLoggedIn ? (
          <div className="rounded-xl border bg-card p-4">
            <div className="text-sm font-medium">Révision</div>
            <div className="mt-1 text-sm text-muted-foreground">
              Nouvelles cartes introduites par jour dans tes révisions. Les cartes déjà
              introduites reviennent à leur échéance, sans plafond.
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              {newCardsPresets.map((value) => (
                <Button
                  key={value}
                  type="button"
                  variant={newCardsPerDay === value ? "default" : "outline"}
                  disabled={preferencesLoading || preferencesSaving}
                  onClick={() => saveNewCardsPerDay(value)}
                >
                  {value}
                </Button>
              ))}
            </div>
          </div>
        ) : null}

        {isLoggedIn ? (
          <div className="rounded-xl border bg-card p-4">
            <div className="text-sm font-medium">Dose du jour</div>
            <div className="mt-1 text-sm text-muted-foreground">
              Nombre de cartes à lire chaque jour. Toute lecture compte, où qu’elle ait
              lieu ; relire la même carte ne la fait pas avancer deux fois.
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              {dosePresets.map((value) => (
                <Button
                  key={value}
                  type="button"
                  variant={doseCardsPerDay === value ? "default" : "outline"}
                  disabled={preferencesLoading || preferencesSaving}
                  onClick={() => saveDoseCardsPerDay(value)}
                >
                  {value}
                </Button>
              ))}
            </div>
          </div>
        ) : null}

        {isLoggedIn ? (
          <div className="rounded-xl border bg-card p-4">
            <div className="text-sm font-medium">Accueil</div>
            <div className="mt-1 text-sm text-muted-foreground">
              Redirection automatique après la landing page.
            </div>

            <label
              htmlFor="landing-redirect-enabled"
              className={cn(
                "mt-4 flex w-full items-center gap-3 rounded-lg border bg-background px-3 py-3 text-left",
                preferencesLoading || preferencesSaving ? "opacity-60" : "cursor-pointer"
              )}
            >
              <Checkbox
                id="landing-redirect-enabled"
                checked={landingRedirectEnabled}
                disabled={preferencesLoading || preferencesSaving}
                onCheckedChange={(v) => saveLandingRedirect({ enabled: Boolean(v) })}
              />
              <div className="min-w-0 flex-1">
                <div className="text-sm font-medium">Activer la redirection</div>
                <div className="mt-0.5 text-xs text-muted-foreground">
                  {preferencesLoading ? "Chargement…" : "Choisis ta page d’arrivée"}
                </div>
              </div>
            </label>

            <div className="mt-3 grid grid-cols-2 gap-2">
              {(
                [
                  ["start", "Commencer"],
                  ["discover", "Dose du jour"],
                  ["cards", "Mes cartes"],
                  ["review", "Révision"],
                ] as const
              ).map(([key, label]) => (
                <Button
                  key={key}
                  type="button"
                  variant={landingRedirectTarget === key ? "default" : "outline"}
                  disabled={!landingRedirectEnabled || preferencesLoading || preferencesSaving}
                  onClick={() => saveLandingRedirect({ target: key })}
                >
                  {label}
                </Button>
              ))}
            </div>
          </div>
        ) : null}
      </div>
    </MobileScaffold>
  );
}
