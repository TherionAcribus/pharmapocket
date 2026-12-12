"""Import de fiches (`MicroArticlePage`) depuis un JSON éditorial.

Ce format est le contrat entre le prompt de génération
(`docs/prompt_generation_cartes.md`) et la base. Il ne contient **aucun
identifiant de base** : les sources, catégories, tags et fiches liées sont
désignés par leur nom, leur slug ou leur URL, et résolus (ou créés pour les
sources et les tags) au moment de l'import.

Les garde-fous éditoriaux (longueurs, cardinalités) sont revalidés ici : les
`max_length` des blocs StreamField ne sont appliqués que par les formulaires
Wagtail, pas à l'enregistrement.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher
from html import unescape
from typing import Any

import bleach
from anyascii import anyascii
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils.text import slugify

from .html import sanitize_rich_text
from .models import (
    CardType,
    CategoryMaladies,
    CategoryMedicament,
    CategoryPharmacologie,
    CategoryTheme,
    MicroArticleIndexPage,
    MicroArticlePage,
    MicroArticleQuestion,
    Question,
    RecapPoint,
    Source,
    Subject,
    SubjectCard,
)

# Clés acceptées à la racine d'une carte. Toute autre clé est ignorée avec un
# avertissement : c'est le signal le plus utile quand le LLM invente un champ.
CARD_KEYS = {
    "title",
    "slug",
    "card_type",
    "answer_express",
    "answer_detail",
    "key_points",
    "takeaway",
    "see_more",
    "sources",
    "links",
    "tags",
    "categories_theme",
    "categories_maladies",
    "categories_medicament",
    "categories_pharmacologie",
    "questions",
    "recap_points",
    "related_articles",
    "subject",
    "cover_image_id",
}

# Champ de la carte -> (modèle, nom de taxonomie de l'API publique). Le second
# permet au rapport de désigner la taxonomie où créer une catégorie manquante.
TAXONOMIES = {
    "categories_theme": (CategoryTheme, "theme"),
    "categories_maladies": (CategoryMaladies, "maladies"),
    "categories_medicament": (CategoryMedicament, "medicament"),
    "categories_pharmacologie": (CategoryPharmacologie, "pharmacologie"),
}

# `see_more` : blocs de type ListBlock(CharBlock) et longueur max par item.
SEE_MORE_LIST_BLOCKS = {
    "indications": 120,
    "adverse_effects": 120,
    "warnings": 140,
    "interactions": 140,
}

MAX_KEY_POINTS = 5
MAX_KEY_POINT_LEN = 90
MAX_SEE_MORE_BLOCKS = 3
MAX_SOURCES = 5
MAX_LINKS = 5
# Au-delà, deux libellés sont considérés comme le même document ou le même sujet
# écrit différemment : assez haut pour ne pas rapprocher deux sources voisines
# d'un même éditeur, assez bas pour attraper la ponctuation et les articles.
NEAR_DUPLICATE_RATIO = 0.85

ANSWER_EXPRESS_SOFT_LIMIT = 350
ANSWER_DETAIL_SOFT_LIMIT = 2000
TAKEAWAY_SOFT_LIMIT = 200


class CardImportError(Exception):
    """Interrompt l'import d'une carte ; les détails sont dans le contexte."""


@dataclass
class _Ctx:
    """Collecte erreurs et avertissements d'une carte pour un rapport unique.

    On accumule au lieu de lever à la première erreur : l'auteur du prompt doit
    pouvoir corriger tout le JSON en une passe.
    """

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    created_sources: list[str] = field(default_factory=list)
    created_tags: list[str] = field(default_factory=list)
    created_questions: int = 0
    reused_questions: int = 0
    # Catégories proposées par le LLM et absentes de l'arbre : une erreur, mais
    # une erreur *réparable* — le back-office propose de les créer.
    unknown_categories: list[dict] = field(default_factory=list)

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def _plain_len(value: str) -> int:
    """Longueur du texte visible, balises retirées."""
    return len(unescape(bleach.clean(value or "", tags=set(), strip=True)).strip())


def _clean_str(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _normalize(value: str) -> str:
    """Clé de comparaison insensible à la casse et aux accents."""
    return anyascii(value or "").strip().lower()


def _closest_name(name: str, candidates: Iterable[str]) -> str | None:
    """Nom le plus proche parmi `candidates`, au-dessus du seuil de similarité.

    Sert à signaler les quasi-doublons : sources et sujets sont des ensembles
    ouverts, on ne peut pas refuser un nom inconnu, mais « HAS — Vaccination
    zona » créé à côté de « HAS – Vaccination contre le zona » dégrade la base
    aussi sûrement qu'un tag dupliqué.
    """
    target = _normalize(name)
    if not target:
        return None

    best: str | None = None
    best_ratio = 0.0
    for candidate in candidates:
        ratio = SequenceMatcher(None, target, _normalize(candidate)).ratio()
        if ratio > best_ratio:
            best, best_ratio = candidate, ratio
    return best if best_ratio >= NEAR_DUPLICATE_RATIO else None


def _parse_date(value: Any, label: str, ctx: _Ctx) -> date | None:
    """Accepte une date bibliographique partielle.

    Un article ou un ouvrage ne porte souvent que son année : exiger un jour
    reviendrait à en faire inventer un. `Source.publication_date` étant un
    `DateField`, une date partielle est ramenée au premier jour de la période —
    convention signalée par un avertissement, pour qu'un « 2009-01-01 » affiché
    ne se lise pas comme un 1er janvier attesté.
    """
    if value in (None, ""):
        return None

    # Un JSON peut porter l'année comme un nombre.
    text = str(value).strip() if isinstance(value, (str, int)) else ""
    if not text:
        ctx.error(f"{label} : date attendue au format AAAA-MM-JJ.")
        return None

    if re.fullmatch(r"\d{4}", text):
        ctx.warn(f"{label} : année seule « {text} », enregistrée au {text}-01-01.")
        return date(int(text), 1, 1)

    if re.fullmatch(r"\d{4}-\d{2}", text):
        year, month = (int(part) for part in text.split("-"))
        if 1 <= month <= 12:
            ctx.warn(f"{label} : mois seul « {text} », enregistré au {text}-01.")
            return date(year, month, 1)

    # Format français, fréquent dans les sources francophones.
    french = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", text)
    if french:
        day, month, year = (int(part) for part in french.groups())
        try:
            return date(year, month, day)
        except ValueError:
            pass

    try:
        return date.fromisoformat(text)
    except ValueError:
        ctx.error(
            f"{label} : date invalide « {text} » (attendu AAAA-MM-JJ, "
            "ou AAAA / AAAA-MM si la source ne donne que l'année ou le mois)."
        )
        return None


def _str_list(value: Any, label: str, ctx: _Ctx) -> list[str]:
    if value in (None, ""):
        return []
    if not isinstance(value, list):
        ctx.error(f"{label} : liste de chaînes attendue.")
        return []
    items: list[str] = []
    for raw in value:
        text = _clean_str(raw)
        if not isinstance(raw, str):
            ctx.error(f"{label} : chaîne attendue, reçu {type(raw).__name__}.")
            continue
        if text:
            items.append(text)
    return items


# ---------------------------------------------------------------------------
# Résolution des objets référencés
# ---------------------------------------------------------------------------


def _resolve_tags(values: list[str], ctx: _Ctx) -> list[str]:
    """Rattache les tags au vocabulaire existant, à la casse et aux accents près.

    `taggit` compare les noms littéralement : sans ce recalage, « IEC » et « iec »
    feraient deux facettes distinctes, et l'index se dégraderait à chaque import.
    Le rattachement est signalé plutôt que silencieux.
    """
    from taggit.models import Tag

    existing = {_normalize(tag.name): tag.name for tag in Tag.objects.all()}

    resolved: list[str] = []
    for value in values:
        canonical = existing.get(_normalize(value))
        if canonical is None:
            ctx.created_tags.append(value)
            resolved.append(value)
            continue
        if canonical != value:
            ctx.warn(f"tags : « {value} » rattaché au tag existant « {canonical} ».")
        if canonical not in resolved:
            resolved.append(canonical)
    return resolved


def _resolve_taxonomy(model, values: list[str], field_name: str, taxonomy: str, ctx: _Ctx) -> list:
    """Résout des catégories par slug, par nom, ou par chemin « parent/enfant »."""
    if not values:
        return []

    nodes = list(model.objects.all())
    by_slug = {n.slug: n for n in nodes}
    by_name = {_normalize(n.name): n for n in nodes}

    resolved = []
    for raw in values:
        # Un chemin hiérarchique ne sert qu'à lever une ambiguïté de saisie :
        # seule la feuille est rattachée à la fiche.
        leaf = raw.split("/")[-1].strip()
        node = by_slug.get(leaf) or by_slug.get(slugify(leaf)) or by_name.get(_normalize(leaf))
        if node is None:
            ctx.error(
                f"{field_name} : catégorie inconnue « {raw} ». "
                "La créer depuis le rapport d'import, ou utiliser un slug existant."
            )
            ctx.unknown_categories.append(
                {
                    "field": field_name,
                    "taxonomy": taxonomy,
                    "value": raw,
                    "suggested_name": leaf,
                    "suggested_slug": slugify(leaf),
                }
            )
            continue
        if node not in resolved:
            resolved.append(node)
    return resolved


def _resolve_source(raw: Any, label: str, ctx: _Ctx, *, create_sources: bool) -> Source | None:
    """Retrouve une `Source` par URL puis par nom, ou la crée si autorisé."""
    if isinstance(raw, str):
        raw = {"name": raw}
    if not isinstance(raw, dict):
        ctx.error(f"{label} : objet source attendu.")
        return None

    name = _clean_str(raw.get("name"))
    url = _clean_str(raw.get("url"))
    if not name and not url:
        ctx.error(f"{label} : `name` (ou au minimum `url`) est obligatoire.")
        return None

    kind = _clean_str(raw.get("kind"))
    valid_kinds = {choice.value for choice in Source.SourceKind}
    if kind and kind not in valid_kinds:
        ctx.error(f"{label}.kind : valeur invalide « {kind} » (attendu : {', '.join(sorted(valid_kinds))}).")
        kind = ""

    publisher = _clean_str(raw.get("publisher"))
    author = _clean_str(raw.get("author"))
    publication_date = _parse_date(raw.get("publication_date"), f"{label}.publication_date", ctx)
    accessed_date = _parse_date(raw.get("accessed_date"), f"{label}.accessed_date", ctx)

    existing = None
    if url:
        # Une barre finale ne fait pas deux documents.
        bare = url.rstrip("/")
        existing = Source.objects.filter(Q(url__iexact=bare) | Q(url__iexact=f"{bare}/")).first()

    known: list[Source] = []
    if existing is None and name:
        known = list(Source.objects.all())
        if publisher:
            same_publisher = [s for s in known if _normalize(s.publisher) == _normalize(publisher)]
            pool = same_publisher or known
        else:
            pool = known
        existing = next((s for s in pool if _normalize(s.name) == _normalize(name)), None)

    if existing is not None:
        if name and existing.name != name:
            ctx.warn(f"{label} : rattaché à la source existante « {existing.name} » (#{existing.id}).")
        return existing

    if not create_sources:
        ctx.error(f"{label} : source inconnue « {name or url} » et création de sources désactivée.")
        return None
    if not name:
        ctx.error(f"{label} : `name` est obligatoire pour créer une nouvelle source.")
        return None

    near = _closest_name(name, [s.name for s in known])
    if near is not None:
        ctx.warn(
            f"{label} : nouvelle source « {name} », très proche de « {near} » déjà "
            "en base — vérifier qu'il ne s'agit pas du même document."
        )

    source = Source.objects.create(
        name=name[:200],
        kind=kind,
        url=url,
        publisher=publisher[:200],
        author=author[:200],
        publication_date=publication_date,
        accessed_date=accessed_date,
        notes=_clean_str(raw.get("notes")),
    )
    ctx.created_sources.append(source.name)
    return source


def _build_reference(raw: Any, label: str, ctx: _Ctx, *, create_sources: bool) -> dict | None:
    """Construit la valeur d'un `ReferenceBlock` (source + note + page)."""
    if isinstance(raw, str):
        raw = {"source": {"name": raw}}
    if not isinstance(raw, dict):
        ctx.error(f"{label} : objet référence attendu.")
        return None

    # Tolère la forme aplatie {name, url, ...} en plus de {source: {...}}.
    source_raw = raw.get("source", raw)
    source = _resolve_source(source_raw, f"{label}.source", ctx, create_sources=create_sources)
    if source is None:
        return None

    return {
        "source": source,
        "note": _clean_str(raw.get("note")),
        "page": _clean_str(raw.get("page"))[:60],
    }


