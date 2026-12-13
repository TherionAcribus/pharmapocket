/**
 * Lecture des questions du JSON d'import, avant enregistrement.
 *
 * Les vérifications reflètent celles de `content/importers.py` : l'aperçu doit
 * montrer les mêmes problèmes que le dry-run, mais au moment où l'on juge la
 * carte — pas après coup. Les `issues` sont bloquantes à l'import, les
 * `notices` sont éditoriales (l'import accepte, le prompt impose).
 */

export type ParsedQuestion = {
  type: string;
  prompt: string;
  /** Propositions dans l'ordre du JSON (correcte en première position pour un QCM). */
  choices: string[];
  /** Index dans `choices`, -1 si indéterminé. */
  correctIndex: number;
  explanation: string;
  difficulty: number | null;
  issues: string[];
  notices: string[];
};

function cleanStr(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

/** Forme canonique de comparaison, identique à `Question._normalized_answer`. */
export function normalizeAnswer(value: string): string {
  return value.replace(/\s+/g, " ").trim().toLowerCase();
}

function parseDifficulty(raw: unknown, issues: string[]): number | null {
  const value = raw ?? 3;
  const asNumber =
    typeof value === "number" ? value : typeof value === "string" && value.trim() ? Number(value) : NaN;
  if (Number.isInteger(asNumber) && asNumber >= 1 && asNumber <= 5) return asNumber;
  issues.push(`difficulty : entier entre 1 et 5 attendu (reçu « ${String(raw)} »).`);
  return null;
}

function parseQcmAnswers(item: Record<string, unknown>): string[] {
  if (Array.isArray(item.answers)) return item.answers.map(cleanStr);
  return [1, 2, 3, 4].map((n) => cleanStr(item[`qcm_answer_${n}`]));
}

function parseTrueFalseCorrect(item: Record<string, unknown>): number {
  const raw = item.correct ?? item.true_false_correct;
  if (typeof raw === "boolean") return raw ? 0 : 1;
  const value = cleanStr(raw).toLowerCase();
  if (value === "true" || value === "vrai") return 0;
  if (value === "false" || value === "faux") return 1;
  return -1;
}

export function parseQuestion(raw: unknown): ParsedQuestion | null {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;

  const item = raw as Record<string, unknown>;
  const type = cleanStr(item.type);
  const prompt = cleanStr(item.prompt);
  const explanation = cleanStr(item.explanation);
  const issues: string[] = [];
  const notices: string[] = [];

  if (!prompt) {
    issues.push("prompt : obligatoire.");
  } else if (prompt.length > 500) {
    issues.push(`prompt : dépasse 500 caractères (${prompt.length}).`);
  }

  const difficulty = parseDifficulty(item.difficulty, issues);

  if (!explanation) {
    notices.push("explication absente : le prompt impose d'en rédiger une — c'est elle qui fait apprendre.");
  }

  let choices: string[] = [];
  let correctIndex = -1;

  if (type === "qcm") {
    const answers = parseQcmAnswers(item);
    choices = answers;
    correctIndex = answers.length ? 0 : -1;

    if (answers.length !== 4 || answers.some((a) => !a)) {
      issues.push(`answers : 4 propositions non vides attendues (${answers.filter(Boolean).length} reçues).`);
    }
    if (answers.some((a) => a.length > 200)) {
      issues.push("answers : chaque proposition doit tenir en 200 caractères.");
    }
    const seen = new Map<string, number>();
    answers.forEach((answer, index) => {
      const key = normalizeAnswer(answer);
      if (!key) return;
      const firstIndex = seen.get(key);
      if (firstIndex !== undefined) {
        issues.push(
          `answers[${index}] : doublon de la proposition ${firstIndex + 1} (« ${answers[firstIndex]} ») — elles doivent être distinctes.`
        );
      } else {
        seen.set(key, index);
      }
    });
  } else if (type === "true_false") {
    choices = ["Vrai", "Faux"];
    correctIndex = parseTrueFalseCorrect(item);
    if (correctIndex === -1) {
      issues.push("correct : attendu « true » ou « false ».");
    }
  } else {
    issues.push(`type : attendu « qcm » ou « true_false » (reçu « ${type || "?"} »).`);
  }

  return { type, prompt, choices, correctIndex, explanation, difficulty, issues, notices };
}

export function parseQuestions(raw: unknown): (ParsedQuestion | null)[] {
  if (!Array.isArray(raw)) return [];
  return raw.map(parseQuestion);
}
