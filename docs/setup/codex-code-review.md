# Codex code review and merge policy

## Repository inspection

The repository currently has one GitHub Actions workflow, `.github/workflows/ci.yml`. It runs backend Pytest and the Angular production build and unit tests. The workflow is CI; it does not invoke Codex. No repository file can establish whether Codex's GitHub integration, automatic review, personal review preference, or branch protection is enabled. Those controls must be checked in Codex and GitHub settings; do not infer that they are active from the Actions workflow.

## Option A — Automatic review on pull requests

Codex automatic review requires the GitHub repository to be connected to Codex and access to Codex review settings.

1. Connect this GitHub repository from Codex settings.
2. In Codex settings, choose `pirathee587/ai-red-team-lab` and turn on **Automatic review** under **Review code**.
3. Set the repository's review policy to **All PRs** to cover every pull request, or **Follow personal preferences** when each author is expected to enable their own automatic reviews.
4. In **Personal preferences**, enable **Automatic review** and set **Review trigger** to cover both newly opened pull requests and new commits pushed to an open pull request. Use the current settings UI to confirm the available event labels and save the selection.
5. Open a test pull request and push a follow-up commit. Verify that a Codex review appears for both events before relying on the setup.

Repository policy and personal preferences interact. A repository set to follow personal preferences depends on those preferences for the relevant author; a repository-wide policy such as **All PRs** applies across the repository. Check both settings when a review does not run. Organization controls, repository connection, permissions, plan availability, and review-trigger settings can also affect whether a review runs.

Codex's GitHub guide describes the setup, repository policy, personal automatic-review preference, trigger selection, and troubleshooting. See [Review GitHub pull requests with Codex](https://learn.chatgpt.com/docs/third-party/github).

## Option B — Manual review with a PR comment

After pushing the branch and opening or updating its pull request:

1. Open the PR's **Conversation** tab on GitHub.
2. Add a comment containing exactly:

   ```text
   @codex review
   ```

3. Wait for Codex to react and post a GitHub review. A pushed commit alone is not proof that a review was requested or completed.
4. Read the review and inline comments against the latest diff. Open the PR in Codex Code Review if you need the review summary, changed files, comments, or checks together.
5. If Codex does not react or post a review, confirm the repository is connected, repository review is enabled, the trigger is exact, and relevant repository/personal preferences match the PR event. Retry only after checking those settings.

Treat a review as **Completed** only when GitHub or Codex shows the posted review/task as completed. A missing comment is not a clean review. General GitHub Code Review focuses on high-priority findings; reviewers must still inspect the complete change and tests. See the [Codex GitHub review guide](https://learn.chatgpt.com/docs/third-party/github) and [Code Review guide](https://learn.chatgpt.com/docs/code-review).

## Option C — GitHub Actions checks

GitHub Actions provide repeatable mechanical checks. They are not equivalent to Codex AI review and do not replace human review.

The project CI workflow runs:

- Backend Pytest, including tests added under `backend/tests/security/` as security regression tests are implemented.
- Python linting with Ruff and static type checking with mypy.
- Python dependency vulnerability checks with `pip-audit`.
- Angular unit tests and a production build.
- npm dependency vulnerability checks with `npm audit`.

Review the workflow result on every PR and fix failed checks before approval. Security regression tests do not exist yet; the full Pytest suite will discover them when added. Add tests alongside each future security boundary and include a safe synthetic regression case. Keep dependency audit results and any accepted exceptions documented and time-bounded.

If the project later adds the optional Codex GitHub Action, treat it as a separate, explicitly configured AI workflow. It requires its own credentials, GitHub permissions, and workflow review. Do not describe its output as enabled until the action is present and a run has completed. The [Codex GitHub Action guide](https://learn.chatgpt.com/docs/github-action) documents that separate integration.

## Option D — Human review

At least one human approval is required before merging. The reviewer checks the latest pushed commit and confirms:

- Bugs and logical errors.
- Security vulnerabilities and unsafe behavior changes.
- SQL injection and parameterized database access.
- Authentication and authorization boundaries.
- Input validation and target allowlisting.
- Sensitive information exposure in code, prompts, logs, evidence, or reports.
- Performance, request limits, and resource use.
- Code duplication and unnecessary complexity.
- Error handling and safe stop behavior.
- Missing unit, integration, and security regression tests.
- Maintainability, documentation, and migration ownership.

Codex findings are suggestions that require human validation. A Codex review or CI pass is not a human approval.

## Option E — Review status and merge policy

Use this checklist for each pull request:

| Gate | Required state |
|---|---|
| CI checks | Pass: backend tests, Ruff, mypy, pip-audit, Angular tests/build, and npm audit. |
| Codex review | Completed when configured and available; otherwise mark not configured or pending. Never claim it ran without a posted review/task or other GitHub/Codex evidence. |
| Critical/high findings | Resolved, or explicitly accepted by the maintainer with a reason, scope, and expiry. |
| Human approval | At least one human reviewer approves the latest revision. |
| Merge | Only after required checks and approval. Do not merge automatically. |

Configure GitHub branch protection or rulesets for `main` to require the CI status checks and human approval. Repository configuration is outside this source tree; verify it in GitHub settings rather than assuming it exists. Keep the PR open if required checks, Codex review, or human approval is still pending.

## Current status

The repository contains GitHub Actions CI, but this checkout does not provide evidence that Codex review is connected or enabled. The Codex repository and personal settings are external to Git, so their status is **unverified** until a maintainer checks the Codex settings and observes a completed review on a PR. Branch protection is likewise not configured by this document.
