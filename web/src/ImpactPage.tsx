import { useEffect, useId, useRef, useState } from "react";
import type { Impact as Data } from "./data";
import { count, Frame } from "./parts";

type Rule = Data["rules"][number];
type Result = Data["whatIf"][number]["rows"][number];

const CENTS = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const exact = (cents: number) => CENTS.format(cents / 100);
const usd = (cents: number) => (cents >= 1e8 ? `$${(cents / 1e8).toFixed(1)} million` : exact(cents));
// Rounding must never turn "almost all" into all, or "a little" into none.
function percent(part: number, of: number): string {
  if (part === 0) return "0%";
  if (part / of < 0.001) return "under 0.1%";
  return part < of && part / of > 0.999 ? "over 99.9%" : `${((100 * part) / of).toFixed(1)}%`;
}
const wide = (part: number, of: number) => `${Math.max(0, (100 * part) / of)}%`;
const joined = (names: string[]) =>
  names.length < 2 ? names.join() : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
const started = (rule: Rule, month: string) => month >= rule.from;

export function Impact({ impact }: { impact: Data }) {
  const [month, setMonth] = useState(impact.opensOn);
  const [off, setOff] = useState<string[]>([]);
  const [refused, setRefused] = useState("");
  const [heard, setHeard] = useState("");

  const name = (id: string) => impact.months.find((m) => m.id === id)?.name ?? id;
  const results = impact.whatIf.find((w) => w.month === month)?.rows ?? [];

  // The address holds the month and the switches. Anything in it that isn't a real choice is ignored.
  useEffect(() => {
    const asked = new URLSearchParams(location.search);
    const wanted = asked.get("month");
    const known = impact.whatIf.some((w) => w.month === wanted);
    const shown = known && wanted ? wanted : impact.opensOn;
    const noAnswer = !known && impact.months.find((m) => m.id === wanted);
    if (noAnswer) setRefused(`${noAnswer.name} has no approved answer, so this shows ${name(shown)}.`);
    const rules = (asked.get("off") ?? "").split(",");
    setMonth(shown);
    setOff(impact.rules.filter((r) => rules.includes(r.id) && started(r, shown)).map((r) => r.id));
  }, [impact]);

  function show(nextMonth: string, nextOff: string[], said: string) {
    setMonth(nextMonth);
    setOff(nextOff);
    setRefused("");
    history.replaceState(null, "", `?month=${nextMonth}${nextOff.length ? `&off=${nextOff.join(",")}` : ""}`);
    const x = find(impact.whatIf.find((w) => w.month === nextMonth)?.rows ?? [], nextOff);
    setHeard(
      `${said} Reported: ${usd(x.reported)}. Left out: ${usd(x.missing)}, ${percent(x.missing, x.correct)}.`,
    );
  }

  function flip(rule: Rule) {
    if (!started(rule, month)) {
      setHeard(`${rule.name} can’t be switched off. It hadn’t started in ${name(month)}.`);
      return;
    }
    const turnOff = !off.includes(rule.id);
    const next = impact.rules.map((r) => r.id).filter((id) => (id === rule.id ? turnOff : off.includes(id)));
    show(month, next, `${rule.name} ${turnOff ? "off" : "on"}.`);
  }

  function pick(next: string) {
    const back = impact.rules.filter((r) => off.includes(r.id) && !started(r, next));
    const why = back.length
      ? ` ${joined(back.map((r) => r.name))} back on, because ${back[1] ? "they" : "it"} hadn’t started.`
      : "";
    show(next, off.filter((id) => !back.some((r) => r.id === id)), `${name(next)}.${why}`);
  }

  return (
    <Frame here="Impact">
      <div className="top">
        <h1>{impact.title}</h1>
        <p className="muted">{impact.intro}</p>
      </div>
      <section className="break" aria-labelledby="break">
        <h2 id="break">Break the report</h2>
        <p>
          {month === impact.opensOn && off.length === 0
            ? impact.first
            : "Switch rules off to see what a report would leave out if its query didn’t know them."}
        </p>
        <div className="month">
          <label htmlFor="month">Month</label>
          <select id="month" value={month} onChange={(e) => pick(e.target.value)}>
            {[...impact.whatIf].reverse().map((w) => (
              <option key={w.month} value={w.month}>
                {name(w.month)}
              </option>
            ))}
          </select>
          <small>{refused || `Only the ${impact.whatIf.length} months with an approved answer`}</small>
        </div>
        <div className="sim">
          <Outcome impact={impact} results={results} off={off} />
          <Switches
            impact={impact}
            month={month}
            results={results}
            off={off}
            flip={flip}
            reset={() => show(month, [], "Every rule on.")}
            say={setHeard}
          />
        </div>
        <p className="hidden" role="status">
          {heard}
        </p>
        <Combinations impact={impact} month={name(month)} results={results} off={off} />
      </section>
      <Overview impact={impact} month={month} off={off} />
      <Bridges bridge={impact.bridge} />
      <Ranking ranking={impact.ranking} />
      <Trust impact={impact} />
    </Frame>
  );
}

