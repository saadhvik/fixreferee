# Web app, Phase 1: design

Nothing here is application code. `build.py` draws the pages from `results/` and stops if a quote or SQL line doesn't match the saved AI reply. `measure.py` and `cost.py` write the other numbers used below.

Redraw: `PYTHONPATH=src uv run python design/build.py`, then `design/shoot.sh home 1366 1700`.

## 1. Where the brief and the repository disagree

| The brief says | The repository or AWS says | Proposal |
|---|---|---|
| Load one of three real AI fixes | C02 has four finished fixes, and all four get APPROVE. A visitor would never see a REJECT without editing | Offer today's unfixed query first (a real REJECT), then three AI fixes |
| C02 is one change: a doubled charge | Its files hold two problems. Correcting only the doubled charge still gets REJECT, because some genuine trips paid the old $0.30 (`numbers/tries.json`) | Say both on the page, so a sensible fix isn't rejected without a reason |
| Show stages: queued, running, checking, judging | One waiting request can't report stages. Showing them would be made up | Show real seconds and the list of steps. Tick them, with measured times, when the answer returns |
| Visitors can run SQL | The first brief, ADR 0002, `docs/aws.md` and the site's settings all say visitors can't run anything | Write a new ADR that replaces that rule, and update those places in the same change |
| Interactive pages | `tests/test_site.py` forbids scripts, and the content policy blocks them | Allow scripts from our own domain only. Still no inline scripts |
| No attack may end in APPROVE | One known gap does: the right total with the wrong charge corrected (`docs/limits.md`) | Show it on the page. Test it as a known gap, apart from the attacks |
| The $20.52 story sits below the home round | It is the answer to that round | Keep it closed under "Show the answer without playing" |
| Reserved concurrency | This account allows 10 runs at once in total, so none can be reserved | A lock in DynamoDB allows two visitor runs at a time |
| Up to five example trips | The frozen referee gives counts, not trips | A separate reader finds them after the verdict and can't change it |
| Yellow accent only | The site uses blue bars. Yellow is too faint for text on white | Yellow is a fill behind dark ink. Blue goes |
| Monitor shows monthly checks | AWS has run one real month. Nine earlier months were worked out on my computer | Show both, labelled |
| Private subnets, no permissions | A function in a private network needs permission to create network cards | Grant only that, and deny it to the code itself, as AWS documents |
| 50 runs a day in total | One person can use all 50, because we don't store IP addresses | Accept it. Saved results still open |

Also: the round receipts and example trips aren't in `results/` yet. Phase 2 starts by writing them there with code.

## 2. Visitor journey

1. **0–10 s.** Land on a real fix. Read what changed, what the AI said and the lines that matter.
2. **10–30 s.** Press Approve or Reject. The last line of the receipt fills in.
3. **30–60 s.** See the truth, what dbt said and what FixReferee said. That is the whole idea.
4. **After that.** A hiring manager plays four more rounds. A data engineer goes to Try it live. A data lead reads where FixReferee loses.

## 3. Page map

| Address | Page | Data |
|---|---|---|
| `/` | One round, the 40 fixes, where it loses | saved |
| `/play` | Five rounds and a score | saved |
| `/try` | C02 only | live, or saved when live runs are off |
| `/explore` and `/explore/<fix>` | 57 fixes, one address each | saved |
| `/monitor` | Monthly checks and the 19 changes | saved copy, then live |

Each address is a real file made at build time. A small CloudFront function maps `/play` to it.

**The five rounds:** C01 GPT (bad), C02 DeepSeek (good), C05 Claude (bad), C06 GPT (bad), C07 Qwen (good, FixReferee asked for a person). I chose them because the answers are settled and easy to show. The page says so, and says the score isn't a measurement. C01 GPT ran out of memory in the first labelling and was labelled bad in the second. Its evidence page must say that.

## 4. Components

Receipt, Verdict stamp, SQL pair, Answer table, Fix marks (the 40 dots), Message (every state), Button, Filter row, Page frame. Nine in all. The receipt is the only decorated one.

- Verdicts always carry a word and a mark. NEEDS HUMAN is dashed and plain ink, never green.
- Lowest text contrast in either theme is 6.2 to 1. WCAG AA needs 4.5.
- Only one movement: the receipt's last line prints, in 200 ms. None with reduced motion.
- Approve and Reject look the same, so the page doesn't suggest an answer.

## 5. Data contracts

