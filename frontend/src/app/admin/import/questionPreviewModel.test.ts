import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { parseQuestion, parseQuestions } from "./questionPreviewModel.ts";

describe("parseQuestion — qcm", () => {
  it("lit un QCM valide, bonne réponse en première position", () => {
    const q = parseQuestion({
      type: "qcm",
      prompt: "Quel délai ?",
      answers: ["7 jours", "24 heures", "1 mois", "3 mois"],
      explanation: "Le délai court depuis la prescription.",
      difficulty: 2,
    });
    assert.ok(q);
    assert.equal(q.correctIndex, 0);
    assert.deepEqual(q.choices, ["7 jours", "24 heures", "1 mois", "3 mois"]);
    assert.equal(q.difficulty, 2);
    assert.deepEqual(q.issues, []);
    assert.deepEqual(q.notices, []);
  });

  it("signale les propositions en double malgré casse et espaces", () => {
    const q = parseQuestion({
      type: "qcm",
      prompt: "Quel délai ?",
      answers: ["7 jours", "24 heures", " 7 JOURS ", "3 mois"],
      explanation: "…",
    });
    assert.ok(q);
    assert.equal(q.issues.length, 1);
    assert.ok(q.issues[0].includes("distinctes"));
  });

  it("signale un nombre de propositions incorrect", () => {
    const q = parseQuestion({ type: "qcm", prompt: "Quel délai ?", answers: ["a", "b"], explanation: "…" });
    assert.ok(q);
    assert.ok(q.issues.some((i) => i.includes("4 propositions")));
  });

  it("signale plus de 4 propositions", () => {
    const q = parseQuestion({
      type: "qcm",
      prompt: "Quel délai ?",
      answers: ["a", "b", "c", "d", "e"],
      explanation: "…",
    });
    assert.ok(q);
    assert.ok(q.issues.some((i) => i.includes("4 propositions")));
  });

  it("retombe sur les champs qcm_answer_N sans tableau answers", () => {
    const q = parseQuestion({
      type: "qcm",
      prompt: "Quel délai ?",
      qcm_answer_1: "7 jours",
      qcm_answer_2: "24 heures",
      qcm_answer_3: "1 mois",
      qcm_answer_4: "3 mois",
      explanation: "…",
    });
    assert.ok(q);
    assert.deepEqual(q.choices, ["7 jours", "24 heures", "1 mois", "3 mois"]);
    assert.deepEqual(q.issues, []);
  });
});

describe("parseQuestion — vrai/faux", () => {
  it("accepte correct en chaîne", () => {
    const q = parseQuestion({ type: "true_false", prompt: "Affirmation ?", correct: "true", explanation: "…" });
    assert.ok(q);
    assert.equal(q.correctIndex, 0);
    assert.deepEqual(q.choices, ["Vrai", "Faux"]);
  });

  it("accepte correct en booléen JSON false", () => {
    const q = parseQuestion({ type: "true_false", prompt: "Affirmation ?", correct: false, explanation: "…" });
    assert.ok(q);
    assert.equal(q.correctIndex, 1);
    assert.deepEqual(q.issues, []);
  });

  it("signale une bonne réponse absente", () => {
    const q = parseQuestion({ type: "true_false", prompt: "Affirmation ?", explanation: "…" });
    assert.ok(q);
    assert.equal(q.correctIndex, -1);
    assert.ok(q.issues.some((i) => i.includes("correct")));
  });
});

describe("parseQuestion — règles communes", () => {
  it("signale une explication absente en notice éditoriale, pas en erreur", () => {
    const q = parseQuestion({ type: "true_false", prompt: "Affirmation ?", correct: "true" });
    assert.ok(q);
    assert.deepEqual(q.issues, []);
    assert.ok(q.notices.some((n) => n.includes("explication")));
  });

  it("signale un type inconnu", () => {
    const q = parseQuestion({ type: "vrai_faux", prompt: "Affirmation ?", correct: "true", explanation: "…" });
    assert.ok(q);
    assert.ok(q.issues.some((i) => i.includes("type")));
  });

  it("signale une difficulté non entière", () => {
    const q = parseQuestion({
      type: "true_false",
      prompt: "Affirmation ?",
      correct: "true",
      explanation: "…",
      difficulty: 3.5,
    });
    assert.ok(q);
    assert.equal(q.difficulty, null);
    assert.ok(q.issues.some((i) => i.includes("difficulty")));
  });

  it("signale un énoncé trop long", () => {
    const q = parseQuestion({
      type: "true_false",
      prompt: "x".repeat(501),
      correct: "true",
      explanation: "…",
    });
    assert.ok(q);
    assert.ok(q.issues.some((i) => i.includes("500")));
  });

  it("renvoie null pour une entrée non objet", () => {
    assert.equal(parseQuestion("pas un objet"), null);
    assert.deepEqual(parseQuestions("pas une liste"), []);
  });
});
