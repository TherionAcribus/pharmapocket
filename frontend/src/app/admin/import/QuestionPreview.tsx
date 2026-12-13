"use client";

import * as React from "react";
import { Check, RotateCcw, Shuffle, X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

import { parseQuestions, type ParsedQuestion } from "./questionPreviewModel";

const TYPE_LABELS: Record<string, string> = {
  qcm: "QCM",
  true_false: "Vrai / Faux",
};

const DIFFICULTY_LABELS: Record<number, string> = {
  1: "reconnaître",
  2: "restituer",
  3: "appliquer",
  4: "distinguer",
  5: "combiner",
};

/** Mélange reproductible : la même question se présente toujours de la même
 * façon (pas de divergence serveur/client), le bouton « Mélanger » change la
 * graine pour simuler d'autres sessions. */
function hashString(text: string): number {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function shuffledIndices(length: number, seed: number): number[] {
  const indices = Array.from({ length }, (_, i) => i);
  const rand = mulberry32(seed);
  for (let i = indices.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [indices[i], indices[j]] = [indices[j], indices[i]];
  }
  return indices;
}

const LETTERS = ["A", "B", "C", "D", "E", "F"];

function DifficultyLabel({ difficulty }: { difficulty: number | null }) {
  if (difficulty === null) return null;
  return (
    <span className="text-xs text-muted-foreground">
      Difficulté {difficulty}/5{DIFFICULTY_LABELS[difficulty] ? ` · ${DIFFICULTY_LABELS[difficulty]}` : ""}
    </span>
  );
}

function IssueList({ question }: { question: ParsedQuestion }) {
  return (
    <>
      {question.issues.length ? (
        <ul className="space-y-0.5 rounded-md border border-destructive/40 bg-destructive/5 p-2 text-xs text-destructive">
          {question.issues.map((issue, i) => (
            <li key={i}>✗ {issue}</li>
          ))}
        </ul>
      ) : null}
      {question.notices.length ? (
        <ul className="space-y-0.5 rounded-md border border-amber-500/40 bg-amber-500/5 p-2 text-xs text-amber-800 dark:text-amber-300">
          {question.notices.map((notice, i) => (
            <li key={i}>⚠ {notice}</li>
          ))}
        </ul>
      ) : null}
    </>
  );
}

function ChoiceButton({
  letter,
  text,
  state,
  disabled,
  onClick,
}: {
  letter: string;
  text: string;
  state: "idle" | "correct" | "wrong" | "missed";
  disabled: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className={cn(
        "flex w-full items-center gap-2 rounded-lg border px-3 py-2 text-left text-sm transition-colors",
        state === "idle" && "hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        state === "correct" && "border-emerald-600/40 bg-emerald-600/5 text-emerald-900 dark:text-emerald-200",
        state === "wrong" && "border-destructive/50 bg-destructive/5",
        state === "missed" && "opacity-60",
        disabled && "cursor-default"
      )}
    >
      <span
        aria-hidden
        className={cn(
          "flex size-6 shrink-0 items-center justify-center rounded-full border text-xs font-semibold",
          state === "correct" && "border-emerald-600/60 bg-emerald-600/15",
          state === "wrong" && "border-destructive/60 bg-destructive/10"
        )}
      >
        {letter}
      </span>
      <span className="flex-1">{text}</span>
      {state === "correct" ? <Check aria-hidden className="size-4 shrink-0 text-emerald-700 dark:text-emerald-300" /> : null}
      {state === "wrong" ? <X aria-hidden className="size-4 shrink-0 text-destructive" /> : null}
    </button>
  );
}

function QuestionPreviewItem({ question, index }: { question: ParsedQuestion; index: number }) {
  const isQcm = question.type === "qcm";
  const testable = question.choices.length >= 2 && question.correctIndex >= 0;

  const [shuffleCount, setShuffleCount] = React.useState(0);
  const [selected, setSelected] = React.useState<number | null>(null);
  const revealed = selected !== null;

  const order = React.useMemo(() => {
    const identity = question.choices.map((_, i) => i);
    if (!isQcm) return identity;
    return shuffledIndices(question.choices.length, hashString(question.prompt) + shuffleCount);
  }, [isQcm, question.choices, question.prompt, shuffleCount]);

  const correct = selected !== null && selected === question.correctIndex;

  const retry = () => {
    setSelected(null);
    if (isQcm) setShuffleCount((n) => n + 1);
  };

  return (
    <div className="space-y-2 rounded-lg border bg-muted/30 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="outline">{TYPE_LABELS[question.type] ?? question.type}</Badge>
        <span className="text-xs text-muted-foreground">Question {index + 1}</span>
        <DifficultyLabel difficulty={question.difficulty} />
      </div>

      <IssueList question={question} />

      <div className="text-sm font-medium leading-snug">{question.prompt || "(énoncé manquant)"}</div>

      {testable ? (
        <>
          <div className="space-y-1.5" role="group" aria-label="Propositions">
            {order.map((choiceIndex, position) => {
              const isCorrectChoice = choiceIndex === question.correctIndex;
              const isSelected = selected === choiceIndex;
              const state = !revealed
                ? "idle"
                : isCorrectChoice
                  ? "correct"
                  : isSelected
                    ? "wrong"
                    : "missed";
              return (
                <ChoiceButton
                  key={choiceIndex}
                  letter={LETTERS[position] ?? String(position + 1)}
                  text={question.choices[choiceIndex]}
                  state={state}
                  disabled={revealed}
                  onClick={() => setSelected(choiceIndex)}
                />
              );
            })}
          </div>

          <div className="flex items-center gap-3">
            {isQcm && !revealed ? (
              <button
                type="button"
                onClick={() => setShuffleCount((n) => n + 1)}
                className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground underline underline-offset-4 hover:text-foreground"
              >
                <Shuffle aria-hidden className="size-3" /> Mélanger
              </button>
            ) : null}
            {revealed ? (
              <button
                type="button"
                onClick={retry}
                className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground underline underline-offset-4 hover:text-foreground"
              >
                <RotateCcw aria-hidden className="size-3" /> Réessayer
              </button>
            ) : null}
          </div>

          <div aria-live="polite">
            {revealed ? (
              <div
                className={cn(
                  "rounded-md border p-2 text-xs",
                  correct
                    ? "border-emerald-600/30 bg-emerald-600/5 text-emerald-800 dark:text-emerald-300"
                    : "border-destructive/40 bg-destructive/5 text-foreground"
                )}
              >
                <div className="font-semibold">
                  {correct
                    ? "Bonne réponse."
                    : `Mauvaise réponse — la bonne réponse était « ${question.choices[question.correctIndex]} ».`}
                </div>
                {question.explanation ? (
                  <div className="mt-1">{question.explanation}</div>
                ) : (
                  <div className="mt-1 italic">Aucune explication rédigée.</div>
                )}
              </div>
            ) : null}
          </div>
        </>
      ) : (
        <div className="text-xs text-muted-foreground italic">
          Question non testable dans cet état — corrigez les erreurs ci-dessus.
        </div>
      )}
    </div>
  );
}

/**
 * Questions du JSON présentées comme un mini-quiz : on les éprouve en cliquant
 * plutôt qu'en relisant le JSON, et les problèmes que le dry-run signalera sont
 * déjà visibles.
 */
export function QuestionPreviewList({ raw }: { raw: unknown }) {
  const questions = parseQuestions(raw);
  if (!questions.length) return null;

  return (
    <div className="space-y-2 border-t pt-3">
      <div className="text-sm font-semibold">Questions ({questions.length})</div>
      <p className="text-xs text-muted-foreground">
        Testez-les : les propositions de QCM sont mélangées comme elles le seront pour
        l&apos;utilisateur, la bonne réponse se révèle au clic.
      </p>
      {questions.map((question, index) =>
        question ? (
          <QuestionPreviewItem
            key={`${index}:${question.prompt}:${JSON.stringify(question.choices)}:${question.correctIndex}`}
            question={question}
            index={index}
          />
        ) : (
          <div key={index} className="rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-xs text-destructive">
            Question {index + 1} illisible : un objet est attendu.
          </div>
        )
      )}
    </div>
  );
}
