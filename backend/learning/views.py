from __future__ import annotations

from datetime import datetime

from content.models import Deck, DeckCard, MicroArticlePage
from content.serializers import MicroArticleCardSerializer, ReadStateMapSerializer
from content.serializers.inputs import ReadStateQuerySerializer
from django.db import transaction
from django.db.models.functions import TruncDate
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import CardSRSState, LearningEvent, LessonProgress
from .serializers import (
    DailyDoseSerializer,
    RetentionReportSerializer,
    LessonProgressSerializer,
    LessonProgressUpdateSerializer,
    ProgressImportResponseSerializer,
    ProgressImportSerializer,
    SRSCountsQuerySerializer,
    SRSCountsSerializer,
    SRSNextQuerySerializer,
    SRSNextSerializer,
    SRSReviewSerializer,
    SRSStreakSerializer,
)
from .srs import next_review_state
from .retention import compute_retention
from .streak import compute_streak


def _clamp_to_now(value: datetime | None, now: datetime) -> datetime | None:
    """Plafonne un horodatage venu du client a l heure serveur.

    `updated_at` est lu sur l horloge de l appareil : une horloge en avance
    produirait un horodatage futur qui gagnerait toutes les resolutions de
    conflit suivantes, gelant la ligne jusqu a ce que le temps reel rattrape.
    On ne fait que plafonner, jamais avancer : un appareil hors ligne depuis
    trois jours garde bien sa date passee et perd donc face a plus recent.
    """

    if value is None:
        return None
    return min(value, now)


def _merge_progress(
    *,
    existing: LessonProgress | None,
    incoming: dict,
    now: datetime,
) -> LessonProgress:
    """Merge une progression entrante dans l existante.

    Le client envoie toujours un `time_ms` cumule (il accumule les deltas
    localement), donc le merge prend le max et jamais la somme : additionner
    reinjecterait a chaque sync le total deja stocke cote serveur.
    """

    incoming_updated_at: datetime = _clamp_to_now(incoming["updated_at"], now)

    if existing is None:
        return LessonProgress(
            seen=incoming.get("seen", False),
            completed=incoming.get("completed", False),
            percent=incoming.get("percent", 0),
            time_ms=incoming.get("time_ms", 0),
            score_best=incoming.get("score_best"),
            score_last=incoming.get("score_last"),
            updated_at=incoming_updated_at,
            last_seen_at=_clamp_to_now(incoming.get("last_seen_at"), now),
        )

    # Une ligne deja polluee par une horloge en avance (ecrite avant ce
    # plafonnement) est ramenee a `now`, sinon elle resterait gagnante face a
    # tout ce que les appareils enverront d ici la date future stockee.
    existing_updated_at = min(existing.updated_at, now)

    if incoming_updated_at > existing_updated_at:
        existing.seen = incoming.get("seen", existing.seen)
        existing.completed = incoming.get("completed", existing.completed)
        existing.percent = incoming.get("percent", existing.percent)
        existing.score_last = incoming.get("score_last", existing.score_last)
        if "last_seen_at" in incoming:
            existing.last_seen_at = _clamp_to_now(incoming["last_seen_at"], now)

    incoming_time_ms = incoming.get("time_ms")
    if incoming_time_ms is not None:
        existing.time_ms = max(existing.time_ms, incoming_time_ms)

    incoming_score_best = incoming.get("score_best")
    if incoming_score_best is not None:
        existing.score_best = (
            incoming_score_best
            if existing.score_best is None
            else max(existing.score_best, incoming_score_best)
        )

    existing.updated_at = max(existing_updated_at, incoming_updated_at)
    return existing


def _public_microarticle_by_id(microarticle_id: int, *, select_cover: bool = False):
    queryset = MicroArticlePage.objects.live().public().filter(id=microarticle_id)
    if select_cover:
        queryset = queryset.select_related("cover_image")
    return queryset.specific().first()


