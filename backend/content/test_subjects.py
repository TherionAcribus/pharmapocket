from __future__ import annotations

from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APITestCase
from wagtail.models import Page, Site

from .models import CardType, MicroArticleIndexPage, MicroArticlePage, Subject, SubjectCard


class SubjectListQueryCountTests(APITestCase):
    """La liste des sujets doit annoter cards_count / has_recap au lieu de compter par sujet."""

    def setUp(self):
        super().setUp()
        root = Page.get_first_root_node()
        if not Site.objects.exists():
            Site.objects.create(hostname="localhost", root_page=root, is_default_site=True)

        self.index = MicroArticleIndexPage(title="Micro subjects", slug="micro-subjects")
        root.add_child(instance=self.index)
        self.index.save_revision().publish()

        self.subject_count = 0

    def _add_subjects(self, count: int):
        for _ in range(count):
            self.subject_count += 1
            n = self.subject_count
            subject = Subject.objects.create(name=f"Sujet {n}", slug=f"sujet-{n}")
            for card_type in (CardType.RECAP, CardType.DETAIL):
                page = MicroArticlePage(
                    title=f"Carte {n} {card_type}",
                    slug=f"carte-sujet-{n}-{card_type}",
                    answer_express=f"Réponse {n}.",
                    card_type=card_type,
                )
                self.index.add_child(instance=page)
                page.save_revision().publish()
                SubjectCard.objects.create(subject=subject, microarticle=page)

    def _query_count(self) -> int:
        with CaptureQueriesContext(connection) as ctx:
            resp = self.client.get("/api/v1/content/subjects/", secure=True)
        self.assertEqual(resp.status_code, 200)
        return len(ctx)

    def test_subject_list_query_count_is_constant(self):
        self._add_subjects(2)
        with_two = self._query_count()
        self._add_subjects(4)
        with_six = self._query_count()
        self.assertEqual(
            with_two,
            with_six,
            f"subjects/ : {with_two} requêtes pour 2 sujets vs {with_six} pour 6 → N+1",
        )

    def test_annotations_match_previous_values(self):
        self._add_subjects(1)
        subject_without_recap = Subject.objects.create(name="Sans récap", slug="sans-recap")
        page = MicroArticlePage(
            title="Détail seul",
            slug="detail-seul",
            answer_express="Réponse.",
            card_type=CardType.DETAIL,
        )
        self.index.add_child(instance=page)
        page.save_revision().publish()
        SubjectCard.objects.create(subject=subject_without_recap, microarticle=page)

        resp = self.client.get("/api/v1/content/subjects/", secure=True)
        self.assertEqual(resp.status_code, 200)

        by_slug = {item["slug"]: item for item in resp.data}
        self.assertEqual(by_slug["sujet-1"]["cards_count"], 2)
        self.assertTrue(by_slug["sujet-1"]["has_recap"])
        self.assertEqual(by_slug["sans-recap"]["cards_count"], 1)
        self.assertFalse(by_slug["sans-recap"]["has_recap"])


class MicroArticleDetailSubjectQueryTests(APITestCase):
    """Le bloc sujet du détail (sujet + cartes détail + récap) tient en une requête."""

    def setUp(self):
        super().setUp()
        root = Page.get_first_root_node()
        if not Site.objects.exists():
            Site.objects.create(hostname="localhost", root_page=root, is_default_site=True)

        self.index = MicroArticleIndexPage(title="Micro sujet detail", slug="micro-sujet-detail")
        root.add_child(instance=self.index)
        self.index.save_revision().publish()

        self.subject = Subject.objects.create(name="Sujet détail", slug="sujet-detail")

    def _add_card(self, slug: str, card_type: str, *, subject=None, label: str = "") -> MicroArticlePage:
        page = MicroArticlePage(
            title=slug.replace("-", " ").capitalize(),
            slug=slug,
            answer_express="Réponse.",
            card_type=card_type,
        )
        self.index.add_child(instance=page)
        page.save_revision().publish()
        if subject is not None:
            SubjectCard.objects.create(subject=subject, microarticle=page, label=label)
        return page

    def _get_detail(self, page: MicroArticlePage):
        with CaptureQueriesContext(connection) as ctx:
            resp = self.client.get(f"/api/v1/content/microarticles/{page.slug}/", secure=True)
        self.assertEqual(resp.status_code, 200)
        subject_queries = [q for q in ctx.captured_queries if "content_subjectcard" in q["sql"]]
        return resp, subject_queries

    def test_detail_returns_subject_block_in_a_single_query(self):
        recap = self._add_card("sujet-recap", CardType.RECAP, subject=self.subject)
        self._add_card("sujet-detail-1", CardType.DETAIL, subject=self.subject, label="Point 1")
        page = self._add_card("sujet-detail-2", CardType.DETAIL, subject=self.subject)

        resp, subject_queries = self._get_detail(page)

        self.assertEqual(
            len(subject_queries),
            1,
            f"{len(subject_queries)} requêtes sur subject_cards au lieu d'une",
        )
        self.assertEqual(resp.data["subject"]["slug"], "sujet-detail")
        self.assertEqual(resp.data["recap_card"]["id"], recap.id)
        self.assertEqual(
            [(item["slug"], item["label"]) for item in resp.data["detail_cards"]],
            [("sujet-detail-1", "Point 1"), ("sujet-detail-2", page.title)],
        )

    def test_detail_without_subject_stays_empty(self):
        page = self._add_card("carte-orpheline", CardType.DETAIL)

        resp, subject_queries = self._get_detail(page)

        self.assertEqual(len(subject_queries), 1)
        self.assertIsNone(resp.data["subject"])
        self.assertIsNone(resp.data["recap_card"])
        self.assertEqual(resp.data["detail_cards"], [])
