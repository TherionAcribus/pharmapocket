from __future__ import annotations

from unittest import mock

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models.query import QuerySet
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APITestCase
from wagtail.models import Page, Site

from content.views.helpers import _get_or_create_default_deck

from .models import (
    Deck,
    DeckCard,
    MicroArticleIndexPage,
    MicroArticlePage,
    Subject,
    SubjectCard,
    UserDeckProgress,
)


class DefaultDeckConcurrencyTests(APITestCase):
    def test_creation_collision_returns_the_concurrent_default_deck(self):
        user = get_user_model().objects.create_user(
            username="default-deck-race",
            email="default-deck-race@example.com",
            password="pharmapocket-test-pwd",
        )
        concurrent_deck = Deck.objects.create(
            user=user,
            type=Deck.DeckType.USER,
            name="Deck concurrent",
            is_default=True,
            sort_order=0,
        )

        original_first = QuerySet.first
        first_deck_read = True

        def hide_default_on_initial_read(queryset):
            nonlocal first_deck_read
            if first_deck_read and queryset.model is Deck:
                first_deck_read = False
                return None
            return original_first(queryset)

        with mock.patch.object(QuerySet, "first", autospec=True, side_effect=hide_default_on_initial_read):
            deck = _get_or_create_default_deck(user)

        self.assertEqual(deck.pk, concurrent_deck.pk)
        self.assertEqual(
            Deck.objects.filter(user=user, type=Deck.DeckType.USER, is_default=True).count(),
            1,
        )


class DeckCardQueryCountTests(APITestCase):
    """Les vues qui sérialisent des DeckCard en boucle ne doivent pas faire de N+1 sur les tags."""

    def setUp(self):
        super().setUp()
        root = Page.get_first_root_node()
        if not Site.objects.exists():
            Site.objects.create(hostname="localhost", root_page=root, is_default_site=True)

        self.index = MicroArticleIndexPage(title="Micro queries", slug="micro-queries")
        root.add_child(instance=self.index)
        self.index.save_revision().publish()

        self.user = get_user_model().objects.create_user(
            username="deck-queries",
            email="deck-queries@example.com",
            password="pharmapocket-test-pwd",
        )
        self.client.force_authenticate(user=self.user)

        self.deck = Deck.objects.create(
            user=self.user,
            type=Deck.DeckType.USER,
            name="Mes cartes",
            is_default=True,
            sort_order=0,
        )
        self.card_count = 0

    def _add_cards(self, count: int):
        for _ in range(count):
            self.card_count += 1
            n = self.card_count
            page = MicroArticlePage(
                title=f"Carte {n}",
                slug=f"carte-{n}",
                answer_express=f"Réponse {n}.",
            )
            self.index.add_child(instance=page)
            # Plusieurs tags par carte : un N+1 sur les tags coûterait 1 requête par carte.
            page.tags.add(f"tag-a-{n}", f"tag-b-{n}")
            page.save()
            page.save_revision().publish()
            DeckCard.objects.create(deck=self.deck, microarticle=page, sort_order=n)

    def _query_count(self, url: str) -> int:
        with CaptureQueriesContext(connection) as ctx:
            resp = self.client.get(url, secure=True)
        self.assertEqual(resp.status_code, 200)
        return len(ctx)

    def _assert_constant_query_count(self, url: str):
        self._add_cards(2)
        with_two = self._query_count(url)
        self._add_cards(4)
        with_six = self._query_count(url)
        self.assertEqual(
            with_two,
            with_six,
            f"{url} : {with_two} requêtes pour 2 cartes vs {with_six} pour 6 → N+1",
        )

    def test_deck_cards_query_count_is_constant(self):
        self._assert_constant_query_count(f"/api/v1/content/decks/{self.deck.id}/cards/")

    def test_deck_detail_query_count_is_constant(self):
        self._assert_constant_query_count(f"/api/v1/content/decks/{self.deck.id}/")

    def test_saved_list_query_count_is_constant(self):
        self._assert_constant_query_count("/api/v1/content/saved/")

    def test_tags_are_still_serialized(self):
        self._add_cards(1)
        resp = self.client.get(f"/api/v1/content/decks/{self.deck.id}/cards/", secure=True)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["count"], 1)
        self.assertEqual(sorted(resp.data["results"][0]["tags"]), ["tag-a-1", "tag-b-1"])