def _resolve_card(slug_or_title: str, batch: dict[str, MicroArticlePage]) -> MicroArticlePage | None:
    """Cherche une fiche dans le lot en cours puis en base."""
    key = slugify(slug_or_title)
    if key in batch:
        return batch[key]
    return MicroArticlePage.objects.filter(slug=key).first()


# ---------------------------------------------------------------------------
# Construction des champs
# ---------------------------------------------------------------------------


def _build_key_points(raw: Any, ctx: _Ctx) -> list[tuple[str, str]]:
    points = _str_list(raw, "key_points", ctx)
    if len(points) > MAX_KEY_POINTS:
        ctx.error(f"key_points : {len(points)} items pour un maximum de {MAX_KEY_POINTS}.")
        points = points[:MAX_KEY_POINTS]
    for point in points:
        if len(point) > MAX_KEY_POINT_LEN:
            ctx.error(f"key_points : « {point[:40]}… » dépasse {MAX_KEY_POINT_LEN} caractères.")
    return [("point", point) for point in points]


def _build_sources(raw: Any, ctx: _Ctx, *, create_sources: bool) -> list[tuple[str, dict]]:
    if not isinstance(raw, list) or not raw:
        ctx.error("sources : au moins une source est obligatoire.")
        return []
    if len(raw) > MAX_SOURCES:
        ctx.error(f"sources : {len(raw)} entrées pour un maximum de {MAX_SOURCES}.")
        raw = raw[:MAX_SOURCES]

    blocks = []
    for i, item in enumerate(raw):
        value = _build_reference(item, f"sources[{i}]", ctx, create_sources=create_sources)
        if value is not None:
            blocks.append(("reference", value))
    return blocks


