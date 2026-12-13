# SRS (révision espacée) – doc technique

## Entrée des cartes en révision

Une carte entre en révision dès qu'elle appartient à **au moins un deck de
l'utilisateur** (le scope par défaut `all_decks` couvre tous les decks, dont le
deck par défaut). Deux chemins d'entrée, aucun automatique :

- l'étoile « sauvegarder » (ou le double-tap) ajoute au **deck par défaut** ;
- le sélecteur de decks (icône dossier / appui long sur l'étoile) permet tout
  rangement explicite, y compris la copie d'un pack officiel entier.

Le pont lecture → révision est matérialisé par une **bannière en fin de
lecture** (`ReviewEnrollCta` dans le lecteur) : quand une fiche est marquée
lue et n'appartient à aucun deck, elle propose « Ajouter à mes révisions » —
un tap déclenche la même sauvegarde que l'étoile. Choix produit : pas d'ajout
automatique à la lecture, car feuilleter `/discover` par curiosité ne vaut pas
intention de mémoriser, et chaque lecture créerait une dette de révision.

Sens inverse — révision d'une carte jamais lue : **accepté et voulu**. Les
packs existent pour être copiés puis étudiés ; la micro-carte étant elle-même
le contenu, la première revue d'une carte non lue est une première lecture
valide, et l'échelle Leitner démarre au niveau 1 quoi qu'il arrive. Filtrer
les non-lues viderait la file après chaque copie de pack.

## Objectif
Mettre en place un système de **révision espacée (SRS)** pour les cartes (micro-articles), avec un MVP basé sur **Leitner**.

Contraintes produit/tech :
- Simple et maintenable.
- Algorithme facilement remplaçable (ex : SM-2 type Anki) sans refondre tout le backend.
- Fonctionne par utilisateur.
- Permet de réviser :
  - un deck,
  - plusieurs decks,
  - tous les decks,
  - toutes les cartes de l’app.

---

## Vue d’ensemble de l’architecture

### Backend
Le backend implémente :
- Un **modèle de persistance** pour stocker l’état SRS d’une carte pour un utilisateur.
- Une **couche d’algorithme** (module Python) responsable de calculer le prochain état après une revue.
- Deux endpoints DRF :
  - `srs/next` : choisir la prochaine carte à présenter,
  - `srs/review` : soumettre la note de l’utilisateur et mettre à jour l’état.

### Frontend
Le frontend consomme l’API via :
- `fetchSrsNext()` pour obtenir la carte suivante.
- `postSrsReview()` pour soumettre la note (know/medium/again).

---

## Modèle de données

### `learning.models.CardSRSState`
**Rôle** : stocker l’état SRS d’une carte **par utilisateur**.

Champs (principaux) :
- `user` : FK vers `AUTH_USER_MODEL`.
- `microarticle` : FK vers `content.models.MicroArticlePage`.
- `srs_level` : entier 1..8 (niveau Leitner).
- `due_at` : date/heure à laquelle la carte redevient « due ».
- `last_reviewed_at` : dernière date de revue (nullable).
- `reviews_count` : nombre de revues effectuées.
- `last_rating` : dernière note (`know|medium|again`).
- `created_at`, `updated_at` : timestamps.

Contraintes & indexes :
- **Unicité** : `(user, microarticle)`.
- Indexes :
  - `(user, due_at)` pour requêter rapidement les cartes dues d’un utilisateur.
  - `(microarticle)`.

Migration : `backend/learning/migrations/0002_cardsrsstate.py`.

---

## Notion de « carte due »

Une carte est considérée **due** si :
- elle a un `CardSRSState` et `due_at <= now`.

Cas important (MVP) : **carte jamais vue**
- Une carte **sans** `CardSRSState` est considérée **due immédiatement**.
- Elle est traitée comme si elle était au niveau **1**.

Cela permet de démarrer une session SRS sans pré-initialisation.

---

## API (backend)

### 1) Récupérer la prochaine carte

Endpoint :
- `GET /api/v1/learning/srs/next/`

Paramètres :
- `scope` (obligatoire) :
  - `deck` : révision sur un deck donné
  - `decks` : révision sur une liste de decks
  - `all_decks` : tous les decks de l’utilisateur
  - `all_cards` : toutes les cartes de l’app (MVP)
- `deck_id` : requis si `scope=deck`.
- `deck_ids` : CSV d’ids requis si `scope=decks`.
- `only_due` :
  - `true` (défaut) : ne renvoyer que des cartes dues (ou jamais vues)
  - `false` : autoriser aussi des cartes non dues (utile pour « faire du volume »)

Réponse (shape) :
- `card`: objet carte ou `null` si rien à proposer.
- `srs`: état SRS correspondant ou `null`.

Comportement :
- Si `only_due=true` et qu’il n’existe aucune carte due : `card=null`.
- Les cartes jamais vues (pas de `CardSRSState`) sont proposées comme **niveau 1**.

Ordre de service :
1. les cartes échues d’abord, de la plus en retard à la moins en retard ;
2. puis les cartes jamais vues, **dans un ordre aléatoire** — pas par id
   croissant : les cartes d’un même sujet sont créées en bloc (récap puis
   détails, ids consécutifs) et s’enchaînaient, chacune soufflant la réponse
   de la suivante. Le hasard brise ces chaînes et entrelace les sujets ;
3. en mode « tout » (`only_due=false`), les cartes à échéance future enfin,
   de la plus proche à la plus lointaine.

Implémentation : `backend/learning/views.py` (`SRSNextView`).

### 2) Soumettre une revue

Endpoint :
- `POST /api/v1/learning/srs/review/`

Payload JSON :
- `card_id` : id de `MicroArticlePage`
- `rating` :
  - `know`
  - `medium`
  - `again`
- `device_id` (optionnel) : identifiant stable de l'appareil, conservé dans
  le journal

Réponse :
- même shape que `srs/next` (retourne la carte revue + état mis à jour).

Effet de bord : chaque revue est **journalisée** dans `LearningEvent`
(type `srs_reviewed`), dans la même transaction que la mise à jour de l'état.
Le payload retient note, niveaux et échéances avant/après, plus deux drapeaux
qui distinguent les revues ne testant pas la mémoire après un vrai intervalle :
`introduction` (première revue de la carte) et `early` (revue avant échéance).
C'est la seule trace détaillée — `CardSRSState` ne garde que la dernière
note — et la matière première pour mesurer la rétention ou changer
d'algorithme. Aucune lecture n'existe encore : l'exploitation (statistiques,
badges) reste à construire.

