from content.models import MicroArticlePage
from django.conf import settings
from django.db import models
from django.utils import timezone


class LessonProgress(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="lesson_progress",
    )
    lesson = models.ForeignKey(
        MicroArticlePage,
        on_delete=models.CASCADE,
        related_name="progress_records",
    )

    seen = models.BooleanField(default=False)
    completed = models.BooleanField(default=False)
    percent = models.PositiveSmallIntegerField(default=0)
    time_ms = models.BigIntegerField(default=0)

    # Réservés au quiz, pas encore alimentés : aucun producteur n'existe côté
    # client (les `Question` sont servies dans le détail d'une fiche mais
    # affichées en lecture seule, et /quiz est un placeholder). Le transport est
    # complet — serializers, merge serveur, store local, sync — donc le jour où
    # une UI de réponse calcule un score /100, il suffira de l'écrire via
    # `upsertLessonProgress` : aucun nouvel endpoint n'est nécessaire pour le
    # score agrégé. Voir docs/progression_offline_sync.md § « Scores de quiz ».
    score_best = models.PositiveSmallIntegerField(null=True, blank=True)
    score_last = models.PositiveSmallIntegerField(null=True, blank=True)

    updated_at = models.DateTimeField()
    last_seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "lesson"], name="uniq_user_lesson_progress"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.lesson_id}"


class LearningEvent(models.Model):
    """Journal d'événements d'apprentissage.

    Alimenté à ce jour par un seul producteur : `SRSReviewView` y écrit un
    `srs_reviewed` par revue, dans la même transaction que la mise à jour de
    l'état — c'est la seule trace détaillée (l'état ne garde que la dernière
    note) et la matière première pour mesurer la rétention ou changer
    d'algorithme. Aucune lecture n'existe encore : l'exploitation (stats,
    badges) reste à construire.

    Les autres types prévus au cadrage (`quiz_scored`, `streak_day`, réponses
    individuelles aux questions) demanderont un endpoint d'écriture dédié.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="learning_events",
    )
    device_id = models.CharField(max_length=64, blank=True)
    type = models.CharField(max_length=64)
    lesson = models.ForeignKey(
        MicroArticlePage,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="learning_events",
    )
    payload = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.type


class CardSRSState(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="card_srs_states",
    )
    microarticle = models.ForeignKey(
        MicroArticlePage,
        on_delete=models.CASCADE,
        related_name="srs_states",
    )

    srs_level = models.PositiveSmallIntegerField(default=1)
    due_at = models.DateTimeField(default=timezone.now)
    last_reviewed_at = models.DateTimeField(null=True, blank=True)
    reviews_count = models.PositiveIntegerField(default=0)
    last_rating = models.CharField(max_length=16, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "microarticle"],
                name="uniq_user_microarticle_srs",
            )
        ]
        indexes = [
            models.Index(fields=["user", "due_at"]),
            models.Index(fields=["microarticle"]),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.microarticle_id} L{self.srs_level}"