def _build_links(raw: Any, ctx: _Ctx) -> list[tuple[str, dict]]:
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        ctx.error("links : liste attendue.")
        return []
    if len(raw) > MAX_LINKS:
        ctx.error(f"links : {len(raw)} entrées pour un maximum de {MAX_LINKS}.")
        raw = raw[:MAX_LINKS]

    blocks = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            ctx.error(f"links[{i}] : objet attendu.")
            continue
        title = _clean_str(item.get("title"))
        url = _clean_str(item.get("url"))
        if not title or not url:
            ctx.error(f"links[{i}] : `title` et `url` sont obligatoires.")
            continue
        if not url.startswith(("http://", "https://")):
            ctx.error(f"links[{i}].url : URL absolue http(s) attendue.")
            continue
        value = {
            "title": title[:120],
            "url": url,
            "type": _clean_str(item.get("type"))[:40],
            "source": _clean_str(item.get("source"))[:120],
        }
        link_date = _parse_date(item.get("date"), f"links[{i}].date", ctx)
        if link_date is not None:
            value["date"] = link_date
        blocks.append(("link", value))
    return blocks


def _build_see_more(raw: Any, ctx: _Ctx, *, create_sources: bool) -> list[tuple[str, Any]]:
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        ctx.error("see_more : liste de blocs attendue.")
        return []
    if len(raw) > MAX_SEE_MORE_BLOCKS:
        ctx.error(f"see_more : {len(raw)} blocs pour un maximum de {MAX_SEE_MORE_BLOCKS}.")
        raw = raw[:MAX_SEE_MORE_BLOCKS]

    blocks: list[tuple[str, Any]] = []
    for i, item in enumerate(raw):
        label = f"see_more[{i}]"
        if not isinstance(item, dict):
            ctx.error(f"{label} : objet {{type, value}} attendu.")
            continue

        block_type = _clean_str(item.get("type"))
        value = item.get("value")

        if block_type == "detail":
            text = sanitize_rich_text(value) if isinstance(value, str) else ""
            if not text:
                ctx.error(f"{label}.value : texte HTML attendu.")
                continue
            blocks.append(("detail", text))

        elif block_type == "mechanism_3_steps":
            if not isinstance(value, dict):
                ctx.error(f"{label}.value : objet {{target, action, consequence}} attendu.")
                continue
            limits = {"target": 120, "action": 180, "consequence": 180}
            struct = {}
            for key, limit in limits.items():
                text = _clean_str(value.get(key))
                if not text:
                    ctx.error(f"{label}.value.{key} : obligatoire.")
                elif len(text) > limit:
                    ctx.error(f"{label}.value.{key} : dépasse {limit} caractères.")
                struct[key] = text
            blocks.append(("mechanism_3_steps", struct))

        elif block_type in SEE_MORE_LIST_BLOCKS:
            limit = SEE_MORE_LIST_BLOCKS[block_type]
            items = _str_list(value, f"{label}.value", ctx)
            if not 1 <= len(items) <= 8:
                ctx.error(f"{label}.value : entre 1 et 8 items attendus.")
            for entry in items:
                if len(entry) > limit:
                    ctx.error(f"{label}.value : « {entry[:40]}… » dépasse {limit} caractères.")
            blocks.append((block_type, items[:8]))

        elif block_type == "monitoring":
            if not isinstance(value, dict):
                ctx.error(f"{label}.value : objet {{what, why}} attendu.")
                continue
            what = _clean_str(value.get("what"))
            why = _clean_str(value.get("why"))
            if not what or not why:
                ctx.error(f"{label}.value : `what` et `why` sont obligatoires.")
            if len(what) > 140:
                ctx.error(f"{label}.value.what : dépasse 140 caractères.")
            if len(why) > 200:
                ctx.error(f"{label}.value.why : dépasse 200 caractères.")
            blocks.append(("monitoring", {"what": what, "why": why}))

        elif block_type == "references":
            if not isinstance(value, list) or not value:
                ctx.error(f"{label}.value : liste d'au moins une référence attendue.")
                continue
            refs = []
            for j, entry in enumerate(value[:8]):
                ref = _build_reference(entry, f"{label}.value[{j}]", ctx, create_sources=create_sources)
                if ref is not None:
                    refs.append(ref)
            if refs:
                blocks.append(("references", refs))

        elif block_type == "final_summary":
            text = _clean_str(value)
            if not text:
                ctx.error(f"{label}.value : phrase attendue.")
                continue
            if len(text) > 220:
                ctx.error(f"{label}.value : dépasse 220 caractères.")
            blocks.append(("final_summary", text))

        elif block_type == "image":
            # Réservé à un import manuel : le LLM ne connaît pas les images.
            if not isinstance(value, dict):
                ctx.error(f"{label}.value : objet {{image_id, caption}} attendu.")
                continue
            image = _resolve_image(value.get("image_id"), f"{label}.value.image_id", ctx)
            if image is None:
                continue
            blocks.append(("image", {"image": image, "caption": _clean_str(value.get("caption"))[:200]}))

        else:
            ctx.error(
                f"{label}.type : bloc inconnu « {block_type} ». Types acceptés : "
                "detail, mechanism_3_steps, indications, adverse_effects, warnings, "
                "interactions, monitoring, references, final_summary, image."
            )

    return blocks


