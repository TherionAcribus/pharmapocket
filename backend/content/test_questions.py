"""Validation du modèle Question, commune à la saisie Wagtail et à l'import JSON."""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.test import TestCase

from .models import Question


def _qcm(**overrides) -> Question:
    data = {
        "type": Question.QuestionType.QCM,
        "prompt": "Sous quel délai contrôler la kaliémie ?",
        "qcm_answer_1": "7 à 14 jours",
        "qcm_answer_2": "24 heures",
        "qcm_answer_3": "3 mois",
        "qcm_answer_4": "1 an",
    }
    data.update(overrides)
    return Question(**data)


class QuestionValidationTests(TestCase):
    def test_distinct_answers_are_valid(self):
        _qcm().full_clean()

    def test_duplicate_answers_are_rejected_despite_case_and_spaces(self):
        question = _qcm(qcm_answer_3=" 7 à 14 JOURS ")

        with self.assertRaises(ValidationError) as caught:
            question.full_clean()

        self.assertIn("qcm_answer_3", caught.exception.message_dict)
        self.assertIn("distinctes", caught.exception.message_dict["qcm_answer_3"][0])

    def test_missing_answer_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            _qcm(qcm_answer_4="").full_clean()

        self.assertIn("qcm_answer_4", caught.exception.message_dict)

    def test_answers_are_stripped_on_clean(self):
        question = _qcm(qcm_answer_1="  7 à 14 jours  ")

        question.full_clean()

        self.assertEqual(question.qcm_answer_1, "7 à 14 jours")

    def test_true_false_requires_a_correct_answer(self):
        question = Question(
            type=Question.QuestionType.TRUE_FALSE,
            prompt="Les IEC exposent à l'hyperkaliémie ?",
        )

        with self.assertRaises(ValidationError) as caught:
            question.full_clean()

        self.assertIn("true_false_correct", caught.exception.message_dict)
