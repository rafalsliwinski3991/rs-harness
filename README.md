# rs-harness

Reusable commands, skills, and agents for Claude Code, OpenCode, GitHub Copilot,
and Antigravity. The harness supports brainstorming, planning, implementation,
review, feedback, and pull-request workflows.

## Install in a project

1. Clone this repository and compare the files below with the target project.
   Merge files deliberately; do not overwrite existing project instructions,
   agent settings, commands, skills, or scripts.
2. Copy the desired harness files:
   - Claude Code: `.claude/commands/`, `.claude/agents/`, `.claude/skills/`.
   - OpenCode: `.opencode/command/`, `.opencode/agent/`,
     `.opencode/agents/`, `.opencode/skills/`, and `.claude/skills/`.
   - Copilot: `.github/prompts/`, `.github/agents/`, `.github/skills/`,
     `.claude/skills/`, and `.github/copilot/settings.json`. Merge settings
     instead of replacing existing settings. Copilot CLI command skills read
     the matching files in `.github/prompts/`.
   - Antigravity: `.agents/skills/` and `.claude/skills/`.
   `rs-implement-plan` and `rs-implement-from-brainstorm-in-loop` write PR bodies with the
   `pr-description` skill and stop without it, so copy that skill with either command.
3. Preserve the symlinks in `.opencode/skills/` and `.agents/skills/`; their
   targets are relative to the project root. Copy `scripts/log_metrics.py` and
   `docs/harness_logs/TEMPLATE.md` for workflows that write run logs.
   Copy `scripts/check_conventions.py` to check test sections and constant
   placement, then run `python3 scripts/check_conventions.py --write-baseline`
   once to record the project's current offenders.
4. Keep the target project's own `CLAUDE.md` and `AGENTS.md`. The workflows
   rely on its instructions for validation commands, naming, and generated
   files. Ignore generated run logs and local agent settings in the target.
5. Configure the integrations used by your workflows. Some commands need the
   `gh` CLI and its `stack` extension, Context7, Asana, or Aikido. Missing
   integrations are not installed or authenticated by this repository.

Copilot CLI also discovers `.claude/skills/`. Trust the project and reload the
session after installation. `/e2e` is user-invoked and follows the target
project's Playwright setup; `swarm` needs its QuickJS PTC runtime and is disabled
for Copilot CLI.

See [the harness guide](docs/harness/harness-guide.md) for workflow entry points,
the maintenance commands, and evaluation setup.

## Develop

Python 3 and `uvx` are needed for the checks:

```sh
make sync-copilot link-skills inventory
make test
make lint
```

`sync-copilot` rebuilds `.github/skills/`; edit shared skills under
`.claude/skills/` and Copilot commands under `.github/prompts/`. `link-skills`
creates relative links without replacing real skill directories.

## License

MIT. The `writing-for-people` skill includes the upstream Humanizer license. The `pr-description`
skill adapts the `pr` skill from mattpocock/skills, which credits `show-me` from humanlayer/skills;
both MIT licenses are in its folder.
