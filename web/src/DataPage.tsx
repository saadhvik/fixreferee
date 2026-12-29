import type { DataView } from "./data";
import { count, Frame, Views } from "./parts";

export function DataPage({ view }: { view: DataView }) {
  return (
    <Frame here="Monitor">
      <div className="top">
        <Views here="Data" />
        <h1>{view.title}</h1>
        <p>{view.intro}</p>
      </div>
      <section>
        <h2>Trips in, trips out</h2>
        <table className="steps">
          <caption className="hidden">Trips and charges at each step</caption>
          <thead>
            <tr>
              <th scope="col">Step</th>
              <th scope="col">Trips in</th>
              <th scope="col">Trips out</th>
              <th scope="col">Set aside</th>
              <th scope="col">Charges out</th>
            </tr>
          </thead>
          <tbody>
            {view.steps.map((s) => (
              <tr key={s.name}>
                <th scope="row">{s.name}</th>
                <td data-t="Trips in">{count(s.in)}</td>
                <td data-t="Trips out">{count(s.out)}</td>
                <td data-t="Set aside">{count(s.aside)}</td>
                <td data-t="Charges out">{s.charges}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>{view.money}</p>
        <p>{view.all}</p>
      </section>
      <section>
        <h2>The trips set aside</h2>
        <p>{view.asideWhy}</p>
        <table className="aside">
          <caption className="hidden">Trips set aside from the newest file</caption>
          <thead>
            <tr>
              <th scope="col">Row in the file</th>
              <th scope="col">Trip began</th>
              <th scope="col">Total charge</th>
            </tr>
          </thead>
          <tbody>
            {view.aside.map((a) => (
              <tr key={a.row}>
                <td>{a.row}</td>
                <td>{a.when}</td>
                <td>{a.total}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section>
        <h2>How fresh it is</h2>
        <Facts of={view.fresh} />
      </section>
      <section>
        <h2>Where one number comes from</h2>
        <p>{view.number}</p>
        <ol className="path">
          {view.path.map((p) => (
            <li key={p.name}>
              <b>{p.name}</b>
              <span>{p.value}</span>
            </li>
          ))}
        </ol>
      </section>
      <section>
        <h2>Failures</h2>
        <p>{view.real}</p>
        <h3>Tests</h3>
        <p>{view.testsIntro}</p>
        <table className="broke">
          <thead>
            <tr>
              <th scope="col">Problem</th>
              <th scope="col">What it does</th>
            </tr>
          </thead>
          <tbody>
            {view.tests.map((t) => (
              <tr key={t.broken}>
                <th scope="row">{t.broken}</th>
                <td>{t.safe}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section>
        <h2>How I checked it, and where it fails</h2>
        <p>{view.tested}</p>
        <p>{view.fails}</p>
        <p>
          <a href={view.code}>The code behind this page</a>
        </p>
      </section>
    </Frame>
  );
}

function Facts({ of }: { of: DataView["fresh"] }) {
  return (
    <dl className="facts">
      {of.map((f) => (
        <div key={f.name}>
          <dt>{f.name}</dt>
          <dd>{f.value}</dd>
        </div>
      ))}
    </dl>
  );
}
