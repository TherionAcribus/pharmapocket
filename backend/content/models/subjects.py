from django.db import models
from django.utils.text import slugify
from modelcluster.fields import ParentalKey
from modelcluster.models import ClusterableModel
from wagtail.admin.panels import FieldPanel, InlinePanel, PageChooserPanel
from wagtail.models import Orderable
from wagtail.search import index
from wagtail.snippets.models import register_snippet

from .cards import CardType


@register_snippet
class Subject(index.Indexed, ClusterableModel):
    """
    Sujet/dossier intermédiaire entre Pack et Cards.
    Regroupe 0..1 fiche récap + N fiches détails.
    Peut être rattaché à plusieurs Packs.
    """

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    description = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    search_fields = [
        index.SearchField("name"),
        index.SearchField("slug"),
        index.SearchField("description"),
        index.AutocompleteField("name"),
    ]

    panels = [
        FieldPanel("name"),
        FieldPanel("slug"),
        FieldPanel("description"),
        InlinePanel("subject_cards", label="Cartes du sujet"),
    ]

    class Meta:
        ordering = ["name"]
        verbose_name = "Sujet"
        verbose_name_plural = "Sujets"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name

    def get_recap_card(self):
        """Retourne la carte récap si elle existe, sinon None."""
        link = (
            self.subject_cards.filter(microarticle__card_type=CardType.RECAP)
            .select_related("microarticle")
            .first()
        )
        return link.microarticle if link else None

    def get_detail_cards(self):
        """Retourne les cartes détails ordonnées."""
        return [
            sc.microarticle
            for sc in self.subject_cards.filter(microarticle__card_type=CardType.DETAIL)
            .select_related("microarticle")
            .order_by("sort_order")
        ]

    def get_all_cards(self):
        """Retourne toutes les cartes du sujet ordonnées."""
        return [
            sc.microarticle for sc in self.subject_cards.select_related("microarticle").order_by("sort_order")
        ]


class SubjectCard(Orderable):
    """
    Relation Subject ↔ MicroArticlePage avec ordre et label.
    """

    subject = ParentalKey(
        "content.Subject",
        on_delete=models.CASCADE,
        related_name="subject_cards",
    )
    microarticle = models.ForeignKey(
        "content.MicroArticlePage",
        on_delete=models.CASCADE,
        related_name="subject_links",
    )
    label = models.CharField(
        max_length=120,
        blank=True,
        default="",
        help_text="Nom court du point (affiché dans la liste récap).",
    )

    panels = [
        PageChooserPanel("microarticle", page_type="content.MicroArticlePage"),
        FieldPanel("label"),
    ]

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["subject", "microarticle"],
                name="uniq_subject_card",
            )
        ]
        indexes = [
            models.Index(fields=["subject", "sort_order"]),
            models.Index(fields=["microarticle"]),
        ]

    def __str__(self) -> str:
        return f"{self.subject.name} → {self.microarticle.title}"
