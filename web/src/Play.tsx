import { useEffect, useRef, useState } from "react";
import type { Answer, Common, Round } from "./data";
import { fetchAnswer, isRight, ROUNDS, save, type Choice } from "./game";
import { KpiTable, Message, Reasons, Receipt, SqlPair, Stamp } from "./parts";

type State =
  | { at: "asking" }
  | { at: "loading" }
  | { at: "failed"; choice: Choice }
  | { at: "answered"; choice: Choice; answer: Answer };

type Props = { round: Round; common: Common; intro?: string; onAnswer?: () => void };

export function Play({ round, common, intro, onAnswer }: Props) {
  const [state, setState] = useState<State>({ at: "asking" });
  const heading = useRef<HTMLHeadingElement>(null);

  // Ask early so the answer shows at once. A failure here is reported only if the visitor answers.
  useEffect(() => {
    fetchAnswer(round.id).catch(() => undefined);
  }, [round.id]);

  // The question is gone, so move the reader to the result.
  useEffect(() => {
    if (state.at === "answered") heading.current?.focus();
  }, [state.at]);

  async function choose(choice: Choice) {
    // The answer is usually here already, so say "loading" only if it takes a moment.
    const slow = setTimeout(() => setState({ at: "loading" }), 300);
    try {
      const answer = await fetchAnswer(round.id);
      save(round.id, choice);
      setState({ at: "answered", choice, answer });
      onAnswer?.();
    } catch {
      setState({ at: "failed", choice });
    } finally {
      clearTimeout(slow);
    }
  }

  // The receipt stays in place in both states. Only its last line changes.
  const done = state.at === "answered" ? state : null;
  return (
    <div className={done ? "round" : "round asking"}>
      {done ? (
        <div>
          <p className="lead" id="outcome">
            Round {round.id} of {ROUNDS.length} ·{" "}
            {isRight(done.choice, done.answer) ? "You were right." : "That’s not right."}
          </p>
          <h1 ref={heading} tabIndex={-1} aria-describedby="outcome label">
            {done.answer.headline}
          </h1>
          <div id="label">
            <Stamp of={done.answer.label} big />
          </div>
        </div>
      ) : (
        <div>
          <h1>AI wrote this fix. Would you approve it?</h1>
          <p className="lead">{intro ?? `Round ${round.id} of ${ROUNDS.length}`}</p>
        </div>
      )}
      <Receipt
        trip={round.trip}
        after={done && { valid: done.answer.validAfter, taxCents: done.answer.taxAfterCents, print: true }}
      />
      {done ? (
        <Evidence round={round} common={common} choice={done.choice} answer={done.answer} />
      ) : (
        <>
          <dl className="what">
            <dt>What changed</dt>
            <dd>{round.changed}</dd>
            <dt>What the AI said</dt>
            <dd>
              {round.says} <a href={`/play/reply-${round.id}/`}>Full reply</a>
            </dd>
          </dl>
          <SqlPair lines={round.sql} left="Today’s query" right="The AI’s fix" />
          <div className="act">
            <button className="b" type="button" onClick={() => choose("APPROVE")}>
              Approve
            </button>
            <button className="b" type="button" onClick={() => choose("REJECT")}>
              Reject
            </button>
            <small>The AI’s name is shown after you answer.</small>
            {state.at === "loading" ? <Message title="Loading the answer…" /> : null}
            {state.at === "failed" ? <Failed retry={() => choose(state.choice)} /> : null}
          </div>
        </>
      )}
    </div>
  );
}

function Failed({ retry }: { retry: () => void }) {
  return (
    <Message title={navigator.onLine ? "The answer didn’t load." : "You’re offline."}>
      <p>Your choice is kept.</p>
      <button className="b" type="button" onClick={retry}>
        Try again
      </button>
    </Message>
  );
}

const REFEREE = {
  APPROVE: "Approved it. It found nothing wrong.",
  REJECT: "Rejected it, for these reasons:",
  NEEDS_HUMAN: "Asked for a person, because of this:",
};

type EvidenceProps = { round: Round; common: Common; choice: Choice; answer: Answer };

function Evidence({ round, common, choice, answer }: EvidenceProps) {
  const last = round.id === ROUNDS.length;
  return (
    <>
      <div>
        {answer.proof.map((p) => (
          <p key={p}>{p}</p>
        ))}
      </div>
      {answer.correct.length ? <SqlPair lines={answer.correct} left="The AI’s fix" right="The reference" /> : null}
      <table className="who">
        <caption className="hidden">Who said what</caption>
        <tbody>
          <tr>
            <th scope="row">You</th>
            <td>
              <Stamp of={choice} />
            </td>
            <td>{isRight(choice, answer) ? "Right." : "Not this time."}</td>
          </tr>
          <tr>
            <th scope="row">dbt’s {common.ordinaryTests} ordinary tests</th>
            <td>
              <Stamp of={answer.dbt} />
            </td>
            <td>{answer.dbtNote}</td>
          </tr>
          <tr>
            <th scope="row">FixReferee</th>
            <td>
              <Stamp of={answer.referee} />
            </td>
            <td>
              {REFEREE[answer.referee]}
              <Reasons of={answer.reasons} />
            </td>
          </tr>
        </tbody>
      </table>
      <div>
        <h2>What it would do to the numbers</h2>
        <KpiTable kpi={answer.kpi} />
        {answer.why === null ? null : <p>{answer.why}</p>}
      </div>
      <div className="act">
        <a className="b p" href={last ? "/play/score/" : `/play/${round.id + 1}/`}>
          {last ? "See your score" : `Round ${round.id + 1}`}
        </a>
        <a href={`/explore/${answer.slug}/`}>Full evidence for this fix</a>
        <small>
          Written by {answer.model}. {common.labels}
        </small>
      </div>
    </>
  );
}
