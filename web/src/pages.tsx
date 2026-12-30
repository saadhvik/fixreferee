// Runs only while building. Checks the results files and returns every page as HTML.
import { StrictMode, type ComponentType } from "react";
import { renderToString } from "react-dom/server";
import * as data from "./data";
import { DataPage } from "./DataPage";
import { Explore } from "./ExplorePage";
import { FixPage } from "./FixPage";
import { Home } from "./HomePage";
import { Monitor } from "./MonitorPage";
import { NotFound, ReplyPage } from "./ReplyPage";
import { RoundPage } from "./RoundPage";
import { Score } from "./ScorePage";
import { DATA_PAGE } from "./parts";
import { list } from "./shape";

export type Page = { path: string; title: string; script: string | null; props: string | null; html: string };
type Read = (name: string) => unknown;

export function build(read: Read): { pages: Page[]; answers: data.Answer[]; description: string } {
  const common = data.common(read("common.json"), "common");
  const home = data.home(read("home.json"), "home");
  const rounds = list(data.round)(read("rounds.json"), "rounds");
  const answers = list(data.answer)(read("answers.json"), "answers");
  const explore = data.explore(read("explore.json"), "explore");
  const monitor = data.monitor(read("monitor.json"), "monitor");
  const view = data.dataView(read("data.json"), "data");
  const fixes = list(data.fix)(read("fixes.json"), "fixes");
  const replies = list(data.reply)(read("replies.json"), "replies");
  const first = rounds[0];
  if (!first) throw new Error("There are no rounds");

  const pages = [
    live("/", "FixReferee", "home", Home, { home, round: first, common }),
    ...rounds.map((round) =>
      live(round.id === 1 ? "/play/" : `/play/${round.id}/`, `Round ${round.id}`, "round", RoundPage, {
        round,
        common,
      }),
    ),
    live("/play/score/", "Your score", "score", Score, { common }),
    live("/fixes/", "Every fix", "explore", Explore, { explore }),
    live("/monitor/", "Monthly checks", "monitor", Monitor, { monitor }),
    ...(DATA_PAGE ? [still("/monitor/data/", "Data", <DataPage view={view} />)] : []),
    ...fixes.map((fix) =>
      still(`/fixes/${fix.slug}/`, `${fix.change} by ${fix.model}`, <FixPage fix={fix} common={common} />),
    ),
    ...replies.map((reply) =>
      still(`/play/reply-${reply.id}/`, `Full reply, round ${reply.id}`, <ReplyPage reply={reply} />),
    ),
    still("/404.html", "Not found", <NotFound />),
  ];
  return { pages, answers, description: home.score };
}

function live<P extends object>(path: string, title: string, script: string, Page: ComponentType<P>, props: P): Page {
  const html = renderToString(
    <StrictMode>
      <Page {...props} />
    </StrictMode>,
  );
  return { path, title, script, props: JSON.stringify(props), html };
}

function still(path: string, title: string, page: React.ReactElement): Page {
  return { path, title, script: null, props: null, html: renderToString(page) };
}
