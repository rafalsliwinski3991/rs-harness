# Harness development

- Keep Claude, OpenCode, Copilot, and Antigravity ports consistent. Claude skills
  are canonical; run `make sync-copilot link-skills inventory` after changes.
- `scripts/install.py` overwrites the target's `rs-*` harness files but must
  never write its project instructions (`CLAUDE.md`, `AGENTS.md`,
  `.github/copilot-instructions.md`) or anything outside the harness paths,
  and never deletes. Name every new command, skill and agent with the `rs-`
  prefix: the installer finds stale harness files by it.
- Run `make test` and `make lint` for changes to the harness tooling.
- `make lint` runs `scripts/check_conventions.py` (test sections, constant
  placement). Its baseline, `scripts/conventions_baseline.txt`, only shrinks:
  remove a line when you fix its offender, never add one.
- Never commit credentials or local agent settings.
