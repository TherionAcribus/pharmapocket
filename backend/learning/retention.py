"""Statistiques de rétention, calculées depuis le journal `LearningEvent`.

Même philosophie que `streak.py` : le journal est la seule source, le calcul
se fait à la demande. L'agrégation est faite en Python plutôt qu'en SQL sur
champs JSON — le volume est modeste (quelques dizaines de revues par jour et
par utilisateur) et la lisibilité du calcul prime ; si le volume grandit, la
frontière de la fonction est le bon endroit pour optimiser.

Définitions centrales :

- un **vrai test** est une revue qui mesure réellement la mémoire : ni une
  introduction (la première revue mesure la difficulté initiale de la carte,
  pas sa rétention) ni une revue en avance (l'intervalle n'a pas eu le temps
  de tester l'oubli) ;
- **retenue** = note « know » ou « medium » ; **oubliée** = « again ». La
  note « medium » compte comme une réussite : elle signifie que le contenu
  a été retrouvé, même péniblement — c'est la définition standard de la
  rétention (Anki compte de même tout ce qui n'est pas « again »).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta

from django.utils import timezone

from .models import CardSRSState, LearningEvent
from .srs import LEITNER_INTERVAL_DAYS_BY_LEVEL

RETENTION_WINDOW_DAYS = 30


@dataclass(frozen=True)
class LevelRetention:
    level: int
    interval_days: int | None
    tests: int
    remembered: int
    forgotten: int

    @property
    def rate(self) -> float | None:
        if not self.tests:
            return None
        return self.remembered / self.tests


@dataclass(frozen=True)
class RetentionReport:
    scope: str
    reviews_total: int
    true_tests: int
    remembered: int
    forgotten: int
    retention_rate: float | None
    retention_rate_30d: float | None
    true_tests_30d: int
    introduction_total: int
    introduction_rate: float | None
    by_level: list[LevelRetention] = field(default_factory=list)
    levels_distribution: list[dict] = field(default_factory=list)


def compute_retention(*, user=None) -> RetentionReport:
    """Rapport de rétention pour un utilisateur, ou agrégé si `user` est None.

    L'agrégation tous utilisateurs sert au calibrage de l'échelle : la
    rétention par niveau indique si les intervalles tiennent leurs promesses
    (une chute marquée en haut de l'échelle signifierait que 60/120/240 jours
    sont trop longs).
    """

    events = LearningEvent.objects.filter(type="srs_reviewed")
    states = CardSRSState.objects.all()
    scope = "all"
    if user is not None:
        events = events.filter(user=user)
        states = states.filter(user=user)
        scope = "user"

    now = timezone.now()
    window_start = now - timedelta(days=RETENTION_WINDOW_DAYS)

    tests = 0
    remembered = 0
    tests_30d = 0
    remembered_30d = 0
    introductions = 0
    introductions_success = 0
    per_level: dict[int, list[int]] = defaultdict(lambda: [0, 0])  # level -> [tests, remembered]
    reviews_total = 0

    for created_at, payload in events.values_list("created_at", "payload"):
        reviews_total += 1
        payload = payload or {}
        rating = payload.get("rating")
        success = rating in ("know", "medium")

        if payload.get("introduction"):
            introductions += 1
            if success:
                introductions_success += 1
            continue
        if payload.get("early"):
            continue

        tests += 1
        if success:
            remembered += 1
        if created_at >= window_start:
            tests_30d += 1
            if success:
                remembered_30d += 1

        level = payload.get("level_before")
        if isinstance(level, int) and not isinstance(level, bool):
            bucket = per_level[level]
            bucket[0] += 1
            if success:
                bucket[1] += 1

    by_level = []
    for level in sorted(per_level):
        level_tests, level_remembered = per_level[level]
        by_level.append(
            LevelRetention(
                level=level,
                interval_days=LEITNER_INTERVAL_DAYS_BY_LEVEL.get(level),
                tests=level_tests,
                remembered=level_remembered,
                forgotten=level_tests - level_remembered,
            )
        )

    distribution: dict[int, int] = defaultdict(int)
    for level in states.values_list("srs_level", flat=True):
        distribution[level] += 1
    levels_distribution = [
        {
            "level": level,
            "interval_days": LEITNER_INTERVAL_DAYS_BY_LEVEL.get(level),
            "cards": distribution[level],
        }
        for level in sorted(distribution)
    ]

    return RetentionReport(
        scope=scope,
        reviews_total=reviews_total,
        true_tests=tests,
        remembered=remembered,
        forgotten=tests - remembered,
        retention_rate=(remembered / tests) if tests else None,
        retention_rate_30d=(remembered_30d / tests_30d) if tests_30d else None,
        true_tests_30d=tests_30d,
        introduction_total=introductions,
        introduction_rate=(introductions_success / introductions) if introductions else None,
        by_level=by_level,
        levels_distribution=levels_distribution,
    )
