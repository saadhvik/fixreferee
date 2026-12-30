import { list, number, object, oneOf, orNull, text, whole, yesNo, type Of, type Shape } from "./shape";

const verdict = oneOf("APPROVE", "REJECT", "NEEDS_HUMAN");
const label = oneOf("good", "bad", "unknown");
// A sentence from results/web/, which also lists its source files. Those stay in the results, so by the
// time a sentence reaches the browser it is plain text.
const fact: Shape<string> = (x, at) => (typeof x === "string" ? x : object({ text })(x, at).text);
const reason = object({ check: text, why: text, trips: whole });
const charge = object({ name: text, cents: whole });
const tripFields = {
  taxi: text,
  file: text,
  row: whole,
  when: text,
  miles: number,
  charges: list(charge),
  totalCents: whole,
  validToday: yesNo,
};
const counts = object({ good: whole, bad: whole, unknown: whole });

const cell = object({ value: text, gap: orNull(text) });
const kpi = object({
  headline: orNull(fact),
  rows: list(object({ name: text, today: cell, fix: cell, reference: text })),
  notes: list(fact),
});

export const common = object({ ordinaryTests: whole, site: text, labels: fact, picked: fact });
export const round = object({
  id: whole,
  changed: fact,
  says: fact,
  sql: list(object({ before: orNull(text), after: orNull(text) })),
  trip: object(tripFields),
});
export const answer = object({
  id: whole,
  slug: text,
  title: text,
  model: text,
  label: oneOf("good", "bad"),
  headline: fact,
  proof: list(fact),
  correct: list(object({ before: orNull(text), after: orNull(text) })),
  kpi,
  why: orNull(fact),
  dbt: verdict,
  dbtNote: fact,
  referee: verdict,
  reasons: list(reason),
  validAfter: yesNo,
  taxAfterCents: orNull(whole),
});
export const home = object({
  score: fact,
  story: object({ title: fact, body: fact, link: text }),
  chart: object({
    title: fact,
    caveat: fact,
    rows: list(object({ name: text, counts: object({ APPROVE: counts, REJECT: counts, NEEDS_HUMAN: counts }) })),
    later: fact,
    laterLink: text,
  }),
  loses: list(object({ figure: text, words: fact })),
  limitsLink: text,
});
const row = {
  slug: text,
  change: text,
  title: text,
  model: text,
  verdict,
  label,
  heldOut: yesNo,
};
export const explore = object({ intro: fact, fixes: list(object({ ...row, challenged: yesNo })) });
export const fix = object({
  ...row,
  date: text,
  claim: object({ changed: text, why: text }),
  sql: list(
    object({
      kind: oneOf("same", "changed", "skipped"),
      before: optional(text),
      after: optional(text),
      lines: optional(whole),
    }),
  ),
  reasons: list(reason),
  checked: fact,
  later: orNull(object({ verdict, note: fact, reasons: list(reason) })),
  dbt: verdict,
  dbtNote: fact,
  labelNote: fact,
  firstLabel: oneOf("good", "bad", "could not run"),
  firstLabelNote: fact,
  challenge: orNull(fact),
  kpi,
  trip: orNull(object({ ...tripFields, validAfter: yesNo, taxAfterCents: orNull(whole) })),
  link: text,
});
const month = object({
  month: text,
  aws: yesNo,
  verdict,
  flagged: orNull(whole),
  trips: text,
  valid: text,
  charges: text,
  invalid: text,
});
export const monitor = object({
  newest: month,
  title: fact,
  meaning: fact,
  why: list(fact),
  file: fact,
  next: object({ at: text, title: fact, body: fact, passed: fact, passedBody: fact }),
  months: list(month),
  notes: list(fact),
  examples: list(object({ state: oneOf("late", "failed"), month: text, name: text, title: fact, body: fact })),
  tested: fact,
});
const named = object({ name: text, value: fact });
export const dataView = object({
  title: fact,
  intro: fact,
  steps: list(object({ name: text, in: whole, out: whole, aside: whole, charges: text })),
  money: fact,
  asideWhy: fact,
  aside: list(object({ row: text, when: text, total: text })),
  all: fact,
  fresh: list(named),
  number: fact,
  path: list(named),
  real: fact,
  testsIntro: fact,
  tests: list(object({ broken: text, safe: text })),
  tested: fact,
  fails: fact,
  code: text,
});
const money = whole; // US cents
export const impact = object({
  title: fact,
  intro: fact,
  first: fact,
  opensOn: text,
  tryFirst: text,
  months: list(
    object({ id: text, name: text, short: text, year: orNull(text), answered: yesNo, cents: money }),
  ),
  rules: list(
    object({
      id: text,
      name: text,
      said: text,
      from: text,
      began: text,
      cannot: text,
      about: orNull(fact),
      cents: list(orNull(money)),
    }),
  ),
  whatIf: list(
    object({
      month: text,
      rows: list(object({ off: list(text), correct: money, reported: money, missing: money, trips: whole })),
    }),
  ),
  allOff: fact,
  overview: fact,
  scale: object({ cents: money, name: text }),
  overviewNotes: list(fact),
  bridge: object({
    title: fact,
    intro: fact,
    months: list(
      object({
        name: text,
        note: orNull(fact),
        steps: list(object({ name: text, kind: oneOf("start", "step", "end"), cents: money })),
      }),
    ),
  }),
  ranking: object({
    title: fact,
    intro: fact,
    rows: list(object({ rule: text, month: text, cents: money, share: text })),
  }),
  kpis: list(object({ name: text, means: fact, misleads: fact })),
  checked: list(fact),
  fails: list(fact),
  sql: object({ name: text, text }),
  links: list(object({ name: text, to: text })),
});
export const reply = object({ id: whole, text });

function optional<T>(shape: Shape<T>): Shape<T | null> {
  return (x, at) => (x === undefined || x === null ? null : shape(x, at));
}

export type Verdict = Of<typeof verdict>;
export type Label = Of<typeof label>;
export type Common = Of<typeof common>;
export type Round = Of<typeof round>;
export type Answer = Of<typeof answer>;
export type Home = Of<typeof home>;
export type Explore = Of<typeof explore>;
export type Fix = Of<typeof fix>;
export type Monitor = Of<typeof monitor>;
export type DataView = Of<typeof dataView>;
export type Impact = Of<typeof impact>;
export type Kpi = Of<typeof kpi>;
export type Reason = Of<typeof reason>;
export type Reply = Of<typeof reply>;
export type Trip = Round["trip"];
