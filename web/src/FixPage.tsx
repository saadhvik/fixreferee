import type { Common, Fix } from "./data";
import { count, Frame, KpiTable, Reasons, Receipt, Stamp, Words } from "./parts";

// Plain HTML. This page runs no script.
export function FixPage({ fix, common }: { fix: Fix; common: Common }) {
  return (
    <Frame here="Explore">
      <div className="top">
        <p className="lead">
          <a href="/explore/">All fixes</a> · {fix.change} · {fix.date}
        </p>
        <h1>
          <Words>{fix.title}</Words>
        </h1>
        <p>
          {fix.model} wrote this fix.{" "}
          {fix.heldOut
            ? "This change was held out while FixReferee was built."
            : "FixReferee was built on this change, so its verdict here isn’t a fair test."}
        </p>
        <table className="who">
          <caption className="hidden">How it was judged</caption>
          <tbody>
            <tr>
              <th scope="row">The fix is</th>
              <td>
                <Stamp of={fix.label} />
              </td>
              <td>
                <Words>{fix.labelNote}</Words> {fix.challenge}
              </td>
            </tr>
            <tr>
              <th scope="row">FixReferee said</th>
              <td>
                <Stamp of={fix.verdict} />
              </td>
              <td>
                {fix.checked}
                {fix.reasons.length ? null : " It found nothing wrong."}
                <Reasons of={fix.reasons} />
              </td>
            </tr>
            {fix.later ? (
              <tr>
                <th scope="row">With the later checks</th>
                <td>
                  <Stamp of={fix.later.verdict} />
                </td>
                <td>
                  {fix.later.note}
                  <Reasons of={fix.later.reasons} />
                </td>
              </tr>
            ) : null}
            <tr>
              <th scope="row">dbt’s {common.ordinaryTests} ordinary tests</th>
              <td>
                <Stamp of={fix.dbt} />
              </td>
              <td>{fix.dbtNote}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <section className={fix.trip ? "side" : undefined}>
        <div>
          <h2>What the AI said</h2>
          <h3>What changed</h3>
          <p className="said">{fix.claim.changed}</p>
          <h3>Why this fix</h3>
          <p className="said">{fix.claim.why}</p>
          <p>
            <a href={fix.link}>The saved reply, unedited</a>
          </p>
        </div>
        {fix.trip ? (
          <Receipt
            trip={fix.trip}
            after={{ valid: fix.trip.validAfter, taxCents: fix.trip.taxAfterCents, print: false }}
          />
        ) : null}
      </section>
      <section>
        <h2>What it would do to the numbers</h2>
        <KpiTable kpi={fix.kpi} />
      </section>
      <section>
        <h2>What it changed in the query</h2>
        <Difference rows={fix.sql} />
      </section>
      <section>
        <h2>How its label was decided</h2>
        <table className="who">
          <caption className="hidden">Label history</caption>
          <tbody>
            <tr>
              <th scope="row">First version</th>
              <td>
                {fix.firstLabel === "could not run" ? (
                  <span className="v ask">COULD NOT RUN</span>
                ) : (
                  <Stamp of={fix.firstLabel} />
                )}
              </td>
              <td>
                <Words>{fix.firstLabelNote}</Words>
              </td>
            </tr>
            <tr>
              <th scope="row">Second version, used here</th>
              <td>
                <Stamp of={fix.label} />
              </td>
              <td>
                <Words>{fix.labelNote}</Words> {fix.challenge}
              </td>
            </tr>
          </tbody>
        </table>
        <p className="muted">
          {common.labels}{" "}
          <a href="https://github.com/saadhvik/fixreferee/blob/main/docs/reference-v2.md">Why there are two versions</a>
        </p>
      </section>
    </Frame>
  );
}

function Difference({ rows }: { rows: Fix["sql"] }) {
  if (rows.length === 0) return <p>Nothing. The AI returned the query as it was.</p>;
  return (
    <table className="sql diff">
      <caption className="hidden">Both queries, side by side</caption>
      <thead>
        <tr>
          <th scope="col">Before</th>
          <th scope="col">The AI’s fix</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) =>
          r.kind === "skipped" ? (
            <tr key={i} className="skipped">
              <td colSpan={2}>{count(r.lines ?? 0)} matching lines</td>
            </tr>
          ) : (
            <tr key={i} className={r.kind}>
              <td data-t="Before">{r.before === null ? null : <code>{r.before}</code>}</td>
              <td data-t="The AI’s fix">{r.after === null ? null : <code>{r.after}</code>}</td>
            </tr>
          ),
        )}
      </tbody>
    </table>
  );
}
