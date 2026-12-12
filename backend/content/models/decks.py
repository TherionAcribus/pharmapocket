from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from modelcluster.fields import ParentalKey
from modelcluster.models import ClusterableModel
from wagtail.admin.panels import FieldPanel, InlinePanel, MultiFieldPanel, PageChooserPanel
from wagtail.images import get_image_model_string
from wagtail.models import Orderable
from wagtail.snippets.models import register_snippet


class Deck(ClusterableModel):
    class DeckType(models.TextChoices):
        USER = "user", "User"
        OFFICIAL = "official", "Official"

    class Difficulty(models.TextChoices):
        BEGINNER = "beginner", "Beginner"
        INTERMEDIATE = "intermediate", "Intermediate"
        ADVANCED = "advanced", "Advanced"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    type = models.CharField(max_length=16, choices=DeckType.choices, default=DeckType.USER)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="decks",
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=60)
    description = models.TextField(blank=True, default="")
    cover_image = models.ForeignKey(
        get_image_model_string(),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deck_covers",
        verbose_name="Illustration",
    )
    difficulty = models.CharField(max_length=16, choices=Difficulty.choices, blank=True, default="")
    estimated_minutes = models.PositiveSmallIntegerField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PUBLISHED)
    is_default = models.BooleanField(default=False)
    sort_order = models.IntegerField(default=0)
    source_pack = models.ForeignKey(
        "content.Deck",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="copied_user_decks",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    panels = [
        MultiFieldPanel(
            [
                FieldPanel("type"),
                FieldPanel("status"),
                FieldPanel("user"),
                FieldPanel("name"),
            ],
            heading="Identité",
        ),
        MultiFieldPanel(
            [
                FieldPanel("description"),
                FieldPanel("cover_image"),
                FieldPanel("difficulty"),
                FieldPanel("estimated_minutes"),
            ],
            heading="Métadonnées",
        ),
        MultiFieldPanel(
            [
                FieldPanel("is_default"),
                FieldPanel("sort_order"),
                FieldPanel("source_pack"),
            ],
            heading="Affichage",
        ),
        MultiFieldPanel(
            [
                InlinePanel("deck_subjects", label="Sujets"),
            ],
            heading="Sujets",
        ),
        MultiFieldPanel(
            [
                InlinePanel("deck_cards", label="Cartes"),
            ],
            heading="Cartes",
        ),
    ]

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "name"],
                name="uniq_deck_user_name",
            ),
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(is_default=True, type="user"),
                name="uniq_deck_default_per_user",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "sort_order"]),
        ]

    def clean(self):
        super().clean()

        if self.type == self.DeckType.OFFICIAL:
            if self.user_id is not None:
                raise ValidationError({"user": "Official decks must not have an owner."})
            if self.is_default:
                raise ValidationError({"is_default": "Official decks cannot be default."})
            if self.source_pack_id is not None:
                raise ValidationError({"source_pack": "Official decks cannot have a source pack."})
            return

        if self.type == self.DeckType.USER:
            if self.user_id is None:
                raise ValidationError({"user": "User decks must have an owner."})
            if self.source_pack_id is not None:
                src = Deck.objects.filter(id=self.source_pack_id).only("id", "type").first()
                if src is None or src.type != Deck.DeckType.OFFICIAL:
                    raise ValidationError({"source_pack": "source_pack must reference an official deck."})
            return

    def __str__(self) -> str:
        return f"{self.name} ({self.type}:{self.user_id})"


class PackManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(type="official")


@register_snippet
class Pack(Deck):
    objects = PackManager()

    panels = [
        MultiFieldPanel(
            [
                FieldPanel("status"),
                FieldPanel("name"),
            ],
            heading="Identité",
        ),
        MultiFieldPanel(
            [
                FieldPanel("description"),
                FieldPanel("cover_image"),
                FieldPanel("difficulty"),
                FieldPanel("estimated_minutes"),
            ],
            heading="Métadonnées",
        ),
        MultiFieldPanel(
            [
                FieldPanel("sort_order"),
            ],
            heading="Affichage",
        ),
        MultiFieldPanel(
            [
                InlinePanel("deck_subjects", label="Sujets"),
            ],
            heading="Sujets",
        ),
        MultiFieldPanel(
            [
                InlinePanel("deck_cards", label="Cartes"),
            ],
            heading="Cartes",
        ),
    ]

    class Meta:
        proxy = True
        verbose_name = "Pack"
        verbose_name_plural = "Packs"

    def save(self, *args, **kwargs):
        self.type = self.DeckType.OFFICIAL
        self.user_id = None
        self.is_default = False
        return super().save(*args, **kwargs)


class DeckCard(Orderable):
    deck = ParentalKey(
        "content.Deck",
        on_delete=models.CASCADE,
        related_name="deck_cards",
    )
    microarticle = models.ForeignKey(
        "content.MicroArticlePage",
        on_delete=models.CASCADE,
        related_name="deck_links",
    )
    is_optional = models.BooleanField(default=False)
    notes = models.TextField(blank=True, default="")
    added_at = models.DateTimeField(auto_now_add=True)

    panels = [
        PageChooserPanel("microarticle", page_type="content.MicroArticlePage"),
        FieldPanel("is_optional"),
        FieldPanel("notes"),
    ]

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["deck", "microarticle"],
                name="uniq_deck_card",
            )
        ]
        indexes = [
            models.Index(fields=["deck", "added_at"]),
            models.Index(fields=["deck", "sort_order"], name="content_dec_deck_id_sort_idx"),
            models.Index(fields=["microarticle"]),
        ]


class UserDeckProgress(models.Model):
    class ProgressMode(models.TextChoices):
        ORDERED = "ordered", "Ordered"
        SHUFFLE = "shuffle", "Shuffle"
        DUE_ONLY = "due_only", "Due only"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="deck_progress",
    )
    deck = models.ForeignKey(
        "content.Deck",
        on_delete=models.CASCADE,
        related_name="user_progress",
    )
    started_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    cards_seen_count = models.PositiveIntegerField(default=0)
    cards_done_count = models.PositiveIntegerField(default=0)
    mode_last = models.CharField(
        max_length=16,
        choices=ProgressMode.choices,
        default=ProgressMode.ORDERED,
    )
    last_card = models.ForeignKey(
        "content.MicroArticlePage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="last_seen_in_deck_progress",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "deck"],
                name="uniq_user_deck_progress",
            )
        ]
        indexes = [
            models.Index(fields=["user", "deck"]),
            models.Index(fields=["user", "last_seen_at"]),
        ]


class DeckSubject(Orderable):
    """
    Relation Deck/Pack ↔ Subject (many-to-many avec ordre).
    """

    deck = ParentalKey(
        "content.Deck",
        on_delete=models.CASCADE,
        related_name="deck_subjects",
    )
    subject = models.ForeignKey(
        "content.Subject",
        on_delete=models.CASCADE,
        related_name="deck_links",
    )

    panels = [
        FieldPanel("subject"),
    ]

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["deck", "subject"],
                name="uniq_deck_subject",
            )
        ]
        indexes = [
            models.Index(fields=["deck", "sort_order"]),
            models.Index(fields=["subject"]),
        ]

    def __str__(self) -> str:
        return f"{self.deck.name} → {self.subject.name}"