```ts
type Verdict = "APPROVE" | "REJECT" | "NEEDS_HUMAN";
type Label = "good" | "bad" | "unknown" | "incomplete";
type Reason = { check: string; why: string; trips: number };
type Trip = { file: string; row: number; pickup: string; miles: number;
  charges: { name: string; cents: number }[]; totalCents: number;
  validToday: boolean; validAfter: boolean | null };

type Round = { id: string; change: string; claim: string;
  sql: { before: string | null; after: string | null }[]; trip: Trip };
// A separate file, fetched after the visitor answers, so the page never holds the answer early.
type Answer = { id: string; model: string; label: "good" | "bad"; proof: string;
  dbt: Verdict; referee: Verdict; reasons: Reason[]; validAfter: boolean };

type Fix = { id: string; change: string; model: string; claim: string;
  sqlBefore: string; sqlAfter: string; labels: { v1: string; v2: Label };
  challenged: boolean; verdict: Verdict; reasons: Reason[] };
type Month = { file: string; fetchedAt: string | null; changes: string[];
  verdict: Verdict; trips: number; ranOn: "aws" | "my computer" };

// POST /api/run   { sql: string }   at most 20 KB
type RunResult =
  | { status: "done"; verdict: Verdict; reasons: Reason[]; examples: Trip[];
      tripsSeen: number; tripsInFiles: number; seconds: { query: number; checks: number } }
  | { status: "query_failed"; message: string }
  | { status: "refused"; reason: "off" | "daily_limit" | "busy" | "too_long" | "not_one_select" };
// GET /api/monitor   Month[]   kept by CloudFront for one hour
```

Python writes the saved files from `results/` and checks them against the same shapes. The build stops if a value is missing or differs. Money is in whole cents, so the browser never rounds it.

## 6. Live runs

```
browser → CloudFront → HTTP API → gate → runner
                                   │        └ private network, no way out, holds only 3 public files
                                   └ DynamoDB: switch, daily count, two locks
```

**One waiting request, no queue.** On this computer the query takes about 1.0 s and the checks 1.8 s (`numbers/timing.json`). The HTTP API allows 30 s. Phase 5 measures cold starts on AWS. If the slowest of 20 passes 20 s, I'd revisit this.

**The gate, in order:** size and shape, switch, daily count, lock, run, save. It counts the run before starting it. If it can't read the switch or the count, it refuses.

**The runner, in order:**
1. Empty the work folder and start a new process with no environment variables.
2. DuckDB runs one SELECT. It can read only the data folder. Outside access and extensions are off, and settings are locked.
3. End that process and everything it started.
4. A new process runs the three checks: rows, frozen referee, columns. Any that doesn't finish gives NEEDS HUMAN.
5. Read up to five example trips. Empty the folder again.

**Risks and answers**

| Risk | Answer | Tested in |
|---|---|---|
| SQL reads other files or variables | DuckDB's lock, an empty environment, nothing secret in the container | Phase 4 |
| SQL sends data out | No route out | Phases 4 and 5 |
| SQL changes the checks | Read-only container. The query's process is gone before the checks start | Phase 4 |
| One run reads another's | The folder is emptied before and after | Phase 4 |
| Huge or endless query | Limits on memory, threads, time and output | Phase 4 |
| Someone runs up the bill | 50 a day, two at once, one call every two seconds, off switch | Phase 5 |
| Text in errors runs as code | Plain text only, paths removed, strict content policy | Phases 2 and 4 |
| Someone skips CloudFront | The gate wants a header that only CloudFront adds. The call limit applies either way | Phase 5 |

**What remains.** Both processes run as the same user on one machine. A flaw inside DuckDB itself could let a query tamper with a later visitor's result on that machine. It would find only public data and couldn't reach the real records. Two separate functions would close this, for more moving parts. DuckDB also fixed a path flaw in November 2026. Version 2.0.1, which this project uses, [has the fix](https://github.com/duckdb/duckdb/pull/28746). Phase 4 still tests it.

**We record** the time, verdict and duration. Never SQL or IP addresses.

## 7. Cost each month

| | Now | Added | Total | Your limit |
|---|---|---|---|---|
| Usual: 300 runs | $0.29 | $0.19 | **$0.48** | $3 |
| Worst: every run hits its time limit, and calls arrive at the limit all month | $3.34 | $4.90 | **$8.24** | $10 |

My first design cost $12.34 at worst. Halving the call limit to one every two seconds, and refusing without writing to the database, brought it down. The usual case assumes 10 s a run, which is a guess until Phase 5. Not included: CloudFront traffic beyond its free allowance, which has no cap today. Phase 5 looks at CloudFront's flat plan, which does.

Spent so far: $4.74 on AI replies and about $0.01 on AWS, of $75. Phase 1 cost nothing.

## 8. Left out on purpose

- **A queue and live stages.** Runs are short, and one request is easier to explain.
- **A code editor library.** A plain text box works with keyboards and screen readers, and weighs nothing.
- **A chart library, web fonts, a component kit, a state library.** Nothing here needs them.
- **Other changes in Try it live.** C02 is the smallest. Others would need more data and time.
- **A leaderboard.** It needs accounts or tracking.
- **A deliberately damaged example.** The unfixed query already shows a real REJECT.
