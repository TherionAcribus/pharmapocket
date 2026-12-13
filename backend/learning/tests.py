from __future__ import annotations

from datetime import datetime, time as dt_time, timedelta

from content.models import Deck, DeckCard, MicroArticleIndexPage, MicroArticlePage
from content.serializers import MicroArticleCardSerializer
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APITestCase
from wagtail.models import Page, Site

from learning.models import CardSRSState, LearningEvent, LessonProgress
from learning.srs import SRS_DUE_HOUR_LOCAL, next_review_state


def paris_due_at(now: datetime, days: int) -> datetime:
    """L'échéance attendue : `days` jours après `now`, à 4 h heure de Paris."""

    local = timezone.localtime(now)
    due_date = (local + timedelta(days=days)).date()
    return datetime.combine(due_date, dt_time(hour=SRS_DUE_HOUR_LOCAL), tzinfo=local.tzinfo)


class NextReviewStateTests(SimpleTestCase):
    """Règle des revues en avance, testée sans base : c'est le contrat qui
    empêche le mode « Tout » de promener un deck au niveau 5 en une séance."""

    def test_due_review_promotes_normally(self):
        now = timezone.now()
        update = next_review_state(level=2, rating="know", due_at=now - timedelta(hours=1), now=now)
        self.assertEqual(update.level, 3)
        self.assertEqual(update.due_at, paris_due_at(now, 7))

    def test_due_date_is_set_at_fixed_morning_hour(self):
        # Revue à 22 h 30 : « à revoir dans 3 jours » (niveau 1 → 2) veut dire
        # dans 3 jours au petit matin, pas à 22 h 30 — sinon le compteur du
        # matin la rate et les sessions dérivent vers le soir.
        now = timezone.make_aware(datetime(2026, 3, 10, 22, 30))
        update = next_review_state(level=1, rating="know", due_at=now - timedelta(hours=1), now=now)
        local_due = timezone.localtime(update.due_at)
        self.assertEqual((local_due.hour, local_due.minute), (4, 0))
        self.assertEqual(local_due.date(), datetime(2026, 3, 13).date())

    def test_failure_drops_two_levels(self):
        # La sanction vaut partout, pas seulement en avance : un oubli au
        # niveau 5 revient au niveau 3, pas au 4 — sinon la carte ne
        # réapparaîtrait que dans 14 jours.
        now = timezone.now()
        update = next_review_state(level=5, rating="again", due_at=now - timedelta(hours=1), now=now)
        self.assertEqual(update.level, 3)
        self.assertEqual(update.due_at, paris_due_at(now, 7))

    def test_ladder_extends_beyond_thirty_days(self):
        # Sans paliers au-delà de 30 jours, une carte acquise reviendrait tous
        # les mois indéfiniment. L'échelle double : 60, 120 puis 240 jours.
        now = timezone.now()
        update = next_review_state(level=5, rating="know", due_at=now - timedelta(hours=1), now=now)
        self.assertEqual(update.level, 6)
        self.assertEqual(update.due_at, paris_due_at(now, 60))

        update = next_review_state(level=6, rating="know", due_at=now - timedelta(hours=1), now=now)
        self.assertEqual((update.level, update.due_at), (7, paris_due_at(now, 120)))

    def test_ladder_tops_out_at_two_hundred_forty_days(self):
        now = timezone.now()
        update = next_review_state(level=8, rating="know", due_at=now - timedelta(hours=1), now=now)
        self.assertEqual(update.level, 8)
        self.assertEqual(update.due_at, paris_due_at(now, 240))

    def test_failure_at_the_top_stays_proportionate(self):
        # La chute de deux niveaux vaut aussi en haut de l'échelle : 240
        # jours contre 60 — le même ratio qu'un oubli au niveau 5.
        now = timezone.now()
        update = next_review_state(level=8, rating="again", due_at=now - timedelta(hours=1), now=now)
        self.assertEqual(update.level, 6)
        self.assertEqual(update.due_at, paris_due_at(now, 60))

    def test_failure_at_low_level_bottoms_out_at_one(self):
        now = timezone.now()
        for level in (1, 2):
            update = next_review_state(
                level=level, rating="again", due_at=now - timedelta(hours=1), now=now
            )
            self.assertEqual(update.level, 1)
            self.assertEqual(update.due_at, paris_due_at(now, 1))

    def test_early_review_never_promotes(self):
        now = timezone.now()
        due_at = now + timedelta(days=5)
        update = next_review_state(level=3, rating="know", due_at=due_at, now=now)
        self.assertEqual(update.level, 3)
        self.assertEqual(update.due_at, due_at)

    def test_early_review_never_pushes_due_date_out(self):
        now = timezone.now()
        # Même quand l'intervalle du niveau courant irait plus loin que
        # l'échéance restante (ici « medium » recalculerait +7 jours).
        due_at = now + timedelta(days=2)
        update = next_review_state(level=3, rating="medium", due_at=due_at, now=now)
        self.assertEqual(update.level, 3)
        self.assertEqual(update.due_at, due_at)

    def test_early_failure_still_demotes(self):
        now = timezone.now()
        due_at = now + timedelta(days=5)
        update = next_review_state(level=4, rating="again", due_at=due_at, now=now)
        # Deux niveaux de sanction : l'oubli, même prématuré, coûte réellement.
        self.assertEqual(update.level, 2)
        self.assertEqual(update.due_at, paris_due_at(now, 3))

    def test_early_failure_at_level_one_keeps_original_due_date(self):
        # La carte est déjà au plus bas et due ce soir même : la sanction ne
        # peut rien changer — mais surtout l'échéance ne doit pas reculer au
        # lendemain 4 h. L'heure de la revue est fixée pour que le test ne
        # dépende pas de l'heure d'exécution.
        now = timezone.make_aware(datetime(2026, 3, 10, 10, 0))
        due_at = now + timedelta(hours=12)
        update = next_review_state(level=1, rating="again", due_at=due_at, now=now)
        self.assertEqual(update.level, 1)
        self.assertEqual(update.due_at, due_at)


class SrsApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        root = Page.get_first_root_node()

        if not Site.objects.exists():
            Site.objects.create(hostname="localhost", root_page=root, is_default_site=True)

        index = MicroArticleIndexPage(title="Micro", slug="micro")
        root.add_child(instance=index)
        index.save_revision().publish()

        page = MicroArticlePage(
            title="Metformine",
            slug="metformine",
            answer_express="Elle améliore la sensibilité à l'insuline.",
            key_points=[
                {"type": "point", "value": "Diminue la production hépatique de glucose"},
            ],
            takeaway="Médicament de première intention.",
        )
        index.add_child(instance=page)
        page.save_revision().publish()

    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="u1", email="u1@example.com", password="pw")
        self.client.force_login(self.user)

        self.card = MicroArticlePage.objects.filter(slug="metformine").first()
        assert self.card is not None

        self.deck = Deck.objects.create(user=self.user, name="Test", is_default=True, sort_order=0)
        DeckCard.objects.get_or_create(deck=self.deck, microarticle_id=self.card.id)

    def test_srs_next_returns_unseen_due_card(self):
        resp = self.client.get(
            f"/api/v1/learning/srs/next/?scope=deck&deck_id={self.deck.id}",
            secure=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIsNotNone(resp.data.get("card"))
        self.assertEqual(resp.data["card"]["id"], self.card.id)
        self.assertEqual(resp.data["card"], MicroArticleCardSerializer(self.card).data)
        self.assertEqual(resp.data["srs"]["level"], 1)

    def test_srs_next_varies_which_unseen_card_is_served(self):
        """Les nouvelles cartes ne sortent pas par id croissant.

        Les cartes d'un même sujet ont des ids consécutifs (créées en bloc) :
        servies dans cet ordre, elles se soufflent leurs réponses. Le service
        est donc aléatoire — testé statistiquement : avec 6 cartes jamais vues
        et 20 tirages, un ordre fixe ne servirait qu'une seule carte (échec
        certain), tandis que le hasard n'en servirait une seule qu'une fois
        sur ~10^14.
        """
        for i in range(5):
            self._add_card(title=f"Carte {i}", slug=f"carte-{i}")

        served_ids = set()
        for _ in range(20):
            resp = self.client.get(
                f"/api/v1/learning/srs/next/?scope=deck&deck_id={self.deck.id}",
                secure=True,
            )
            self.assertEqual(resp.status_code, 200)
            self.assertIsNotNone(resp.data.get("card"))
            served_ids.add(resp.data["card"]["id"])

        self.assertGreater(len(served_ids), 1)

    def test_srs_review_updates_state(self):
        resp = self.client.post(
            "/api/v1/learning/srs/review/",
            {"card_id": self.card.id, "rating": "know"},
            format="json",
            secure=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["card"]["id"], self.card.id)
        self.assertEqual(resp.data["srs"]["level"], 2)

        due_at = resp.data["srs"]["due_at"]
        self.assertTrue(due_at)

        resp2 = self.client.get(
            f"/api/v1/learning/srs/next/?scope=deck&deck_id={self.deck.id}&only_due=true",
            secure=True,
        )
        self.assertEqual(resp2.status_code, 200)
        self.assertIsNone(resp2.data.get("card"))

        from learning.models import CardSRSState

        CardSRSState.objects.filter(user=self.user, microarticle_id=self.card.id).update(
            due_at=timezone.now() - timedelta(days=1)
        )

        resp3 = self.client.get(
            f"/api/v1/learning/srs/next/?scope=deck&deck_id={self.deck.id}",
            secure=True,
        )
        self.assertEqual(resp3.status_code, 200)
        self.assertIsNotNone(resp3.data.get("card"))

    def _review(self, rating: str):
        resp = self.client.post(
            "/api/v1/learning/srs/review/",
            {"card_id": self.card.id, "rating": rating},
            format="json",
            secure=True,
        )
        self.assertEqual(resp.status_code, 200)
        return resp.data["srs"]

    def _srs_state(self):
        return CardSRSState.objects.get(user=self.user, microarticle_id=self.card.id)

    def test_review_is_journaled_as_learning_event(self):
        """Chaque revue laisse une trace détaillée : l'état ne garde que la
        dernière note, le journal est la seule matière pour mesurer la
        rétention."""
        self._review("know")

        events = LearningEvent.objects.filter(user=self.user, type="srs_reviewed")
        self.assertEqual(events.count(), 1)
        event = events.get()
        self.assertEqual(event.lesson_id, self.card.id)
        self.assertEqual(event.device_id, "")
        self.assertEqual(event.payload["rating"], "know")
        self.assertEqual((event.payload["level_before"], event.payload["level_after"]), (1, 2))
        self.assertTrue(event.payload["introduction"])
        self.assertFalse(event.payload["early"])
        self.assertEqual(event.payload["reviews_count"], 1)

    def test_every_review_appends_one_event(self):
        self._review("know")
        self._review("medium")
        self.assertEqual(
            LearningEvent.objects.filter(user=self.user, type="srs_reviewed").count(),
            2,
        )

    def test_early_review_is_flagged_in_the_journal(self):
        """Les revues en avance ne testent pas la mémoire après un vrai
        intervalle : sans le drapeau, elles fausseraient les statistiques."""
        self._review("know")  # introduction — pas en avance
        self._review("know")  # la carte n'est due que dans 3 jours : en avance

        events = LearningEvent.objects.filter(user=self.user, type="srs_reviewed").order_by("id")
        self.assertFalse(events[0].payload["early"])
        self.assertTrue(events[1].payload["early"])
        self.assertFalse(events[1].payload["introduction"])

    def test_review_device_id_is_stored_when_sent(self):
        resp = self.client.post(
            "/api/v1/learning/srs/review/",
            {"card_id": self.card.id, "rating": "know", "device_id": "device-test"},
            format="json",
            secure=True,
        )
        self.assertEqual(resp.status_code, 200)
        event = LearningEvent.objects.get(user=self.user, type="srs_reviewed")
        self.assertEqual(event.device_id, "device-test")

    def test_early_review_does_not_promote_nor_postpone(self):
        """« Réviser en avance » ne doit pas gonfler les niveaux : une carte
        revue avant son échéance garde niveau et échéance."""
        first = self._review("know")
        self.assertEqual(first["level"], 2)

        # La carte vient d'être revue, elle n'est due que dans 3 jours : la
        # revue suivante est en avance et ne change ni le niveau ni l'échéance.
        before = self._srs_state()
        second = self._review("know")
        self.assertEqual(second["level"], 2)
        self.assertEqual(second["due_at"], first["due_at"])
        # L'activité reste comptabilisée : c'est bien une revue effectuée.
        self.assertEqual(second["reviews_count"], before.reviews_count + 1)

    def test_early_review_can_still_demote(self):
        """Un échec reste un signal, même prématuré."""
        self._review("know")
        CardSRSState.objects.filter(user=self.user, microarticle_id=self.card.id).update(
            srs_level=3,
            due_at=timezone.now() + timedelta(days=5),
        )

        srs = self._review("again")
        # Niveau 3 − 2 niveaux de sanction = retour au niveau 1, échéance à demain.
        self.assertEqual(srs["level"], 1)
        state = self._srs_state()
        self.assertGreater(state.due_at, timezone.now())
        self.assertLess(state.due_at, timezone.now() + timedelta(days=2))

    def test_due_review_still_promotes(self):
        """La règle des revues en avance ne doit pas freiner le flux normal."""
        self._review("know")
        CardSRSState.objects.filter(user=self.user, microarticle_id=self.card.id).update(
            due_at=timezone.now() - timedelta(hours=1)
        )

        srs = self._review("know")
        self.assertEqual(srs["level"], 3)

    def _add_card(self, *, title: str, slug: str) -> MicroArticlePage:
        index = MicroArticleIndexPage.objects.first()
        assert index is not None
        page = MicroArticlePage(
            title=title,
            slug=slug,
            answer_express="Réponse express.",
            takeaway="À retenir.",
        )
        index.add_child(instance=page)
        page.save_revision().publish()
        DeckCard.objects.get_or_create(deck=self.deck, microarticle_id=page.id)
        return page

    def test_srs_next_skips_excluded_cards(self):
        """« Passer » : sans exclusion, la file redonnerait la même carte.

        Indépendant de l'ordre de service (aléatoire pour les nouvelles) :
        avec deux cartes, exclure celle qui vient d'être servie rend l'autre
        déterministe.
        """
        other = self._add_card(title="Aspirine", slug="aspirine")
        url = f"/api/v1/learning/srs/next/?scope=deck&deck_id={self.deck.id}"

        first = self.client.get(url, secure=True)
        self.assertEqual(first.status_code, 200)
        first_id = first.data["card"]["id"]
        self.assertIn(first_id, (self.card.id, other.id))
        other_id = other.id if first_id == self.card.id else self.card.id

        # La carte servie exclue, il ne reste que l'autre.
        second = self.client.get(f"{url}&exclude_ids={first_id}", secure=True)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.data["card"]["id"], other_id)

        # L'exclusion ne vaut que pour la requête : rien n'a été noté ni
        # écrit — la carte passée est toujours serviable. C'est déterministe
        # en excluant l'autre : il ne reste alors qu'elle.
        third = self.client.get(f"{url}&exclude_ids={other_id}", secure=True)
        self.assertEqual(third.data["card"]["id"], first_id)

        empty = self.client.get(f"{url}&exclude_ids={self.card.id},{other.id}", secure=True)
        self.assertEqual(empty.status_code, 200)
        self.assertIsNone(empty.data.get("card"))

    def test_srs_next_excludes_apply_to_future_due_cards(self):
        """Même en mode « tout », la carte passée ne doit pas revenir."""
        other = self._add_card(title="Ibuprofene", slug="ibuprofene")
        for card_id in (self.card.id, other.id):
            self.client.post(
                "/api/v1/learning/srs/review/",
                {"card_id": card_id, "rating": "know"},
                format="json",
                secure=True,
            )

        url = f"/api/v1/learning/srs/next/?scope=deck&deck_id={self.deck.id}&only_due=false"
        resp = self.client.get(f"{url}&exclude_ids={self.card.id}", secure=True)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["card"]["id"], other.id)

    def test_new_cards_quota_caps_counts(self):
        """Sans plafond, un pack de 60 fiches afficherait « 60 à revoir »."""
        self.user.srs_new_cards_per_day = 1
        self.user.save()
        self._add_card(title="Aspirine", slug="aspirine-quota")
        self._add_card(title="Ibuprofene", slug="ibuprofene-quota")

        # Trois cartes jamais vues, mais le plafond n'en laisse servir qu'une.
        data = self._counts(f"?scope=deck&deck_id={self.deck.id}")
        self.assertEqual(data["total"], 3)
        self.assertEqual(data["new"], 1)

    def test_new_cards_quota_exhaustion_stops_unseen_but_not_due(self):
        self.user.srs_new_cards_per_day = 1
        self.user.save()
        other = self._add_card(title="Aspirine", slug="aspirine-quota")

        url = f"/api/v1/learning/srs/next/?scope=deck&deck_id={self.deck.id}"
        first = self.client.get(url, secure=True)
        # L'une des deux cartes jamais vues est servie — laquelle importe peu
        # (ordre aléatoire), ce qui compte est qu'elle le soit avant épuisement.
        self.assertIn(first.data["card"]["id"], (self.card.id, other.id))

        # Une première revue introduit la carte : le quota du jour est épuisé.
        self._review("know")
        self.assertEqual(self._counts(f"?scope=deck&deck_id={self.deck.id}")["new"], 0)

        # La carte jamais vue n'est plus servie, même en mode « tout » : le
        # plafond vaut partout. Seule l'échéance future reste servable.
        resp = self.client.get(f"{url}&only_due=true", secure=True)
        self.assertIsNone(resp.data.get("card"))
        resp = self.client.get(f"{url}&only_due=false", secure=True)
        self.assertEqual(resp.data["card"]["id"], self.card.id)

    def test_new_cards_quota_resets_the_next_day(self):
        self.user.srs_new_cards_per_day = 1
        self.user.save()
        self._add_card(title="Aspirine", slug="aspirine-quota")
        self._review("know")
        self.assertEqual(self._counts(f"?scope=deck&deck_id={self.deck.id}")["new"], 0)

        # La revue d'hier ne consomme pas le quota d'aujourd'hui.
        CardSRSState.objects.filter(user=self.user, microarticle_id=self.card.id).update(
            created_at=timezone.now() - timedelta(days=1)
        )
        self.assertEqual(self._counts(f"?scope=deck&deck_id={self.deck.id}")["new"], 1)

    def test_zero_new_cards_per_day_disables_introductions(self):
        self.user.srs_new_cards_per_day = 0
        self.user.save()
        data = self._counts(f"?scope=deck&deck_id={self.deck.id}")
        self.assertEqual(data["new"], 0)

        url = f"/api/v1/learning/srs/next/?scope=deck&deck_id={self.deck.id}"
        resp = self.client.get(url, secure=True)
        self.assertIsNone(resp.data.get("card"))

    def _counts(self, query: str = ""):
        resp = self.client.get(f"/api/v1/learning/srs/counts/{query}", secure=True)
        self.assertEqual(resp.status_code, 200)
        return resp.data

    def test_srs_counts_reports_unseen_cards_as_available(self):
        data = self._counts(f"?scope=deck&deck_id={self.deck.id}")
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["new"], 1)
        self.assertEqual(data["due"], 0)
        self.assertEqual(data["later"], 0)

    def test_srs_counts_follow_reviews(self):
        # Après une note, la carte sort de la file du jour…
        self.client.post(
            "/api/v1/learning/srs/review/",
            {"card_id": self.card.id, "rating": "know"},
            format="json",
            secure=True,
        )
        data = self._counts(f"?scope=deck&deck_id={self.deck.id}")
        self.assertEqual((data["due"], data["new"], data["later"]), (0, 0, 1))

        # …et y revient dès que l'échéance est passée.
        from learning.models import CardSRSState

        CardSRSState.objects.filter(user=self.user, microarticle_id=self.card.id).update(
            due_at=timezone.now() - timedelta(days=1)
        )
        data = self._counts(f"?scope=deck&deck_id={self.deck.id}")
        self.assertEqual((data["due"], data["new"], data["later"]), (1, 0, 0))

    def test_srs_counts_reject_deck_scope_without_deck_id(self):
        resp = self.client.get("/api/v1/learning/srs/counts/?scope=deck", secure=True)
        self.assertEqual(resp.status_code, 400)

    def test_srs_counts_ignore_other_users_decks(self):
        User = get_user_model()
        other = User.objects.create_user(username="u2", email="u2@example.com", password="pw")
        self.client.force_login(other)

        data = self._counts()
        self.assertEqual((data["total"], data["due"], data["new"]), (0, 0, 0))

    def _import_progress(self, *, time_ms: int, updated_at):
        return self.client.post(
            "/api/v1/learning/progress/import/",
            {
                "device_id": "dev-1",
                "lessons": {
                    str(self.card.id): {
                        "seen": True,
                        "time_ms": time_ms,
                        "updated_at": updated_at.isoformat(),
                    }
                },
            },
            format="json",
            secure=True,
        )

    def _server_time_ms(self) -> int:
        resp = self.client.get("/api/v1/learning/progress/", secure=True)
        self.assertEqual(resp.status_code, 200)
        row = next(r for r in resp.data if r["lesson_id"] == self.card.id)
        return row["time_ms"]

    def test_import_does_not_double_count_cumulative_time(self):
        """Le client envoie un time_ms cumule : les imports successifs ne doivent pas s additionner."""
        now = timezone.now()

        self.assertEqual(self._import_progress(time_ms=60_000, updated_at=now).status_code, 200)
        self.assertEqual(self._server_time_ms(), 60_000)

        # Nouvelle session de 30s : le client renvoie le total cumule, pas le delta.
        resp = self._import_progress(time_ms=90_000, updated_at=now + timedelta(minutes=1))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self._server_time_ms(), 90_000)

    def test_import_is_idempotent_on_time_ms(self):
        now = timezone.now()
        self._import_progress(time_ms=60_000, updated_at=now)
        self._import_progress(time_ms=60_000, updated_at=now)
        self.assertEqual(self._server_time_ms(), 60_000)

    def test_import_keeps_highest_time_ms_when_a_device_lags(self):
        now = timezone.now()
        self._import_progress(time_ms=90_000, updated_at=now)
        # Un appareil en retard renvoie un total plus ancien : on ne regresse pas.
        self._import_progress(time_ms=60_000, updated_at=now + timedelta(minutes=1))
        self.assertEqual(self._server_time_ms(), 90_000)

    def _patch_progress(self, *, updated_at, **fields):
        return self.client.patch(
            f"/api/v1/learning/progress/{self.card.id}/",
            {**fields, "updated_at": updated_at.isoformat()},
            format="json",
            secure=True,
        )

    def test_future_client_clock_is_capped_to_server_now(self):
        before = timezone.now()
        resp = self._patch_progress(seen=True, updated_at=before + timedelta(hours=1))
        self.assertEqual(resp.status_code, 200)

        stored = LessonProgress.objects.get(user=self.user, lesson_id=self.card.id)
        self.assertGreaterEqual(stored.updated_at, before)
        self.assertLessEqual(stored.updated_at, timezone.now())

    def test_future_client_clock_does_not_freeze_later_writes(self):
        now = timezone.now()

        # Appareil dont l horloge avance d une heure.
        self._patch_progress(percent=10, completed=False, updated_at=now + timedelta(hours=1))
        # Appareil a l heure, qui ecrit apres : il doit gagner malgre l horodatage
        # nominalement plus ancien.
        resp = self._patch_progress(percent=100, completed=True, updated_at=now + timedelta(seconds=1))

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["percent"], 100)
        self.assertTrue(resp.data["completed"])

    def test_row_already_poisoned_by_a_future_timestamp_is_repaired(self):
        now = timezone.now()
        LessonProgress.objects.create(
            user=self.user,
            lesson_id=self.card.id,
            seen=True,
            percent=10,
            updated_at=now + timedelta(days=2),
        )

        resp = self._patch_progress(percent=100, completed=True, updated_at=now)
        self.assertEqual(resp.status_code, 200)

        stored = LessonProgress.objects.get(user=self.user, lesson_id=self.card.id)
        self.assertLessEqual(stored.updated_at, timezone.now())

        # La ligne n est plus gelee : l ecriture suivante passe.
        resp2 = self._patch_progress(percent=100, completed=True, updated_at=timezone.now())
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(resp2.data["percent"], 100)
        self.assertTrue(resp2.data["completed"])

    def test_future_last_seen_at_is_capped_too(self):
        now = timezone.now()
        resp = self._patch_progress(
            seen=True,
            last_seen_at=(now + timedelta(hours=1)).isoformat(),
            updated_at=now,
        )
        self.assertEqual(resp.status_code, 200)

        stored = LessonProgress.objects.get(user=self.user, lesson_id=self.card.id)
        self.assertLessEqual(stored.last_seen_at, timezone.now())

    def test_unpublished_card_cannot_be_reviewed_or_receive_progress(self):
        index = MicroArticleIndexPage.objects.first()
        assert index is not None
        draft = MicroArticlePage(
            title="Brouillon interne",
            slug="brouillon-interne",
            live=False,
        )
        index.add_child(instance=draft)

        review = self.client.post(
            "/api/v1/learning/srs/review/",
            {"card_id": draft.id, "rating": "know"},
            format="json",
            secure=True,
        )
        self.assertEqual(review.status_code, 404)

        progress = self.client.patch(
            f"/api/v1/learning/progress/{draft.id}/",
            {"seen": True, "updated_at": timezone.now().isoformat()},
            format="json",
            secure=True,
        )
        self.assertEqual(progress.status_code, 404)


