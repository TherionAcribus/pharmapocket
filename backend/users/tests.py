from __future__ import annotations

from unittest.mock import patch

from django.contrib.auth import authenticate, get_user_model
from django.test import TestCase

from users.auth_backends import PseudoAuthenticationBackend


class PseudoAuthenticationBackendTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user(
            username="u1", email="u1@example.com", password="pw", pseudo="Zoe"
        )

    def setUp(self):
        self.backend = PseudoAuthenticationBackend()

    def test_authenticates_with_pseudo_case_insensitively(self):
        self.assertEqual(self.backend.authenticate(None, username="zoe", password="pw"), self.user)
        self.assertEqual(self.backend.authenticate(None, username=" Zoe ", password="pw"), self.user)

    def test_rejects_wrong_password(self):
        self.assertIsNone(self.backend.authenticate(None, username="Zoe", password="nope"))

    def test_rejects_unknown_pseudo(self):
        self.assertIsNone(self.backend.authenticate(None, username="inconnu", password="pw"))

    def test_rejects_inactive_user(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        self.addCleanup(lambda: get_user_model().objects.filter(pk=self.user.pk).update(is_active=True))
        self.assertIsNone(self.backend.authenticate(None, username="Zoe", password="pw"))

    def test_email_identifier_is_skipped_without_hashing(self):
        """Un identifiant contenant "@" ne peut pas etre un pseudo : pas de hachage."""
        User = get_user_model()
        with patch.object(User, "set_password") as set_password:
            self.assertIsNone(self.backend.authenticate(None, username="u1@example.com", password="pw"))
        set_password.assert_not_called()

    def test_missing_credentials_return_none(self):
        self.assertIsNone(self.backend.authenticate(None, username="", password="pw"))
        self.assertIsNone(self.backend.authenticate(None, username="Zoe", password=None))

    def test_unknown_pseudo_still_hashes_password(self):
        """Protection contre l'énumération d'utilisateurs par mesure de timing."""
        User = get_user_model()
        with patch.object(User, "set_password") as set_password:
            self.backend.authenticate(None, username="inconnu", password="pw")
        set_password.assert_called_once_with("pw")

    def test_inactive_user_still_checks_password(self):
        """Un compte inactif ne doit pas répondre plus vite qu'un compte actif."""
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        self.addCleanup(lambda: get_user_model().objects.filter(pk=self.user.pk).update(is_active=True))
        with patch.object(get_user_model(), "check_password", return_value=False) as check_password:
            self.assertIsNone(self.backend.authenticate(None, username="Zoe", password="pw"))
        check_password.assert_called_once_with("pw")


class AuthenticationBackendChainTests(TestCase):
    """La chaine complete de `AUTHENTICATION_BACKENDS` (sans `ModelBackend`)."""

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user(
            username="Alice", email="alice@example.com", password="pw", pseudo="Zoe"
        )

    def test_authenticates_by_username(self):
        self.assertEqual(authenticate(None, username="Alice", password="pw"), self.user)

    def test_authenticates_by_username_case_insensitively(self):
        self.assertEqual(authenticate(None, username="alice", password="pw"), self.user)

    def test_authenticates_by_email(self):
        self.assertEqual(authenticate(None, username="alice@example.com", password="pw"), self.user)

    def test_authenticates_by_pseudo(self):
        self.assertEqual(authenticate(None, username="zoe", password="pw"), self.user)

    def test_rejects_wrong_password(self):
        self.assertIsNone(authenticate(None, username="Alice", password="nope"))

    def test_rejects_inactive_user(self):
        get_user_model().objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertIsNone(authenticate(None, username="Alice", password="pw"))
        self.assertIsNone(authenticate(None, username="Zoe", password="pw"))

    def test_permissions_are_still_resolved(self):
        # `ModelBackend` a ete retire de la liste : c'est le backend allauth, qui
        # en herite, qui doit desormais fournir les permissions.
        self.assertFalse(self.user.has_perm("users.change_user"))
        self.assertTrue(
            get_user_model()
            .objects.create_superuser(username="root", email="r@example.com", password="pw")
            .has_perm("users.change_user")
        )


class PreferencesApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="u-pref", email="p@example.com", password="pw")
        self.client.force_login(self.user)

    def _patch(self, payload):
        return self.client.patch(
            "/api/v1/auth/preferences/",
            payload,
            content_type="application/json",
            secure=True,
        )

    def test_new_cards_per_day_roundtrip(self):
        resp = self.client.get("/api/v1/auth/preferences/", secure=True)
        self.assertEqual(resp.status_code, 200)
        # Plafond par défaut.
        self.assertEqual(resp.json()["srs_new_cards_per_day"], 10)

        resp = self._patch({"srs_new_cards_per_day": 25})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["srs_new_cards_per_day"], 25)

        self.user.refresh_from_db()
        self.assertEqual(self.user.srs_new_cards_per_day, 25)

    def test_new_cards_per_day_validation(self):
        for invalid in (-1, 101, "10", True, None):
            resp = self._patch({"srs_new_cards_per_day": invalid})
            self.assertEqual(resp.status_code, 400, f"{invalid!r} devrait être refusé")

    def test_accent_color_roundtrip_and_canonicalization(self):
        resp = self.client.get("/api/v1/auth/preferences/", secure=True)
        # `null` = jamais définie : le frontend migrera la couleur locale.
        self.assertIsNone(resp.json()["accent_color"])

        # Majuscules et espaces sont normalisés : la valeur stockée est canonique.
        resp = self._patch({"accent_color": "  #F5B700 "})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["accent_color"], "#f5b700")

        self.user.refresh_from_db()
        self.assertEqual(self.user.accent_color, "#f5b700")

        resp = self.client.get("/api/v1/auth/preferences/", secure=True)
        self.assertEqual(resp.json()["accent_color"], "#f5b700")

    def test_accent_color_clear(self):
        self._patch({"accent_color": "#f5b700"})
        resp = self._patch({"accent_color": ""})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["accent_color"], "")
        self.user.refresh_from_db()
        self.assertEqual(self.user.accent_color, "")

    def test_accent_color_null_is_not_a_valid_write(self):
        # NULL est réservé à l'état « jamais défini » : le seul moyen
        # d'effacer la préférence est la chaîne vide.
        resp = self._patch({"accent_color": None})
        self.assertEqual(resp.status_code, 400)

    def test_accent_color_validation(self):
        # Le frontend ne sait exploiter que `#RRGGBB` : le format court, le
        # format alpha et tout le reste sont refusés à l'écriture.
        for invalid in ("#fff", "#f5b70080", "f5b700", "red", 12, True, "#f5b70"):
            resp = self._patch({"accent_color": invalid})
            self.assertEqual(resp.status_code, 400, f"{invalid!r} devrait être refusé")

    def test_requires_authentication(self):
        self.client.logout()
        self.assertEqual(self.client.get("/api/v1/auth/preferences/", secure=True).status_code, 403)
        self.assertEqual(self._patch({"landing_redirect_enabled": True}).status_code, 403)

    def test_get_returns_all_fields_with_defaults(self):
        resp = self.client.get("/api/v1/auth/preferences/", secure=True)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            resp.json(),
            {
                "landing_redirect_enabled": False,
                "landing_redirect_target": "start",
                "srs_new_cards_per_day": 10,
                "dose_cards_per_day": 5,
                "accent_color": None,
            },
        )

    def test_landing_redirect_roundtrip(self):
        resp = self._patch({"landing_redirect_enabled": True})
        self.assertEqual(resp.status_code, 200)
        self.assertIs(resp.json()["landing_redirect_enabled"], True)

        resp = self._patch({"landing_redirect_target": "quiz"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["landing_redirect_target"], "quiz")

        self.user.refresh_from_db()
        self.assertTrue(self.user.landing_redirect_enabled)
        self.assertEqual(self.user.landing_redirect_target, "quiz")

    def test_landing_redirect_target_validation(self):
        for invalid in ("accueil", "START", "", 12, True, None):
            resp = self._patch({"landing_redirect_target": invalid})
            self.assertEqual(resp.status_code, 400, f"{invalid!r} devrait être refusé")

    def test_landing_redirect_enabled_is_strictly_typed(self):
        # Les coercions de DRF ("true", "1") sont refusées : en JSON, une
        # chaîne est une erreur de typage du client, pas une valeur valide.
        for invalid in ("true", "1", 1, 0, None):
            resp = self._patch({"landing_redirect_enabled": invalid})
            self.assertEqual(resp.status_code, 400, f"{invalid!r} devrait être refusé")

    def test_partial_patch_preserves_other_fields(self):
        # Régression du bug d'écrasement : un PATCH ne touche qu'au champ
        # demandé, les autres préférences ne doivent pas bouger.
        self._patch({"landing_redirect_target": "quiz"})
        self._patch({"dose_cards_per_day": 20})

        resp = self._patch({"landing_redirect_enabled": True})
        self.assertEqual(resp.status_code, 200)

        self.user.refresh_from_db()
        self.assertEqual(self.user.landing_redirect_target, "quiz")
        self.assertEqual(self.user.dose_cards_per_day, 20)
        self.assertTrue(self.user.landing_redirect_enabled)

    def test_dose_cards_per_day_roundtrip(self):
        resp = self._patch({"dose_cards_per_day": 15})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["dose_cards_per_day"], 15)

        self.user.refresh_from_db()
        self.assertEqual(self.user.dose_cards_per_day, 15)

    def test_dose_cards_per_day_validation(self):
        # Pas de zéro : une dose à 0 carte n'a pas de sens, le minimum est 1.
        for invalid in (0, 51, "5", True, None, -1):
            resp = self._patch({"dose_cards_per_day": invalid})
            self.assertEqual(resp.status_code, 400, f"{invalid!r} devrait être refusé")

    def test_empty_payload_rejected(self):
        resp = self._patch({})
        self.assertEqual(resp.status_code, 400)

    def test_unknown_fields_only_rejected(self):
        # Les clés inconnues sont ignorées : si c'est tout ce que le client a
        # envoyé, il n'y a rien à écrire — même rejet qu'un payload vide.
        resp = self._patch({"couleur_preferee": "bleu"})
        self.assertEqual(resp.status_code, 400)

    def test_unknown_fields_are_ignored_alongside_valid_ones(self):
        resp = self._patch({"dose_cards_per_day": 8, "couleur_preferee": "bleu"})
        self.assertEqual(resp.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.dose_cards_per_day, 8)
        self.assertFalse(hasattr(self.user, "couleur_preferee"))

    def test_me_and_preferences_agree_on_landing_redirect(self):
        """La duplication `/me/` ↔ `/preferences/` est un modèle de lecture
        délibéré (voir `MeView`) : ce contrat épingle que les deux endpoints
        ne peuvent pas diverger, avant comme après une écriture."""

        def read_pair(path):
            data = self.client.get(path, secure=True).json()
            return (data["landing_redirect_enabled"], data["landing_redirect_target"])

        # Défauts : les deux lectures racontent la même chose.
        self.assertEqual(
            read_pair("/api/v1/auth/me/"),
            read_pair("/api/v1/auth/preferences/"),
        )

        self._patch({"landing_redirect_enabled": True, "landing_redirect_target": "review"})
        self.assertEqual(
            read_pair("/api/v1/auth/me/"),
            read_pair("/api/v1/auth/preferences/"),
        )
        self.assertEqual(read_pair("/api/v1/auth/me/"), (True, "review"))
