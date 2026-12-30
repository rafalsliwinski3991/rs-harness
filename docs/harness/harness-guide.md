# Harness guide

## Workflows

Run a workflow by its `/rs-...` name. The exact invocation interface depends
on the agent client. Claude commands live in `.claude/commands/`; OpenCode
ports are in `.opencode/command/`; Copilot VS Code prompts are in
`.github/prompts/`, with CLI skills pointing to those files; Antigravity uses
`.agents/skills/rs-*/`.

| Workflow | Purpose |
|---|---|
| `rs-brainstorming` | Challenge an idea and reach an approved design |
| `rs-plan-from-brainstorm` | Turn a brainstorm into a plan |
| `rs-plan-from-gh-issues`, `rs-plan-from-asana` | Plan from issue trackers |
| `rs-improve-plan` | Audit and revise a plan |
| `rs-implement-plan` | Implement an approved plan and optionally open PRs |
| `rs-implement-from-brainstorm-in-loop` | Implement against an agreed definition of done |
| `rs-prototype-from-brainstorm-in-loop` | Build a throwaway prototype to answer a question |
| `rs-code-review`, `rs-address-feedback` | Review PRs and address review threads |
| `rs-interactive-code-review` | Review a PR or stack as a conversation, posting comments at the end |
| `rs-gh-stack-merge` | Merge an explicitly approved PR stack |
| `rs-explain-plan`, `rs-guidebook` | Produce local explanatory pages |
| `rs-improve-codebase` | Find architecture or structure improvements |
| `rs-e2e` | Write, regenerate, or run a Playwright end-to-end test from an approved spec |

These workflows perform network operations, may spend model credits, and may
create commits or PRs. Read each workflow's prerequisites and approval gates
before running it. Model identifiers, extensions, and MCP servers depend on the
client and account; configure them for your environment.

## User-invocable agents

Copilot and OpenCode also ship agents you pick by hand in the chat's agent
menu; no workflow calls them, and Claude Code has no counterpart.

| Agent | Harnesses | Purpose |
|---|---|---|
| `rs-plan-auditor` | Copilot (`.github/agents/`), OpenCode (`.opencode/agent/`) | Read-only: check a plan in `docs/plans/` against the live code and explain its findings |
| `rs-plan-explainer` | Copilot (`.github/agents/`) | Read-only: explain a plan's scope, tasks, and branch boundaries |

In Claude Code, use `rs-improve-plan` and `rs-explain-plan` for the same jobs.

## Shared skills

`.claude/skills/` is canonical. `make sync-copilot` regenerates
`.github/skills/` and the Copilot CLI command entries. `make link-skills`
creates relative links in OpenCode and Antigravity without replacing their
client-specific skill directories. The links exist only in this repository: the
installer writes each agent its own copy. `make inventory` checks that command ports
and shared skills exist, not whether their bodies have equivalent meaning.
It also runs `scripts/harness_integrity/plan_contract.py`, which fails when
a port of `rs-plan-from-brainstorm`, `rs-improve-plan`, or `rs-implement-plan`
drops a phrase the plan format depends on (`Repo state planned against:`,
`+ uncommitted changes`, `Plan has no usable base SHA`, `Ruling:`).

## Installing and releasing

`scripts/install.py <target>` installs or updates the harness in a project,
asking in a terminal for the coding agents and the docs directory;
the README describes what it writes, refuses and warns about. Releases are git
tags `vX.Y.Z`: the installer records `git describe --tags` of this checkout,
so an install between tags reads like `v1.0.0-3-ga69eeee`. Pre-prefix names the
installer warns about live in `LEGACY_PATHS` in the script.

## Artifacts

Workflows write brainstorms to `docs/brainstorming/`, plans to `docs/plans/`,
and run logs under `docs/harness_logs/`. A project installed with
`scripts/install.py <target> --docs-dir <dir>` gets them under `<dir>/` instead:
the installer rewrites `docs/brainstorming/`, `docs/plans/` and
`docs/harness_logs/` in the files it copies, so always spell these paths out in
full in a workflow. The template moves with them. Preserve `docs/harness_logs/TEMPLATE.md`
and ignore generated artifacts if the target project does not track them.
`scripts/log_metrics.py` adds usage metrics when the client exposes them.

## Maintaining ports

Run `make sync-copilot link-skills inventory`, `make test`, and `make lint`
after changing the harness. `sync-copilot` replaces `.github/skills/`; edit
shared skills in `.claude/skills/` and command workflows in their respective
ports. The manual audit workflow can compare the ports, but requires a
configured Claude credential.
