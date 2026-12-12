import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { buildCardPrompt, type PromptInput } from "./promptTemplate.ts";

/**
 * Le prompt est le contrat passé au LLM : ces tests vérifient que les règles de
 * qualité des questions ne disparaissent pas au fil des rééditions du template.
 */

function input(overrides: Partial<PromptInput> = {}): PromptInput {
  return {
    information: "Faire passer le délai de contrôle de la kaliémie.",
    cardCount: "",
    source: {
      name: "Bon usage des IEC",
      publisher: "ANSM",
      url: "https://ansm.example/iec",
      publicationDate: "2024-03-01",
      content: "Contenu de la source.",
    },
    taxonomies: {
      theme: [
        {
          id: 1,
          name: "Cardiologie",
          slug: "cardiologie",
          parent_id: null,
          children: [],
        },
      ],
      maladies: [],
      medicament: [],
      pharmacologie: [],
    },
    tags: ["iec", "biologie"],
    ...overrides,
  };
}

describe("buildCardPrompt", () => {
  it("assemble un prompt avec taxonomies, tags et source", () => {
    const prompt = buildCardPrompt(input());
    assert.ok(prompt.includes("- cardiologie — Cardiologie"));
    assert.ok(prompt.includes("iec, biologie"));
    assert.ok(prompt.includes("Bon usage des IEC"));
    assert.ok(!prompt.includes("undefined"));
  });

  it("impose les règles de qualité des questions", () => {
    const prompt = buildCardPrompt(input());
    // Bonne réponse en première position, propositions distinctes.
    assert.ok(prompt.includes("bonne réponse est toujours en première position"));
    assert.ok(prompt.includes("distinctes"));
    // Distracteurs plausibles, pas de réponses qui s'éliminent d'elles-mêmes.
    assert.ok(prompt.includes("plausibles"));
    // La bonne réponse ne doit pas être reconnaissable à sa forme.
    assert.ok(prompt.includes("ne doit pas se reconnaître à sa formulation"));
    // Vrai/faux : une seule affirmation, pas de piège « toujours/jamais ».
    assert.ok(prompt.includes("jamais partiellement vraie"));
    // Explication obligatoire et pédagogique.
    assert.ok(prompt.includes("explanation"));
    assert.ok(prompt.includes("pourquoi"));
    // Échelle de difficulté explicite.
    assert.ok(prompt.includes("distinguer des situations proches"));
    assert.ok(prompt.includes("combiner plusieurs connaissances"));
  });

  it("refuse de générer si le contenu de la source n'est pas fourni", () => {
    const prompt = buildCardPrompt(input({ source: { ...input().source, content: "" } }));
    assert.ok(prompt.includes("ne génère aucune fiche"));
    assert.ok(prompt.includes("merci de coller son contenu"));
  });

  it("la liste d'auto-vérification couvre les questions", () => {
    const prompt = buildCardPrompt(input());
    assert.ok(prompt.includes("distracteurs plausibles"));
    assert.ok(prompt.includes("une seule compétence"));
  });
});