class BulkWriteQueryCountTests(APITestCase):
    """Les écritures en lot (reorder, bulk-add) ne doivent pas faire 1 requête par carte."""

    def setUp(self):
        super().setUp()
        root = Page.get_first_root_node()
        if not Site.objects.exists():
            Site.objects.create(hostname="localhost", root_page=root, is_default_site=True)

        self.index = MicroArticleIndexPage(title="Micro bulk", slug="micro-bulk")
        root.add_child(instance=self.index)
        self.index.save_revision().publish()

        self.user = get_user_model().objects.create_user(
            username="bulk-staff",
            email="bulk-staff@example.com",
            password="pharmapocket-test-pwd",
            is_staff=True,
        )
        self.client.force_authenticate(user=self.user)

        self.page_count = 0

    def _make_pages(self, count: int) -> list[MicroArticlePage]:
        pages = []
        for _ in range(count):
            self.page_count += 1
            n = self.page_count
            page = MicroArticlePage(
                title=f"Carte bulk {n}",
                slug=f"carte-bulk-{n}",
                answer_express=f"Réponse {n}.",
            )
            self.index.add_child(instance=page)
            page.save_revision().publish()
            pages.append(page)
        return pages

    def _post_query_count(self, url: str, payload: dict) -> int:
        with CaptureQueriesContext(connection) as ctx:
            resp = self.client.post(url, payload, format="json", secure=True)
        self.assertEqual(resp.status_code, 200, resp.data)
        return len(ctx)

    # --- Subject reorder -------------------------------------------------

    def _subject_with_cards(self, slug: str, count: int) -> Subject:
        subject = Subject.objects.create(name=slug, slug=slug)
        for page in self._make_pages(count):
            SubjectCard.objects.create(subject=subject, microarticle=page)
        return subject

    def _reorder_query_count(self, subject: Subject) -> int:
        ids = list(subject.subject_cards.order_by("sort_order", "id").values_list("id", flat=True))
        # Ordre inversé : chaque carte change de position, donc chaque carte doit être écrite.
        return self._post_query_count(
            f"/api/v1/content/subjects/{subject.slug}/cards/reorder/",
            {"order": list(reversed(ids))},
        )

    def test_subject_reorder_query_count_is_constant(self):
        with_two = self._reorder_query_count(self._subject_with_cards("reorder-2", 2))
        with_six = self._reorder_query_count(self._subject_with_cards("reorder-6", 6))
        self.assertEqual(
            with_two,
            with_six,
            f"reorder : {with_two} requêtes pour 2 cartes vs {with_six} pour 6 → écriture en boucle",
        )

    def test_subject_reorder_applies_the_requested_order(self):
        subject = self._subject_with_cards("reorder-apply", 3)
        ids = list(subject.subject_cards.order_by("sort_order", "id").values_list("id", flat=True))
        expected = [ids[2], ids[0], ids[1]]

        resp = self.client.post(
            f"/api/v1/content/subjects/{subject.slug}/cards/reorder/",
            {"order": expected},
            format="json",
            secure=True,
        )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["updated"], 3)
        self.assertEqual(
            list(subject.subject_cards.order_by("sort_order", "id").values_list("id", flat=True)),
            expected,
        )

    def test_subject_reorder_ignores_unknown_ids(self):
        subject = self._subject_with_cards("reorder-unknown", 2)
        ids = list(subject.subject_cards.order_by("sort_order", "id").values_list("id", flat=True))

        resp = self.client.post(
            f"/api/v1/content/subjects/{subject.slug}/cards/reorder/",
            {"order": [999999, ids[1], ids[0]]},
            format="json",
            secure=True,
        )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            list(subject.subject_cards.order_by("sort_order", "id").values_list("id", flat=True)),
            [ids[1], ids[0]],
        )

    # --- Pack bulk-add ---------------------------------------------------

    def _official_pack(self, name: str) -> Deck:
        return Deck.objects.create(
            type=Deck.DeckType.OFFICIAL,
            name=name,
            sort_order=0,
        )

    def _bulk_add_query_count(self, count: int) -> int:
        deck = self._official_pack(f"pack-bulk-{count}")
        pages = self._make_pages(count)
        return self._post_query_count(
            f"/api/v1/content/admin/packs/{deck.id}/bulk-add/",
            {"microarticle_ids": [p.id for p in pages]},
        )

    def test_bulk_add_query_count_is_constant(self):
        with_two = self._bulk_add_query_count(2)
        with_six = self._bulk_add_query_count(6)
        self.assertEqual(
            with_two,
            with_six,
            f"bulk-add : {with_two} requêtes pour 2 cartes vs {with_six} pour 6 → écriture en boucle",
        )

    def test_bulk_add_resolves_ids_slugs_and_reports_counts(self):
        deck = self._official_pack("pack-bulk-mixed")
        by_id, by_slug, already = self._make_pages(3)
        DeckCard.objects.create(deck=deck, microarticle=already, sort_order=0)

        resp = self.client.post(
            f"/api/v1/content/admin/packs/{deck.id}/bulk-add/",
            {
                "items": f"{by_id.id}\n{by_slug.slug}\n{already.slug}\ninconnu-xyz\n{by_id.id}",
            },
            format="json",
            secure=True,
        )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["added"], 2)
        # already.slug + le doublon de by_id.id
        self.assertEqual(resp.data["already_present"], 2)
        self.assertEqual(resp.data["not_found"], 1)

        links = list(DeckCard.objects.filter(deck=deck).order_by("sort_order", "id"))
        self.assertEqual(
            [link.microarticle_id for link in links],
            [already.id, by_id.id, by_slug.id],
        )
        self.assertEqual([link.sort_order for link in links], [0, 1, 2])


