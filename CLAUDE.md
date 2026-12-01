# Harness development

- Keep Claude, OpenCode, Copilot, and Antigravity ports consistent. Claude skills
  are canonical; run `make sync-copilot link-skills inventory` after changes.
- Preserve existing project instructions and files when installing the harness.
- Run `make test` and `make lint` for changes to the harness tooling.
- Never commit credentials or local agent settings.
