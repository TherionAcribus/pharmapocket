from django.db import models
from django.utils.text import slugify
from treebeard.mp_tree import MP_Node
from wagtail.admin.panels import FieldPanel
from wagtail.search import index
from wagtail.snippets.models import register_snippet

from ..forms import CategoryNodeForm


class BaseCategory(index.Indexed, MP_Node):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True, blank=True)

    node_order_by = ["name"]

    search_fields = [
        index.SearchField("name"),
        index.SearchField("slug"),
    ]

    class Meta:
        abstract = True

    base_form_class = CategoryNodeForm

    panels = [
        FieldPanel("name"),
        FieldPanel("slug"),
        FieldPanel("parent"),
    ]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)

        # treebeard must allocate path/depth through add_root() or add_child().
        # The Wagtail snippet form does this from its explicit parent field;
        # programmatic creation must use the same treebeard APIs.
        if self._state.adding and not self.path:
            raise ValueError(
                f"New {type(self).__name__} nodes must be created with add_root() or parent.add_child()"
            )

        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


@register_snippet
class CategoryTheme(BaseCategory):
    class Meta:
        verbose_name_plural = "Catégories"


@register_snippet
class CategoryMaladies(BaseCategory):
    class Domain(models.TextChoices):
        """Grand domaine thérapeutique, qui pilote la palette des vignettes.

        Laisser vide sur un nœud pour hériter du domaine de son ancêtre le plus
        proche qui en porte un : en pratique on renseigne les racines de l'arbre
        et les pathologies filles suivent. Voir content.domains.
        """

        INFECTIO = "infectio", "Infectiologie"
        CARDIO = "cardio", "Cardiologie / vasculaire"
        ENDOCRINO = "endocrino", "Endocrinologie / métabolisme"
        NEURO = "neuro", "Neurologie / psychiatrie"
        PNEUMO = "pneumo", "Pneumologie / ORL"
        GASTRO = "gastro", "Gastro-entérologie / hépatologie"
        DERMATO = "dermato", "Dermatologie"
        RHUMATO = "rhumato", "Rhumatologie / douleur"
        UROGYNECO = "urogyneco", "Urologie / gynécologie"
        ONCO = "onco", "Oncologie / hématologie"
        OPHTALMO = "ophtalmo", "Ophtalmologie / stomatologie"
        OTHER = "other", "Autre"

    domain = models.CharField(
        max_length=20,
        choices=Domain.choices,
        blank=True,
        default="",
        verbose_name="Domaine",
        help_text=(
            "Pilote la couleur et le motif de la vignette générée. Laisser vide pour hériter du parent."
        ),
    )

    panels = BaseCategory.panels + [FieldPanel("domain")]

    class Meta:
        verbose_name_plural = "Catégories maladies"

    def __str__(self) -> str:
        return self.name


@register_snippet
class CategoryMedicament(BaseCategory):
    class Meta:
        verbose_name_plural = "Catégories médicaments"
        verbose_name = "Catégorie médicament"


@register_snippet
class CategoryPharmacologie(BaseCategory):
    class Meta:
        verbose_name_plural = "Catégories pharmacologie"
        verbose_name = "Catégorie pharmacologie"


def taxonomy_model(taxonomy: str):
    if taxonomy in ("theme", "classes"):
        return CategoryTheme, "categories_theme"
    if taxonomy == "maladies":
        return CategoryMaladies, "categories_maladies"
    if taxonomy == "medicament":
        return CategoryMedicament, "categories_medicament"
    if taxonomy == "pharmacologie":
        return CategoryPharmacologie, "categories_pharmacologie"
    return None, None
