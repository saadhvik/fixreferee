import type { Common, Round } from "./data";
import { Frame } from "./parts";
import { Play } from "./Play";

export type RoundProps = { round: Round; common: Common };

export function RoundPage({ round, common }: RoundProps) {
  return (
    <Frame here="Play">
      <Play round={round} common={common} />
    </Frame>
  );
}