function find(results: Result[], off: string[]): Result {
  const found = results.find((r) => r.off.length === off.length && r.off.every((id) => off.includes(id)));
  if (!found) throw new Error(`No count for ${off.join(",")}`);
  return found;
}

function Hatch({ id }: { id: string }) {
  return (
    <defs>
      <pattern id={id} width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <rect className="gapback" width="9" height="9" />
        <rect className="gapline" width="6" height="9" />
      </pattern>
    </defs>
  );
}

function Outcome({ impact, results, off }: { impact: Data; results: Result[]; off: string[] }) {
  const hatch = useId();
  const x = find(results, off);
  const said = impact.rules.filter((r) => off.includes(r.id)).map((r) => r.said);
  const reported = wide(x.reported, x.correct);
  return (
    <div className="outcome">
      <h3>
        {off.length === 0
          ? `With every rule on, today’s query reports ${usd(x.reported)} and leaves out ${usd(x.missing)}.`
          : `Without ${joined(said)}, the report leaves out ${usd(x.missing)} of ${usd(x.correct)} (${percent(x.missing, x.correct)}).`}
      </h3>
      <svg
        className="bar"
        role="img"
        aria-label={`Bar from zero to the correct charges. Reported: ${percent(x.reported, x.correct)}. Left out: ${percent(x.missing, x.correct)}.`}
      >
        <Hatch id={hatch} />
        <rect width="100%" height="100%" fill={`url(#${hatch})`} />
        <rect className="told" width={reported} height="100%" />
      </svg>
      <dl className="nums">
        <div>
          <dt>
            <i className="sw told" /> Reported
          </dt>
          <dd>
            <b>{usd(x.reported)}</b>
            <small>{exact(x.reported)}</small>
          </dd>
        </div>
        <div>
          <dt>
            <i className="sw gapkey" /> Left out
          </dt>
          <dd>
            <b>{usd(x.missing)}</b>
            <small>
              {percent(x.missing, x.correct)} of correct
              {x.missing >= 1e8 ? `, ${exact(x.missing)}` : ""}
            </small>
          </dd>
        </div>
        <div>
          <dt>Correct</dt>
          <dd>
            <b>{usd(x.correct)}</b>
            <small>{exact(x.correct)}</small>
          </dd>
        </div>
      </dl>
      {off[1] ? <Together together={x} apart={off.map((id) => find(results, [id]))} /> : null}
      {off.length === impact.rules.length ? <p className="muted alloff">{impact.allOff}</p> : null}
    </div>
  );
}

// Two rules can leave out the same trip, so separate amounts can't simply be added.
function Together({ together, apart }: { together: Result; apart: Result[] }) {
  const sum = apart.reduce((total, r) => total + r.missing, 0);
  const extra = sum - together.missing;
  const shared = apart.reduce((total, r) => total + r.trips, 0) - together.trips;
  const which =
    apart.length > 2
      ? "some trips are in more than one of the separate amounts"
      : `${count(shared)} ${shared === 1 ? "trip is" : "trips are"} in both separate amounts`;
  return (
    <div className="both">
      <dl>
        <div>
          <dt>Left out together</dt>
          <dd>{usd(together.missing)}</dd>
        </div>
        <div>
          <dt>Separate amounts added up</dt>
          <dd>{usd(sum)}</dd>
        </div>
      </dl>
      <p>
        {extra === 0
          ? "They match, because no trip is in more than one of the separate amounts."
          : `The sum is ${usd(extra)} too high, because ${which}, and a trip can only be left out once.`}
      </p>
    </div>
  );
}

