# Personnalisation de la couleur d’accent

## Résumé
- L’UI reste noir & blanc par défaut, mais l’utilisateur peut choisir une couleur d’accent appliquée aux boutons et éléments interactifs.
- La préférence est stockée côté client (`localStorage`, clé `pp_accent_color`) et appliquée via les variables CSS shadcn (`--primary`, `--ring`, `--sidebar-primary`, etc.).
- Le texte des boutons s’adapte automatiquement (choix clair/sombre) pour conserver le contraste.

## Parcours utilisateur
1. Ouvrir **Compte → Préférences** (`/account/preferences`).
2. Choisir une couleur via le sélecteur ou saisir un hex `#RRGGBB`.
3. L’aperçu met à jour immédiatement les boutons (persiste après reload).
4. Bouton **Réinitialiser** : supprime la préférence et revient au thème par défaut (noir/gris).

## Comportement technique
- Lecture/écriture de la préférence : `src/lib/accentColor.ts` (fonctions `getStoredAccentColor`, `setStoredAccentColor`, `clearStoredAccentColor`, `applyAccentColorToDocument`).
- Application globale : `AccentColorProvider` (`src/components/AccentColorProvider.tsx`) monté dans `src/app/layout.tsx`.
- La valeur est appliquée avant le premier rendu par un script inline du `<head>` (sérialisé depuis `accentColor.ts`), puis confirmée à l’hydratation : pas de flash.
- Le foreground (`--primary-foreground`) et les variantes texte (`--primary-text-light/dark`, utilisées via `text-primary-text`) sont calculés automatiquement pour préserver le contraste, dans les deux modes clair et sombre.

## Synchronisation serveur
- Connecté, la préférence du compte (`accent_color` sur l’utilisateur, via `GET/PATCH /api/v1/auth/preferences/`) fait foi et se propage à tous les appareils.
- `null` côté serveur = jamais définie : la couleur locale de l’appareil est migrée vers le compte, une seule fois.
- Chaîne vide = réinitialisation explicite : elle s’efface partout. C’est ce qui distingue un reset d’un compte vierge.
- `localStorage` reste la source pour les visiteurs anonymes et pour l’affichage avant hydratation.
- Écriture debouncée (600 ms) depuis les préférences : le sélecteur de couleur émet en continu pendant le glisser ; seules les valeurs valides partent, l’effacement passe par le bouton Réinitialiser.

## Points à connaître
- Accessibilité : overlays utilisent `bg-foreground/50` au lieu de `bg-black/50` pour rester cohérents en clair/sombre.
- Pour rétablir la palette par défaut en code : appeler `applyAccentColorToDocument(null)` et `clearStoredAccentColor()`.

## Tests rapides
- Changer la couleur puis recharger la page : la couleur reste appliquée.
- Tester une couleur claire (ex. `#f5b700`) et une très sombre (ex. `#0a0a0a`) : le texte du bouton reste lisible.
- Utiliser « Réinitialiser » : retour au thème noir & blanc.