class OfficialDeckProgressPayloadTests(APITestCase):
    """Les 4 endpoints qui exposent la progression partagent `build_progress_payload`."""

    PROGRESS_FIELDS = (
        "started_at",
        "last_seen_at",
        "cards_seen_count",
        "cards_done_count",
        "progress_pct",
        "mode_last",
        "last_card_id",
    )

    def setUp(self):
        super().setUp()
        root = Page.get_first_root_node()
        if not Site.objects.exists():
            Site.objects.create(hostname="localhost", root_page=root, is_default_site=True)

        self.index = MicroArticleIndexPage(title="Micro progress", slug="micro-progress")
        root.add_child(instance=self.index)
        self.index.save_revision().publish()

        self.user = get_user_model().objects.create_user(
            username="deck-progress",
            email="deck-progress@example.com",
            password="pharmapocket-test-pwd",
        )
        self.client.force_authenticate(user=self.user)

        self.deck = Deck.objects.create(
            type=Deck.DeckType.OFFICIAL,
            status=Deck.Status.PUBLISHED,
            name="Pack progression",
            sort_order=0,
        )
        self.cards = []
        for n in range(4):
            page = MicroArticlePage(
                title=f"Progress {n}",
                slug=f"progress-{n}",
                answer_express=f"Réponse {n}.",
            )
            self.index.add_child(instance=page)
            page.save_revision().publish()
            DeckCard.objects.create(deck=self.deck, microarticle=page, sort_order=n)
            self.cards.append(page)

    def _payloads(self) -> dict[str, dict]:
        listing = self.client.get("/api/v1/content/decks/?type=official", secure=True)
        self.assertEqual(listing.status_code, 200)
        listed = next(item for item in listing.data if item["id"] == self.deck.id)

        detail = self.client.get(f"/api/v1/content/decks/{self.deck.id}/", secure=True)
        self.assertEqual(detail.status_code, 200)

        start = self.client.post(f"/api/v1/content/decks/{self.deck.id}/start/", secure=True)
        self.assertEqual(start.status_code, 200)

        progress = self.client.post(
            f"/api/v1/content/decks/{self.deck.id}/progress/",
            {},
            format="json",
            secure=True,
        )
        self.assertEqual(progress.status_code, 200)

        return {
            "list": listed["progress"],
            "detail": detail.data["progress"],
            "start": start.data,
            "progress": progress.data,
        }

    def _assert_all_agree(self, expected: dict):
        for name, payload in self._payloads().items():
            for field, value in expected.items():
                self.assertEqual(payload[field], value, f"{name}.{field}")

    def test_progress_is_none_before_any_start(self):
        listing = self.client.get("/api/v1/content/decks/?type=official", secure=True)
        listed = next(item for item in listing.data if item["id"] == self.deck.id)
        self.assertIsNone(listed["progress"])

        detail = self.client.get(f"/api/v1/content/decks/{self.deck.id}/", secure=True)
        self.assertIsNone(detail.data["progress"])

    def test_counts_and_pct_are_identical_on_every_endpoint(self):
        self.client.post(f"/api/v1/content/decks/{self.deck.id}/start/", secure=True)
        self.client.post(
            f"/api/v1/content/decks/{self.deck.id}/progress/",
            {"cards_seen_count": 3, "cards_done_count": 1},
            format="json",
            secure=True,
        )

        # effective = max(done, seen) = 3 sur 4 cartes.
        self._assert_all_agree({"cards_seen_count": 3, "cards_done_count": 1, "progress_pct": 75})

        payloads = self._payloads()
        for name, payload in payloads.items():
            self.assertEqual(
                sorted(f for f in payload if f != "deck_id"),
                sorted(self.PROGRESS_FIELDS),
                f"{name} : champs de progression divergents",
            )

    def test_seen_count_is_backfilled_from_last_card_id_everywhere(self):
        # Progression enregistrée sans compteur : seul last_card_id est connu.
        self.client.post(f"/api/v1/content/decks/{self.deck.id}/start/", secure=True)
        UserDeckProgress.objects.filter(user=self.user, deck=self.deck).update(
            cards_seen_count=0,
            cards_done_count=0,
            last_card=self.cards[2],
        )

        # 3e carte (sort_order=2) → 3 cartes vues sur 4.
        self._assert_all_agree({"cards_seen_count": 3, "progress_pct": 75})

    def test_deck_list_progress_query_count_is_constant(self):
        self.client.post(f"/api/v1/content/decks/{self.deck.id}/start/", secure=True)
        UserDeckProgress.objects.filter(user=self.user, deck=self.deck).update(
            cards_seen_count=0,
            last_card=self.cards[2],
        )
        url = "/api/v1/content/decks/?type=official"

        def count() -> int:
            with CaptureQueriesContext(connection) as ctx:
                resp = self.client.get(url, secure=True)
            self.assertEqual(resp.status_code, 200)
            return len(ctx)

        with_one = count()

        other = Deck.objects.create(
            type=Deck.DeckType.OFFICIAL,
            status=Deck.Status.PUBLISHED,
            name="Pack progression 2",
            sort_order=1,
        )
        DeckCard.objects.create(deck=other, microarticle=self.cards[0], sort_order=0)
        UserDeckProgress.objects.create(
            user=self.user,
            deck=other,
            cards_seen_count=0,
            last_card=self.cards[0],
        )

        self.assertEqual(
            with_one,
            count(),
            "le rattrapage de cards_seen_count doit rester groupé (pas de requête par deck)",
        )
