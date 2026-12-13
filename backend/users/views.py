import re
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from pharmapocket.throttling import SensitiveBurstThrottle, SensitiveSustainedThrottle
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import (
    AccountSummarySerializer,
    AccountUpdateSerializer,
    CurrentUserSerializer,
    DeleteAccountSerializer,
    DetailResponseSerializer,
    UserPreferencesSerializer,
    UserPreferencesUpdateSerializer,
)

try:
    from allauth.account.models import EmailAddress
except Exception:  # pragma: no cover
    EmailAddress = None


def _get_display_email(user) -> str:
    if EmailAddress is not None:
        # Une seule requete : l'adresse principale d'abord, sinon la plus recente verifiee.
        address = (
            EmailAddress.objects.filter(user=user)
            .filter(Q(primary=True) | Q(verified=True))
            .order_by("-primary", "-verified", "-id")
            .first()
        )
        if address and address.email:
            return address.email

    return getattr(user, "email", "") or ""


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(operation_id="auth_csrf", responses=DetailResponseSerializer)
    def get(self, request):
        return Response({"detail": "CSRF cookie set"})


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="auth_me", responses=CurrentUserSerializer)
    def get(self, request):
        user = request.user

        return Response(
            {
                "id": user.id,
                "email": _get_display_email(user),
                "username": user.get_username(),
                "pseudo": getattr(user, "pseudo", "") or "",
                "has_usable_password": bool(user.has_usable_password()),
                "is_staff": user.is_staff,
                "is_superuser": user.is_superuser,
                "landing_redirect_enabled": bool(getattr(user, "landing_redirect_enabled", False)),
                "landing_redirect_target": getattr(user, "landing_redirect_target", "start"),
            }
        )


class AccountView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="auth_account", responses=AccountSummarySerializer)
    def get(self, request):
        user = request.user
        return Response(
            {
                "email": _get_display_email(user),
                "username": user.get_username(),
                "pseudo": getattr(user, "pseudo", "") or "",
                "has_usable_password": bool(user.has_usable_password()),
            }
        )

    @extend_schema(
        operation_id="auth_account_update",
        request=AccountUpdateSerializer,
        responses=AccountSummarySerializer,
    )
    def patch(self, request):
        user = request.user
        payload = request.data if isinstance(request.data, dict) else {}

        if "pseudo" not in payload:
            return Response({"detail": "No fields to update"}, status=400)

        pseudo = payload.get("pseudo")
        if pseudo is None:
            pseudo = ""
        if not isinstance(pseudo, str):
            return Response({"pseudo": "Must be a string"}, status=400)
        pseudo = pseudo.strip()
        if len(pseudo) > 60:
            return Response({"pseudo": "Max 60 characters"}, status=400)

        if "@" in pseudo:
            return Response({"pseudo": "Must not contain '@'"}, status=400)

        if pseudo:
            user_model = get_user_model()
            if user_model.objects.filter(pseudo__iexact=pseudo).exclude(id=user.id).exists():
                return Response({"pseudo": "Already taken"}, status=400)

        user.pseudo = pseudo
        user.save(update_fields=["pseudo"])

        return Response(
            {
                "email": _get_display_email(user),
                "username": user.get_username(),
                "pseudo": getattr(user, "pseudo", "") or "",
                "has_usable_password": bool(user.has_usable_password()),
            }
        )


class DeleteAccountView(APIView):
    permission_classes = [IsAuthenticated]
    # This endpoint verifies the account password, so it gets a tighter budget
    # than the default per-user one.
    throttle_classes = [SensitiveBurstThrottle, SensitiveSustainedThrottle]

    @extend_schema(
        operation_id="auth_account_delete",
        request=DeleteAccountSerializer,
        responses={204: None},
    )
    def post(self, request):
        user = request.user
        payload = request.data if isinstance(request.data, dict) else {}

        password = payload.get("password")
        if password is None:
            password = ""
        if not isinstance(password, str):
            return Response({"password": "Must be a string"}, status=400)

        if user.has_usable_password() and not user.check_password(password):
            return Response({"password": "Incorrect password"}, status=400)

        with transaction.atomic():
            user.delete()

        return Response(status=204)


