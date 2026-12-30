// Runs only while building. Checks the results files and returns every page as HTML.
import { StrictMode, type ComponentType } from "react";
import { renderToString } from "react-dom/server";
import * as data from "./data";
import { DataPage } from "./DataPage";
import { Explore } from "./ExplorePage";
import { FixPage } from "./FixPage";
import { Home } from "./HomePage";
import { Impact } from "./ImpactPage";
import { Monitor } from "./MonitorPage";
import { NotFound, ReplyPage } from "./ReplyPage";
import { RoundPage } from "./RoundPage";
import { Score } from "./ScorePage";
import { list } from "./shape";

export type Page = { path: string; title: string; about: string; script: string | null; props: string | null; html: string };
type Read = (name: string) => unknown;

export function build(read: Read): { pages: Page[]; answers: data.Answer[]; site: string } {
  const common = data.common(read("common.json"), "common");
  const home = data.home(read("home.json"), "home");
  const rounds = list(data.round)(read("rounds.json"), "rounds");
  const answers = list(data.answer)(read("answers.json"), "answers");
  const explore = data.explore(read("explore.json"), "explore");
  const monitor = data.monitor(read("monitor.json"), "monitor");
  const view = data.dataView(read("data.json"), "data");
  const impact = data.impact(read("impact.json"), "impact");
  const fixes = list(data.fix)(read("fixes.json"), "fixes");
  const replies = list(data.reply)(read("replies.json"), "replies");
  const first = rounds[0];
  if (!first) throw new Error("There are no rounds");

  const pages = [
    live("/", "FixReferee checks whether an AI’s data pipeline fix can be trusted", home.score, "home", Home, { home, round: first, common }),
    ...rounds.map((round) =>
      live(round.id === 1 ? "/play/" : `/play/${round.id}/`, `Round ${round.id}`, `Would you approve this AI fix? ${round.changed}`, "round", RoundPage, {
        round,
        common,
      }),
    ),
    live("/play/score/", "Your score", "See how many of the five AI fixes you judged correctly, and the answer to each.", "score", Score, { common }),
    live("/fixes/", "Every fix", explore.intro, "explore", Explore, { explore }),
    live("/impact/", "Impact", `${impact.title}. ${impact.intro}`, "impact", Impact, { impact }),
    live("/monitor/", "Monthly checks", `Does today’s query still handle each new month of New York taxi data? ${monitor.title}`, "monitor", Monitor, { monitor }),
    still("/monitor/data/", "Data", view.intro, <DataPage view={view} />),
    ...fixes.map((fix) =>
      still(`/fixes/${fix.slug}/`, `${fix.change} by ${fix.model}`, about(fix), <FixPage fix={fix} common={common} />),
    ),
    ...replies.map((reply) =>
      still(`/play/reply-${reply.id}/`, `Full reply, round ${reply.id}`, `The full AI reply behind round ${reply.id} of the FixReferee game.`, <ReplyPage reply={reply} />),
    ),
    still("/404.html", "Not found", "There’s nothing at this address.", <NotFound />),
  ];
  return { pages, answers, site: common.site };
}

const SAID = { APPROVE: "approved it", REJECT: "rejected it", NEEDS_HUMAN: "sent it to a person" };

function about(fix: data.Fix): string {
  const label = fix.label === "unknown" ? "I couldn’t settle whether it’s right" : `It’s a ${fix.label} fix`;
  const doubt = fix.challenge ? ", though that label can be challenged" : "";
  const said =
    fix.dbt === fix.verdict
      ? `FixReferee and ordinary dbt tests both ${SAID[fix.verdict]}.`
      : `FixReferee ${SAID[fix.verdict]}. Ordinary dbt tests ${SAID[fix.dbt]}.`;
  return `${fix.model}’s fix for: ${fix.title.replaceAll("`", "")}. ${label}${doubt}. ${said}`;
}

function live<P extends object>(path: string, title: string, about: string, script: string, Page: ComponentType<P>, props: P): Page {
  const html = renderToString(
    <StrictMode>
      <Page {...props} />
    </StrictMode>,
  );
  return { path, title, about, script, props: JSON.stringify(props), html };
}

function still(path: string, title: string, about: string, page: React.ReactElement): Page {
  return { path, title, about, script: null, props: null, html: renderToString(page) };
}
