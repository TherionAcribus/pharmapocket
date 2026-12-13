"""Série de jours de révision, calculée depuis le journal `LearningEvent`.

Le journal est la seule source : pas de compteur dénormalisé à maintenir, et
l'historique complet permet de répondre à n'importe quelle question plus tard.
Le volume reste modeste (quelques dizaines de revues par jour et par
utilisateur), la requête des jours distincts suffit largement.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import LearningEvent


@dataclass(frozen=True)
class Streak:
    current: int
    longest: int
    today_done: bool
    reviews_today: int
    last_review_on: date | None


def review_days(user) -> list[date]:
    """Jours distincts ayant au moins une revue, au fuseau du serveur.

    Le fuseau est celui du serveur, pas celui du client — même choix que le
    plafond de nouvelles cartes, documenté et assumé tant qu'on ne connaît pas
    le fuseau de l'utilisateur.
    """

    rows = (
        LearningEvent.objects.filter(user=user, type="srs_reviewed")
        .annotate(day=TruncDate("created_at", tzinfo=timezone.get_current_timezone()))
        .values_list("day", flat=True)
        .distinct()
        .order_by("day")
    )
    return [d for d in rows if d is not None]


def _longest_run(days: list[date]) -> int:
    longest = 0
    run = 0
    previous = None
    for day in days:
        run = run + 1 if previous is not None and day - previous == timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    return longest


def compute_streak(user, now=None) -> Streak:
    """Série courante et record d'un utilisateur.

    La série courante est vivante si la dernière revue date d'aujourd'hui —
    ou d'*hier* : la journée en cours n'est pas finie, elle ne doit pas tuer
    la série tant que l'utilisateur a encore le temps de réviser.
    """

    if now is None:
        now = timezone.now()

    today = timezone.localtime(now).date()
    days = review_days(user)

    if not days:
        return Streak(current=0, longest=0, today_done=False, reviews_today=0, last_review_on=None)

    today_done = days[-1] == today
    # Le comptage du jour repart des événements eux-mêmes : les jours
    # distincts ne disent pas combien de revues ont eu lieu.
    reviews_today = (
        LearningEvent.objects.filter(user=user, type="srs_reviewed")
        .annotate(day=TruncDate("created_at", tzinfo=timezone.get_current_timezone()))
        .filter(day=today)
        .count()
    )

    # Ancre de la série : aujourd'hui si la revue du jour est faite, sinon
    # hier — au-delà, la série est morte et repartira de 1 à la prochaine revue.
    anchor = today if today_done else today - timedelta(days=1)
    current = 0
    day_set = set(days)
    cursor = anchor
    while cursor in day_set:
        current += 1
        cursor -= timedelta(days=1)

    return Streak(
        current=current,
        longest=_longest_run(days),
        today_done=today_done,
        reviews_today=reviews_today,
        last_review_on=days[-1],
    )
