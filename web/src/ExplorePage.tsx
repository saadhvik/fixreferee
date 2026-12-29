import { useEffect, useState } from "react";
import type { Explore as ExploreData } from "./data";
import { Frame, Message, Stamp, Words } from "./parts";

type Row = ExploreData["fixes"][number];
const FILTERS = {
  change: "Change",
  model: "Model",
  verdict: "FixReferee said",
  label: "The fix is",
} as const;
type Key = keyof typeof FILTERS;
const KEYS = Object.keys(FILTERS) as Key[];
const NAMES: Record<string, string> = {
  APPROVE: "Approve",
  REJECT: "Reject",
  NEEDS_HUMAN: "Needs human",
  good: "Good",
  bad: "Bad",
  unknown: "Unknown",
};
type Chosen = Record<Key, string>;
const NONE: Chosen = { change: "", model: "", verdict: "", label: "" };

const plain = (title: string) => title.replaceAll("`", "");

export function Explore({ explore }: { explore: ExploreData }) {
  const [chosen, setChosen] = useState(NONE);

  // The address holds the filters, so a filtered list can be shared.
  useEffect(() => {
    const asked = new URLSearchParams(location.search);
    const known = (key: Key) => {
      const value = asked.get(key) ?? "";
      return explore.fixes.some((f) => f[key] === value) ? value : "";
    };
    if (asked.size)
      setChosen({ change: known("change"), model: known("model"), verdict: known("verdict"), label: known("label") });
  }, [explore]);

  function choose(next: Chosen) {
    setChosen(next);
    const query = new URLSearchParams(Object.entries(next).filter(([, value]) => value)).toString();
    history.replaceState(null, "", query ? `?${query}` : location.pathname);
  }

  const shown = explore.fixes.filter((f) => KEYS.every((key) => !chosen[key] || f[key] === chosen[key]));
  return (
    <Frame here="Explore">
      <div className="top">
        <h1>Every fix, and how it was judged</h1>
        <p>{explore.intro}</p>
        <div className="filters">
          {KEYS.map((key) => (
            <label key={key}>
              {FILTERS[key]}
              <select value={chosen[key]} onChange={(e) => choose({ ...chosen, [key]: e.target.value })}>
                <option value="">All</option>
                {options(explore.fixes, key).map(([value, name]) => (
                  <option key={value} value={value}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          ))}
        </div>
        <p role="status">
          Showing {shown.length} of {explore.fixes.length}
        </p>
        {shown.length === 0 ? (
          <Message title="No fix matches these filters.">
            <button className="b" type="button" onClick={() => choose(NONE)}>
              Clear filters
            </button>
          </Message>
        ) : (
          <List rows={shown} />
        )}
      </div>
    </Frame>
  );
}

function options(rows: Row[], key: Key): [string, string][] {
  const found = new Map(
    rows.map((r) => [r[key], key === "change" ? `${r.change}: ${plain(r.title)}` : (NAMES[r[key]] ?? r[key])]),
  );
  return [...found];
}

function List({ rows }: { rows: Row[] }) {
  return (
    <table className="fixes">
      <caption className="hidden">Fixes</caption>
      <thead>
        <tr>
          <th scope="col">Change</th>
          <th scope="col">Written by</th>
          <th scope="col">FixReferee said</th>
          <th scope="col">The fix is</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.slug}>
            <th scope="row">
              <a href={`/explore/${r.slug}/`}>
                {r.change} <Words>{r.title}</Words>
                <span className="hidden">, by {r.model}</span>
              </a>
            </th>
            <td>{r.model}</td>
            <td>
              <Stamp of={r.verdict} />
            </td>
            <td>
              <Stamp of={r.label} />
              {r.challenged ? <small> can be challenged</small> : null}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
