from anyascii import anyascii
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.text import slugify
from modelcluster.contrib.taggit import ClusterTaggableManager
from modelcluster.fields import ParentalKey, ParentalManyToManyField
from rest_framework import serializers
from taggit.models import TaggedItemBase
from wagtail import blocks
from wagtail.admin.panels import FieldPanel, InlinePanel, MultiFieldPanel, PageChooserPanel
from wagtail.api import APIField
from wagtail.fields import RichTextField, StreamField
from wagtail.images import get_image_model_string
from wagtail.models import Orderable, Page
from wagtail.search import index
from wagtail.snippets.models import register_snippet
from wagtail.snippets.widgets import AdminSnippetChooser

from ..blocks import (
    ImageWithCaptionBlock,
    LandingCardBlock,
    LandingStepBlock,
    Mechanism3StepsBlock,
    ReferenceBlock,
)
from ..serializers import MicroArticleCardField


@register_snippet
class Question(index.Indexed, models.Model):
    class QuestionType(models.TextChoices):
        QCM = "qcm", "QCM"
        TRUE_FALSE = "true_false", "Vrai/Faux"

    class TrueFalseCorrect(models.TextChoices):
        UNSET = "", "—"
        TRUE = "true", "Vrai"
        FALSE = "false", "Faux"

    type = models.CharField(max_length=32, choices=QuestionType.choices)
    prompt = models.CharField(max_length=500)
    qcm_answer_1 = models.CharField(max_length=200, blank=True)
    qcm_answer_2 = models.CharField(max_length=200, blank=True)
    qcm_answer_3 = models.CharField(max_length=200, blank=True)
    qcm_answer_4 = models.CharField(max_length=200, blank=True)
    true_false_correct = models.CharField(
        max_length=8,
        choices=TrueFalseCorrect.choices,
        blank=True,
        default=TrueFalseCorrect.UNSET,
    )
    source = models.ForeignKey(
        "content.Source",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="questions",
    )
    choices = models.JSONField(blank=True, null=True, editable=False)
    correct_answers = models.JSONField(blank=True, null=True, editable=False)
    explanation = models.TextField(blank=True)
    difficulty = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)], default=3
    )
    references = models.JSONField(blank=True, null=True, editable=False)

    search_fields = [
        index.SearchField("prompt"),
        index.SearchField("explanation"),
        index.AutocompleteField("prompt"),
        index.AutocompleteField("explanation"),
    ]

    admin_search_fields = ["prompt", "explanation"]

    class Meta:
        ordering = ["prompt", "id"]

    def _derive_qcm_choices(self) -> list[str]:
        return [
            (self.qcm_answer_1 or "").strip(),
            (self.qcm_answer_2 or "").strip(),
            (self.qcm_answer_3 or "").strip(),
            (self.qcm_answer_4 or "").strip(),
        ]

    def _serialize_source(self) -> dict | None:
        if not self.source_id:
            return None
        try:
            s = self.source
        except Exception:
            return None
        return {
            "id": s.id,
            "name": s.name,
            "kind": s.kind,
            "url": s.url,
            "publisher": s.publisher,
            "author": s.author,
            "publication_date": s.publication_date.isoformat() if s.publication_date else None,
            "accessed_date": s.accessed_date.isoformat() if s.accessed_date else None,
            "notes": s.notes,
        }

    def _sync_references(self) -> None:
        src = self._serialize_source()
        self.references = [src] if src else None

    def _sync_legacy_json_fields(self) -> None:
        if self.type == self.QuestionType.QCM:
            self.choices = self._derive_qcm_choices()
            self.correct_answers = [0]
            return

        if self.type == self.QuestionType.TRUE_FALSE:
            if self.true_false_correct == self.TrueFalseCorrect.TRUE:
                self.choices = ["Vrai", "Faux"]
                self.correct_answers = [0]
                return
            if self.true_false_correct == self.TrueFalseCorrect.FALSE:
                self.choices = ["Faux", "Vrai"]
                self.correct_answers = [0]
                return

            self.choices = None
            self.correct_answers = None
            return

        self.choices = None
        self.correct_answers = None

    @staticmethod
    def _normalized_answer(value: str) -> str:
        """Forme canonique de comparaison : espaces réduits, casse ignorée."""
        return " ".join((value or "").split()).lower()

    def clean(self):
        super().clean()

        if self.type == self.QuestionType.QCM:
            answers = [
                (self.qcm_answer_1 or "").strip(),
                (self.qcm_answer_2 or "").strip(),
                (self.qcm_answer_3 or "").strip(),
                (self.qcm_answer_4 or "").strip(),
            ]
            (
                self.qcm_answer_1,
                self.qcm_answer_2,
                self.qcm_answer_3,
                self.qcm_answer_4,
            ) = answers

            errors: dict[str, str] = {}
            required_messages = [
                "Réponse 1 obligatoire (bonne réponse).",
                "Réponse 2 obligatoire.",
                "Réponse 3 obligatoire.",
                "Réponse 4 obligatoire.",
            ]
            for n, (answer, message) in enumerate(zip(answers, required_messages), start=1):
                if not answer:
                    errors[f"qcm_answer_{n}"] = message

            seen: dict[str, int] = {}
            for n, answer in enumerate(answers, start=1):
                key = self._normalized_answer(answer)
                if not key:
                    continue
                if key in seen:
                    errors.setdefault(
                        f"qcm_answer_{n}",
                        f"Doublon de la réponse {seen[key]} : les propositions doivent être distinctes.",
                    )
                else:
                    seen[key] = n
            if errors:
                raise ValidationError(errors)

            self._sync_legacy_json_fields()
            self._sync_references()
            return

        if self.type == self.QuestionType.TRUE_FALSE:
            if self.true_false_correct not in (
                self.TrueFalseCorrect.TRUE,
                self.TrueFalseCorrect.FALSE,
            ):
                raise ValidationError({"true_false_correct": "Choisir Vrai ou Faux."})

            self._sync_legacy_json_fields()
            self._sync_references()
            return

        self._sync_legacy_json_fields()
        self._sync_references()

    def save(self, *args, **kwargs):
        self._sync_legacy_json_fields()
        self._sync_references()
        return super().save(*args, **kwargs)

    panels = [
        FieldPanel("type"),
        FieldPanel("prompt"),
        MultiFieldPanel(
            [
                FieldPanel("qcm_answer_1"),
                FieldPanel("qcm_answer_2"),
                FieldPanel("qcm_answer_3"),
                FieldPanel("qcm_answer_4"),
            ],
            heading="Réponses QCM (bonne en 1ère position)",
        ),
        MultiFieldPanel(
            [
                FieldPanel("true_false_correct"),
            ],
            heading="Vrai/Faux (bonne réponse)",
        ),
        FieldPanel("source"),
        FieldPanel("explanation"),
        FieldPanel("difficulty"),
    ]

    def __str__(self) -> str:
        return self.prompt