def _journal_read_completion(*, user, lesson, was_completed: bool, merged: LessonProgress, device_id: str = ""):
    """Journalise la transition vers « lu », et rien d'autre.

    Seule la bascule `completed` False → True écrit un événement : les syncs
    répétées d'une fiche déjà lue ne doivent pas compter plusieurs fois, et la
    dose du jour dédoublonne de toute façon par fiche. L'événement emporte le
    `device_id` quand l'écriture vient de l'import — la vue unitaire ne le
    transporte pas, la colonne reste vide sans gravité.
    """

    if was_completed or not merged.completed:
        return
    LearningEvent.objects.create(
        user=user,
        device_id=device_id,
        type="card_read",
        lesson=lesson,
        payload={"source": "progress_sync"},
    )


class ProgressListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="learning_progress_list",
        responses=LessonProgressSerializer(many=True),
    )
    def get(self, request):
        rows = (
            LessonProgress.objects.filter(
                user=request.user,
                lesson_id__in=MicroArticlePage.objects.live().public().values_list("id", flat=True),
            )
            .select_related("lesson")
            .order_by("lesson_id")
        )
        data = [
            {
                "lesson_id": r.lesson_id,
                "seen": r.seen,
                "completed": r.completed,
                "percent": r.percent,
                "time_ms": r.time_ms,
                "score_best": r.score_best,
                "score_last": r.score_last,
                "updated_at": r.updated_at,
                "last_seen_at": r.last_seen_at,
            }
            for r in rows
        ]
        serializer = LessonProgressSerializer(data, many=True)
        return Response(serializer.data)


class ProgressUpsertView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="learning_progress_update",
        request=LessonProgressUpdateSerializer,
        responses=LessonProgressSerializer,
    )
    def patch(self, request, lesson_id: int):
        serializer = LessonProgressUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        lesson = _public_microarticle_by_id(lesson_id)
        if lesson is None:
            return Response({"detail": "Lesson not found."}, status=404)

        payload = serializer.validated_data
        now = timezone.now()

        with transaction.atomic():
            existing = (
                LessonProgress.objects.select_for_update()
                .filter(user=request.user, lesson_id=lesson_id)
                .first()
            )

            was_completed = bool(existing.completed) if existing else False
            merged = _merge_progress(existing=existing, incoming=payload, now=now)
            merged.user = request.user
            merged.lesson = lesson
            merged.save()
            _journal_read_completion(
                user=request.user, lesson=lesson, was_completed=was_completed, merged=merged
            )

        return Response(
            {
                "lesson_id": merged.lesson_id,
                "seen": merged.seen,
                "completed": merged.completed,
                "percent": merged.percent,
                "time_ms": merged.time_ms,
                "score_best": merged.score_best,
                "score_last": merged.score_last,
                "updated_at": merged.updated_at,
                "last_seen_at": merged.last_seen_at,
            }
        )


class ProgressImportView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="learning_progress_import",
        request=ProgressImportSerializer,
        responses=ProgressImportResponseSerializer,
    )
    def post(self, request):
        serializer = ProgressImportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        lessons: dict[str, dict] = serializer.validated_data["lessons"]

        imported = 0
        updated = 0
        # Un seul `now` pour tout le lot : les fiches d un meme import sont
        # plafonnees de facon coherente entre elles.
        now = timezone.now()

        with transaction.atomic():
            for lesson_id_str, incoming in lessons.items():
                try:
                    lesson_id = int(lesson_id_str)
                except ValueError:
                    continue

                lesson = _public_microarticle_by_id(lesson_id)
                if lesson is None:
                    continue

                existing = (
                    LessonProgress.objects.select_for_update()
                    .filter(user=request.user, lesson_id=lesson_id)
                    .first()
                )

                before_updated_at = existing.updated_at if existing else None
                was_completed = bool(existing.completed) if existing else False
                merged = _merge_progress(existing=existing, incoming=incoming, now=now)
                merged.user = request.user
                merged.lesson = lesson
                merged.save()
                _journal_read_completion(
                    user=request.user,
                    lesson=lesson,
                    was_completed=was_completed,
                    merged=merged,
                    device_id=serializer.validated_data.get("device_id", ""),
                )

                imported += 1
                if before_updated_at is None or merged.updated_at > before_updated_at:
                    updated += 1

        return Response({"imported": imported, "updated": updated})