def _resolve_image(image_id: Any, label: str, ctx: _Ctx):
    from wagtail.images import get_image_model

    if image_id in (None, ""):
        ctx.error(f"{label} : identifiant d'image attendu.")
        return None
    try:
        image_id = int(image_id)
    except (TypeError, ValueError):
        ctx.error(f"{label} : entier attendu.")
        return None
    image = get_image_model().objects.filter(id=image_id).first()
    if image is None:
        ctx.error(f"{label} : image {image_id} introuvable.")
    return image


def _question_payload_field(field_name: str) -> str:
    """Nom du champ du modèle ramené à la clé du JSON d'import, pour des
    messages d'erreur directement utilisables par l'auteur du fichier."""
    if field_name == "true_false_correct":
        return "correct"
    if field_name.startswith("qcm_answer_"):
        try:
            return f"answers[{int(field_name.rsplit('_', 1)[1]) - 1}]"
        except ValueError:
            pass
    return field_name


def _question_differences(existing: Question, qtype: str, fields: dict[str, Any]) -> list[str]:
    """Différences significatives entre une question en base et son contenu réimporté.

    La question existante n'est jamais modifiée (elle peut être partagée entre
    plusieurs fiches) : ces éléments alimentent un avertissement pour que le
    rédacteur tranche en connaissance de cause.
    """
    differences: list[str] = []
    tf_labels = {
        Question.TrueFalseCorrect.TRUE: "vrai",
        Question.TrueFalseCorrect.FALSE: "faux",
    }

    if qtype == Question.QuestionType.QCM:
        imported_correct = Question._normalized_answer(fields.get("qcm_answer_1", ""))
        current_correct = Question._normalized_answer(existing.qcm_answer_1)
        if imported_correct != current_correct:
            differences.append(f"bonne réponse différente (« {existing.qcm_answer_1} » en base)")
        else:
            imported = sorted(
                Question._normalized_answer(fields.get(f"qcm_answer_{n}", "")) for n in range(1, 5)
            )
            current = sorted(
                Question._normalized_answer(getattr(existing, f"qcm_answer_{n}")) for n in range(1, 5)
            )
            if imported != current:
                differences.append("propositions différentes")
    elif qtype == Question.QuestionType.TRUE_FALSE:
        imported_correct = fields.get("true_false_correct")
        if imported_correct and imported_correct != existing.true_false_correct:
            differences.append(
                "bonne réponse différente "
                f"(« {tf_labels.get(existing.true_false_correct, existing.true_false_correct)} » en base, "
                f"« {tf_labels.get(imported_correct, imported_correct)} » importé)"
            )

    imported_explanation = _clean_str(fields.get("explanation"))
    if imported_explanation and imported_explanation != (existing.explanation or "").strip():
        differences.append("explication différente")

    if fields.get("difficulty") and fields["difficulty"] != existing.difficulty:
        differences.append(
            f"difficulté différente ({existing.difficulty} en base, {fields['difficulty']} importé)"
        )

    source = fields.get("source")
    if source is not None and source.id != existing.source_id:
        differences.append("source différente")

    return differences


