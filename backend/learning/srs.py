from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time as dt_time, timedelta
from typing import Literal

from django.utils import timezone

Rating = Literal["know", "medium", "again"]

# Les échéances sont posées à heure fixe (heure du serveur) plutôt qu'à
# l'heure exacte de la revue : une carte revue à 22 h n'est sinon due qu'à
# 22 h le jour voulu — le compteur du matin la rate et les sessions dérivent
# vers le soir. Comme chez Anki, « à revoir dans 1 jour » veut dire « demain »,
# peu importe l'heure de la revue. 4 h précède le réveil des utilisateurs et
# esquive les changements d'heure, qui ont lieu entre 1 h et 3 h.
SRS_DUE_HOUR_LOCAL = 4


def _due_at_after(*, interval_days: int, now: datetime) -> datetime:
    """Échéance dans `interval_days` jours, à l'heure fixe locale du serveur."""

    local_now = timezone.localtime(now)
    due_date = (local_now + timedelta(days=interval_days)).date()
    return datetime.combine(due_date, dt_time(hour=SRS_DUE_HOUR_LOCAL), tzinfo=local_now.tzinfo)


@dataclass(frozen=True)
class SRSUpdate:
    level: int
    due_at: datetime


# L'échelle double à peu près à chaque palier (×2 à ×2,3) et s'arrête à 240
# jours : au-delà d'une rétention de 8 mois, la carte est acquise et son
# oubli même rare la fera redescendre — un palier supplémentaire ne changerait
# rien. Le plafond bas reste 1.
SRS_MAX_LEVEL = 8

LEITNER_INTERVAL_DAYS_BY_LEVEL: dict[int, int] = {
    1: 1,
    2: 3,
    3: 7,
    4: 14,
    5: 30,
    6: 60,
    7: 120,
    8: 240,
}


def next_leitner_state(*, level: int, rating: Rating, now=None) -> SRSUpdate:
    if now is None:
        now = timezone.now()

    current = max(1, min(SRS_MAX_LEVEL, int(level)))

    if rating == "know":
        next_level = min(SRS_MAX_LEVEL, current + 1)
    elif rating == "again":
        # Deux niveaux de sanction, pas un : un oubli signe une mémoire
        # défaillante, pas un simple fléchissement. La chute reste proportionnée
        # en haut de l'échelle — niveau 8 vers 6 : 240 jours contre 60 — puis
        # converge vite en cas d'échecs répétés. Le rejeu en fin de session
        # offre déjà la re-exposition immédiate.
        next_level = max(1, current - 2)
    else:
        next_level = current

    interval_days = LEITNER_INTERVAL_DAYS_BY_LEVEL.get(next_level, 1)
    due_at = _due_at_after(interval_days=int(interval_days), now=now)
    return SRSUpdate(level=next_level, due_at=due_at)


def next_review_state(*, level: int, rating: Rating, due_at: datetime, now=None) -> SRSUpdate:
    """État suivant d'une revue, en tenant compte de l'avance éventuelle.

    `next_leitner_state` applique la transition quoi qu'il arrive. Or une carte
    revue *avant* son échéance n'a pas été testée après un vrai intervalle de
    rétention : la laisser monter de niveau permettrait de promener tout un
    deck au niveau 5 en une seule séance en mode « Tout ». Une revue en avance
    ne peut donc ni faire monter la carte, ni repousser son échéance au-delà
    de la date initialement prévue. Elle peut en revanche la faire descendre :
    un échec reste un signal, même prématuré.
    """

    if now is None:
        now = timezone.now()

    update = next_leitner_state(level=level, rating=rating, now=now)
    if due_at <= now:
        return update

    current = max(1, min(SRS_MAX_LEVEL, int(level)))
    capped_level = min(update.level, current)
    interval_days = LEITNER_INTERVAL_DAYS_BY_LEVEL.get(capped_level, 1)
    capped_due_at = min(_due_at_after(interval_days=int(interval_days), now=now), due_at)
    return SRSUpdate(level=capped_level, due_at=capped_due_at)