class MicroArticleReadStateView(APIView):
    """Projection en lecture seule de `LessonProgress.completed`, indexée par slug.

    La progression (`/api/v1/learning/progress/`) est la seule source de vérité :
    cette vue existe uniquement parce que le feed raisonne en slugs et non en
    `lesson_id`. Les écritures passent par le sync de progression.

    POST malgré la lecture seule : le feed accumule les slugs au fil du
    défilement infini et une liste en query string finit par dépasser la limite
    de longueur d'URL des serveurs et proxys. Le corps de requête n'a pas cette
    limite, et la taille du lot reste bornée par `READ_STATE_MAX_SLUGS`.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="content_read_state_list",
        request=ReadStateQuerySerializer,
        responses=ReadStateMapSerializer,
    )
    def post(self, request):
        serializer = ReadStateQuerySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        slugs = serializer.validated_data["slugs"]
        if not slugs:
            return Response({"items": {}})

        pages = MicroArticlePage.objects.live().public().filter(slug__in=slugs)
        slug_by_id = {p.id: p.slug for p in pages}

        completed_ids = LessonProgress.objects.filter(
            user=request.user,
            lesson_id__in=list(slug_by_id),
            completed=True,
        ).values_list("lesson_id", flat=True)

        # Un slug inconnu, non publié ou sans progression vaut « non lu ».
        items = {slug: False for slug in slugs}
        for lesson_id in completed_ids:
            items[slug_by_id[lesson_id]] = True

        return Response({"items": items})


def _parse_int(value: str | None) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _parse_int_list(value: str | None) -> list[int]:
    if not value or not isinstance(value, str):
        return []
    out: list[int] = []
    for part in value.split(","):
        p = part.strip()
        if not p:
            continue
        try:
            out.append(int(p))
        except ValueError:
            continue
    return out


def _parse_bool(value: str | None, *, default: bool) -> bool:
    if value is None:
        return default
    v = value.strip().lower()
    if v in {"1", "true", "yes", "y", "on"}:
        return True
    if v in {"0", "false", "no", "n", "off"}:
        return False
    return default


def _scope_candidates(user, *, scope: str | None, deck_id: int | None, deck_ids: list[int]):
    """Fiches concernées par un scope de révision.

    Partagé par `srs/next/` et `srs/counts/` : les deux doivent parler du même
    ensemble de cartes, sinon le compteur annoncerait des cartes que la session
    ne sert jamais.
    """

    if not scope:
        scope = "all_decks"

    if scope == "all_cards":
        return MicroArticlePage.objects.live().public().select_related("cover_image")

    decks_qs = Deck.objects.filter(user=user, type=Deck.DeckType.USER)
    if scope == "deck":
        if deck_id is None:
            raise DRFValidationError({"deck_id": "deck_id is required when scope=deck"})
        decks_qs = decks_qs.filter(id=deck_id)
    elif scope == "decks":
        if not deck_ids:
            raise DRFValidationError({"deck_ids": "deck_ids is required when scope=decks"})
        decks_qs = decks_qs.filter(id__in=deck_ids)
    elif scope != "all_decks":
        raise DRFValidationError({"scope": "scope must be one of: all_decks, deck, decks, all_cards"})

    card_ids_qs = (
        DeckCard.objects.filter(deck__in=decks_qs).values_list("microarticle_id", flat=True).distinct()
    )
    return MicroArticlePage.objects.live().public().filter(id__in=card_ids_qs).select_related("cover_image")


def _new_cards_quota_remaining(user, now) -> int:
    """Nouvelles cartes encore introduisables aujourd'hui pour cet utilisateur.

    Le plafond (`srs_new_cards_per_day`, réglable dans les préférences) est
    global, tous scopes confondus : il rythme la charge de travail du jour,
    pas un deck en particulier. Sans lui, ajouter un pack de 60 fiches met
    aussitôt « 60 à revoir maintenant » et la session devient un marathon de
    premières expositions — l'inverse de la révision espacée. Le plafond vaut
    aussi en mode « Tout » : ce mode sert à revoir en avance des cartes déjà
    introduites, pas à contourner le rythme d'introduction.

    « Aujourd'hui » est le jour du serveur, pas celui de l'appareil — choix de
    MVP assumé, le fuseau de l'utilisateur n'est pas connu.
    """

    cap = int(getattr(user, "srs_new_cards_per_day", 10) or 0)
    introduced_today = CardSRSState.objects.filter(
        user=user,
        created_at__date=timezone.localdate(now),
    ).count()
    return max(0, cap - introduced_today)


class SRSNextView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="learning_srs_next",
        parameters=[SRSNextQuerySerializer],
        responses=SRSNextSerializer,
    )
    def get(self, request):
        only_due = _parse_bool(request.query_params.get("only_due"), default=True)

        candidates = _scope_candidates(
            request.user,
            scope=request.query_params.get("scope"),
            deck_id=_parse_int(request.query_params.get("deck_id")),
            deck_ids=_parse_int_list(request.query_params.get("deck_ids")),
        )

        # Retiré du vivier plutôt que de chaque branche : la file est servie
        # dans un ordre déterministe (échéance, puis id), donc sans cette
        # soustraction « Passer » redemanderait exactement la même carte.
        # L'exclusion ne vaut que pour la requête : rien n'est écrit, la carte
        # revient à la session suivante.
        exclude_ids = _parse_int_list(request.query_params.get("exclude_ids"))
        if exclude_ids:
            candidates = candidates.exclude(id__in=exclude_ids)

        candidate_ids_qs = candidates.values_list("id", flat=True)
        now = timezone.now()

        due_state = (
            CardSRSState.objects.filter(
                user=request.user,
                microarticle_id__in=candidate_ids_qs,
                due_at__lte=now,
            )
            .select_related("microarticle", "microarticle__cover_image")
            .order_by("due_at", "id")
            .first()
        )

        if due_state is not None:
            payload = {
                "card": MicroArticleCardSerializer(due_state.microarticle).data,
                "srs": {
                    "level": due_state.srs_level,
                    "due_at": due_state.due_at,
                    "last_reviewed_at": due_state.last_reviewed_at,
                    "reviews_count": due_state.reviews_count,
                    "last_rating": due_state.last_rating,
                },
            }
            serializer = SRSNextSerializer(payload)
            return Response(serializer.data)

        # Quota du jour épuisé : les cartes jamais vues attendent demain, quel
        # que soit le mode — seules les échéances restent servables.
        #
        # Ordre aléatoire, pas croissant : les cartes d'un même sujet sont
        # créées en bloc (récap puis détails, ids consécutifs) et l'ordre par
        # id les enchaînait — chacune soufflant la réponse de la suivante.
        # Le hasard brise ces chaînes et entrelace les sujets, ce qui est de
        # surcroît meilleur pour l'apprentissage. Le coût de RANDOM() est
        # négligeable à l'échelle d'un vivier de decks utilisateur, et la file
        # n'a pas besoin d'être stable : les cartes déjà servies sont exclues
        # par `exclude_ids` le temps de la session.
        unseen = None
        if _new_cards_quota_remaining(request.user, now) > 0:
            unseen = candidates.exclude(srs_states__user=request.user).order_by("?").first()
        if unseen is not None:
            payload = {
                "card": MicroArticleCardSerializer(unseen).data,
                "srs": {
                    "level": 1,
                    "due_at": now,
                    "last_reviewed_at": None,
                    "reviews_count": 0,
                    "last_rating": "",
                },
            }
            serializer = SRSNextSerializer(payload)
            return Response(serializer.data)

        if only_due:
            serializer = SRSNextSerializer({"card": None, "srs": None})
            return Response(serializer.data)

        next_state = (
            CardSRSState.objects.filter(
                user=request.user,
                microarticle_id__in=candidate_ids_qs,
            )
            .select_related("microarticle", "microarticle__cover_image")
            .order_by("due_at", "id")
            .first()
        )
        if next_state is None:
            serializer = SRSNextSerializer({"card": None, "srs": None})
            return Response(serializer.data)

        payload = {
            "card": MicroArticleCardSerializer(next_state.microarticle).data,
            "srs": {
                "level": next_state.srs_level,
                "due_at": next_state.due_at,
                "last_reviewed_at": next_state.last_reviewed_at,
                "reviews_count": next_state.reviews_count,
                "last_rating": next_state.last_rating,
            },
        }
        serializer = SRSNextSerializer(payload)
        return Response(serializer.data)


class SRSCountsView(APIView):
    """Compteurs de la file de révision pour un scope donné.

    `due` + `new` = ce que `srs/next/?only_due=true` sait servir aujourd'hui :
    c'est le nombre affiché à l'utilisateur (badge d'onglet, page /review).
    `later` compte les cartes déjà vues dont l'échéance est future, servies
    uniquement quand `only_due=false`.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="learning_srs_counts",
        parameters=[SRSCountsQuerySerializer],
        responses=SRSCountsSerializer,
    )
    def get(self, request):
        candidates = _scope_candidates(
            request.user,
            scope=request.query_params.get("scope"),
            deck_id=_parse_int(request.query_params.get("deck_id")),
            deck_ids=_parse_int_list(request.query_params.get("deck_ids")),
        )

        candidate_ids_qs = candidates.values_list("id", flat=True)
        now = timezone.now()

        states = CardSRSState.objects.filter(user=request.user, microarticle_id__in=candidate_ids_qs)
        due = states.filter(due_at__lte=now).count()
        seen = states.count()
        total = candidates.count()
        # Une carte jamais notée est servie immédiatement par `srs/next/`, même
        # en mode « dues » : elle compte donc comme disponible, pas comme future —
        # dans la limite du quota du jour. Le reliquat éventuel n'apparaît pas
        # ici : il se déduit côté client de `total - due - later - new`.
        new = min(max(0, total - seen), _new_cards_quota_remaining(request.user, now))

        serializer = SRSCountsSerializer(
            {
                "due": due,
                "new": new,
                "later": max(0, seen - due),
                "total": total,
            }
        )
        return Response(serializer.data)