def _build_questions(raw: Any, ctx: _Ctx, *, create_sources: bool) -> list[Question]:
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        ctx.error("questions : liste attendue.")
        return []

    questions: list[Question] = []
    for i, item in enumerate(raw):
        label = f"questions[{i}]"
        if not isinstance(item, dict):
            ctx.error(f"{label} : objet attendu.")
            continue

        prompt = _clean_str(item.get("prompt"))
        if not prompt:
            ctx.error(f"{label}.prompt : obligatoire.")
            continue
        if len(prompt) > 500:
            ctx.error(f"{label}.prompt : dépasse 500 caractères.")
            continue

        qtype = _clean_str(item.get("type"))
        if qtype not in {c.value for c in Question.QuestionType}:
            ctx.error(f"{label}.type : attendu « qcm » ou « true_false ».")
            continue

        difficulty = item.get("difficulty", 3)
        if isinstance(difficulty, bool) or (isinstance(difficulty, float) and not difficulty.is_integer()):
            ctx.error(f"{label}.difficulty : entier entre 1 et 5 attendu.")
            continue
        try:
            difficulty = int(difficulty)
        except (TypeError, ValueError):
            ctx.error(f"{label}.difficulty : entier entre 1 et 5 attendu.")
            continue
        if not 1 <= difficulty <= 5:
            ctx.error(f"{label}.difficulty : valeur entre 1 et 5 attendue.")
            continue

        fields: dict[str, Any] = {
            "type": qtype,
            "explanation": _clean_str(item.get("explanation")),
            "difficulty": difficulty,
        }

        if qtype == Question.QuestionType.QCM:
            answers = item.get("answers")
            if isinstance(answers, list):
                answers = [_clean_str(a) for a in answers]
            else:
                answers = [_clean_str(item.get(f"qcm_answer_{n}")) for n in range(1, 5)]
            if len(answers) != 4 or not all(answers):
                ctx.error(
                    f"{label}.answers : 4 propositions attendues, la bonne réponse en première position."
                )
                continue
            if any(len(a) > 200 for a in answers):
                ctx.error(f"{label}.answers : chaque proposition doit tenir en 200 caractères.")
                continue
            for n, answer in enumerate(answers, start=1):
                fields[f"qcm_answer_{n}"] = answer
        else:
            correct_value = item.get("correct")
            if correct_value in (None, ""):
                correct_value = item.get("true_false_correct")
            if isinstance(correct_value, bool):
                correct = (
                    Question.TrueFalseCorrect.TRUE if correct_value else Question.TrueFalseCorrect.FALSE
                )
            else:
                normalized = _clean_str(correct_value).lower()
                if normalized in ("vrai", "true"):
                    correct = Question.TrueFalseCorrect.TRUE
                elif normalized in ("faux", "false"):
                    correct = Question.TrueFalseCorrect.FALSE
                else:
                    ctx.error(f"{label}.correct : attendu « true » ou « false ».")
                    continue
            fields["true_false_correct"] = correct

        source_raw = item.get("source")
        if source_raw:
            source = _resolve_source(source_raw, f"{label}.source", ctx, create_sources=create_sources)
            if source is not None:
                fields["source"] = source

        existing = Question.objects.filter(prompt=prompt, type=qtype).first()
        if existing is not None:
            differences = _question_differences(existing, qtype, fields)
            if differences:
                ctx.warn(
                    f"{label} : question existante réutilisée sans modification, mais le contenu "
                    f"importé en diffère ({'; '.join(differences)})."
                )
            ctx.reused_questions += 1
            questions.append(existing)
            continue

        question = Question(prompt=prompt, **fields)
        try:
            question.full_clean()
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field_name, messages in exc.message_dict.items():
                    payload_name = _question_payload_field(field_name)
                    for message in messages:
                        ctx.error(f"{label}.{payload_name} : {message}")
            else:
                for message in exc.messages:
                    ctx.error(f"{label} : {message}")
            continue
        question.save()
        ctx.created_questions += 1
        questions.append(question)

    return questions


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------


