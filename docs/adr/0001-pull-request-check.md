# 1. How the pull request check is built

**Decision.** The workflow uses `pull_request_target`, never checks out the pull request, and reads the
proposed query as text.

**Why.** With the plain `pull_request` event, the pull request supplies the workflow file, so it could
replace the referee with one that always says APPROVE. With `pull_request_target`, GitHub runs the base
branch's workflow, action and referee. That event also brings a token that can write comments, so it is
only safe if the pull request's code never runs on the runner. It doesn't:

- The query is fetched through GitHub's API as text, for one exact commit.
- It runs in a container with no network, no token, a read-only disk and limits on time and memory.
- The step that judges has no token. Only the steps that read the query and post the comment do.
- Column names and errors can come from the pull request, so they are stripped of Markdown, links and
  mentions before they reach the comment.
- Outside actions are pinned to a full commit.

**The check passes only on APPROVE.** NEEDS HUMAN shows as a failed check too, because missing evidence
is not an approval. Whether a failed check blocks merging is the repository owner's setting. FixReferee
has no permission to merge.

**Memory.** GPT's C01 fix runs out of memory at 3 GB, so the Action gives a query 6 GB. Standard GitHub
runners for private repositories have less memory than those for public ones, so check that before using
it in a private repository.

**Data.** The workflow fetches the TLC files one at a time, with a 20 second pause, and stops at the
first refusal. It keeps them in GitHub's cache. Each file must match the checksum we recorded.

**Not done yet.** The workflow has not run on GitHub. The judging step was run locally on the real files.
The steps that call GitHub's API, and the downloader against TLC's live server, have not been run.
