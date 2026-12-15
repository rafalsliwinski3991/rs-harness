# rs-harness

Reusable commands, skills, and agents for Claude Code, OpenCode, GitHub Copilot,
and Antigravity. The harness supports brainstorming, planning, implementation,
review, feedback, and pull-request workflows.

## Install in a project

1. Commit or stash your work in the target project, then run the installer
   from a checkout of this repository:

   ```sh
   python3 scripts/install.py ../my-project
   python3 scripts/install.py ../my-project --only claude,copilot
   python3 scripts/install.py ../my-project --docs-dir tmp/docs
   ```

   In a terminal the installer asks which coding agents to install for (one,
   several or all) and where generated docs go. Enter keeps what the project
   already has, or all agents and `docs` on a first install. Each option below
   answers its question in advance; with both, or outside a terminal (CI, a
   pipe), nothing is asked.

   `--only` takes any of `claude`, `opencode`, `copilot`, `antigravity`
   (default without a terminal: all four). Each agent gets its own files, shared
   skills included, and needs no other agent's folder: a Copilot-only install
   writes nothing under `.claude/`. `scripts/log_metrics.py`,
   `scripts/check_conventions.py` and the run-log template
   `docs/harness_logs/TEMPLATE.md` are always installed. Earlier versions linked
   the OpenCode and Antigravity skills to `.claude/skills/`; an update replaces
   those links with real copies, and lists `.claude/skills/` folders that no
   installed agent uses any more for you to remove.

   `--docs-dir` sets where the workflows save brainstorms, plans and run logs,
   and where the run-log template goes (default: `docs`). It is a path inside
   the target, such as `tmp/docs`. The
   installer writes it into the installed files, ignores the three generated
   folders there, and remembers it in `.rs-harness-version`, so later updates
   keep it; `--docs-dir docs` goes back. When you change it, reinstall every
   harness the project uses in the same run, and move existing documents
   yourself: the installer only lists the harnesses and documents left on the
   old directory. If the project already ignores the
   directory (say, all of `tmp/`), git does not see the template there: run
   `git add -f <dir>/harness_logs/TEMPLATE.md`, as the installer suggests.
   Otherwise fresh clones lack it, and an update that changes it needs
   `--force`.
2. Review the result with `git diff` in the target. Harness files (every
   `rs-*` command, skill and agent) that differ are **overwritten without a
   backup**; git is the way back. So the installer checks every planned write
   first and writes nothing when the target is outside git, has uncommitted
   changes, or has an ignored or untracked file where a different harness file
   goes; `--force` lifts those checks. A directory, or a file on the way, where
   a harness file goes always stops the install, since replacing it would
   delete project files. So does a symlink at `.rs-harness-version`,
   `scripts/conventions_baseline.txt` or `.gitignore`, which are written in
   place. From a git checkout of this repository only tracked files are
   installed. The target's own `CLAUDE.md`, `AGENTS.md` and
   `.github/copilot-instructions.md` are never written: the workflows read them
   for the project's validation commands, naming and generated files.
3. Act on the warnings. Nothing is deleted: `rs-*` files this version no
   longer ships, and copies under their names from before the `rs-` prefix
   (`unit-tests`, `correctness-lens`, …), are listed for you to remove.
4. Commit the result. On a first install the installer also writes
   `scripts/conventions_baseline.txt` with the project's current
   `check_conventions.py` offenders, appends an `# rs-harness` block to
   `.gitignore` for run logs, brainstorms, plans and local agent settings, and
   records the harness version (`git describe` of this checkout) in
   `.rs-harness-version`. Rerun the installer to update.
5. Configure the integrations used by your workflows. Some commands need the
   `gh` CLI and its `stack` extension, Context7, Tavily, Asana, or Aikido.
   Missing integrations are not installed or authenticated by this repository.

Copilot CLI also discovers `.claude/skills/`. Trust the project and reload the
session after installation.

See [the harness guide](docs/harness/harness-guide.md) for workflow entry points,
the maintenance commands, and evaluation setup.

## Develop

Python 3 and `uv` are needed for the checks; `uv.lock` pins pytest and ruff:

```sh
make sync-copilot link-skills inventory
make test
make lint
```

`sync-copilot` rebuilds `.github/skills/`; edit shared skills under
`.claude/skills/` and Copilot commands under `.github/prompts/`. `link-skills`
creates relative links without replacing real skill directories.

## License

MIT. The `rs-writing-for-people` skill includes the upstream Humanizer license. The `rs-pr-description`
skill adapts the `pr` skill from mattpocock/skills, which credits `show-me` from humanlayer/skills;
both MIT licenses are in its folder.
