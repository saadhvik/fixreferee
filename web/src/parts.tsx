import type { ReactNode } from "react";
import type { Kpi, Reason, Trip } from "./data";

const MONEY = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2 });
const COUNT = new Intl.NumberFormat("en-US");
export const count = (n: number) => COUNT.format(n);
const money = (cents: number) => MONEY.format(cents / 100);

const STAMPS = {
  APPROVE: ["yes", "tick", "APPROVE"],
  REJECT: ["no", "cross", "REJECT"],
  NEEDS_HUMAN: ["ask", "question", "NEEDS HUMAN"],
  good: ["yes", "tick", "GOOD FIX"],
  bad: ["no", "cross", "BAD FIX"],
  unknown: ["ask", "ring", "UNKNOWN"],
  valid: ["yes", "tick", "valid"],
  invalid: ["no", "cross", "invalid"],
  late: ["ask", "ring", "FILE LATE"],
  failed: ["ask", "cross", "RUN FAILED"],
} as const;

// Drawn, not typed: no common font has a tick, so the browser would search every font for one.
const MARKS = {
  tick: "M2 7l3 3 5-8",
  cross: "M2 2l8 8M10 2l-8 8",
  ring: "M6 2a4 4 0 1 0 .01 0",
  question: "M3.5 4a2.5 2.5 0 1 1 3.6 2.2C6.3 6.6 6 7 6 7.8M6 10v.5",
};

function Mark({ shape }: { shape: keyof typeof MARKS }) {
  return (
    <svg className="mark" viewBox="0 0 12 12" aria-hidden="true">
      <path d={MARKS[shape]} />
    </svg>
  );
}

export function Stamp({ of, big = false }: { of: keyof typeof STAMPS; big?: boolean }) {
  const [tone, mark, word] = STAMPS[of];
  return (
    <span className={`v ${tone}${big ? " big" : ""}`}>
      <Mark shape={mark} /> {word}
    </span>
  );
}

// `code` in backticks becomes code.
export function Words({ children }: { children: string }) {
  return children.split("`").map((part, i) => (i % 2 ? <code key={i}>{part}</code> : part));
}

export type After = { valid: boolean; taxCents: number | null; print: boolean };

export function Receipt({ trip, after }: { trip: Trip; after: After | null }) {
  const charges = trip.charges.map((c) => {
    const changed = after?.taxCents != null && c.name === "MTA tax";
    return { ...c, cents: changed ? (after.taxCents ?? 0) : c.cents, reported: changed ? c.cents : null };
  });
  const sum = charges.reduce((total, c) => total + c.cents, 0);
  const gap = trip.totalCents - sum;
  return (
    <div className="paper">
      <table>
        <caption>
          New York {trip.taxi} taxi
          <br />
          {trip.when} · {trip.miles} miles
        </caption>
        <tbody>
          {charges.map((c) => (
            <tr key={c.name}>
              <th scope="row">
                {c.name}
                {c.reported === null ? null : <span className="off"> (file says {money(c.reported)})</span>}
              </th>
              <td>{money(c.cents)}</td>
            </tr>
          ))}
          <tr className="sum">
            <th scope="row">Charges added up</th>
            <td>{money(sum)}</td>
          </tr>
          <tr className="sum">
            <th scope="row">Total charged</th>
            <td>${money(trip.totalCents)}</td>
          </tr>
          {gap === 0 ? null : (
            <tr className="gap">
              <th scope="row">
                <Mark shape="cross" /> Difference
              </th>
              <td>
                {gap > 0 ? "+" : "−"}
                {money(Math.abs(gap))}
              </td>
            </tr>
          )}
          <tr className="sum">
            <th scope="row">Today’s query</th>
            <td>
              <Stamp of={trip.validToday ? "valid" : "invalid"} />
            </td>
          </tr>
          <tr className="after">
            <th scope="row">After this fix</th>
            <td>
              {after ? (
                <span className={after.print ? "print" : undefined}>
                  <Stamp of={after.valid ? "valid" : "invalid"} />
                </span>
              ) : (
                <span className="blank">
                  <span aria-hidden="true">?</span>
                  <span className="hidden">Not shown yet</span>
                </span>
              )}
            </td>
          </tr>
        </tbody>
      </table>
      <p className="src">
        Row {count(trip.row)} of {trip.file}, counting from zero
      </p>
    </div>
  );
}

