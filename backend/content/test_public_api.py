from __future__ import annotations

from django.contrib.auth import get_user_model
from django.utils import timezone
from django.utils.text import slugify
from learning.models import LessonProgress
from rest_framework.test import APITestCase
from taggit.models import Tag
from wagtail.models import Page, Site

from .models import (
    CategoryMaladies,
    CategoryPharmacologie,
    Deck,
    DeckCard,
    MicroArticleIndexPage,
    MicroArticlePage,
    PathologyThumbOverride,
)
from .serializers import MicroArticleCardSerializer


class PublicApiSmokeTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        root = Page.get_first_root_node()

        if not Site.objects.exists():
            Site.objects.create(hostname="localhost", root_page=root, is_default_site=True)
        else:
            # L'API Wagtail v2 ne publie que les pages sous la racine du site.
            root = Site.objects.get(is_default_site=True).root_page

        index = MicroArticleIndexPage(title="Micro", slug="micro")
        root.add_child(instance=index)
        index.save_revision().publish()

        page = MicroArticlePage(
            title="Metformine",
            slug="metformine",
            answer_express="Elle améliore la sensibilité à l'insuline.",
            key_points=[
                {"type": "point", "value": "Diminue la production hépatique de glucose"},
                {"type": "point", "value": "Améliore la sensibilité périphérique"},
                {"type": "point", "value": "Ne provoque pas d'hypoglycémie seule"},
            ],
        )
        index.add_child(instance=page)
        page.save_revision().publish()

        page.tags.add("diabete")

        cat_root = CategoryPharmacologie.add_root(name="Diabète")
        cat_root.add_child(name="Biguanides")

    def test_content_list_smoke(self):
        resp = self.client.get("/api/v1/content/microarticles/", secure=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("results", resp.data)
        self.assertIsInstance(resp.data["results"], list)
        self.assertTrue(resp.data["results"], "Expected at least one microarticle")

        first = resp.data["results"][0]
        self.assertIn("tags_payload", first)
        self.assertIn("published_at", first)

    def test_removed_product_routes_return_404(self):
        for path in (
            "/api/v1/feed/",
            "/api/v1/micro/id/1/",
            "/api/v1/categories/resolve/?taxonomy=theme&path=x",
        ):
            with self.subTest(path=path):
                resp = self.client.get(path, secure=True)
                self.assertEqual(resp.status_code, 404)

    def test_wagtail_asset_lists_remain_public(self):
        for path in ("/api/v2/images/", "/api/v2/documents/"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path, secure=True).status_code, 200)

    def test_content_detail_smoke(self):
        resp = self.client.get("/api/v1/content/microarticles/metformine/", secure=True)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["slug"], "metformine")
        self.assertIn("questions", resp.data)
        self.assertIn("published_at", resp.data)

    def test_content_detail_exposes_authenticated_read_state(self):
        user = get_user_model().objects.create_user(
            username="detail-read-state",
            password="pharmapocket-test-pwd",
        )
        page = MicroArticlePage.objects.get(slug="metformine")
        LessonProgress.objects.create(
            user=user,
            lesson=page,
            seen=True,
            completed=True,
            percent=100,
            updated_at=timezone.now(),
        )
        self.client.force_authenticate(user)

        resp = self.client.get("/api/v1/content/microarticles/metformine/", secure=True)

        self.assertEqual(resp.status_code, 200)
        self.assertIs(resp.data["is_read"], True)

    def test_content_detail_is_cacheable_without_session(self):
        resp = self.client.get("/api/v1/content/microarticles/metformine/", secure=True)

        self.assertEqual(resp.status_code, 200)
        cache_control = resp.headers["Cache-Control"]
        self.assertIn("public", cache_control)
        self.assertIn("max-age=60", cache_control)
        self.assertIn("stale-while-revalidate=300", cache_control)
        # Sans `Vary: Cookie`, un cache partagé pourrait servir cette réponse
        # publique à un utilisateur connecté — ou l'inverse, bien pire.
        self.assertIn("Cookie", resp.headers["Vary"])
        # La réponse cacheable ne doit rien contenir de personnel.
        self.assertNotIn("is_saved", resp.data)
        self.assertNotIn("is_read", resp.data)

    def test_content_detail_is_never_cached_for_a_session(self):
        user = get_user_model().objects.create_user(
            username="detail-cache-headers",
            password="pharmapocket-test-pwd",
        )
        self.client.force_authenticate(user)

        resp = self.client.get("/api/v1/content/microarticles/metformine/", secure=True)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["Cache-Control"], "private, no-store")
        self.assertIn("Cookie", resp.headers["Vary"])
        self.assertIn("is_saved", resp.data)

    def test_card_payload_is_shared_by_content_and_wagtail_v2(self):
        page = MicroArticlePage.objects.get(slug="metformine")
        expected = MicroArticleCardSerializer(page).data

        content_response = self.client.get(
            "/api/v1/content/microarticles/metformine/",
            secure=True,
        )
        self.assertEqual(content_response.status_code, 200)
        for field_name, value in expected.items():
            self.assertEqual(content_response.data[field_name], value)

        wagtail_response = self.client.get(f"/api/v2/pages/{page.id}/", secure=True)
        self.assertEqual(wagtail_response.status_code, 200)
        self.assertEqual(wagtail_response.data["answer_express"], expected["answer_express"])
        self.assertEqual(wagtail_response.data["takeaway"], expected["takeaway"])
        self.assertEqual(wagtail_response.data["api_key_points"], expected["key_points"])
        self.assertEqual(wagtail_response.data["api_cover"], None)
        self.assertEqual(
            wagtail_response.data["api_tags"],
            MicroArticleCardSerializer(page, fields=("tags_payload",)).data["tags_payload"],
        )

    def test_taxonomy_tree_smoke(self):
        resp = self.client.get("/api/v1/taxonomies/pharmacologie/tree/", secure=True)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["taxonomy"], "pharmacologie")
        self.assertIn("tree", resp.data)
        self.assertTrue(resp.data["tree"], "Expected non-empty taxonomy tree")

    def test_maladies_taxonomy_tree_exposes_resolved_domains(self):
        root = CategoryMaladies.add_root(
            name="Couverture cardiovasculaire",
            domain=CategoryMaladies.Domain.CARDIO,
        )
        child = root.add_child(name="Pathologie de couverture")

        resp = self.client.get("/api/v1/taxonomies/maladies/tree/", secure=True)

        self.assertEqual(resp.status_code, 200)
        root_payload = next(node for node in resp.data["tree"] if node["id"] == root.id)
        child_payload = next(node for node in root_payload["children"] if node["id"] == child.id)
        self.assertEqual(root_payload["domain"], CategoryMaladies.Domain.CARDIO)
        self.assertEqual(child_payload["domain"], CategoryMaladies.Domain.CARDIO)

    def test_taxonomy_resolve_smoke(self):
        root_slug = slugify("Diabète")
        child_slug = slugify("Biguanides")
        resp = self.client.get(
            f"/api/v1/taxonomies/pharmacologie/resolve/?path={root_slug}/{child_slug}",
            secure=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["taxonomy"], "pharmacologie")
        self.assertIn("node_id", resp.data)
        self.assertIn("breadcrumb", resp.data)
        self.assertIn("canonical_path", resp.data)

    def test_tags_list_smoke(self):
        resp = self.client.get("/api/v1/tags/", secure=True)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(any(t["slug"] == "diabete" for t in resp.data))

        resp2 = self.client.get("/api/v1/tags/?q=dia&limit=5", secure=True)
        self.assertEqual(resp2.status_code, 200)
        self.assertLessEqual(len(resp2.data), 5)

    def test_content_list_tags_slug_only_validation(self):
        Tag.objects.get_or_create(name="not-slug", slug="not-slug")

        resp = self.client.get("/api/v1/content/microarticles/?tags=Not%20Slug", secure=True)
        self.assertEqual(resp.status_code, 400)
        self.assertIn("tags", resp.data)
        self.assertIn("invalid", resp.data)

    def test_thumb_overrides_public_smoke(self):
        # The data migration already seeds this slug. Keep the test independent
        # of whether it ran against an empty database or the fully migrated one.
        PathologyThumbOverride.objects.update_or_create(
            pathology_slug="grippe",
            defaults={
                "bg": "#6D5BD0",
                "accent": "#D7D2FF",
                "pattern": PathologyThumbOverride.Pattern.WAVES,
            },
        )
        resp = self.client.get("/api/v1/content/thumb-overrides/", secure=True)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(any(r.get("pathology_slug") == "grippe" for r in resp.data))

    def _seed_thumb_override(self, **overrides):
        defaults = {
            "bg": "#6D5BD0",
            "accent": "#D7D2FF",
            "pattern": PathologyThumbOverride.Pattern.WAVES,
        }
        defaults.update(overrides)
        PathologyThumbOverride.objects.update_or_create(pathology_slug="grippe", defaults=defaults)

    def test_thumb_overrides_public_is_cacheable(self):
        self._seed_thumb_override()

        resp = self.client.get("/api/v1/content/thumb-overrides/", secure=True)
        self.assertEqual(resp.status_code, 200)

        cache_control = resp.headers["Cache-Control"]
        self.assertIn("public", cache_control)
        self.assertIn("max-age=60", cache_control)
        self.assertTrue(resp.headers["ETag"])
        # The URL serves both JSON and the DRF browsable API: a shared cache must
        # not hand one out for the other.
        self.assertIn("Accept", resp.headers["Vary"])
        # `Vary: Cookie` would key the shared cache per user and defeat the
        # `public` directive — it appears as soon as the session is read, which
        # is why the view declares no authenticator.
        self.assertNotIn("Cookie", resp.headers.get("Vary", ""))

    def test_thumb_overrides_public_answers_304_to_a_known_etag(self):
        self._seed_thumb_override()

        first = self.client.get("/api/v1/content/thumb-overrides/", secure=True)
        etag = first.headers["ETag"]

        second = self.client.get(
            "/api/v1/content/thumb-overrides/", secure=True, headers={"if-none-match": etag}
        )
        self.assertEqual(second.status_code, 304)
        self.assertEqual(second.content, b"")
        # RFC 9110 §15.4.5: the 304 must carry the validator and the freshness
        # directives, otherwise the client revalidates blind next time.
        self.assertEqual(second.headers["ETag"], etag)
        self.assertIn("max-age=60", second.headers["Cache-Control"])

    def test_thumb_overrides_public_etag_follows_a_write_that_bypasses_save(self):
        # `queryset.update()` leaves `updated_at` untouched, which is exactly the
        # case an ETag derived from `MAX(updated_at)` would miss: the client
        # would keep serving the old colour. The validator hashes the payload
        # precisely so that this write invalidates it.
        self._seed_thumb_override(bg="#111111")
        first = self.client.get("/api/v1/content/thumb-overrides/", secure=True)
        etag = first.headers["ETag"]

        PathologyThumbOverride.objects.filter(pathology_slug="grippe").update(bg="#222222")

        second = self.client.get(
            "/api/v1/content/thumb-overrides/", secure=True, headers={"if-none-match": etag}
        )
        self.assertEqual(second.status_code, 200)
        self.assertNotEqual(second.headers["ETag"], etag)
        row = next(r for r in second.data if r["pathology_slug"] == "grippe")
        self.assertEqual(row["bg"], "#222222")

    def test_admin_thumb_overrides_requires_auth(self):
        resp = self.client.get("/api/v1/content/admin/thumb-overrides/", secure=True)
        self.assertIn(resp.status_code, (401, 403))

    def test_rich_text_is_sanitized_before_it_reaches_the_api(self):
        page = MicroArticlePage.objects.get(slug="metformine")
        MicroArticlePage.objects.filter(id=page.id).update(
            answer_express=(
                "<p>Contenu <strong>fiable</strong></p>"
                '<img src=x onerror="alert(1)">'
                '<a href="javascript:alert(1)">Lien malveillant</a>'
            )
        )

        resp = self.client.get("/api/v1/content/microarticles/metformine/", secure=True)
        self.assertEqual(resp.status_code, 200)
        answer = resp.data["answer_express"]
        self.assertIn("<strong>fiable</strong>", answer)
        self.assertNotIn("<img", answer)
        self.assertNotIn("onerror", answer)
        self.assertNotIn("javascript:", answer)

    def test_published_deck_does_not_expose_unpublished_card(self):
        index = MicroArticleIndexPage.objects.first()
        assert index is not None
        draft = MicroArticlePage(
            title="Brouillon interne",
            slug="brouillon-interne",
            live=False,
        )
        index.add_child(instance=draft)

        deck = Deck.objects.create(
            type=Deck.DeckType.OFFICIAL,
            status=Deck.Status.PUBLISHED,
            name="Pack public",
        )
        DeckCard.objects.create(deck=deck, microarticle=draft)

        detail = self.client.get(f"/api/v1/content/decks/{deck.id}/", secure=True)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["cards_count"], 0)
        self.assertEqual(detail.data["cards"], [])

        cards = self.client.get(f"/api/v1/content/decks/{deck.id}/cards/", secure=True)
        self.assertEqual(cards.status_code, 200)
        self.assertEqual(cards.data["count"], 0)

        listing = self.client.get("/api/v1/content/decks/?type=official", secure=True)
        self.assertEqual(listing.status_code, 200)
        listed_deck = next(item for item in listing.data if item["id"] == deck.id)
        self.assertEqual(listed_deck["cards_count"], 0)
