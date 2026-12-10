# On-demand PR cluster tests

Every PR first gets a lightweight changed-file check. Cluster tests are required
only when a changed file matches `clusterTestRequired` in `cluster-test.yml`.
That filter exactly matches the former PR-trigger paths (also retained under the
push trigger). If no matching files changed, `Cluster Test Gate` succeeds without
an installer build or cluster test, even if the start label is present. A failed
or missing path-check result blocks merging rather than assuming tests are optional.

For relevant changes, ordinary PR cluster tests start only when the
`run-cluster-tests` label is added. A request runs every existing profile listed in the repository variable
`CLUSTER_TEST_TARGET_TYPES`. Installer builds remain conditional on installer
changes. Installation and Testkube steps are unchanged.

Opening, reopening, or pushing commits to an ordinary PR with relevant changes
runs change detection and a pending `Cluster Test Gate` status without starting
cluster tests or installer builds. Pending blocks merging like a failure, but
shows that tests were not requested rather than that they failed.
Add the label when the PR is ready to test. After a requested run, the label is
removed automatically, so adding it again requests the next run. A new commit
requires a new explicit test request.
PRs authored by `renovate[bot]` with `run-cluster-tests` already present also
start required tests automatically when opened, reopened, or updated (including
rebases), and keep the label after the run. Irrelevant changes still skip cluster tests.
This uses the PR author, not the event actor, so a maintainer-triggered rebase of
a Renovate PR is covered. Renovate PRs without the label remain manual. The future
Renovate configuration decides which updates receive the label (for example,
patch automerge PRs); this workflow does not infer update types or enable automerge.
Unrelated labels neither satisfy the gate nor cancel running tests.
The `Cluster Test Decision` job reports `Cluster Test Gate` as a commit status on
the PR head: `success`, `pending` (required tests not requested), or `failure`.
The gate requires successful change detection, installer build job, and cluster
matrix when tests are required. Missing configuration, an empty matrix,
cancellation, failure, or skipped required tests cannot satisfy it; the job
itself fails only when the status is `failure`. A workflow_dispatch run is for diagnostics and does not
satisfy the PR gate; use the label for required PR validation.
The label is only removed while the PR head still matches the run's revision, so
a request for a newer commit is not consumed by a finishing older run.

Fork PRs get a read-only token and cannot report commit statuses. There the job
itself is named `Cluster Test Gate` and passes only on `success`: changes without
cluster-test-relevant files can merge, all others stay blocked (no `pending`).

## One-time repository setup

1. Merge the workflow PR. Create a repository label named `run-cluster-tests`
   if it does not already exist (the label itself is repository metadata).
2. On a PR containing the new workflow, add the label and confirm a successful
   cluster run and a successful `Cluster Test Gate` check.
3. Open **Settings → Rules → Rulesets → protect-main → Edit**.
4. Enable **Require status checks to pass** and add the exact check name
   **Cluster Test Gate** (a commit status, not the `Cluster Test Decision` job).
   Select **GitHub Actions** as the expected source if offered. Keep the ruleset **Active**, targeting the default branch.
5. Keep the bypass list empty if tests must be mandatory even for administrators.
   The independent review ruleset may retain its admin review bypass.
6. For validation against the latest base branch, enable **Require branches to be
   up to date before merging**. Updating an ordinary PR then requires another
   manual test request; labeled Renovate PRs retest automatically. Leaving this disabled saves runs but permits a tested PR to merge
   after the base branch has changed.

Do not require the individual dynamic matrix jobs instead of the gate: GitHub
can accept skipped jobs as successful required checks. Do not configure a required
workflow rule for this gate; configure the named status check.

The existing `protect-main` ruleset targets only the default branch. To protect
maintenance branches too, add those targets explicitly. Apply equivalent ruleset
and label setup independently in kubriX-prime after the workflow sync arrives.
This workflow does not implement merge-queue (`merge_group`) testing.

## Verification

With Python and PyYAML installed:

```sh
python .github/tests/cluster-test-gate.py
git diff --check
```

The regression tests verify path-list parity, the request policy, irrelevant-change
handling, and the gate's actual shell for all combinations of
successful, failed, cancelled, skipped, and missing dependency results.
Live acceptance: confirm an unrequested PR is blocked with a pending status, a
requested successful matrix releases the gate and removes the label, and a
subsequent commit blocks it without starting cluster tests. Also confirm unrelated labels cannot release or cancel the gate.

Also verify a documentation-only PR passes the gate without a label or cluster run.


## Automerging upstream sync PRs in prime

In kubriX-prime, upstream sync PRs authored by `kubrix-ci-sync[bot]` on
`sync-upstream-pr-*` branches also retest automatically on opening, reopening,
and new commits when all three labels `upstream-sync`, `automerge`, and
`run-cluster-tests` are present. Relevant-file filtering and the required gate
still apply. Other sync PRs and backports remain manual.

The prime sync workflow enables GitHub auto-merge for upstream PRs carrying
`automerge`, using its existing sync App token. In prime, enable Allow auto-merge,
require Cluster Test Gate, and grant the sync App a PR-only bypass exclusively
in the review ruleset. Do not grant it a bypass of the required-check ruleset.
Merge and sync this shared workflow change before enabling the prime sync change.

This does not automatically update stale sync branches. With strict up-to-date
checks, use Update branch when needed; that commit automatically requests new
cluster tests for these opted-in sync PRs. Auto-merge remains subject to GitHub's
repository rules and App permissions. Existing sync PRs are not retroactively
modified unless their sync workflow is rerun successfully.
