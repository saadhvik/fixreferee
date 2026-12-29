import { useState } from "react";
import type { Common, Home as HomeData, Round } from "./data";
import { Frame } from "./parts";
import { Play } from "./Play";

export type HomeProps = { home: HomeData; round: Round; common: Common };

export function Home({ home, round, common }: HomeProps) {
  const [answered, setAnswered] = useState(false);
  return (
    <Frame here="Home">
      <Play round={round} common={common} intro={home.score} onAnswer={() => setAnswered(true)} />
      {answered ? null : (
        <section>
          <details>
            <summary>Show the answer without playing</summary>
            <h2>{home.story.title}</h2>
            <p>{home.story.body}</p>
            <p>
              <a href={home.story.link}>See the real pull request</a>
            </p>
          </details>
        </section>
      )}
      <Chart chart={home.chart} />
      <section>
        <h2>Where FixReferee loses</h2>
        <ul className="lose">
          {home.loses.map((x) => (
            <li key={x.figure}>
              <b>{x.figure}</b> {x.words}
            </li>
          ))}
        </ul>
        <p>
          <a href={home.limitsLink}>All known limits and open gaps</a>
        </p>
      </section>
      <section>
        <h2>Look for yourself</h2>
        <p>Every fix has its own page, with what the AI said, its SQL, and each check’s answer.</p>
        <a className="b" href="/explore/">
          Explore the fixes
        </a>
      </section>
    </Frame>
  );
}

const COLUMNS = [
  ["APPROVE", "Approved"],
  ["REJECT", "Rejected"],
  ["NEEDS_HUMAN", "Sent to a person"],
] as const;

function Chart({ chart }: { chart: HomeData["chart"] }) {
  return (
    <section>
      <h2>{chart.title}</h2>
      <p>{chart.caveat}</p>
      <table className="tally">
        <caption className="hidden">{chart.title}</caption>
        <thead>
          <tr>
            <td />
            {COLUMNS.map(([key, name]) => (
              <th key={key} scope="col">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {chart.rows.map((row) => (
            <tr key={row.name}>
              <th scope="row">{row.name}</th>
              {COLUMNS.map(([key, name]) => (
                <td key={key} data-t={`${name}: `}>
                  <Marks {...row.counts[key]} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted" aria-hidden="true">
        ● good fix &nbsp; <span className="bad">✕</span> bad fix &nbsp; ○ unknown: the right answer can’t be proved
      </p>
      <p>
        {chart.later} <a href={chart.laterLink}>See both counts</a>
      </p>
    </section>
  );
}

function Marks({ good, bad, unknown }: { good: number; bad: number; unknown: number }) {
  const words = [
    [good, "good"],
    [bad, "bad"],
    [unknown, "unknown"],
  ] as const;
  const shown = words.filter(([n]) => n > 0).map(([n, word]) => `${n} ${word}`);
  return (
    <>
      <b>{shown.join(", ") || "none"}</b>
      <span className="dots" aria-hidden="true">
        {"●".repeat(good)}
        <span className="bad">{"✕".repeat(bad)}</span>
        {"○".repeat(unknown)}
      </span>
    </>
  );
}