Implémentation : `backend/learning/views.py` (`SRSReviewView`).

---

## Algorithme Leitner (MVP)

### Principes
Leitner utilise des « boîtes » (niveaux) :
- Niveau 1 → très fréquent
- Niveau 5 → espacé

Le principe MVP :
- Une carte a un `level` (1..8)
- Après une revue, on calcule un `next_level` selon la note
- On calcule une prochaine date `due_at` = dans `interval(next_level)` jours,
  **à 4 h du matin heure de Paris** (et non à l'heure exacte de la revue —
  sinon une carte revue à 22 h n'est due qu'à 22 h le jour voulu, le compteur
  du matin la rate et les sessions dérivent vers le soir ; comme chez Anki,
  « à revoir dans 1 jour » veut dire « demain »).
  Référence : `SRS_DUE_HOUR_LOCAL` et `_due_at_after` dans `backend/learning/srs.py`.
  Les échéances écrites avant cette règle restent à l'heure près jusqu'à leur
  prochaine revue — elles se resynchronisent d'elles-mêmes, pas de migration.

### Intervalles
Dans ce repo (MVP), les intervalles sont **fixes** par niveau :
- L1 : 1 jour
- L2 : 3 jours
- L3 : 7 jours
- L4 : 14 jours
- L5 : 30 jours
- L6 : 60 jours
- L7 : 120 jours
- L8 : 240 jours (plafond)

L'échelle double à peu près à chaque palier (×2 à ×2,3). Sans les paliers 6
à 8, une carte acquise revenait tous les 30 jours indéfiniment — des révisions
inutiles qui découragent. Au-delà de 240 jours (~8 mois, l'horizon d'un
semestre), un palier supplémentaire ne changerait rien : l'oubli même rare
fera redescendre la carte. Choix non retenu : la croissance multiplicative
sans plafond de niveau, qui exige de stocker l'intervalle par carte et de
redéfinir la sanction « again » — complexité sans gain à cette échelle.

Référence code : `backend/learning/srs.py` (`LEITNER_INTERVAL_DAYS_BY_LEVEL`,
`SRS_MAX_LEVEL`).

