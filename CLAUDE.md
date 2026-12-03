# Harness development

- Keep Claude, OpenCode, Copilot, and Antigravity ports consistent. Claude skills
  are canonical; run `make sync-copilot link-skills inventory` after changes.
- Preserve existing project instructions and files when installing the harness.
- Run `make test` and `make lint` for changes to the harness tooling.
- `make lint` runs `scripts/check_conventions.py` (test sections, constant
  placement). Its baseline, `scripts/conventions_baseline.txt`, only shrinks:
  remove a line when you fix its offender, never add one.
- Never commit credentials or local agent settings.
