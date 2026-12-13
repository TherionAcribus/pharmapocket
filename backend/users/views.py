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
                # Duplication assumée avec `/preferences/` : la redirection
                # d'accueil est décidée depuis `/me/` — sur la landing, après
                # le login et après le retour OAuth — parce que ce endpoint
                # est déjà indispensable à ces écrans. Lire `/preferences/`
                # à la place ajouterait un aller-retour en cascade (la query
                # ne part qu'une fois la session connue) à chacune de ces
                # navigations. `/preferences/` reste la source canonique et
                # le seul chemin d'écriture ; le frontend répercute la
                # réponse du PATCH dans les deux caches (voir
                # `usePatchPreferences`), et `PreferencesApiTests` épingle
                # l'accord des deux lectures. Accès direct aux champs — un
                # repli `getattr` masquerait une vraie régression (champ
                # renommé, migration manquante) en renvoyant le défaut.
                "landing_redirect_enabled": user.landing_redirect_enabled,
                "landing_redirect_target": user.landing_redirect_target,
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
        # Les champs du serializer suivent les noms du modèle : l'instance
        # utilisateur se sérialise directement, sans reconstruction à la main.
        return Response(UserPreferencesSerializer(request.user).data)

    @extend_schema(
        operation_id="auth_preferences_update",
        request=UserPreferencesUpdateSerializer,
        responses=UserPreferencesSerializer,
    )
    def patch(self, request):
        serializer = UserPreferencesUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        validated = serializer.validated_data
        if not validated:
            return Response({"detail": "No fields to update"}, status=400)

        # Les clés validées sont exactement les champs modifiés : le
        # `update_fields` ne réécrit que ce que le client a demandé, et un
        # PATCH partiel ne peut pas écraser les autres préférences.
        user = request.user
        for field, value in validated.items():
            setattr(user, field, value)
        user.save(update_fields=list(validated))

        return Response(UserPreferencesSerializer(user).data)
