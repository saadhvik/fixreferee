import { useEffect, useState } from "react";
import type { Monitor as Data } from "./data";
import { count, Frame, Stamp, Views } from "./parts";

const where = (aws: boolean) => (aws ? "AWS" : "My computer");

export function Monitor({ monitor }: { monitor: Data }) {
  return (
    <Frame here="Monitor">
      <div className="round">
        <div>
          <Views here="Verdicts" />
          <p className="lead">Monthly checks · newest month</p>
          <h1>{monitor.title}</h1>
          <Stamp of={monitor.newest.verdict} big />
        </div>
        <NewestMonth monitor={monitor} />
        <div>
          <p>{monitor.meaning}</p>
          <h2>Why it was flagged</h2>
          {monitor.why.map((w) => (
            <p key={w}>{w}</p>
          ))}
        </div>
        <NextCheck next={monitor.next} />
      </div>
      <section>
        <h2>Every month checked</h2>
        <Months monitor={monitor} />
        {monitor.notes.map((note) => (
          <p key={note} className="muted">
            {note}
          </p>
        ))}
      </section>
      <section>
        <h2>If a month is late or a run fails</h2>
        <p>These are examples of what this page would show. They aren’t records.</p>
        <div className="examples">
          {monitor.examples.map((x) => (
            <Example key={x.state} of={x} />
          ))}
        </div>
        <p>{monitor.tested}</p>
      </section>
    </Frame>
  );
}

function NewestMonth({ monitor }: { monitor: Data }) {
  const m = monitor.newest;
  return (
    <div className="paper">
      <table>
        <caption>
          Yellow taxi, {m.month}
          <br />
          Checked on {where(m.aws)}
        </caption>
        <tbody>
          <Line name="Total trips" value={m.trips} />
          <Line name="Valid trips" value={m.valid} />
          <Line name="Marked invalid" value={m.invalid} />
          <Line name="Total charges" value={m.charges} />
          <tr className="sum">
            <th scope="row">Trips flagged</th>
            <td>{m.flagged === null ? "none" : count(m.flagged)}</td>
          </tr>
        </tbody>
      </table>
      <p className="src">{monitor.file}</p>
    </div>
  );
}

function Line({ name, value }: { name: string; value: string }) {
  return (
    <tr>
      <th scope="row">{name}</th>
      <td>{value}</td>
    </tr>
  );
}

// The page is saved when the site is built. Once the next check is due it can't know the result, so it says that.
function NextCheck({ next }: { next: Data["next"] }) {
  const [passed, setPassed] = useState(false);
  useEffect(() => setPassed(Date.now() > Date.parse(next.at)), [next.at]);
  return (
    <div className="msg">
      <h2>{passed ? next.passed : next.title}</h2>
      <p>{passed ? next.passedBody : next.body}</p>
    </div>
  );
}

function Months({ monitor }: { monitor: Data }) {
  return (
    <table className="months">
      <caption className="hidden">Every month checked, newest first</caption>
      <thead>
        <tr>
          <th scope="col">Month</th>
          <th scope="col">Checked on</th>
          <th scope="col">Verdict</th>
          <th scope="col">Trips flagged</th>
          <th scope="col">Total trips</th>
          <th scope="col">Valid trips</th>
          <th scope="col">Marked invalid</th>
          <th scope="col">Total charges</th>
        </tr>
      </thead>
      <tbody>
        {monitor.months.map((m) => (
          <tr key={m.month}>
            <th scope="row">{m.month}</th>
            <td data-t="Checked on">{m.aws ? <b>{where(m.aws)}</b> : where(m.aws)}</td>
            <td data-t="Verdict">
              <Stamp of={m.verdict} />
            </td>
            <td data-t="Trips flagged">{m.flagged === null ? "none" : count(m.flagged)}</td>
            <td data-t="Total trips">{m.trips}</td>
            <td data-t="Valid trips">{m.valid}</td>
            <td data-t="Marked invalid">{m.invalid}</td>
            <td data-t="Total charges">{m.charges}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Example({ of }: { of: Data["examples"][number] }) {
  return (
    <div>
      <h3>{of.name}</h3>
      <div className="example">
        <p className="muted">Example, not a record</p>
        <p className="title">{of.title}</p>
        <Stamp of={of.state} />
        <p>{of.body}</p>
      </div>
    </div>
  );
}