type SwitchesProps = {
  impact: Data;
  month: string;
  results: Result[];
  off: string[];
  flip: (rule: Rule) => void;
  reset: () => void;
  say: (words: string) => void;
};

function Switches({ impact, month, results, off, flip, reset, say }: SwitchesProps) {
  const at = impact.months.findIndex((m) => m.id === month);
  const box = useRef<HTMLFieldSetElement>(null);
  const [copied, setCopied] = useState("Copy link");

  async function copy() {
    const link = `${location.origin}${location.pathname}?month=${month}${off.length ? `&off=${off.join(",")}` : ""}`;
    try {
      await navigator.clipboard.writeText(link);
      setCopied("Link copied");
      say("Link copied.");
    } catch {
      setCopied("Couldn’t copy");
      say("Couldn’t copy the link. The address bar has it once you change something.");
    }
    setTimeout(() => setCopied("Copy link"), 2500);
  }

  function detail(rule: Rule): string {
    if (!started(rule, month)) return rule.cannot;
    if (off.includes(rule.id)) return `On its own, leaves out ${usd(find(results, [rule.id]).missing)}`;
    return rule.cents[at] === 0 ? `No trips used it in ${impact.months[at]?.name}` : rule.began;
  }

  return (
    <div className="switches">
      <fieldset ref={box}>
        <legend>Rules in the query</legend>
        {impact.rules.map((rule) => {
          const can = started(rule, month);
          const on = !off.includes(rule.id);
          return (
            <button
              key={rule.id}
              type="button"
              role="switch"
              className="rule"
              aria-checked={on}
              aria-disabled={!can}
              aria-labelledby={`name-${rule.id}`}
              aria-describedby={`detail-${rule.id}`}
              onClick={() => flip(rule)}
            >
              <span>
                <b id={`name-${rule.id}`}>{rule.name}</b>
                <small id={`detail-${rule.id}`}>
                  <span>{detail(rule)}</span>
                  {rule.about ? <span>{rule.about}</span> : null}
                </small>
              </span>
              <em aria-hidden="true">{can ? (on ? "On" : "Off") : "Not started"}</em>
            </button>
          );
        })}
      </fieldset>
      <div className="act">
        <button
          type="button"
          className="b"
          disabled={off.length === 0}
          onClick={() => {
            reset();
            // This button is about to be disabled, so the keyboard needs somewhere to be.
            box.current?.querySelector("button")?.focus();
          }}
        >
          All rules on
        </button>
        <button type="button" className="b" onClick={copy}>
          {copied}
        </button>
      </div>
    </div>
  );
}

type CombinationsProps = { impact: Data; month: string; results: Result[]; off: string[] };