### Règles de transition
Notes (rating) :
- `know` : la carte monte d’un niveau (+1), max 8
- `medium` : la carte reste au même niveau
- `again` : la carte descend de **deux** niveaux (-2), min 1 — un oubli signe
  une mémoire défaillante ; avec -1, une carte niveau 5 ratée ne reviendrait
  que dans 14 jours, bien trop tard. Le rejeu en fin de session offre déjà la
  ré-exposition immédiate.

### Fonction de calcul
Fichier : `backend/learning/srs.py`
- `next_leitner_state(level, rating, now=None) -> SRSUpdate`
- Retourne :
  - `level` : niveau suivant
  - `due_at` : prochaine échéance

Détails :
- Le niveau courant est clampé dans `[1,5]` avant calcul.
- Le `due_at` est calculé à partir de `timezone.now()` si `now` n’est pas fourni.

### Revues en avance (`next_review_state`)

`SRSReviewView` n’appelle pas `next_leitner_state` directement mais
`next_review_state(level, rating, due_at, now=None)`, qui applique la règle
suivante quand la carte est revue **avant** son échéance (`due_at > now`) :

- **Pas de promotion** : le niveau ne peut pas monter — la mémoire n’a pas
  été testée après un vrai intervalle. Sans cela, le mode « Tout » (`only_due=false`)
  permettrait de promener tout un deck au niveau maximal en une seule séance.
- **Pas de report d’échéance** : la nouvelle échéance ne peut pas être plus
  tardive que l’échéance initialement prévue.
- **Un échec reste sanctionné** : `again` fait descendre la carte et recalcule
  une échéance plus proche, même en avance.

Conséquences :
- La première revue d’une carte n’est jamais « en avance » (l’état est créé
  avec `due_at = now`) et compte donc pleinement.
- En mode « Tout », une revue réussie en avance ne change rien à la planification
  (seuls `reviews_count`, `last_reviewed_at` et `last_rating` sont mis à jour).
  Côté client, les cartes déjà notées sont exclues de la file pour le reste de
  la session, sinon le serveur les resservirait en boucle.

Côté client toujours : le rejeu en session d’une carte notée « À revoir »
n’est **pas** reposté au serveur (l’échec initial y est déjà enregistré) —
voir `frontend/src/lib/reviewSession.ts`.

---

## Exemples

### Exemple A – carte jamais vue
1. La carte n’a pas de `CardSRSState`.
2. `srs/next` peut la renvoyer comme :
   - `level = 1`
   - `due_at = now`
3. L’utilisateur note `know`.
4. Nouveau state :
   - `level = 2`
   - `due_at` = dans 3 jours, à 4 h (heure de Paris)

### Exemple B – carte L3 due, note « again »
- Niveau courant : 3
- Note : `again`
- Niveau suivant : 1 (-2, plancher)
- Prochaine échéance : demain, 4 h (heure de Paris)

### Exemple C – carte L5, note « know »
- Niveau courant : 5
- Note : `know`
- Niveau suivant : 5 (cap)
- Prochaine échéance : dans 30 jours, 4 h (heure de Paris)

---

## Points d’attention / décisions MVP

- **Pas de files de session** côté backend : le backend renvoie « une prochaine carte » selon l’état courant.
- **Sélection de la prochaine carte** : MVP pragmatique (objectif : livrer un flux fonctionnel).
- **Unseen cards = due** : facilite le démarrage et évite une phase d’initialisation — **dans la limite du quota du jour** (voir ci-dessous).

### Quota de nouvelles cartes par jour

Une carte jamais vue n’est servie que dans la limite de `User.srs_new_cards_per_day`
(**10 par défaut**, réglable de 0 à 100 dans les préférences,
`PATCH /api/v1/auth/preferences/`). Sans ce plafond, ajouter un pack de 60
fiches afficherait aussitôt « 60 à revoir maintenant ».

- Le compteur de cartes introduites est **global** (tous scopes confondus) :
  une introduction est la création du `CardSRSState`, soit la première revue
  de la carte. « Aujourd’hui » = le jour du serveur.
- Le plafond vaut **aussi en mode « Tout »** (`only_due=false`) : ce mode sert
  à revoir en avance des cartes déjà introduites, pas à contourner le rythme.
