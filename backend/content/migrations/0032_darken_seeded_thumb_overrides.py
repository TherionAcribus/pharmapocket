from django.db import migrations


# La migration 0021 a seedé ces overrides avec les couleurs de la palette
# générée de l'époque. Deux de ces fonds (`endocrino` et `cardio`) ont depuis
# été assombris côté frontend pour passer le contraste WCAG AA du label blanc
# (4.5:1, voir `evaluateThumbContrast`) : sans retouche, les vignettes de ces
# deux pathologies resteraient moins lisibles que celles de leur propre
# domaine. On ne met à jour que les lignes encore identiques au seed — une
# ligne retouchée à la main dans l'admin est une personnalisation et n'est
# pas écrasée.
SEEDED_DARKENINGS = [
    # (pathology_slug, accent du seed, ancien fond, nouveau fond)
    ("diabete", "#CFE3FF", "#2D74DA", "#246ACE"),
    ("hta", "#FFD0D0", "#D64545", "#D13030"),
]


def darken_untouched_seeds(apps, schema_editor):
    PathologyThumbOverride = apps.get_model("content", "PathologyThumbOverride")

    for pathology_slug, seed_accent, old_bg, new_bg in SEEDED_DARKENINGS:
        PathologyThumbOverride.objects.filter(
            pathology_slug=pathology_slug,
            bg__iexact=old_bg,
            accent__iexact=seed_accent,
        ).update(bg=new_bg)


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0031_alter_pathologythumboverride_accent_and_more"),
    ]

    operations = [
        migrations.RunPython(darken_untouched_seeds, migrations.RunPython.noop),
    ]