class PreferencesView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="auth_preferences", responses=UserPreferencesSerializer)
    def get(self, request):
        user = request.user
        return Response(
            {
                "landing_redirect_enabled": bool(getattr(user, "landing_redirect_enabled", False)),
                "landing_redirect_target": getattr(user, "landing_redirect_target", "start"),
                "srs_new_cards_per_day": int(getattr(user, "srs_new_cards_per_day", 10)),
                "dose_cards_per_day": int(getattr(user, "dose_cards_per_day", 5)),
                "accent_color": getattr(user, "accent_color", None),
            }
        )

    @extend_schema(
        operation_id="auth_preferences_update",
        request=UserPreferencesUpdateSerializer,
        responses=UserPreferencesSerializer,
    )
    def patch(self, request):
        user = request.user
        payload = request.data if isinstance(request.data, dict) else {}

        update_fields = []

        if "landing_redirect_enabled" in payload:
            enabled = payload.get("landing_redirect_enabled")
            if not isinstance(enabled, bool):
                return Response({"landing_redirect_enabled": "Must be a boolean"}, status=400)
            user.landing_redirect_enabled = enabled
            update_fields.append("landing_redirect_enabled")

        if "landing_redirect_target" in payload:
            target = payload.get("landing_redirect_target")
            allowed = {"start", "discover", "cards", "review", "quiz"}
            if not isinstance(target, str) or target not in allowed:
                return Response(
                    {"landing_redirect_target": f"Must be one of: {', '.join(sorted(allowed))}"},
                    status=400,
                )
            user.landing_redirect_target = target
            update_fields.append("landing_redirect_target")

        if "srs_new_cards_per_day" in payload:
            new_cards_per_day = payload.get("srs_new_cards_per_day")
            # `bool` est un `int` en Python : sans le test inverse, `true`
            # passerait pour 1.
            if (
                isinstance(new_cards_per_day, bool)
                or not isinstance(new_cards_per_day, int)
                or not 0 <= new_cards_per_day <= 100
            ):
                return Response(
                    {"srs_new_cards_per_day": "Must be an integer between 0 and 100"},
                    status=400,
                )
            user.srs_new_cards_per_day = new_cards_per_day
            update_fields.append("srs_new_cards_per_day")

        if "dose_cards_per_day" in payload:
            dose_cards_per_day = payload.get("dose_cards_per_day")
            # `bool` est un `int` en Python : sans le test inverse, `true`
            # passerait pour 1. Pas de zéro ici : une dose à 0 carte n'a pas
            # de sens, le minimum est 1.
            if (
                isinstance(dose_cards_per_day, bool)
                or not isinstance(dose_cards_per_day, int)
                or not 1 <= dose_cards_per_day <= 50
            ):
                return Response(
                    {"dose_cards_per_day": "Must be an integer between 1 and 50"},
                    status=400,
                )
            user.dose_cards_per_day = dose_cards_per_day
            update_fields.append("dose_cards_per_day")

        if "accent_color" in payload:
            accent_color = payload.get("accent_color")
            # `null` n'est pas une écriture valide ici : la distinction
            # NULL/"" porte la synchronisation (jamais défini / réinitialisé),
            # elle ne peut pas être écrasée par un client. Chaîne vide =
            # retour au thème par défaut. Le format est restreint à `#RRGGBB` :
            # c'est le seul que le frontend sait exploiter.
            if accent_color is None:
                return Response(
                    {"accent_color": "Use an empty string to clear, not null"}, status=400
                )
            if not isinstance(accent_color, str):
                return Response({"accent_color": "Must be a hex color string (ex: #6D5BD0)"}, status=400)
            accent_color = accent_color.strip().lower()
            if accent_color and not re.fullmatch(r"#[0-9a-f]{6}", accent_color):
                return Response({"accent_color": "Must be a hex color string (ex: #6D5BD0)"}, status=400)
            user.accent_color = accent_color
            update_fields.append("accent_color")

        if not update_fields:
            return Response({"detail": "No fields to update"}, status=400)

        user.save(update_fields=update_fields)

        return Response(
            {
                "landing_redirect_enabled": bool(user.landing_redirect_enabled),
                "landing_redirect_target": user.landing_redirect_target,
                "srs_new_cards_per_day": int(user.srs_new_cards_per_day),
                "dose_cards_per_day": int(user.dose_cards_per_day),
                "accent_color": user.accent_color,
            }
        )