type SqlProps = { lines: { before: string | null; after: string | null }[]; left: string; right: string };

export function SqlPair({ lines, left, right }: SqlProps) {
  return (
    <table className="sql">
      <caption className="hidden">
        {left} beside {right}
      </caption>
      <thead>
        <tr>
          <th scope="col">{left}</th>
          <th scope="col">{right}</th>
        </tr>
      </thead>
      <tbody>
        {lines.map((line, i) => (
          <tr key={i}>
            <td data-t={left}>{line.before ? <code>{line.before}</code> : <i>not there</i>}</td>
            <td data-t={right}>{line.after ? <code>{line.after}</code> : <i>line removed</i>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// For scale only. No verdict or label uses these numbers.
export function KpiTable({ kpi }: { kpi: Kpi }) {
  return (
    <>
      {kpi.headline === null ? null : (
        <p>
          <b>{kpi.headline}</b>
        </p>
      )}
      <table className="kpi">
        <caption className="hidden">What each query would report</caption>
        <thead>
          <tr>
            <td />
            <th scope="col">Today’s query</th>
            <th scope="col">The AI’s fix</th>
            <th scope="col">Reference</th>
          </tr>
        </thead>
        <tbody>
          {kpi.rows.map((r) => (
            <tr key={r.name}>
              <th scope="row">{r.name}</th>
              <KpiCell of={r.today} name="Today’s query" />
              <KpiCell of={r.fix} name="The AI’s fix" />
              <td data-t="Reference">{r.reference}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted">
        The smaller figure is the gap from the reference. {kpi.notes.join(" ")} This table plays no part in any verdict.
      </p>
    </>
  );
}

function KpiCell({ of, name }: { of: Kpi["rows"][number]["fix"]; name: string }) {
  return (
    <td data-t={name}>
      {of.value}
      {of.gap === null ? null : <small className={of.gap === "same" ? undefined : "gap"}>{of.gap}</small>}
    </td>
  );
}

export function Reasons({ of }: { of: Reason[] }) {
  if (of.length === 0) return null;
  return (
    <ul className="reasons">
      {of.map((r) => (
        <li key={r.why}>
          {r.why}: <b>{count(r.trips)}</b>
        </li>
      ))}
    </ul>
  );
}

export function Message({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="msg" role="status">
      <p>
        <b>{title}</b>
      </p>
      {children}
    </div>
  );
}

const LINKS = [
  ["Play", "/play/"],
  ["Fixes", "/fixes/"],
  ["Monitor", "/monitor/"],
  ["Code", "https://github.com/saadhvik/fixreferee"],
] as const;

export function Frame({ here, children }: { here: string; children: ReactNode }) {
  return (
    <>
      <a className="skip" href="#main">
        Skip to the page
      </a>
      <header>
        <nav aria-label="Main">
          <div className="brand">
            <a href="/" aria-current={here === "Home" ? "page" : undefined}>
              FixReferee
            </a>
            <span>
              Built by <a href="https://github.com/saadhvik">Saadhvik Muddana</a>
            </span>
          </div>
          {LINKS.map(([name, to]) => (
            <a key={name} href={to} aria-current={here === name ? "page" : undefined}>
              {name}
            </a>
          ))}
        </nav>
      </header>
      <main id="main" tabIndex={-1}>
        {children}
      </main>
      <footer>
        <p>Trips are from the NYC Taxi and Limousine Commission’s public files. No cookies, no tracking.</p>
      </footer>
    </>
  );
}

// The Data page is built but not released. Set this to true to publish it with its tab.
export const DATA_PAGE = false;

// Monitor's two pages.
export function Views({ here }: { here: "Verdicts" | "Data" }) {
  if (!DATA_PAGE) return null;
  const views = { Verdicts: "/monitor/", Data: "/monitor/data/" };
  return (
    <ul className="views" aria-label="Monitor pages">
      {Object.entries(views).map(([name, path]) => (
        <li key={name}>
          <a href={path} aria-current={name === here ? "page" : undefined}>
            {name}
          </a>
        </li>
      ))}
    </ul>
  );
}
