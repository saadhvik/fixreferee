# 1. How the pull request check is built

**Decision.** Two workflows. One runs on the pull request and does nothing but signal. The other starts
from the main branch when the first ends, reads the proposed query as text, judges it and comments.

**Why.** With the plain `pull_request` event, the pull request supplies the workflow file, so it could
replace the referee with one that always says APPROVE. The `workflow_run` event always runs the main
branch's workflow, action and referee. A pull request could stop the first workflow from starting, but
then there is no verdict and no passing check.

**What I tried first.** The first version used `pull_request_target`. GitHub blocks that event on public
repositories by default. I left that protection on and followed GitHub's advice to split the work.

- The query is fetched through GitHub's API as text, for one exact commit.
- It runs in a container with no network, no token, a read-only disk and limits on time and memory.
- The job that judges can only read the repository, and the judging step has no token at all. A separate
  job, which never sees the query, writes the comment and the check.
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