def _import_one(
    index: int,
    payload: Any,
    batch: dict[str, MicroArticlePage],
    *,
    publish: bool,
    create_sources: bool,
    on_existing: str,
    owner=None,
) -> dict:
    ctx = _Ctx()

    if not isinstance(payload, dict):
        return {"index": index, "ok": False, "errors": ["La carte doit être un objet JSON."], "warnings": []}

    unknown = sorted(set(payload) - CARD_KEYS)
    if unknown:
        ctx.warn(f"Champs ignorés : {', '.join(unknown)}.")

    title = _clean_str(payload.get("title"))
    if not title:
        ctx.error("title : obligatoire (formuler une question).")
    elif len(title) > 255:
        ctx.error("title : dépasse 255 caractères.")

    slug = slugify(_clean_str(payload.get("slug")) or title)
    existing: MicroArticlePage | None = None
    if not slug:
        ctx.error("slug : impossible à dériver du titre.")
    elif slug in batch:
        ctx.error(f"slug : « {slug} » est en double dans ce lot.")
    else:
        existing = MicroArticlePage.objects.filter(slug=slug).first()
        if existing is not None and on_existing != "update":
            ctx.error(
                f"slug : « {slug} » est déjà pris par la fiche #{existing.id} « {existing.title} ». "
                "Activer la mise à jour pour réécrire cette fiche."
            )

    card_type = _clean_str(payload.get("card_type")) or CardType.STANDARD
    if card_type not in {c.value for c in CardType}:
        ctx.error(f"card_type : valeur invalide « {card_type} » (standard, recap ou detail).")
        card_type = CardType.STANDARD

    answer_express = sanitize_rich_text(payload.get("answer_express"))
    if not _plain_len(answer_express):
        ctx.error("answer_express : obligatoire (une phrase construite, pas de puces).")
    elif _plain_len(answer_express) > ANSWER_EXPRESS_SOFT_LIMIT:
        ctx.warn(
            f"answer_express : {_plain_len(answer_express)} caractères (cible ≈ {ANSWER_EXPRESS_SOFT_LIMIT})."
        )

    # `answer_detail` est servi par l'API en tête de `see_more` : c'est le
    # développement long de la fiche, hors des blocs structurés.
    answer_detail = sanitize_rich_text(payload.get("answer_detail"))
    if answer_detail and _plain_len(answer_detail) > ANSWER_DETAIL_SOFT_LIMIT:
        ctx.warn(
            f"answer_detail : {_plain_len(answer_detail)} caractères (cible ≈ {ANSWER_DETAIL_SOFT_LIMIT})."
        )

    takeaway = sanitize_rich_text(payload.get("takeaway"))
    if takeaway and _plain_len(takeaway) > TAKEAWAY_SOFT_LIMIT:
        ctx.warn(f"takeaway : {_plain_len(takeaway)} caractères (cible ≈ {TAKEAWAY_SOFT_LIMIT}).")

    key_points = _build_key_points(payload.get("key_points"), ctx)
    sources = _build_sources(payload.get("sources"), ctx, create_sources=create_sources)
    links = _build_links(payload.get("links"), ctx)
    see_more = _build_see_more(payload.get("see_more"), ctx, create_sources=create_sources)

    categories: dict[str, list] = {}
    theme_values: list[str] = []
    for field_name, (model, taxonomy) in TAXONOMIES.items():
        values = _str_list(payload.get(field_name), field_name, ctx)
        if field_name == "categories_theme":
            theme_values = values
        categories[field_name] = _resolve_taxonomy(model, values, field_name, taxonomy, ctx)
    # Une catégorie non résolue a déjà produit son message : ne pas le doubler.
    if not theme_values:
        ctx.error("categories_theme : au moins une catégorie thème est obligatoire.")

    tags = _resolve_tags(_str_list(payload.get("tags"), "tags", ctx), ctx)

    cover_image = None
    if payload.get("cover_image_id") not in (None, ""):
        cover_image = _resolve_image(payload.get("cover_image_id"), "cover_image_id", ctx)

    recap_points_raw = payload.get("recap_points") or []
    if recap_points_raw and card_type != CardType.RECAP:
        ctx.warn("recap_points : ignorés, la carte n'est pas de type « recap ».")
        recap_points_raw = []

    parent = MicroArticleIndexPage.objects.first()
    if parent is None and existing is None:
        ctx.error("Aucune page d'index de micro-articles n'existe : créez-la d'abord dans Wagtail.")

    questions = (
        _build_questions(payload.get("questions"), ctx, create_sources=create_sources)
        if not ctx.errors
        else []
    )

    if ctx.errors:
        return {
            "index": index,
            "ok": False,
            "title": title,
            "slug": slug,
            "errors": ctx.errors,
            "warnings": ctx.warnings,
            "unknown_categories": ctx.unknown_categories,
        }

    # En mise à jour, le JSON fait autorité : tout champ éditorial est réécrit,
    # y compris pour l'effacer. Seule l'illustration est préservée quand le JSON
    # n'en parle pas — elle est toujours ajoutée à la main après coup.
    updating = existing is not None
    page = existing if updating else MicroArticlePage(owner=owner, live=False)

    page.title = title
    page.slug = slug
    page.card_type = card_type
    page.answer_express = answer_express
    page.answer_detail = answer_detail
    page.takeaway = takeaway
    page.key_points = key_points
    page.sources = sources
    page.links = links
    page.see_more = see_more
    if cover_image is not None or not updating:
        page.cover_image = cover_image

    # Modelcluster accepte relations M2M et enfants avant le premier save :
    # `add_child` (ou `save`) les persiste ensuite en une fois.
    for field_name, nodes in categories.items():
        getattr(page, field_name).set(nodes)
    page.tags.clear()
    if tags:
        page.tags.add(*tags)
    page.microarticle_questions.set([MicroArticleQuestion(question=question) for question in questions])

    recap_points: list[RecapPoint] = []
    for i, item in enumerate(recap_points_raw):
        if isinstance(item, str):
            item = {"text": item}
        if not isinstance(item, dict):
            ctx.warn(f"recap_points[{i}] : ignoré (objet attendu).")
            continue
        text = _clean_str(item.get("text"))
        if not text:
            ctx.warn(f"recap_points[{i}] : ignoré (texte vide).")
            continue
        detail_slug = _clean_str(item.get("detail_card_slug"))
        detail_card = _resolve_card(detail_slug, batch) if detail_slug else None
        if detail_slug and detail_card is None:
            ctx.warn(f"recap_points[{i}] : fiche détail « {detail_slug} » introuvable, point créé sans lien.")
        recap_points.append(RecapPoint(text=text[:200], detail_card=detail_card))
    page.recap_points.set(recap_points)

    resolved = []
    for ref in _str_list(payload.get("related_articles"), "related_articles", ctx):
        other = _resolve_card(ref, batch)
        if other is None or other.slug == slug:
            ctx.warn(f"related_articles : « {ref} » introuvable, ignoré.")
            continue
        resolved.append(other)
    # `set([])` est significatif en mise à jour : il retire les liens obsolètes.
    page.related_articles.set(resolved)

    if not updating:
        parent.add_child(instance=page)
    elif not page.live:
        page.save()
    # Fiche déjà publiée : `save()` écrirait directement la version en ligne. La
    # mise à jour ne part donc qu'en révision, et n'atteint le public que si
    # `publish` est demandé — ou depuis Wagtail après relecture.

    subject_payload = payload.get("subject")
    subject_name = None
    created_subject = False
    if subject_payload:
        if isinstance(subject_payload, str):
            subject_payload = {"name": subject_payload}
        if isinstance(subject_payload, dict):
            name = _clean_str(subject_payload.get("name"))
            subject_slug = slugify(_clean_str(subject_payload.get("slug")) or name)
            subject = Subject.objects.filter(slug=subject_slug).first() if subject_slug else None
            if subject is None and name:
                known_subjects = list(Subject.objects.all())
                subject = next((s for s in known_subjects if _normalize(s.name) == _normalize(name)), None)
                if subject is None:
                    near = _closest_name(name, [s.name for s in known_subjects])
                    if near is not None:
                        ctx.warn(
                            f"subject : nouveau sujet « {name} », très proche de « {near} » "
                            "déjà en base — vérifier qu'il ne s'agit pas du même sujet."
                        )
                    subject = Subject.objects.create(name=name[:120], slug=subject_slug)
                    created_subject = True
            if subject is None:
                ctx.warn("subject : ignoré (ni `slug` connu, ni `name`).")
            else:
                label = _clean_str(subject_payload.get("label"))[:120]
                link = SubjectCard.objects.filter(subject=subject, microarticle=page).first()
                if link is None:
                    last = SubjectCard.objects.filter(subject=subject).order_by("-sort_order").first()
                    SubjectCard.objects.create(
                        subject=subject,
                        microarticle=page,
                        label=label,
                        sort_order=(last.sort_order + 1) if last else 0,
                    )
                elif link.label != label:
                    # Réimport : le libellé peut changer, pas la position.
                    link.label = label
                    link.save(update_fields=["label"])
                subject_name = subject.name
        else:
            ctx.warn("subject : ignoré (objet ou chaîne attendus).")

    revision = page.save_revision(user=owner)
    if publish:
        # `owner` sert à tracer l'auteur dans le journal Wagtail ; les droits sont
        # déjà vérifiés en amont (staff), et un membre du staff n'a pas forcément
        # de permission de publication sur l'arbre de pages.
        revision.publish(user=owner, skip_permission_checks=True)

    batch[page.slug] = page

    return {
        "index": index,
        "ok": True,
        "id": page.id,
        "slug": page.slug,
        "title": page.title,
        "card_type": page.card_type,
        "status": "published" if publish else "draft",
        "action": "updated" if updating else "created",
        "subject": subject_name,
        "created_subject": created_subject,
        "created_sources": ctx.created_sources,
        "created_tags": ctx.created_tags,
        "created_questions": ctx.created_questions,
        "reused_questions": ctx.reused_questions,
        "tags": tags,
        "errors": [],
        "warnings": ctx.warnings,
        "unknown_categories": [],
    }


