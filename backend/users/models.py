from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower


class User(AbstractUser):
    class HomeRedirectTarget(models.TextChoices):
        START = "start", "Commencer"
        DISCOVER = "discover", "Dose du jour"
        CARDS = "cards", "Mes cartes"
        REVIEW = "review", "Révision"
        QUIZ = "quiz", "Quiz"

    landing_redirect_enabled = models.BooleanField(default=False)
    landing_redirect_target = models.CharField(
        max_length=32,
        choices=HomeRedirectTarget.choices,
        default=HomeRedirectTarget.START,
    )

    # Plafond de nouvelles cartes introduites par jour dans la file SRS.
    # Sans lui, ajouter un pack de 60 fiches affiche « 60 à revoir maintenant »
    # et la session du jour devient un marathon de premières expositions —
    # exactement ce que la révision espacée cherche à éviter.
    srs_new_cards_per_day = models.PositiveSmallIntegerField(default=10)
    dose_cards_per_day = models.PositiveSmallIntegerField(default=5)

    pseudo = models.CharField(max_length=60, blank=True, default="")

    # Couleur d'accent de l'interface, `#RRGGBB` minuscule. `NULL` = jamais
    # définie (le frontend migrera alors la couleur locale de l'appareil) ;
    # chaîne vide = réinitialisation explicite (thème par défaut), qui doit
    # s'effacer sur tous les appareils. Sans cette distinction, une
    # réinitialisation serait indiscernable d'un compte vierge et la couleur
    # reviendrait depuis un autre appareil. Validée à l'écriture dans
    # `PreferencesView` : le frontend ne sait exploiter que ce format.
    accent_color = models.CharField(max_length=7, blank=True, null=True, default=None)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("pseudo"),
                name="uniq_user_pseudo_ci",
                condition=~Q(pseudo=""),
            )
        ]
