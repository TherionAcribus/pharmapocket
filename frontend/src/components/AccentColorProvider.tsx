"use client";

import * as React from "react";

import {
  ACCENT_COLOR_STORAGE_KEY,
  applyAccentColorToDocument,
  clearStoredAccentColor,
  getStoredAccentColor,
  normalizeHexColor,
  setStoredAccentColor,
} from "@/lib/accentColor";
import { useMe, usePatchPreferences, usePreferences } from "@/lib/queries/session";

/**
 * Applique la couleur d'accent et la synchronise avec le compte.
 *
 * `localStorage` reste la source lue avant l'hydratation (script inline du
 * `<head>`, voir `layout.tsx`) et la seule pour un visiteur anonyme. Connecté,
 * c'est la préférence du compte qui fait foi, avec trois cas distincts :
 *
 * - `null` côté serveur = jamais définie : la couleur locale de l'appareil est
 *   migrée vers le compte (une seule fois, sinon un reset sur un autre
 *   appareil ressusciterait la couleur à chaque connexion) ;
 * - `""` côté serveur = réinitialisation explicite : la couleur locale est
 *   effacée, donc le reset se propage à tous les appareils ;
 * - une couleur côté serveur : elle remplace la locale.
 */
export function AccentColorProvider({ children }: { children: React.ReactNode }) {
  const { data: me } = useMe();
  const isLoggedIn = Boolean(me);
  const { data: preferences } = usePreferences(isLoggedIn);
  const { mutate: patchPreferences } = usePatchPreferences();
  const migrationPushedRef = React.useRef(false);

  React.useEffect(() => {
    applyAccentColorToDocument(getStoredAccentColor());

    const onStorage = (e: StorageEvent) => {
      if (e.key !== ACCENT_COLOR_STORAGE_KEY) return;
      applyAccentColorToDocument(getStoredAccentColor());
    };

    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener("storage", onStorage);
    };
  }, []);

  React.useEffect(() => {
    if (!isLoggedIn || !preferences) return;
    const serverValue = preferences.accent_color;
    const local = getStoredAccentColor();

    if (serverValue == null) {
      if (local && !migrationPushedRef.current) {
        migrationPushedRef.current = true;
        patchPreferences({ accent_color: local });
      }
      return;
    }

    if (serverValue === "") {
      if (local) {
        clearStoredAccentColor();
        applyAccentColorToDocument(null);
      }
      return;
    }

    const server = normalizeHexColor(serverValue);
    if (server && server !== local) {
      setStoredAccentColor(server);
      applyAccentColorToDocument(server);
    }
    // Les mutations passent par react-query : la réponse réécrit le cache et
    // fait rejaillir cet effet, qui devient alors un no-op — pas de boucle.
  }, [isLoggedIn, preferences, patchPreferences]);

  return <>{children}</>;
}
