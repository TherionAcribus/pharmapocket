"""Serializers du contrat OpenAPI pour les endpoints transverses."""

import re

from rest_framework import serializers

from users.models import User

# Les champs stricts ci-dessous refusent les coercions que DRF applique par
# défaut : `BooleanField` accepte les chaînes ("true", "1", "yes") et
# `IntegerField` les chaînes numériques ("10"). En JSON, une erreur de typage
# côté client est un bug du client — la passer pour une valeur valide la
# rendrait invisible.


class StrictBooleanField(serializers.BooleanField):
    def to_internal_value(self, data):
        if not isinstance(data, bool):
            self.fail("invalid")
        return data


class StrictIntegerField(serializers.IntegerField):
    def to_internal_value(self, data):
        # `bool` est un `int` en Python : sans le test inverse, `true`
        # passerait pour 1.
        if isinstance(data, bool) or not isinstance(data, int):
            self.fail("invalid")
        return super().to_internal_value(data)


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
    landing_redirect_target = serializers.ChoiceField(choices=User.HomeRedirectTarget)


class AccountSummarySerializer(serializers.Serializer):
    email = serializers.EmailField(allow_blank=True)
    username = serializers.CharField()
    pseudo = serializers.CharField(allow_blank=True)
    has_usable_password = serializers.BooleanField()


class AccountUpdateSerializer(serializers.Serializer):
    pseudo = serializers.CharField(allow_blank=True, allow_null=True)


class DeleteAccountSerializer(serializers.Serializer):
    password = serializers.CharField(allow_blank=True, required=False, write_only=True)


# Les noms de champs suivent ceux du modèle `User`, donc
# `UserPreferencesSerializer(user)` produit directement la réponse — et le
# `PATCH` peut écrire `validated_data` sur l'instance sans traduction.
# (Commentaire et non docstring : spectacular la publierait dans le schéma.)
class UserPreferencesSerializer(serializers.Serializer):
    landing_redirect_enabled = serializers.BooleanField()
    # Les choix sont lus sur le modèle : ajouter une cible dans
    # `User.HomeRedirectTarget` la propage ici, dans `/me/` et dans le schéma.
    landing_redirect_target = serializers.ChoiceField(choices=User.HomeRedirectTarget)
    srs_new_cards_per_day = serializers.IntegerField()
    dose_cards_per_day = serializers.IntegerField()
    # `null` est une valeur de *lecture* légitime : « jamais définie »,
    # distincte de la chaîne vide (« réinitialisée »).
    accent_color = serializers.CharField(allow_blank=True, allow_null=True)


class UserPreferencesUpdateSerializer(serializers.Serializer):
    landing_redirect_enabled = StrictBooleanField(required=False)
    landing_redirect_target = serializers.ChoiceField(
        choices=User.HomeRedirectTarget,
        required=False,
    )
    srs_new_cards_per_day = StrictIntegerField(required=False, min_value=0, max_value=100)
    dose_cards_per_day = StrictIntegerField(required=False, min_value=1, max_value=50)
    # Pas de `allow_null` : NULL est réservé à l'état « jamais défini » et ne
    # peut pas être écrit par un client — la seule façon d'effacer la
    # préférence est la chaîne vide.
    accent_color = serializers.CharField(required=False, allow_blank=True)

    def validate_accent_color(self, value: str) -> str:
        # La valeur stockée est canonique : minuscules, sans espaces. Le
        # format est restreint à `#RRGGBB`, le seul que le frontend sait
        # exploiter — le format court `#RGB` et le format alpha sont refusés.
        value = value.strip().lower()
        if value and not re.fullmatch(r"#[0-9a-f]{6}", value):
            raise serializers.ValidationError("Must be a hex color string (ex: #6D5BD0)")
        return value
