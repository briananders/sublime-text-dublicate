# sublime-text-duplicate agent guide

Sublime Duplicate Text is a VS Code extension with one command, `sublime-duplicate-text.duplicateText`, bound to Cmd+Shift+D on macOS and Ctrl+Shift+D elsewhere. It duplicates each selection, or the whole line for an empty cursor. The GitHub repository name is spelled `sublime-text-dublicate`.

## Repository map

| Path | Responsibility |
| --- | --- |
| `src/extension.ts` | The whole implementation: plan the inserts, then apply them in one edit. |
| `extension.js` | Legacy import path that re-exports `out/extension.js`. Put no logic here. |
| `src/test/` | VS Code host tests. `runTest.ts` starts a temporary profile. |
| `scripts/extension-contract.test.cjs` | Contract tests for the compiled command. |
| `scripts/test-runner.test.cjs` | Tests for profile cleanup, legacy import and VSIX contents. |
| `test/` | Older host tests that `npm test` does not run. |
| `scripts/` | Release tools. Release-policy tests are in `scripts/release-tests/`. |
| `.vscodeignore` | Controls what ships in the VSIX. |

`out/` is compiled output. Never edit it.

## Commands

Use the Node version in `.nvmrc`.

```sh
npm ci
bash scripts/check.sh                     # full quality gate; on Linux prefix with xvfb-run -a
npm run compile
npm run test:unit                         # contract tests; compile first
npm test                                  # compile, runner and contract tests, then a real VS Code host
npm run package                           # build the VSIX
```

`npm test` downloads VS Code and needs a display.

## Invariants

- Plan every insert from the original document, then apply them in one edit so undo takes one step.
- Duplicate a line once even when several cursors are on it. Handle each nonempty selection separately.
- Preserve LF and CRLF line endings.
- Report a rejected or failed edit to the user. Do nothing when there is no active editor.
- `out/extension.js` must keep 100% line, branch and function coverage.

## Versions and releases

- Pushing to `main` starts `publish.yml`, which publishes each new commit to the VS Code Marketplace. Push to `main` only when the user has asked for a release.
- Never edit version numbers by hand. `scripts/version.py` derives them from Git history and `.release.json`; the pre-commit hook stamps and stages `VERSION`, `package.json` and `package-lock.json`. Never change the `.release.json` anchor or delete release tags.
- Hooks live in `.githooks/`. Install them once per clone with `python3 scripts/version.py --install`.
- A change to source code must include updates to both `README.md` and `MEMORY.md`, or `scripts/check-source.py` fails.
- See `DEPLOYMENT.md` for credentials, retries and recovery.

## Pull request review

`.github/workflows/claude-code-review.yml` runs Claude when a pull request is opened or updated. Each review must:

1. Read the pull request diff, using this file for style and conventions.
2. Give feedback on code quality and best practices, potential bugs, performance, security and test coverage.
3. Leave the review as a comment on the pull request itself with `gh pr comment`. A review that exists only in the Actions log is incomplete.

When editing that workflow, keep the `gh pr comment` instruction in `prompt` and `Bash(gh pr comment:*)` in `claude_args`. The action skips the review, and the job still passes, when the workflow file differs from the copy on the default branch. Look for the comment; a green check does not prove a review happened.

## Engineering requirements

The agent MUST read AGENTS.md, README.md, MEMORY.md, DEPLOYMENT.md and the relevant tests before changing code. MEMORY.md is repository memory: it MUST record current architectural decisions, invariants, known limitations, validation commands and unresolved risks with evidence. The agent MUST update README.md and MEMORY.md in the same change whenever behavior, supported inputs, setup, architecture, test commands or release guarantees change. A passing documentation-presence check does not establish semantic accuracy; the agent MUST verify the claims against the code and actual results.

The agent MUST use test-driven development. Before fixing a bug or changing behavior, add or strengthen a test with concrete input and expected output, run it and observe the intended failure, then implement the smallest correct change and refactor with the test still green. Every named function MUST have direct contract tests or be exercised through an identified integration test. Tests MUST cover valid values, invalid types or ranges, empty inputs, boundaries, deterministic output, side effects and failure cleanup when applicable. External process, browser, filesystem and account boundaries MUST have failure tests. Tests MUST assert observable behavior and original-data preservation; tests that only repeat implementation details are insufficient.

The agent MUST NOT weaken assertions, delete failing cases, skip inconvenient tests, regenerate snapshots without inspection, lower coverage thresholds, suppress lint/type errors or bypass release gates to obtain a green result. An intentionally changed business contract requires an explicit new expectation and documented rationale. Unavailable hardware, signing identities, external credentials or other operating systems MUST be reported as unverified, never counted as passing tests. A failure in the release gate MUST prevent publication.

Each function MUST have a descriptive comment immediately above its declaration explaining its responsibility, input/output contract or non-obvious invariant. Functions MUST do one job, use clear domain names, validate untrusted inputs at boundaries and return predictable outputs or explicit errors. Prefer small helpers over long functions, positional tuples, nested conditionals and duplicated policy. Do not introduce ternary expressions, cryptic one-letter names, silent fallback after data corruption, mutable global test state or unbounded allocations. Use existing design tokens and components. Keep domain policy separate from UI, filesystem and process orchestration without inventing abstractions for hypothetical future features.

Refactoring MUST preserve public contracts unless a tested correctness or safety fix intentionally changes them. Destructive operations MUST validate all relevant paths and inputs before side effects, stay within their declared roots and preserve original user data on failure or cancellation. Concurrent work MUST have explicit ownership and cancellation behavior. Resource bounds, numeric overflow and non-finite values MUST be considered before allocation or integer conversion.

The agent MUST run the repository quality gate and every affected downstream check before completion. Publishing MUST run that same gate against the exact source revision and build the artifact from the tested sources. Source history, release identity and artifact version MUST agree; retries MUST NOT overwrite or downgrade a released version. UI changes MUST be validated for fitting size, overflow, wrapping and squeezing at 360, 600, 800, 1024 and 1440 pixels or native points, with snapshots inspected. No test result establishes a guarantee that bugs are impossible.

The required checks are `bash scripts/check.sh` and `npm run package`. The gate runs `scripts/check-source.py`, the Python release-policy suite (`python3 -B -m unittest discover -s scripts/release-tests -v`), `npm audit --audit-level=moderate`, `npm run lint -- --max-warnings=0`, `npm run format:check` and `npm test`.

Agents MUST keep credential values out of Git, including source files, fixtures, documentation, configuration, archives and commit messages. Supply credentials through the publisher’s trusted identity integration or an encrypted secret store. Examples MUST use empty values or clearly named placeholders. When a suspected credential appears in a public revision, report the repository, commit, path, line and credential type privately to the owner. Omit the value from all output. The owner must be able to revoke and replace an exposed credential even if a later commit removed it.
