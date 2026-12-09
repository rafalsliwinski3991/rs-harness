.PHONY: sync-copilot link-skills inventory test lint

sync-copilot:
	@set -e; rm -rf .github/skills; mkdir -p .github/skills; \
		for d in .claude/skills/*/; do n=$$(basename "$$d"); \
			cp -r "$$d" ".github/skills/$$n"; \
		done; \
		python3 scripts/harness_integrity/copilot_cli_commands.py

link-skills:
	@set -e; \
		for target in .opencode/skills .agents/skills; do \
			mkdir -p "$$target"; \
			for d in .claude/skills/*/; do n=$$(basename "$$d"); \
				if [ -e "$$target/$$n" ] && [ ! -L "$$target/$$n" ]; then \
					echo "$$n already exists in $$target" >&2; exit 1; \
				fi; \
			done; \
			find "$$target" -maxdepth 1 -type l -delete; \
			for d in .claude/skills/*/; do n=$$(basename "$$d"); \
				ln -s "../../.claude/skills/$$n" "$$target/$$n"; \
			done; \
		done

inventory:
	python3 scripts/harness_integrity/ai_tools_inventory.py
	python3 scripts/harness_integrity/plan_contract.py

test:
	uv run pytest -q scripts/tests

lint:
	uv run ruff check scripts/
	uv run ruff format --check scripts/
	python3 scripts/check_conventions.py