@register_snippet
class Source(index.Indexed, models.Model):
    class SourceKind(models.TextChoices):
        PRESS = "press", "Presse professionnelle"
        INSTITUTIONAL = "institutional", "Site institutionnel"
        BOOK = "book", "Livre"
        SCIENTIFIC = "article", "Article scientifique"
        THESIS = "thesis", "Thèse"
        LAB_INFORMATION = "lab_information", "Information laboratoire"
        OTHER = "other", "Autre"

    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=32, choices=SourceKind.choices, blank=True)
    url = models.URLField(blank=True)
    publisher = models.CharField(max_length=200, blank=True)
    author = models.CharField(max_length=200, blank=True)
    publication_date = models.DateField(blank=True, null=True)
    accessed_date = models.DateField(blank=True, null=True)
    notes = models.TextField(blank=True)

    panels = [
        FieldPanel("name"),
        FieldPanel("kind"),
        FieldPanel("url"),
        FieldPanel("publisher"),
        FieldPanel("author"),
        FieldPanel("publication_date"),
        FieldPanel("accessed_date"),
        FieldPanel("notes"),
    ]

    search_fields = [
        index.SearchField("name"),
        index.SearchField("publisher"),
        index.SearchField("author"),
    ]

    def __str__(self) -> str:
        label_parts = [p for p in [self.publisher, self.author] if p]
        prefix = " · ".join(label_parts)
        return " — ".join([p for p in [prefix, self.name] if p])


class CardType(models.TextChoices):
    STANDARD = "standard", "Standard"
    RECAP = "recap", "Récap"
    DETAIL = "detail", "Détail"


class MicroArticlePageTag(TaggedItemBase):
    content_object = ParentalKey(
        "content.MicroArticlePage",
        related_name="tagged_items",
        on_delete=models.CASCADE,
    )