class StreakTests(APITestCase):
    """Série de jours de révision, calculée depuis le journal."""

    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="u1", email="u1@example.com", password="pw")
        self.client.force_login(self.user)

    def _review_event_at(self, when):
        """Journalise une revue à l'instant donné (created_at est en
        auto_now_add : il faut l'écrire après coup pour le fixer)."""
        event = LearningEvent.objects.create(user=self.user, type="srs_reviewed", payload={})
        LearningEvent.objects.filter(id=event.id).update(created_at=when)

    def _days_ago(self, n: int):
        # Retrancher exactement n fois 24 h conserve l'heure dans la journée :
        # on atterrit toujours sur le n-ième jour calendaire précédent.
        return timezone.now() - timedelta(days=n)

    def _streak(self):
        resp = self.client.get("/api/v1/learning/srs/streak/", secure=True)
        self.assertEqual(resp.status_code, 200)
        return resp.data

    def test_no_review_yields_zero_streak(self):
        data = self._streak()
        self.assertEqual(
            (data["current"], data["longest"], data["today_done"], data["reviews_today"]),
            (0, 0, False, 0),
        )
        self.assertIsNone(data["last_review_on"])

    def test_review_today_starts_the_streak(self):
        self._review_event_at(timezone.now())
        data = self._streak()
        self.assertEqual((data["current"], data["longest"]), (1, 1))
        self.assertTrue(data["today_done"])
        self.assertEqual(data["reviews_today"], 1)

    def test_consecutive_days_accumulate(self):
        for n in (2, 1, 0):
            self._review_event_at(self._days_ago(n))
        data = self._streak()
        self.assertEqual((data["current"], data["longest"]), (3, 3))

    def test_several_reviews_same_day_count_once_but_sum_up(self):
        self._review_event_at(timezone.now())
        self._review_event_at(timezone.now())
        data = self._streak()
        self.assertEqual(data["current"], 1)
        self.assertEqual(data["reviews_today"], 2)

    def test_missing_today_does_not_kill_the_streak(self):
        """La journée en cours n'est pas finie : tant qu'elle peut encore être
        remplie, la série reste vivante — sinon elle punirait les habitués du
        soir qui consultent le matin."""
        for n in (2, 1):
            self._review_event_at(self._days_ago(n))
        data = self._streak()
        self.assertEqual(data["current"], 2)
        self.assertFalse(data["today_done"])

    def test_gap_breaks_the_current_streak_but_not_the_record(self):
        # Une série de trois jours, un trou, puis hier seul.
        for n in (5, 4, 3):
            self._review_event_at(self._days_ago(n))
        self._review_event_at(self._days_ago(1))
        data = self._streak()
        self.assertEqual(data["current"], 1)
        self.assertEqual(data["longest"], 3)

    def test_dead_streak_is_zero(self):
        self._review_event_at(self._days_ago(3))
        data = self._streak()
        self.assertEqual(data["current"], 0)
        self.assertEqual(data["longest"], 1)

    def test_unauthenticated_is_rejected(self):
        self.client.logout()
        resp = self.client.get("/api/v1/learning/srs/streak/", secure=True)
        self.assertEqual(resp.status_code, 403)