class SRSReviewView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="learning_srs_review",
        request=SRSReviewSerializer,
        responses=SRSNextSerializer,
    )
    def post(self, request):
        serializer = SRSReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        card_id: int = serializer.validated_data["card_id"]
        rating: str = serializer.validated_data["rating"]

        page = _public_microarticle_by_id(card_id, select_cover=True)
        if page is None:
            return Response({"detail": "Card not found."}, status=404)

        now = timezone.now()

        with transaction.atomic():
            state = (
                CardSRSState.objects.select_for_update()
                .filter(user=request.user, microarticle_id=card_id)
                .first()
            )
            introduction = state is None or int(state.reviews_count or 0) == 0
            if state is None:
                state = CardSRSState(
                    user=request.user,
                    microarticle_id=card_id,
                    srs_level=1,
                    due_at=now,
                )

            # Un état tout juste créé a `due_at == now` : la première revue
            # n'est jamais « en avance » et compte donc pleinement.
            level_before = state.srs_level
            due_at_before = state.due_at
            early = now < state.due_at
            update = next_review_state(
                level=state.srs_level,
                rating=rating,
                due_at=state.due_at,
                now=now,
            )
            state.srs_level = update.level
            state.due_at = update.due_at
            state.last_reviewed_at = now
            state.reviews_count = int(state.reviews_count or 0) + 1
            state.last_rating = rating
            state.save()

            # Journal de chaque revue, dans la même transaction que l'état :
            # l'un ne va jamais sans l'autre. C'est la seule trace détaillée —
            # l'état ne garde que la dernière note — et la matière première
            # pour mesurer la rétention ou changer d'algorithme un jour. Les
            # drapeaux `early` et `introduction` distinguent les revues qui ne
            # testent pas la mémoire après un vrai intervalle : sans eux, les
            # statistiques de réussite seraient faussées.
            LearningEvent.objects.create(
                user=request.user,
                device_id=serializer.validated_data.get("device_id", ""),
                type="srs_reviewed",
                lesson=page,
                payload={
                    "rating": rating,
                    "level_before": level_before,
                    "level_after": update.level,
                    "due_at_before": due_at_before.isoformat(),
                    "due_at_after": update.due_at.isoformat(),
                    "early": early,
                    "introduction": introduction,
                    "reviews_count": state.reviews_count,
                },
            )

        payload = {
            "card": MicroArticleCardSerializer(page).data,
            "srs": {
                "level": state.srs_level,
                "due_at": state.due_at,
                "last_reviewed_at": state.last_reviewed_at,
                "reviews_count": state.reviews_count,
                "last_rating": state.last_rating,
            },
        }
        out = SRSNextSerializer(payload)
        return Response(out.data)


