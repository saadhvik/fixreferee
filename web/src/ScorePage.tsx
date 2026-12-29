import { useEffect, useState } from "react";
import type { Answer, Common } from "./data";
import { clear, fetchAnswer, isRight, ROUNDS, saved, type Choice } from "./game";
import { Frame, Message, Stamp, Words } from "./parts";

export type ScoreProps = { common: Common };
type Played = { answer: Answer; choice: Choice };
type State = { at: "loading" } | { at: "failed" } | { at: "part"; done: number[] } | { at: "done"; played: Played[] };

export function Score({ common }: ScoreProps) {
  const [state, setState] = useState<State>({ at: "loading" });

  async function load() {
    const choices = saved();
    const done = ROUNDS.filter((id) => choices[id]);
    if (done.length < ROUNDS.length) return setState({ at: "part", done });
    try {
      const answers = await Promise.all(ROUNDS.map(fetchAnswer));
      setState({ at: "done", played: answers.map((answer) => ({ answer, choice: choices[answer.id] ?? "REJECT" })) });
    } catch {
      setState({ at: "failed" });
    }
  }
  useEffect(() => {
    void load();
  }, []);

  return (
    <Frame here="Play">
      <div className="top">
        {state.at === "loading" ? (
          <>
            <h1>Your score</h1>
            <p>Adding it up…</p>
          </>
        ) : null}
        {state.at === "failed" ? (
          <>
            <h1>Your score</h1>
            <Message title={navigator.onLine ? "The answers didn’t load." : "You’re offline."}>
              <button className="b" type="button" onClick={() => void load()}>
                Try again
              </button>
            </Message>
          </>
        ) : null}
        {state.at === "part" ? <Unfinished done={state.done} /> : null}
        {state.at === "done" ? <Finished played={state.played} common={common} /> : null}
      </div>
    </Frame>
  );
}

function Unfinished({ done }: { done: number[] }) {
  const next = ROUNDS.find((id) => !done.includes(id)) ?? 1;
  return (
    <>
      <h1>
        {done.length} of {ROUNDS.length} rounds played
      </h1>
      <p>Your score appears when you’ve answered them all. Answers are kept in this browser tab only.</p>
      <a className="b p" href={next === 1 ? "/play/" : `/play/${next}/`}>
        Play round {next}
      </a>
    </>
  );
}

function Finished({ played, common }: { played: Played[]; common: Common }) {
  const [copied, setCopied] = useState("");
  const you = played.filter((p) => isRight(p.choice, p.answer)).length;
  const settled = (verdict: Answer["referee"], a: Answer) => verdict === (a.label === "good" ? "APPROVE" : "REJECT");
  const dbt = played.filter((p) => settled(p.answer.dbt, p.answer)).length;
  const referee = played.filter((p) => settled(p.answer.referee, p.answer)).length;
  const person = played.filter((p) => p.answer.referee === "NEEDS_HUMAN").length;
  const share = `I got ${you} of ${played.length} judging real AI-written data fixes. Can you beat that? ${common.site}/play/`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(share);
      setCopied("Copied.");
    } catch {
      setCopied("Copying didn’t work. Select the text above instead.");
    }
  }
  return (
    <>
      <h1>
        You got {you} of {played.length}
      </h1>
      <p>
        dbt’s ordinary tests got {dbt}. FixReferee got {referee} and sent {person} to a person.
      </p>
      <p>{common.picked}</p>
      <table className="who">
        <caption className="hidden">Your answers</caption>
        <tbody>
          {played.map(({ answer, choice }) => (
            <tr key={answer.id}>
              <th scope="row">
                <a href={`/explore/${answer.slug}/`}>
                  {answer.id}. <Words>{answer.title}</Words>
                </a>
              </th>
              <td>
                <Stamp of={answer.label} />
              </td>
              <td>
                {answer.model} wrote it. You said {choice}: {isRight(choice, answer) ? "right" : "not right"}.
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <h2>Share it</h2>
      <p className="paper share">{share}</p>
      <div className="act">
        <button className="b p" type="button" onClick={() => void copy()}>
          Copy text
        </button>
        <a className="b" href="/play/" onClick={clear}>
          Play again
        </a>
        <small role="status">{copied || "Your score stays in this browser tab."}</small>
      </div>
    </>
  );
}