class CardReadJournalTests(APITestCase):
    """La transition vers « lu » journalise un card_read — une seule fois."""

    @classmethod
    def setUpTestData(cls):
        root = Page.get_first_root_node()
        if not Site.objects.exists():
            Site.objects.create(hostname="localhost", root_page=root, is_default_site=True)
        index = MicroArticleIndexPage(title="Micro", slug="micro")
        root.add_child(instance=index)
        index.save_revision().publish()
        page = MicroArticlePage(
            title="Metformine",
            slug="metformine",
            answer_express="Elle améliore la sensibilité à l'insuline.",
        )
        index.add_child(instance=page)
        page.save_revision().publish()

    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="u1", email="u1@example.com", password="pw")
        self.client.force_login(self.user)
        self.card = MicroArticlePage.objects.get(slug="metformine")

    def _read_events(self):
        return LearningEvent.objects.filter(user=self.user, type="card_read")

    def _patch_progress(self, **fields):
        payload = {"updated_at": timezone.now().isoformat(), **fields}
        resp = self.client.patch(
            f"/api/v1/learning/progress/{self.card.id}/",
            payload,
            format="json",
            secure=True,
        )
        self.assertEqual(resp.status_code, 200)

    def test_completion_writes_one_event(self):
        self._patch_progress(completed=True)
        self.assertEqual(self._read_events().count(), 1)
        self.assertEqual(self._read_events().get().lesson_id, self.card.id)

    def test_repeated_syncs_of_same_completion_count_once(self):
        self._patch_progress(completed=True)
        # Le sync retente tant que la fiche est en pending : la même lecture
        # ne doit pas compter deux fois.
        self._patch_progress(completed=True)
        self.assertEqual(self._read_events().count(), 1)

    def test_seen_without_completion_writes_nothing(self):
        self._patch_progress(seen=True)
        self.assertEqual(self._read_events().count(), 0)

    def test_import_path_also_journals(self):
        resp = self.client.post(
            "/api/v1/learning/progress/import/",
            {
                "device_id": "device-test",
                "lessons": {
                    str(self.card.id): {
                        "completed": True,
                        "updated_at": timezone.now().isoformat(),
                    }
                },
            },
            format="json",
            secure=True,
        )
        self.assertEqual(resp.status_code, 200)
        event = self._read_events().get()
        self.assertEqual(event.device_id, "device-test")

    def test_reread_after_unread_journals_again(self):
        self._patch_progress(completed=True)
        self._patch_progress(completed=False)
        self._patch_progress(completed=True)
        self.assertEqual(self._read_events().count(), 2)


class DailyDoseTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        root = Page.get_first_root_node()
        if not Site.objects.exists():
            Site.objects.create(hostname="localhost", root_page=root, is_default_site=True)
        index = MicroArticleIndexPage(title="Micro", slug="micro")
        root.add_child(instance=index)
        index.save_revision().publish()
        for slug in ("carte-a", "carte-b"):
            page = MicroArticlePage(title=slug, slug=slug, answer_express="…")
            index.add_child(instance=page)
            page.save_revision().publish()

    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="u1", email="u1@example.com", password="pw")
        self.client.force_login(self.user)
        self.card_a = MicroArticlePage.objects.get(slug="carte-a").id
        self.card_b = MicroArticlePage.objects.get(slug="carte-b").id

    def _read_event(self, lesson_id: int, when=None):
        event = LearningEvent.objects.create(
            user=self.user, type="card_read", lesson_id=lesson_id, payload={}
        )
        if when is not None:
            LearningEvent.objects.filter(id=event.id).update(created_at=when)

    def _dose(self):
        resp = self.client.get("/api/v1/learning/dose/", secure=True)
        self.assertEqual(resp.status_code, 200)
        return resp.data

    def test_empty_dose(self):
        data = self._dose()
        self.assertEqual((data["target"], data["done"]), (5, 0))

    def test_target_comes_from_preferences(self):
        self.user.dose_cards_per_day = 12
        self.user.save()
        self.assertEqual(self._dose()["target"], 12)

    def test_reads_count_distinct_lessons_only(self):
        # Deux événements pour la même fiche (relecture après « non lu ») :
        # la dose n'avance que d'un.
        self._read_event(self.card_a)
        self._read_event(self.card_a)
        self._read_event(self.card_b)
        self.assertEqual(self._dose()["done"], 2)

    def test_yesterday_reads_do_not_count(self):
        self._read_event(self.card_a, when=timezone.now() - timedelta(days=1))
        self.assertEqual(self._dose()["done"], 0)

    def test_other_event_types_do_not_count(self):
        LearningEvent.objects.create(
            user=self.user, type="srs_reviewed", lesson_id=self.card_a, payload={}
        )
        self.assertEqual(self._dose()["done"], 0)

    def test_unauthenticated_is_rejected(self):
        self.client.logout()
        resp = self.client.get("/api/v1/learning/dose/", secure=True)
        self.assertEqual(resp.status_code, 403)


class RetentionTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="u1", email="u1@example.com", password="pw")
        self.client.force_login(self.user)

    def _review(self, rating="know", *, introduction=False, early=False, level_before=1,
                user=None, when=None):
        event = LearningEvent.objects.create(
            user=user or self.user,
            type="srs_reviewed",
            payload={
                "rating": rating,
                "level_before": level_before,
                "level_after": level_before + 1,
                "early": early,
                "introduction": introduction,
                "reviews_count": 1,
            },
        )
        if when is not None:
            LearningEvent.objects.filter(id=event.id).update(created_at=when)
        return event

    def _report(self, query=""):
        resp = self.client.get(f"/api/v1/learning/srs/retention/{query}", secure=True)
        self.assertEqual(resp.status_code, 200)
        return resp.data

    def test_empty_report_is_honest_nulls(self):
        data = self._report()
        self.assertEqual(data["reviews_total"], 0)
        self.assertIsNone(data["retention_rate"])
        self.assertIsNone(data["retention_rate_30d"])
        self.assertIsNone(data["introduction_rate"])
        self.assertEqual(data["by_level"], [])

    def test_introductions_and_early_reviews_are_not_tests(self):
        self._review("again", introduction=True)
        self._review("again", early=True)
        self._review("know")
        data = self._report()
        self.assertEqual(data["reviews_total"], 3)
        self.assertEqual(data["true_tests"], 1)
        # L'échec en introduction ne plombe pas la rétention mesurée.
        self.assertEqual(data["retention_rate"], 1.0)

    def test_again_counts_as_forgetting_know_and_medium_as_remembered(self):
        self._review("know")
        self._review("medium")
        self._review("again")
        data = self._report()
        self.assertEqual((data["remembered"], data["forgotten"]), (2, 1))
        self.assertAlmostEqual(data["retention_rate"], 2 / 3)

    def test_by_level_buckets_with_intervals(self):
        self._review("know", level_before=5)
        self._review("again", level_before=5)
        self._review("know", level_before=1)
        data = self._report()
        rows = {row["level"]: row for row in data["by_level"]}
        self.assertEqual(rows[5]["tests"], 2)
        self.assertEqual(rows[5]["remembered"], 1)
        self.assertEqual(rows[5]["interval_days"], 30)
        self.assertEqual(rows[1]["interval_days"], 1)
        self.assertAlmostEqual(rows[1]["rate"], 1.0)

    def test_30d_window_excludes_old_reviews(self):
        self._review("again", when=timezone.now() - timedelta(days=40))
        self._review("know")
        data = self._report()
        # La rétention globale intègre le vieil échec, pas celle des 30 jours.
        self.assertAlmostEqual(data["retention_rate"], 0.5)
        self.assertEqual(data["retention_rate_30d"], 1.0)
        self.assertEqual(data["true_tests_30d"], 1)

    def test_introduction_rate_is_tracked_separately(self):
        self._review("know", introduction=True)
        self._review("again", introduction=True)
        data = self._report()
        self.assertEqual(data["introduction_total"], 2)
        self.assertAlmostEqual(data["introduction_rate"], 0.5)

    def test_scope_all_forbidden_for_regular_users(self):
        resp = self.client.get("/api/v1/learning/srs/retention/?scope=all", secure=True)
        self.assertEqual(resp.status_code, 403)

    def test_scope_all_aggregates_across_users_for_staff(self):
        User = get_user_model()
        staff = User.objects.create_user(
            username="staff", email="s@example.com", password="pw", is_staff=True
        )
        other = User.objects.create_user(username="u2", email="u2@example.com", password="pw")
        self._review("know")
        self._review("again", user=other)
        self.client.force_login(staff)
        data = self._report("?scope=all")
        self.assertEqual(data["scope"], "all")
        self.assertEqual(data["true_tests"], 2)
        self.assertAlmostEqual(data["retention_rate"], 0.5)

    def test_levels_distribution_reflects_current_states(self):
        from content.models import MicroArticleIndexPage, MicroArticlePage
        from wagtail.models import Page

        root = Page.get_first_root_node()
        index = MicroArticleIndexPage(title="Micro", slug="micro-ret")
        root.add_child(instance=index)
        index.save_revision().publish()
        page = MicroArticlePage(title="C", slug="c-ret", answer_express="…")
        index.add_child(instance=page)
        page.save_revision().publish()
        from .models import CardSRSState

        CardSRSState.objects.create(user=self.user, microarticle=page, srs_level=6)
        data = self._report()
        dist = {row["level"]: row for row in data["levels_distribution"]}
        self.assertEqual(dist[6]["cards"], 1)
        self.assertEqual(dist[6]["interval_days"], 60)

    def test_unauthenticated_is_rejected(self):
        self.client.logout()
        resp = self.client.get("/api/v1/learning/srs/retention/", secure=True)
        self.assertEqual(resp.status_code, 403)
