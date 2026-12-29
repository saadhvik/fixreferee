import type { Reply } from "./data";
import { Frame } from "./parts";

// Shown before the visitor answers, so it doesn't name the model.
export function ReplyPage({ reply }: { reply: Reply }) {
  const back = reply.id === 1 ? "/play/" : `/play/${reply.id}/`;
  return (
    <Frame here="Play">
      <div className="top">
        <p className="lead">
          <a href={back}>Back to round {reply.id}</a>
        </p>
        <h1>The AI’s full reply</h1>
        <p>This is the whole reply, exactly as it was sent. The AI’s name is shown after you answer.</p>
        <pre tabIndex={0} aria-label="The AI’s reply">
          {reply.text}
        </pre>
      </div>
    </Frame>
  );
}

export function NotFound() {
  return (
    <Frame here="">
      <div className="top">
        <h1>There’s nothing at this address</h1>
        <p>
          <a href="/explore/">See every fix</a> or <a href="/play/">play a round</a>.
        </p>
      </div>
    </Frame>
  );
}