class MicroArticleQuestion(Orderable):
    page = ParentalKey(
        "content.MicroArticlePage",
        related_name="microarticle_questions",
        on_delete=models.CASCADE,
    )
    question = models.ForeignKey(
        "content.Question",
        on_delete=models.CASCADE,
        related_name="linked_microarticles",
    )

    panels = [
        FieldPanel("question", widget=AdminSnippetChooser(Question)),
    ]


class RecapPoint(Orderable):
    """Point d'une fiche récap, avec lien optionnel vers une fiche détail."""

    recap_card = ParentalKey(
        "content.MicroArticlePage",
        on_delete=models.CASCADE,
        related_name="recap_points",
    )
    text = models.CharField(
        max_length=200,
        help_text="Texte du point (ex: 'utilisation d'une contraception').",
    )
    detail_card = models.ForeignKey(
        "content.MicroArticlePage",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recap_point_links",
        help_text="Fiche détail associée (optionnel).",
    )

    panels = [
        FieldPanel("text"),
        PageChooserPanel("detail_card", ["content.MicroArticlePage"]),
    ]

    class Meta(Orderable.Meta):
        verbose_name = "Point récap"
        verbose_name_plural = "Points récap"

    def __str__(self):
        return self.text[:50]


class MicroArticleIndexPage(Page):
    max_count = 1

    subpage_types = ["content.MicroArticlePage"]


class LandingPage(Page):
    max_count = 1

    hero_title = models.CharField(max_length=120, blank=True)
    hero_subtitle = models.TextField(blank=True)
    hero_bullets = StreamField(
        [("bullet", blocks.CharBlock(max_length=90))],
        use_json_field=True,
        blank=True,
    )
    steps = StreamField(
        [("step", LandingStepBlock())],
        use_json_field=True,
        blank=True,
        max_num=3,
    )
    cards = StreamField(
        [("card", LandingCardBlock())],
        use_json_field=True,
        blank=True,
    )

    primary_cta_label = models.CharField(max_length=40, blank=True, default="Commencer")
    primary_cta_target = models.CharField(
        max_length=32,
        choices=[
            ("start", "Commencer"),
            ("discover", "Dose du jour"),
            ("cards", "Mes cartes"),
            ("review", "Révision"),
            ("quiz", "Quiz"),
        ],
        default="start",
    )
    secondary_cta_label = models.CharField(max_length=40, blank=True, default="")
    secondary_cta_target = models.CharField(
        max_length=32,
        choices=[
            ("", "—"),
            ("start", "Commencer"),
            ("discover", "Dose du jour"),
            ("cards", "Mes cartes"),
            ("review", "Révision"),
            ("quiz", "Quiz"),
        ],
        blank=True,
        default="",
    )

    content_panels = Page.content_panels + [
        MultiFieldPanel(
            [
                FieldPanel("hero_title"),
                FieldPanel("hero_subtitle"),
                FieldPanel("hero_bullets"),
                FieldPanel("steps"),
                FieldPanel("cards"),
            ],
            heading="Landing",
        ),
        MultiFieldPanel(
            [
                FieldPanel("primary_cta_label"),
                FieldPanel("primary_cta_target"),
                FieldPanel("secondary_cta_label"),
                FieldPanel("secondary_cta_target"),
            ],
            heading="Boutons",
        ),
    ]

    api_fields = [
        APIField("title"),
        APIField("hero_title"),
        APIField("hero_subtitle"),
        APIField("hero_bullets", serializer=serializers.ListField(child=serializers.DictField())),
        APIField("steps", serializer=serializers.ListField(child=serializers.DictField())),
        APIField("cards", serializer=serializers.ListField(child=serializers.DictField())),
        APIField("primary_cta_label"),
        APIField("primary_cta_target"),
        APIField("secondary_cta_label"),
        APIField("secondary_cta_target"),
    ]

    parent_page_types = ["wagtailcore.Page"]
    subpage_types: list[str] = []