- Dans `srs/counts`, `new` est la part de nouvelles cartes **servable
  aujourd’hui** (plafonnée). Le reliquat retenu par le quota ne sort pas de
  l’API : il se déduit côté client de `total - due - later - new`
  (`newCardsBacklog` dans `frontend/src/lib/review.ts`) et s’affiche sur
  `/review` (« N nouvelles en réserve », avec explication dans l’état vide).

---

## Évolutions prévues

### Remplacer Leitner par SM-2 (type Anki)
Le design permet de changer l’algo en conservant :
- `CardSRSState` (éventuellement avec nouveaux champs)
- les endpoints (mêmes routes)

Approche recommandée :
- créer un nouveau module `learning/srs_sm2.py` (ou refactorer en stratégie),
- faire pointer `SRSReviewView` vers la nouvelle fonction de calcul,
- migrer le modèle si nécessaire (ex: ease factor, interval, etc.).

---

## Références (dans ce repo)

- Backend
  - `backend/learning/models.py` (CardSRSState)
  - `backend/learning/srs.py` (Leitner)
  - `backend/learning/views.py` (`SRSNextView`, `SRSReviewView`)
  - `backend/learning/serializers.py`
  - `backend/learning/urls.py`

- Frontend
  - `frontend/src/lib/api.ts` (`fetchSrsNext`, `postSrsReview`)
  - `frontend/src/app/review/page.tsx`
  - `frontend/src/lib/types.ts`

---

## Série de jours (streak)

Chaque revue étant journalisée (`LearningEvent`, type `srs_reviewed`), la
série de jours se calcule à la demande — pas de compteur dénormalisé :

- `GET /api/v1/learning/srs/streak/` → `current`, `longest`, `today_done`,
  `reviews_today`, `last_review_on`.
- Un **jour compte** dès la première revue du jour, au fuseau du serveur
  (même choix documenté que le quota de nouvelles cartes).
- La série courante est **vivante** si la dernière revue date d'aujourd'hui
  ou d'hier : la journée en cours ne la tue pas tant qu'elle n'est pas finie.
- `longest` survit aux interruptions : c'est le record, pas la série en cours.

Implémentation : `backend/learning/streak.py` (`compute_streak`).
Affichage : page `/review`, sur l'écran de démarrage et en bilan de session —
cachée tant qu'elle est nulle (« 0 jour de suite » serait une punition sans
information). Le frontend invalide la requête à chaque revue notée.

---

## Statistiques de rétention

Le journal `srs_reviewed` est enfin **lu** : `backend/learning/retention.py`
(`compute_retention`) calcule à la demande — même philosophie que le streak —
et `GET /api/v1/learning/srs/retention/` l'expose.

Définitions centrales :

- un **vrai test** est une revue ni `introduction` ni `early` — seule elle
  mesure la mémoire après un intervalle complet. Les premières revues mesurent
  la difficulté initiale du contenu, les revues en avance ne laissent pas
  l'oubli se produire : les inclure fausserait tout ;
- **retenue** = `know` ou `medium` (le contenu a été retrouvé, même
  péniblement — convention identique à Anki) ; **oubliée** = `again` ;
- la **rétention par niveau** (`by_level`, avec `interval_days` pour éviter
  au client de dupliquer l'échelle) est le verdict de calibrage : une chute
  marquée en haut de l'échelle signifierait que 60/120/240 jours sont trop
  longs, une rétention proche de 100 % en bas que les courts intervalles
  sont trop prudents.

`?scope=all` agrège tous les utilisateurs — réservé au staff (403 sinon) :
c'est la vue de calibrage, la volumétrie d'un seul utilisateur étant trop
faible pour conclure. Les taux sont `null` (et non 0) quand il n'y a rien à
mesurer : un écran honnête distingue « pas encore de données » de « 0 % ».

Affichage : page `/stats` (lien depuis l'écran de démarrage de `/review`) —
taux global avec la fenêtre 30 jours, rétention par intervalle, réussite des
premières revues, distribution actuelle du vivier par niveau, et pour le
staff la section agrégée. Chaque note invalide la requête.

Limitation documentée du calcul : agrégation en Python sur le journal, non
en SQL sur champs JSON — lisibilité d'abord, le volume (quelques dizaines de
revues/jour/utilisateur) le permet largement ; si l'agrégé `scope=all`
grandit au-delà, la frontière de `compute_retention` est le bon endroit pour
optimiser.
