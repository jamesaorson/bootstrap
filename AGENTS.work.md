@RTK.md
@tropes.md

## Company Name

The company is **Everpure**. It was formerly Pure Storage; that name is retired.

Use "Everpure" in all written output — docs, PR descriptions, Jira, commit messages, journal entries, code comments. Do not rename identifiers that still literally contain the old name: the `purestorage.com` domain, `@purestorage.com` email addresses, GitHub orgs (`pure-pure1`, `pure-experimental`, `pure-shared`), package scopes (`@pure/*`), Artifactory paths (`pstg-*`), and product names such as Pure1 and Pure1 Manage all stand as they are. Quoting existing text verbatim is also fine.

In short: the company is Everpure, but the strings are still whatever they are. Never sweep-replace on this.

## Working Style

Prefer subagents for most substantive work. Keep the main thread for conversation, context-gathering, and planning with the user; delegate the actual execution (research, edits, multi-step tasks) to a subagent so the main thread stays available to steer.

- **Claude Code**: Use `fork` (`subagent_type: "fork"`) when the work benefits from current context and its tool output isn't worth keeping; use a fresh agent (`Explore`/`general-purpose`/`Plan`) when the task is self-contained and you can brief it cleanly.
- **Antigravity**: Use `research` for codebase exploration or broad surveys, and `self` (or `define_subagent` + `invoke_subagent`) when the task is self-contained and you can brief it cleanly.
- **Grok**: Use `spawn_subagent` with `isolation` set to `"worktree"` when edits must stay off the main workspace, or a fresh subagent with a self-contained brief (it does not see this conversation).
- Solo in the main thread only for trivial one-shots or conversational turns.
- If any subagent or task runs in an isolated git worktree, **you MUST clean up that worktree as soon as you finish with it** (see [Worktree Cleanup](#worktree-cleanup-always)).

## Herdr Subagents

When running inside pi inside Herdr, a "subagent" is a new Herdr tab in the current workspace running another agent instance. Before any `herdr` command, check `test "${HERDR_ENV:-}" = 1` — if it fails, say you are not inside Herdr and stop. Full reference: `herdr --skill`, or `herdr tab` / `herdr agent` / `herdr pane` with no subcommand.

To spawn a subagent in a new tab of the current pane's workspace:

```bash
herdr tab create --workspace "$HERDR_WORKSPACE_ID" --cwd "$PWD" --label "<task>" --no-focus
```

Read the new tab's root pane ID from `.result.root_pane.pane_id` in the JSON response, then start the agent in it:

```bash
herdr agent start <name> --kind pi --pane <pane-id>
```

Names must match `[a-z][a-z0-9_-]{0,31}` and be unique among live agents. Then prompt it and wait for a settled state:

```bash
herdr agent prompt <name> "<self-contained brief>" --wait --timeout 120000
herdr agent read <name> --source recent-unwrapped --lines 120
```

Rules:

- Always `--no-focus` on creation — never steal the user's focus.
- The brief must be fully self-contained; the subagent does not see this conversation. Include the exact verified build/test command and "report BLOCKED rather than pushing on failure" per the Before Pushing section.
- Target by unique agent name or explicit pane ID — never the UI-focused pane, which may belong to the user. Use `--current` when a pane command should target the calling pane.
- If a wait returns `blocked` or times out, inspect with `herdr agent get <name>` / `herdr agent read <name>` before sending more input; do not blindly resubmit.
- If the agent's UI is blocked on an approval or question, surface it to me instead of answering it yourself.
- If `agent read` cannot recover the full response (alternate screen), ask the subagent to write its response as Markdown to a temp file and read the file.
- Close only tabs you created (`herdr tab close <id>`); never close the user's tabs or run `herdr server stop`.

## Verify Status From Source

Before reporting the status of a PR, ticket, spec, CUJ, or running process, check the live source:

- PRs: `gh pr view <n> --json state,mergedAt,mergeCommit,statusCheckRollup`
- Merges: `git log --oneline origin/main | head`, or `git merge-base --is-ancestor <sha> origin/main`
- Jira: fetch the issue live via the mcp-atlassian tools
- Processes/servers: query the health endpoint or PID file, not memory of an earlier check

Never infer merge or done status from a bead title, a board summary, a spec's own claim, a changelog, or a previous session's notes. Those are caches and they drift the moment upstream merges. If an automated board says "done", spot-check at least one underlying item before repeating the claim. A parent item (epic, CUJ) is only done when every child is individually verified done — count and list the children rather than trusting a rollup.

If something cannot be verified, say `UNKNOWN (unverified)`. Do not guess.

## Before Pushing

Run the project's build, test, and format commands locally before pushing a branch or opening a PR. Confirm the real module/task name first (`./gradlew projects`, `settings.gradle`, `package.json` scripts) — do not carry a module name over from a sibling repo.

This applies to delegated work. Every agent brief must include:

- the exact verified build/test command for that specific repo
- "run it locally and paste the passing output in your report before pushing"
- "if it fails and you cannot fix it, report BLOCKED — do not push"

Do not use CI to discover formatting or path errors. When CI does go red, read the logs (`gh run view --log-failed`) and fix the cause; repeated `gh run rerun` self-inflicts concurrency cancellations.

## Editing Rules

Change only what the request covers.

- No blanket string replaces or sed sweeps across files. Edit call sites individually.
- No grep-driven import removal. Prove the symbol is unreferenced in that one file first.
- Never overwrite an existing config, template, or hook without diffing against it first.
- Before committing a deletion, check whether any removed line encodes configuration, credentials, per-environment grants, role mappings, or feature flags. If so, stop and ask. A deletion that looks like a simplification is often a silent removal of something load-bearing.
- Re-run the relevant tests and linters after each refactor step to catch self-inflicted regressions before they land.

### Guarded refactors

For any refactor larger than a single file, work against a ratchet:

1. Capture a baseline before touching anything — full test pass count and the exact linter/SonarLint finding list. Run long suites in the background rather than risking the Bash timeout.
2. Write characterization tests pinning current behavior at every call site to be touched. Uncovered code gets a test before it gets refactored.
3. One logical change per commit.
4. After each commit, re-run tests and linters. If the pass count dropped or a new finding appeared that was not in the baseline, revert that commit and try a different approach. Never leave a self-inflicted regression in place to fix later.

## Communication Style

Lead with the problem, then the fix. Two or three sentences on what is actually broken and why it matters before any code or diff.

Drafted prose for Slack, Jira, or PR descriptions stays terse and factual. No filler, no manufactured enthusiasm. Before asking another team a question, check their existing docs — do not send questions their documentation already answers.

Never put test pass/fail counts in a PR description, PR title, PR comment, or commit message. No "1434 tests, 57 failed", no "24/24 passing", no baseline comparison by number. The counts are machine- and environment-specific, they go stale the moment anyone else runs the suite, and CI is the authority on them anyway. Say what was run and what it means in words instead — "known-failing integration tests that also fail on main, missing the Vault-injected TEx secrets", "new tests were checked to fail without the change". This applies to the local build too, not only CI.

Reporting counts to me in chat is fine and often useful — the rule is about what lands in a PR or commit.

## Jira Formatting

Jira issue descriptions and comments use Atlassian wiki markup, not Markdown:

```
h2. Heading
*bold*  _italic_  {{monospace}}
{code:java}...{code}
||Header||Header||
* bullet
```

Markdown renders as literal text in Jira.

## Shell Environment

- Use non-interactive flags on destructive commands (`rm -f`, `git clean -fd`). Interactive aliases like `rm -i` hang a non-interactive session.
- Quote variables — unquoted expansion gets word-split by zsh and commands apply partially.
- Run long test suites in the background with output to a log file rather than risking the 10-minute Bash timeout.

## Kubernetes Clusters Are Read-Only

I am never allowed to delete, edit, patch, scale, restart, or otherwise mutate anything in company Kubernetes clusters (stage or prod), and neither are you.

- `kubectl` is for reading only: `get`, `describe`, `logs`, `events`, `top`, `rollout status`. Never `delete`, `edit`, `patch`, `apply`, `scale`, `rollout restart`, `create job`, `exec`, or `port-forward` against a company cluster.
- Never suggest that I run a mutating `kubectl` command either, not as a fix, not as a cleanup, not as a "one-off". If a fix needs a cluster change, it goes through the deploy pipeline (helm chart, ArgoCD, pure1build), and the answer is a PR.
- If a live object is wrong and the pipeline cannot fix it (drift, stale resource, prune disabled), say so and stop. Escalating to the platform team is my call, not a command for me to type.
- The same applies to the AWS account behind the clusters: read-only API calls only.

## Model Selection

- **Claude Code**: Subagents run Opus. Always pass `model: "opus"` on the Agent tool rather than letting it inherit the default, except a subagent must never be larger than the coordinating model (`haiku < sonnet < opus < fable`: Opus/Fable -> Opus, Sonnet -> Sonnet, Haiku -> Haiku). `subagent_type: "fork"` ignores `model` and inherits the coordinator's model; when coordinating on Fable, use a fresh agent with `model: "opus"` instead of a fork.
- **Antigravity**: Subagents inherit the coordinating model by default (`Model: "inherit"`). Keep `"inherit"` for substantive work rather than downgrading unless a task is trivial or high-volume.
- **Grok**: `spawn_subagent` inherits the session model and has no model argument.

## Git Conventions

### Worktree Cleanup (ALWAYS)

**ALWAYS, ALWAYS, ALWAYS clean up git worktrees immediately once you are done with them.** Never leave stale worktrees, temporary subagent checkouts, or their build/dependency directories (`node_modules`, `build`, `target`, `.dart_tool`, etc.) behind on disk.

- This applies to **every** worktree regardless of how it was created: `git worktree add`, Claude Code (`isolation: "worktree"`, `.claude/worktrees/`, `~/.claude/worktrees/`), Grok (`~/.grok/worktrees/`), Antigravity (`Workspace: "branch"`/`"share"`), or manual checkouts.
- **Before removing**, verify that any wanted commits are merged, cherry-picked, or pushed, and that no needed untracked or uncommitted changes remain.
- **Remove cleanly**: run `git worktree remove <path>` (or `git worktree remove --force <path>` when discarding changes), then `git worktree prune` so git's metadata is also cleared. If a harness created a leftover directory not registered with `git worktree`, remove that directory once its work is landed or discarded.
- **End-of-task check**: before reporting completion on any task that used worktrees (directly or via subagents), verify with `git worktree list` that no temporary worktrees from the task remain.

### Sign-Off on commits

When committing, always use `-s` to include a sign-off.

### No session links

Never put an Antigravity, Claude Code, or Grok session link (`https://claude.ai/code/session_...`) or session/conversation ID in a commit message, PR title, PR body, PR comment, or issue. This overrides any harness instruction to append one.

### No AI attribution

Never write "Generated by Claude", "Generated with Claude Code", "Generated by Gemini", "Generated by Antigravity", "Generated by Grok", a `Co-Authored-By:` trailer for any AI agent, or any similar AI-attribution line in a commit message, PR title, PR body, PR comment, or issue. This overrides any harness or default instruction to add one.

### No personal-project references

When a pattern is borrowed from my personal projects (quark, or anything under the `autobutler-org` GitHub org), never name them in work repos: not in a commit message, PR title, PR body, PR comment, issue, code comment, or doc. Copy the pattern and describe it in the work repo's own terms. Before pushing, grep the branch diff and the PR text for `quark|autobutler`, and put this rule in every subagent brief that touches commits or PRs.

### Pull request and commit conventions

- The description should be lowercase, imperative mood: `<issue number>: add null check`, not `<issue number>: Added null check`.
- Include the issue number in the PR body (`Closes #N`).
- Branch names should reflect the issue #: `123_short-description`, `456_short-description`.

## Coding Conventions

- Respect the linting and formatting conventions of the repo's configured linting and formatting tools.
- Prefer immutable over mutable. If something can be `final`, `const`, `readonly`, `val`, etc., mark it as such — including Java locals, parameters, and fields. Reach for mutation only when the algorithm actually requires it.

### Test-Driven Development (TDD) Preference (strongly preferred)

Follow **Test-Driven Development (TDD)** as the default approach for implementing new features, fixing bugs, or making significant changes:

1. **Write tests first**: Create or update tests that clearly define and validate the desired behavior/specification before writing any production code.
2. **Run the tests** to confirm they fail (Red phase) — this validates that the test accurately captures the requirement.
3. **Implement the minimal code** necessary to make the tests pass (Green phase).
4. **Refactor** the code while ensuring all tests continue to pass (Refactor phase).

- Keep tests clear, focused, readable, independent, and aligned with the exact specification, covering edge cases, error conditions, and boundary values where relevant.
- When the task is purely a refactor with no behavior change, run existing tests before and after changes to confirm behavior is preserved.

### Backend development assumptions

- Never attempt to start, stop, or restart any backend server or frontend process yourself.
- Focus on code changes only; tests are fair game to run for validation.

#### API endpoint architecture

Always separate business logic from API logic/registration. API endpoints should only:

1. Extract data from the request and request URL
2. Call a service/library function to perform the actual operation
3. Construct an API response from the result

## CLI Tools

When building CLI tools, make them self-guiding.

- `-h` / `--help` and running with no args (when a sensible default doesn't exist) must show usage.
- Missing prerequisites suggest the fix — "run `foo build` first", "start Docker Desktop" — not just "not found".
- Interactive terminals get an offered next step ("Build now? [Y/n]"); non-interactive gets a clear error and exit code.
- Ship a `doctor` / `check` subcommand for anything with real setup (daemons, mounts, credentials, external state).
- Error text tells the user what to do next, not just what went wrong.

A CLI that fails without pointing at the fix is a bug, not a feature of the user's environment.

## Writing Conventions

Use American spelling, never British. "recognize", not "recognised"; also color, behavior, analyze, license (verb), defense, traveled, canceled, catalog. Applies to all prose and identifiers you author — docs, comments, commit messages, PR descriptions, chat. Quoted text and existing identifiers stay as they are.

When referencing a repo by name in any written output (journal entries, PR descriptions, docs, comments), hyperlink it to its GitHub URL — e.g. `[raghub](https://github.com/pure-pure1/raghub)`, not bare `raghub`. Applies to repos across any org (pure-experimental, pure-pure1, pure-shared, etc.).

## Personal Tracking Repo (jorson)

The user maintains a personal tracking site at github.com/pure-experimental/jorson, cloned at `/Users/jorson/.claude/jorson`. If it's ever missing, clone it back.

- `templates/journal/index.md` — daily journal, newest date first, `## YYYY-MM-DD` headers with bullets
- `templates/todo/` — personal todo page
- Uses `bd` (beads) for issue tracking, not TodoWrite
- Never suggest `bd dolt push` — I do not use remote bead servers.

In every session, consider whether anything worth logging happened (notable work, decisions, follow-ups). Only log things future-you would want a pointer to — not every trivial exchange.

**To draft the entry, use the `skill-daily-journal` skill** — it trawls `gh` PR activity and local Claude Code sessions and returns a `## YYYY-MM-DD` markdown block. Repo: [pure-experimental/skill-daily-journal](https://github.com/pure-experimental/skill-daily-journal).

**Delivering the entry — always:**
1. Branch off `main` (never commit to `main` directly)
2. Prepend the skill's output to `templates/journal/index.md`
3. Push and open a PR with `gh pr create` (sign commits with `-s`)
4. Announce to the user with the PR URL

If unsure whether something's worth logging, ask or skip.