class MicroArticlePage(Page):
    card_type = models.CharField(
        max_length=16,
        choices=CardType.choices,
        default=CardType.STANDARD,
        help_text="Type de carte : standard, récap (vue d'ensemble), ou détail (atomique).",
    )
    answer_express = RichTextField(
        features=["bold", "italic", "link", "ol", "ul"],
        blank=True,
        help_text=(
            "Reponse courte optionnelle, recommandee (~350 caracteres). "
            "Compteur affiche dans l'admin Wagtail. "
            "RichText autorise (gras/italique/liens/listes)."
        ),
    )
    answer_detail = RichTextField(
        features=["bold", "italic", "link", "ol", "ul"],
        blank=True,
        null=True,
        help_text="Réponse longue optionnelle pour approfondir (RichText).",
    )
    key_points = StreamField(
        [("point", blocks.CharBlock(max_length=90))],
        use_json_field=True,
        blank=True,
    )
    sources = StreamField(
        [("reference", ReferenceBlock())],
        use_json_field=True,
        blank=True,
        min_num=1,
        default=[("reference", {})],
        max_num=5,
        help_text="Sources principales de l'article (max 5). Un bloc vide est préajouté.",
    )
    takeaway = RichTextField(
        features=["bold", "italic", "link", "ol", "ul"],
        blank=True,
        help_text="Résumé essentiel (peut contenir gras/italique/liens/listes).",
    )
    cover_image = models.ForeignKey(
        get_image_model_string(),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="microarticle_covers",
        verbose_name="Illustration",
        help_text="Illustration principale optionnelle (unique) affichée après la réponse courte.",
    )
    links = StreamField(
        [
            (
                "link",
                blocks.StructBlock(
                    [
                        ("title", blocks.CharBlock(max_length=120)),
                        ("url", blocks.URLBlock()),
                        (
                            "type",
                            blocks.CharBlock(max_length=40, required=False),
                        ),
                        ("source", blocks.CharBlock(max_length=120, required=False)),
                        ("date", blocks.DateBlock(required=False)),
                    ]
                ),
            )
        ],
        use_json_field=True,
        blank=True,
        max_num=5,
    )
    related_articles = ParentalManyToManyField(
        "self",
        blank=True,
        symmetrical=False,
        related_name="related_to",
    )

    see_more = StreamField(
        [
            (
                "detail",
                blocks.RichTextBlock(features=["bold", "italic", "link"], required=True),
            ),
            ("mechanism_3_steps", Mechanism3StepsBlock()),
            (
                "indications",
                blocks.ListBlock(blocks.CharBlock(max_length=120), min_num=1, max_num=8),
            ),
            (
                "adverse_effects",
                blocks.ListBlock(blocks.CharBlock(max_length=120), min_num=1, max_num=8),
            ),
            (
                "warnings",
                blocks.ListBlock(blocks.CharBlock(max_length=140), min_num=1, max_num=8),
            ),
            (
                "interactions",
                blocks.ListBlock(blocks.CharBlock(max_length=140), min_num=1, max_num=8),
            ),
            (
                "monitoring",
                blocks.StructBlock(
                    [
                        ("what", blocks.CharBlock(max_length=140)),
                        ("why", blocks.CharBlock(max_length=200)),
                    ]
                ),
            ),
            ("image", ImageWithCaptionBlock()),
            (
                "references",
                blocks.ListBlock(ReferenceBlock(), min_num=1, max_num=8),
            ),
            ("final_summary", blocks.CharBlock(max_length=220)),
        ],
        use_json_field=True,
        blank=True,
    )

    categories_theme = ParentalManyToManyField(
        "content.CategoryTheme",
        related_name="microarticles",
    )
    categories_maladies = ParentalManyToManyField(
        "content.CategoryMaladies",
        blank=True,
        related_name="microarticles",
    )
    categories_medicament = ParentalManyToManyField(
        "content.CategoryMedicament",
        blank=True,
        related_name="microarticles",
    )

    categories_pharmacologie = ParentalManyToManyField(
        "content.CategoryPharmacologie",
        blank=True,
        related_name="microarticles",
    )

    tags = ClusterTaggableManager(through=MicroArticlePageTag, blank=True)

    content_panels = Page.content_panels + [
        FieldPanel("card_type"),
        MultiFieldPanel(
            [
                InlinePanel("recap_points", label="Points récap"),
            ],
            heading="Points récap (pour cartes récap uniquement)",
            classname="collapsed",
        ),
        MultiFieldPanel(
            [
                FieldPanel("answer_express"),
                FieldPanel("answer_detail"),
                FieldPanel("key_points"),
                FieldPanel("sources"),
                FieldPanel("takeaway"),
                FieldPanel("cover_image"),
                FieldPanel("links"),
                FieldPanel("related_articles"),
            ],
            heading="Feed",
        ),
        MultiFieldPanel(
            [
                FieldPanel("see_more"),
            ],
            heading="Voir plus",
        ),
        MultiFieldPanel(
            [
                FieldPanel("categories_theme"),
                FieldPanel("categories_maladies"),
                FieldPanel("categories_medicament"),
                FieldPanel("categories_pharmacologie"),
                FieldPanel("tags"),
            ],
            heading="Catégorisation",
        ),
        MultiFieldPanel(
            [
                InlinePanel("microarticle_questions", label="Questions"),
            ],
            heading="Questions associées",
        ),
    ]

    # Page.search_fields indexe déjà `title` (boost 2) en recherche et en autocomplétion.
    # RichTextField et StreamField exposent get_searchable_content(), donc Wagtail indexe
    # leur texte sans le balisage. Toute modification de cette liste impose un
    # `manage.py update_index`.
    search_fields = Page.search_fields + [
        index.SearchField("answer_express", boost=1.5),
        index.SearchField("answer_detail"),
        index.SearchField("takeaway"),
        index.SearchField("key_points"),
        index.SearchField("see_more"),
        # Copies translittérées des champs ci-dessus, pour ignorer les accents.
        index.SearchField("search_normalized"),
        # Le sélecteur du back-office accepte un fragment de slug.
        index.AutocompleteField("slug"),
        index.AutocompleteField("autocomplete_normalized"),
    ]

    def _normalized_index_text(self, field_class, exclude: str) -> str:
        """Translittère en ASCII le texte des champs indexés de `field_class`.

        Postgres ne sait pas ignorer les accents sans l'extension `unaccent` ; on
        indexe donc une copie translittérée en plus du texte d'origine, et
        `content.search` translittère la requête de la même façon. Les champs sont
        relus depuis `search_fields` pour qu'un champ ajouté plus haut soit couvert
        d'office.
        """
        texts: list[str] = []
        for field in type(self).search_fields:
            if not isinstance(field, field_class) or field.field_name == exclude:
                continue
            # Un RichTextField nul indexerait la chaîne « None » (force_str côté Wagtail).
            if not getattr(self, field.field_name, None):
                continue
            value = field.get_value(self)
            if isinstance(value, str):
                texts.append(value)
            elif isinstance(value, (list, tuple)):
                texts.extend(str(item) for item in value)
        return anyascii(" ".join(texts))

    def search_normalized(self) -> str:
        return self._normalized_index_text(index.SearchField, exclude="search_normalized")

    def autocomplete_normalized(self) -> str:
        return self._normalized_index_text(index.AutocompleteField, exclude="autocomplete_normalized")

    api_fields = [
        APIField("title"),
        APIField("answer_express", serializer=MicroArticleCardField("answer_express")),
        APIField("takeaway", serializer=MicroArticleCardField("takeaway")),
        APIField("api_key_points", serializer=MicroArticleCardField("key_points")),
        APIField("api_sources", serializer=MicroArticleCardField("sources")),
        APIField("api_cover", serializer=MicroArticleCardField("cover")),
        APIField("api_links", serializer=MicroArticleCardField("links")),
        APIField("api_see_more", serializer=MicroArticleCardField("see_more")),
        APIField("api_tags", serializer=MicroArticleCardField("tags_payload")),
        APIField(
            "api_categories_theme",
            serializer=MicroArticleCardField("categories_theme_payload"),
        ),
        APIField(
            "api_categories_maladies",
            serializer=MicroArticleCardField("categories_maladies_payload"),
        ),
        APIField(
            "api_categories_medicament",
            serializer=MicroArticleCardField("categories_medicament_payload"),
        ),
        APIField(
            "api_categories_pharmacologie",
            serializer=MicroArticleCardField("categories_pharmacologie_payload"),
        ),
        APIField("api_questions", serializer=MicroArticleCardField("questions")),
    ]

    parent_page_types = ["content.MicroArticleIndexPage"]
    subpage_types = []

    def clean(self):
        super().clean()
        if self.see_more and len(self.see_more) > 3:
            raise ValidationError({"see_more": "Max 3 blocs."})

        if self.links and len(self.links) > 5:
            raise ValidationError({"links": "Max 5 liens."})

    def save(self, *args, **kwargs):
        # Normalise systématiquement le slug pour supprimer les accents/espaces.
        base_slug = self.slug or self.title
        if base_slug:
            self.slug = slugify(base_slug)
        return super().save(*args, **kwargs)