class SRSStreakView(APIView):
    """Série de jours de révision, calculée à la demande depuis le journal.

    Pas de cache ni de compteur dénormalisé : le calcul est une requête de
    jours distincts sur un volume modeste, et la fraîcheur compte — la série
    change à chaque revue.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="learning_srs_streak", responses=SRSStreakSerializer)
    def get(self, request):
        streak = compute_streak(request.user)
        serializer = SRSStreakSerializer(
            {
                "current": streak.current,
                "longest": streak.longest,
                "today_done": streak.today_done,
                "reviews_today": streak.reviews_today,
                "last_review_on": streak.last_review_on,
            }
        )
        return Response(serializer.data)


class DailyDoseView(APIView):
    """Objectif quotidien de lecture : N fiches lues dans la journée.

    Le comptage repart du journal (`card_read`), dédoublonné par fiche — relire
    deux fois la même carte ne fait pas avancer la dose deux fois. Le jour est
    celui du serveur, même choix documenté que le quota de nouvelles cartes.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="learning_daily_dose", responses=DailyDoseSerializer)
    def get(self, request):
        now = timezone.now()
        today = timezone.localtime(now).date()
        done = (
            LearningEvent.objects.filter(user=request.user, type="card_read")
            .annotate(day=TruncDate("created_at", tzinfo=timezone.get_current_timezone()))
            .filter(day=today)
            .values("lesson_id")
            .distinct()
            .count()
        )
        serializer = DailyDoseSerializer(
            {
                "target": int(getattr(request.user, "dose_cards_per_day", 5)),
                "done": done,
            }
        )
        return Response(serializer.data)