function Combinations({ impact, month, results, off }: CombinationsProps) {
  const now = find(results, off);
  return (
    <details>
      <summary>Show every combination for this month as a table</summary>
      <div className="wide" tabIndex={0} role="region" aria-label="Every combination">
        <table className="t">
          <thead>
            <tr>
              <th scope="col">Rules off, {month}</th>
              <th scope="col">Reported</th>
              <th scope="col">Correct</th>
              <th scope="col">Left out</th>
              <th scope="col">Share</th>
            </tr>
          </thead>
          <tbody>
            {results.map((r) => (
              <tr key={r.off.join()} aria-current={r === now ? "true" : undefined}>
                <th scope="row">
                  {impact.rules
                    .filter((rule) => r.off.includes(rule.id))
                    .map((rule) => rule.name)
                    .join(", ") || "None"}
                </th>
                <td>{exact(r.reported)}</td>
                <td>{exact(r.correct)}</td>
                <td>{exact(r.missing)}</td>
                <td>{percent(r.missing, r.correct)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

// The finding for the month chosen above, so the title and the figures beside the charts always agree.
function overviewTitle(impact: Data, at: number): string {
  const month = impact.months[at];
  if (!month) return "";
  const used = impact.rules
    .map((rule) => ({ said: rule.said, cents: rule.cents[at] ?? 0 }))
    .filter((r) => r.cents / month.cents >= 0.001)
    .sort((a, b) => b.cents - a.cents);
  const [most, next] = used;
  if (!most) return `None of the five rules had started in ${month.name}`;
  const lead = `${percent(most.cents, month.cents)} of ${month.name}’s charges used ${most.said}`;
  return next ? `${lead}, and ${percent(next.cents, month.cents)} used ${next.said}` : lead;
}

function Overview({ impact, month, off }: { impact: Data; month: string; off: string[] }) {
  const at = impact.months.findIndex((m) => m.id === month);
  const total = impact.months[at];
  if (!total) return null;
  return (
    <section aria-labelledby="overview">
      <h2 id="overview">{overviewTitle(impact, at)}</h2>
      <p className="muted">{impact.overview}</p>
      {impact.rules.map((rule, i) => {
        const cents = rule.cents[at] ?? null;
        const some = cents !== null && cents / total.cents >= 0.001;
        const none = cents === null ? "Not recorded" : started(rule, month) ? "None" : "Not started";
        return (
          <div className="use" key={rule.id}>
            <p>
              <b>{rule.name}</b>
              <small>{rule.began}</small>
            </p>
            <Columns impact={impact} rule={rule} at={at} scaled={i === 0} />
            <p className="now">
              {some ? <strong>{percent(cents, total.cents)}</strong> : null}
              <small>
                {some ? usd(cents) : none}, {total.short}
              </small>
              {off.includes(rule.id) ? <span className="offabove">Off above</span> : null}
            </p>
          </div>
        );
      })}
      <div className="use dotsrow">
        <p>
          <small>Has an approved answer</small>
        </p>
        <svg className="answered" aria-hidden="true">
          {impact.months.map((m, i) => (
            <g key={m.id}>
              {m.answered ? <circle cx={place(impact, i + 0.39)} cy="8" r="3" /> : null}
              {m.year ? (
                <text x={place(impact, i)} y="30">
                  {m.year}
                </text>
              ) : null}
            </g>
          ))}
        </svg>
      </div>
      <p className="key">
        <span>
          <i className="sw used" /> used this rule
        </span>
        <span>
          <i className="sw rest" /> all other charges
        </span>
        <span>
          <i className="sw unknown" /> not recorded which
        </span>
      </p>
      {impact.overviewNotes.map((note) => (
        <p key={note} className="muted">
          <small>{note}</small>
        </p>
      ))}
      <Exposure impact={impact} />
    </section>
  );
}

const place = (impact: Data, i: number) => `${(100 * i) / impact.months.length}%`;
const HIGH = 66;

// Every chart uses one scale, which starts at zero and ends at the biggest month.
function Columns({ impact, rule, at, scaled }: { impact: Data; rule: Rule; at: number; scaled: boolean }) {
  const top = Math.max(...impact.months.map((m) => m.cents));
  const tall = (cents: number) => (HIGH * cents) / top;
  const slot = place(impact, 1);
  const column = place(impact, 0.78);
  const line = HIGH - tall(impact.scale.cents);
  return (
    <svg
      className="columns"
      role="img"
      aria-label={`${rule.name}, charges in each month. The table below has every number.`}
    >
      <line className="grid" x1="0" x2="100%" y1={line} y2={line} />
      {scaled ? (
        <text x="0" y={line - 4}>
          {impact.scale.name}
        </text>
      ) : null}
      {impact.months.map((m, i) => {
        const used = rule.cents[i] ?? null;
        const x = place(impact, i);
        const high = tall(m.cents);
        return (
          <g key={m.id}>
            <rect className={used === null ? "unknown" : "rest"} x={x} y={HIGH - high} width={column} height={high} />
            <rect className="cap" x={x} y={HIGH - high - 1} width={column} height="1.5" />
            {used ? (
              <rect className="used" x={x} y={HIGH - tall(used)} width={column} height={tall(used)} />
            ) : null}
          </g>
        );
      })}
      <line className="base" x1="0" x2="100%" y1={HIGH} y2={HIGH} />
      <rect className="chosen" x={place(impact, at - 0.11)} y="-4" width={slot} height={HIGH + 6} />
    </svg>
  );
}

function Exposure({ impact }: { impact: Data }) {
  return (
    <details>
      <summary>Show these numbers as a table</summary>
      <div className="wide" tabIndex={0} role="region" aria-label="Share of charges by rule and month">
        <table className="t">
          <thead>
            <tr>
              <th scope="col">Month</th>
              <th scope="col">Total charges</th>
              {impact.rules.map((r) => (
                <th scope="col" key={r.id}>
                  {r.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {impact.months.map((m, i) => (
              <tr key={m.id}>
                <th scope="row">{m.name}</th>
                <td>{exact(m.cents)}</td>
                {impact.rules.map((r) => {
                  const cents = r.cents[i] ?? null;
                  const shown = started(r, m.id) ? percent(cents ?? 0, m.cents) : "not started";
                  return <td key={r.id}>{cents === null ? "not recorded" : shown}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function Bridges({ bridge }: { bridge: Data["bridge"] }) {
  return (
    <section aria-labelledby="bridge">
      <h2 id="bridge">{bridge.title}</h2>
      <p className="muted">{bridge.intro}</p>
      <div className="bridges">
        {bridge.months.map((m) => (
          <div key={m.name}>
            <BridgeTable name={m.name} steps={m.steps} />
            {m.note === null ? null : <p className="bridgenote">{m.note}</p>}
          </div>
        ))}
      </div>
    </section>
  );
}

function BridgeTable({ name, steps }: Pick<Data["bridge"]["months"][number], "name" | "steps">) {
  const correct = steps.at(-1)?.cents ?? 1;
  let sofar = 0;
  return (
    <table className="steps-up">
      <caption>{name}, US dollars</caption>
      <thead className="hidden">
        <tr>
          <th scope="col">Step</th>
          <th scope="col">Bar</th>
          <th scope="col">Charges</th>
        </tr>
      </thead>
      <tbody>
        {steps.map((s) => {
          const from = s.kind === "step" ? sofar : 0;
          sofar = from + s.cents;
          return (
            <tr key={s.name} className={s.kind}>
              <th scope="row">{s.name}</th>
              <td className="track">
                <svg aria-hidden="true">
                  <rect
                    className={s.kind === "step" ? "used" : "told"}
                    x={wide(from, correct)}
                    width={wide(s.cents, correct)}
                    height="100%"
                  />
                </svg>
              </td>
              <td>
                {s.kind === "step" ? "+" : ""}
                {exact(s.cents)}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function Ranking({ ranking }: { ranking: Data["ranking"] }) {
  const most = Math.max(...ranking.rows.map((r) => r.cents));
  return (
    <section aria-labelledby="ranking">
      <h2 id="ranking">{ranking.title}</h2>
      <p className="muted">{ranking.intro}</p>
      <table className="ranks">
        <thead>
          <tr>
            <th scope="col">If the query missed</th>
            <th scope="col">First full month</th>
            <th scope="col" colSpan={2}>
              Charges left out
            </th>
            <th scope="col">Share of correct</th>
          </tr>
        </thead>
        <tbody>
          {ranking.rows.map((r) => (
            <tr key={r.rule}>
              <th scope="row">{r.rule}</th>
              <td>{r.month}</td>
              <td className="track">
                <svg aria-hidden="true">
                  <rect className="used" width={wide(r.cents, most)} height="100%" />
                </svg>
              </td>
              <td>{usd(r.cents)}</td>
              <td data-t="of correct charges">{r.share}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Trust({ impact }: { impact: Data }) {
  return (
    <section aria-labelledby="trust">
      <h2 id="trust">Can you trust these numbers?</h2>
      <div className="trust">
        <div>
          <h3>How I checked them</h3>
          <ul>
            {impact.checked.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </div>
        <div>
          <h3>Where they fall short</h3>
          <ul>
            {impact.fails.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
        </div>
        {impact.kpis.map((k) => (
          <div key={k.name}>
            <h3>{k.name}</h3>
            <p>{k.means}</p>
            <p className="muted">{k.misleads}</p>
          </div>
        ))}
      </div>
      <details>
        <summary>Show the SQL behind the switches</summary>
        <pre className="wide" tabIndex={0} role="region" aria-label={impact.sql.name}>
          <code>{impact.sql.text}</code>
        </pre>
      </details>
      <p>
        {impact.links.map((l, i) => (
          <span key={l.to}>
            {i ? " · " : ""}
            <a href={l.to}>{l.name}</a>
          </span>
        ))}
      </p>
    </section>
  );
}
