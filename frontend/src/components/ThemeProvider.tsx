"use client";

import * as React from "react";

import { applyThemeToDocument, getStoredTheme, THEME_STORAGE_KEY } from "@/lib/theme";

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  React.useEffect(() => {
    applyThemeToDocument(getStoredTheme() ?? "system");

    const onStorage = (e: StorageEvent) => {
      if (e.key !== THEME_STORAGE_KEY) return;
      applyThemeToDocument(getStoredTheme() ?? "system");
    };

    // En mode « système » (clé absente), le thème suit l'OS : il faut réagir
    // à ses changements sans que l'utilisateur ait à recharger.
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const onMediaChange = () => {
      if (getStoredTheme() != null) return;
      applyThemeToDocument("system");
    };

    window.addEventListener("storage", onStorage);
    media.addEventListener("change", onMediaChange);
    return () => {
      window.removeEventListener("storage", onStorage);
      media.removeEventListener("change", onMediaChange);
    };
  }, []);

  return <>{children}</>;
}