class SRSRetentionView(APIView):
    """Statistiques de rétention calculées depuis le journal des revues.

    `?scope=all` agrège tous les utilisateurs pour le calibrage de l'échelle —
    réservé au staff : la rétention des autres n'est pas l'affaire d'un
    utilisateur ordinaire. Le calcul partagé vit dans `retention.py`.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="learning_srs_retention",
        parameters=[
            OpenApiParameter(
                name="scope",
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                enum=["user", "all"],
                description="`all` agrège tous les utilisateurs (staff uniquement).",
            )
        ],
        responses=RetentionReportSerializer,
    )
    def get(self, request):
        scope = request.query_params.get("scope", "user")
        if scope == "all":
            if not request.user.is_staff:
                return Response(
                    {"detail": "scope=all est réservé au staff."},
                    status=403,
                )
            report = compute_retention(user=None)
        else:
            report = compute_retention(user=request.user)

        rows = [
            {
                "level": row.level,
                "interval_days": row.interval_days,
                "tests": row.tests,
                "remembered": row.remembered,
                "forgotten": row.forgotten,
                "rate": row.rate,
            }
            for row in report.by_level
        ]
        serializer = RetentionReportSerializer(
            {
                "scope": report.scope,
                "reviews_total": report.reviews_total,
                "true_tests": report.true_tests,
                "remembered": report.remembered,
                "forgotten": report.forgotten,
                "retention_rate": report.retention_rate,
                "retention_rate_30d": report.retention_rate_30d,
                "true_tests_30d": report.true_tests_30d,
                "introduction_total": report.introduction_total,
                "introduction_rate": report.introduction_rate,
                "by_level": rows,
                "levels_distribution": report.levels_distribution,
            }
        )
        return Response(serializer.data)
