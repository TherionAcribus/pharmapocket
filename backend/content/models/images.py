from django.core.validators import RegexValidator
from django.db import models
from wagtail.admin.panels import FieldPanel
from wagtail.images.models import AbstractImage, AbstractRendition, Image
from wagtail.snippets.models import register_snippet

# Doublon volontaire de `HexColorField` (couche API) : le serializer ne protège que
# les écritures passant par `/api/thumb-overrides`, alors qu'une édition depuis
# l'admin Django/Wagtail, un `loaddata` ou un shell écrit directement en base. La
# grammaire acceptée est la même que côté API (`#RGB`, `#RRGGBB`, `#RRGGBBAA`), à
# ceci près que les espaces autour ne sont pas tolérés : le serializer les retire
# avant l'enregistrement, donc une valeur stockée n'en comporte jamais.
validate_hex_color = RegexValidator(
    regex=r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$",
    message="Couleur hexadécimale attendue (ex: #6D5BD0).",
)


class PathologyThumbOverride(models.Model):
    class Pattern(models.TextChoices):
        WAVES = "waves", "waves"
        CHEVRONS = "chevrons", "chevrons"
        DOTS = "dots", "dots"
        VLINES = "vlines", "vlines"
        DIAGONALS = "diagonals", "diagonals"
        GRID = "grid", "grid"
        CROSSHATCH = "crosshatch", "crosshatch"
        RINGS = "rings", "rings"
        PLUSES = "pluses", "pluses"
        TRIANGLES = "triangles", "triangles"

    pathology_slug = models.SlugField(max_length=140, unique=True)
    bg = models.CharField(max_length=20, validators=[validate_hex_color])
    accent = models.CharField(max_length=20, validators=[validate_hex_color])
    pattern = models.CharField(max_length=20, choices=Pattern.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Override vignette pathologie"
        verbose_name_plural = "Overrides vignettes pathologies"

    def __str__(self) -> str:
        return self.pathology_slug


@register_snippet
class ImageLicense(models.Model):
    name = models.CharField(max_length=120, unique=True)
    url = models.URLField(blank=True)
    code = models.CharField(
        max_length=50,
        blank=True,
        help_text="Facultatif (ex: CC-BY-4.0). Sert pour l'auto-complétion / filtres.",
    )

    panels = [
        FieldPanel("name"),
        FieldPanel("url"),
        FieldPanel("code"),
    ]

    class Meta:
        verbose_name = "Licence d'image"
        verbose_name_plural = "Licences d'image"

    def __str__(self) -> str:
        return self.name


class CustomImage(AbstractImage):
    credit_author = models.CharField(max_length=200, blank=True)
    credit_source = models.CharField(max_length=200, blank=True)
    credit_source_url = models.URLField(blank=True)
    credit_license = models.CharField(max_length=120, blank=True)
    credit_license_url = models.URLField(blank=True)
    license = models.ForeignKey(
        "content.ImageLicense",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="images",
        help_text="Choisir une licence préremplie (prioritaire sur le champ texte ci-dessus).",
    )

    admin_form_fields = Image.admin_form_fields + (
        "credit_author",
        "credit_source",
        "credit_source_url",
        "credit_license",
        "credit_license_url",
        "license",
    )

    def credit_text(self) -> str:
        license_label = self.license.name if self.license_id else self.credit_license
        parts = [p for p in [self.credit_author, self.credit_source, license_label] if p]
        return " · ".join(parts)


class CustomRendition(AbstractRendition):
    image = models.ForeignKey(
        "content.CustomImage",
        on_delete=models.CASCADE,
        related_name="renditions",
    )

    class Meta:
        unique_together = (("image", "filter_spec", "focal_point_key"),)
