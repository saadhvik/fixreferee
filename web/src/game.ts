import { answer, type Answer } from "./data";

export type Choice = "APPROVE" | "REJECT";
export const ROUNDS = [1, 2, 3, 4, 5] as const;
const KEY = "fixreferee.answers";

// Kept in this browser tab only. If storage is blocked, the game still works without a score.
export function saved(): Partial<Record<number, Choice>> {
  try {
    const raw: unknown = JSON.parse(sessionStorage.getItem(KEY) ?? "{}");
    if (typeof raw !== "object" || raw === null) return {};
    const choices: Partial<Record<number, Choice>> = {};
    for (const [id, choice] of Object.entries(raw)) {
      if (choice === "APPROVE" || choice === "REJECT") choices[Number(id)] = choice;
    }
    return choices;
  } catch {
    return {};
  }
}

export function save(id: number, choice: Choice): void {
  try {
    sessionStorage.setItem(KEY, JSON.stringify({ ...saved(), [id]: choice }));
  } catch {
    // Storage is blocked, so this round won't count towards the score.
  }
}

export function clear(): void {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    // Nothing was stored.
  }
}

const waiting = new Map<number, Promise<Answer>>();

// Fetched apart from the page, so the page never holds its own answer. A failed try isn't kept.
export function fetchAnswer(id: number): Promise<Answer> {
  const known = waiting.get(id);
  if (known) return known;
  const asked = fetch(`/answers/${id}.json`).then(async (r) => {
    if (!r.ok) throw new Error(`Answer ${id} didn't load`);
    return answer(await r.json(), "answer");
  });
  waiting.set(id, asked);
  asked.catch(() => waiting.delete(id));
  return asked;
}

export const isRight = (choice: Choice, a: Answer) => (choice === "APPROVE") === (a.label === "good");