def import_cards(
    cards: Any,
    *,
    publish: bool = False,
    dry_run: bool = False,
    create_sources: bool = True,
    on_existing: str = "error",
    owner=None,
) -> dict:
    """Importe un lot de fiches ; tout ou rien.

    `dry_run` exécute réellement l'import (résolution des sources, catégories et
    fiches liées comprise) puis annule la transaction : c'est la seule
    validation qui couvre les mêmes cas que l'import réel.

    `on_existing="update"` réécrit la fiche portant le même slug au lieu de la
    refuser : le JSON fait alors autorité sur tous les champs éditoriaux.
    """
    if isinstance(cards, dict):
        cards = cards.get("cards", [cards])
    if not isinstance(cards, list):
        return {
            "ok": False,
            "dry_run": dry_run,
            "results": [],
            "unknown_categories": [],
            "detail": "Le JSON doit être une carte ou une liste de cartes.",
        }
    if not cards:
        return {
            "ok": False,
            "dry_run": dry_run,
            "results": [],
            "unknown_categories": [],
            "detail": "Aucune carte à importer.",
        }

    results: list[dict] = []
    batch: dict[str, MicroArticlePage] = {}

    with transaction.atomic():
        for index, payload in enumerate(cards):
            try:
                # Point de sauvegarde par carte : une erreur d'intégrité sur une
                # carte ne doit pas empêcher de valider les suivantes.
                with transaction.atomic():
                    result = _import_one(
                        index,
                        payload,
                        batch,
                        publish=publish,
                        create_sources=create_sources,
                        on_existing=on_existing,
                        owner=owner,
                    )
                    if not result["ok"]:
                        raise CardImportError
            except CardImportError:
                pass
            except Exception as exc:  # noqa: BLE001 - remonté tel quel dans le rapport
                result = {
                    "index": index,
                    "ok": False,
                    "errors": [f"Erreur inattendue : {exc}"],
                    "warnings": [],
                    "unknown_categories": [],
                }
            results.append(result)

        ok = all(r["ok"] for r in results)
        if dry_run or not ok:
            transaction.set_rollback(True)

    return {
        "ok": ok,
        "dry_run": dry_run,
        "published": publish and ok and not dry_run,
        "imported": sum(1 for r in results if r["ok"]) if ok and not dry_run else 0,
        "updated": sum(1 for r in results if r.get("action") == "updated") if ok and not dry_run else 0,
        "unknown_categories": _aggregate_unknown_categories(results),
        "results": results,
    }


def _aggregate_unknown_categories(results: list[dict]) -> list[dict]:
    """Dédoublonne les catégories manquantes du lot.

    Le back-office en fait un formulaire de création : une même catégorie citée
    par trois fiches ne doit apparaître qu'une fois.
    """
    seen: set[tuple[str, str]] = set()
    aggregated: list[dict] = []
    for result in results:
        for entry in result.get("unknown_categories", []):
            key = (entry["taxonomy"], entry["suggested_slug"])
            if key in seen:
                continue
            seen.add(key)
            aggregated.append(entry)
    return aggregated
