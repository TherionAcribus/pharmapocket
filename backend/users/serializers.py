"""Serializers du contrat OpenAPI pour les endpoints transverses."""

from rest_framework import serializers

LANDING_TARGETS = ["start", "discover", "cards", "review", "quiz"]


class DetailResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()


class CurrentUserSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    email = serializers.EmailField(allow_blank=True)
    username = serializers.CharField()
    pseudo = serializers.CharField(allow_blank=True)
    has_usable_password = serializers.BooleanField()
    is_staff = serializers.BooleanField()
    is_superuser = serializers.BooleanField()
    landing_redirect_enabled = serializers.BooleanField()
    landing_redirect_target = serializers.ChoiceField(choices=LANDING_TARGETS)


class AccountSummarySerializer(serializers.Serializer):
    email = serializers.EmailField(allow_blank=True)
    username = serializers.CharField()
    pseudo = serializers.CharField(allow_blank=True)
    has_usable_password = serializers.BooleanField()


class AccountUpdateSerializer(serializers.Serializer):
    pseudo = serializers.CharField(allow_blank=True, allow_null=True)


class DeleteAccountSerializer(serializers.Serializer):
    password = serializers.CharField(allow_blank=True, required=False, write_only=True)


class UserPreferencesSerializer(serializers.Serializer):
    landing_redirect_enabled = serializers.BooleanField()
    landing_redirect_target = serializers.ChoiceField(choices=LANDING_TARGETS)
    srs_new_cards_per_day = serializers.IntegerField()
    dose_cards_per_day = serializers.IntegerField()
    accent_color = serializers.CharField(allow_blank=True, allow_null=True)


class UserPreferencesUpdateSerializer(serializers.Serializer):
    landing_redirect_enabled = serializers.BooleanField(required=False)
    landing_redirect_target = serializers.ChoiceField(
        choices=LANDING_TARGETS,
        required=False,
    )
    srs_new_cards_per_day = serializers.IntegerField(required=False, min_value=0, max_value=100)
    dose_cards_per_day = serializers.IntegerField(required=False, min_value=1, max_value=50)
    accent_color = serializers.CharField(required=False, allow_blank=True, allow_null=True)
