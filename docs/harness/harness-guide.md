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
| `rs-gh-stack-merge` | Merge an explicitly approved PR stack |
| `rs-explain-plan`, `rs-guidebook` | Produce local explanatory pages |
| `rs-improve-codebase` | Find architecture or structure improvements |

These workflows perform network operations, may spend model credits, and may
create commits or PRs. Read each workflow's prerequisites and approval gates
before running it. Model identifiers, extensions, and MCP servers depend on the
client and account; configure them for your environment.

## Shared skills

`.claude/skills/` is canonical. `make sync-copilot` regenerates
`.github/skills/` and the Copilot CLI command entries. `make link-skills`
creates relative links in OpenCode and Antigravity without replacing their
client-specific skill directories. `make inventory` checks that command ports
and shared skills exist, not whether their bodies have equivalent meaning.

`/e2e` is available directly to Claude Code and Copilot CLI. It discovers the
target project's Playwright conventions and asks when setup is unknown.
`swarm` requires the QuickJS PTC `swarm_task` runtime. Both are excluded from
the copied and linked shared-skill ports; CLI disables `swarm` explicitly.

## Artifacts

Workflows write brainstorms to `docs/brainstorming/`, plans to `docs/plans/`,
and run logs under `docs/harness_logs/`. Preserve `docs/harness_logs/TEMPLATE.md`
and ignore generated artifacts if the target project does not track them.
`scripts/log_metrics.py` adds usage metrics when the client exposes them.

## Evaluations

The optional `harness-eval.yml` workflow is manual and fixture-driven. It
runs Claude Code and/or OpenCode against a historical task, judges the result
through OpenRouter, and records history on an `eval-history` branch. It can
incur provider charges and executes agents with broad permissions. Use only
trusted fixtures and repositories, with scoped credentials.

Create a fixture directory under `scripts/harness_eval/fixtures/` in the
repository being evaluated. Use the included `deep_forecaster/task.json` as a
schema example, replacing its commit IDs, plan, brainstorm, reference files,
unit sections, and allowed files with ones from that repository. Those
historical IDs belong to the original project and are not usable in this
repository's history.

For an implementation leg, add `test.sh` and `lint.sh` to the fixture. The
workflow runs them from the candidate workspace before and after the agent;
they must set up their own dependencies and exit nonzero on failure. Plan-only
legs do not need these scripts. Reference commits must be present in the
evaluated repository's Git history. Configure the provider credentials used by
the chosen agent and the judge as Actions secrets, then dispatch the workflow
with the fixture directory as `task`.

The preparer overlays the current harness onto the selected start commit and
does not copy local Claude settings. The original fixture remains as a schema
and benchmark example, not a ready-to-run benchmark for arbitrary projects.
The portable workflow has not been validated against live providers here.

## Maintaining ports

Run `make sync-copilot link-skills inventory`, `make test`, and `make lint`
after changing the harness. `sync-copilot` replaces `.github/skills/`; edit
shared skills in `.claude/skills/` and command workflows in their respective
ports. The manual audit workflow can compare the ports, but requires a
configured Claude credential.
