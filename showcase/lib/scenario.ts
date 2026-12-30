import { LAB } from "@/lib/data";

/** A month, and which of the five rules the query has missed. "00100" means only the third is missed. */
export type Scenario = { month: string; off: string };
export const START: Scenario = { month: "2026-09", off: "00000" };

const known = new Set(LAB.months.map((m) => m.m));
const shape = /^#?(?:lab-)?(\d{4}-\d{2})-([01]{5})$/;

export const started = (month: string) => LAB.rules.map((r) => r.start.slice(0, 7) <= month);

/** A rule that had not started yet cannot be missed. */
export function clean({ month, off }: Scenario): Scenario {
  const live = started(month);
  return { month, off: [...off].map((b, i) => (live[i] ? b : "0")).join("") };
}

/** Links carry the whole state, for example #2026-09-00100. Anything else in a link is ignored. */
export function decode(hash: string): Scenario | null {
  const [, month, off] = shape.exec(hash) ?? [];
  return month && off && known.has(month) ? clean({ month, off }) : null;
}
export const encode = (s: Scenario) => `${s.month}-${s.off}`;

/** The missed rules that some trip that month needed. Missing any other rule changes nothing, so it gets no blame. */
export function blamed({ month, off }: Scenario): number[] {
  const x = LAB.months.find((m) => m.m === month)?.x ?? {};
  return [...off].flatMap((b, i) => (b === "1" && x["00000".slice(0, i) + "1" + "00000".slice(i + 1)]?.[2] !== x["00000"]?.[2] ? [i] : []));
}

export type Result = { trips: number; cents: number; shown: number; shownTrips: number; missing: number; missingTrips: number; share: number; twice: number };

export function result(s: Scenario): Result {
  const month = LAB.months.find((m) => m.m === s.month);
  if (!month) throw new Error(`No data for ${s.month}`);
  const row = month.x[s.off];
  if (!row) throw new Error(`No count for ${encode(s)}`);
  const [shownTrips, shown, missingTrips, missing] = row;
  // Trips that need two of these rules appear in both rules' own amounts. This is how much would be counted twice.
  const base = month.x["00000"]?.[3] ?? 0;
  let added = 0;
  [...s.off].forEach((b, i) => {
    if (b === "1") added += (month.x["00000".slice(0, i) + "1" + "00000".slice(i + 1)]?.[3] ?? base) - base;
  });
  return { trips: month.t, cents: month.c, shown, shownTrips, missing, missingTrips, share: missing / month.c, twice: Math.max(0, added - (missing - base)) };
}

/**
 * Give every dot the set of rules its trips depend on, as five bits.
 * A trip is missed when any rule it depends on is off, so the counts for each exact set follow from the
 * counts for every combination. That way the dots that fall are the right number for any mix of switches.
 */
export function dotMasks(month: string, tripsPerDot: number): Uint8Array {
  const data = LAB.months.find((m) => m.m === month);
  if (!data) return new Uint8Array();
  const live = started(month);
  const all = live.reduce((n, on, i) => (on ? n | (1 << i) : n), 0);
  const bits = (n: number) => LAB.rules.map((_, i) => (n & (1 << i) ? "1" : "0")).join("");
  const missing = (n: number) => data.x[bits(n)]?.[2] ?? 0;
  const kept = (n: number) => data.t - missing(n); // trips that depend on none of the rules in n
  const exact = new Map<number, number>();
  const sets: number[] = [];
  for (let n = 0; n <= all; n++) if ((n & ~all) === 0) sets.push(n);
  for (const set of sets) {
    let total = 0;
    for (const sub of sets) {
      if ((sub & ~set) !== 0) continue;
      const sign = popcount(set ^ sub) % 2 ? -1 : 1;
      total += sign * kept(all & ~sub);
    }
    exact.set(set, Math.max(0, total));
  }
  exact.set(ALWAYS, missing(0));
  const dots = Math.round(data.t / tripsPerDot);
  const shares = [...exact].map(([set, trips]) => ({ set, want: (trips / data.t) * dots }));
  const given = shares.map((s) => Math.floor(s.want));
  let left = dots - given.reduce((a, b) => a + b, 0);
  for (const i of shares.map((_, i) => i).sort((a, b) => shares[b]!.want % 1 - (shares[a]!.want % 1))) {
    if (left-- <= 0) break;
    given[i]!++;
  }
  const masks = new Uint8Array(dots);
  let at = 0;
  shares.forEach((s, i) => { masks.fill(s.set, at, at + given[i]!); at += given[i]!; });
  return shuffle(masks);
}
/** A few correct trips are missed even by today's query, so their dots are always down. */
const ALWAYS = 1 << 5;
export const toMask = (off: string) => [...off].reduce((n, b, i) => (b === "1" ? n | (1 << i) : n), ALWAYS);
const popcount = (n: number) => { let c = 0; for (; n; n &= n - 1) c++; return c; };

function shuffle(a: Uint8Array): Uint8Array {
  let seed = 20260930; // The same field every time.
  for (let i = a.length - 1; i > 0; i--) {
    seed = (Math.imul(seed, 1103515245) + 12345) >>> 0;
    const j = Math.floor((seed / 4294967296) * (i + 1));
    [a[i], a[j]] = [a[j]!, a[i]!];
  }
  return a;
}

