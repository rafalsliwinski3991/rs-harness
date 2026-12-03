.PHONY: sync-copilot link-skills inventory test lint

SKIP_SKILLS := swarm e2e

sync-copilot:
	@set -e; rm -rf .github/skills; mkdir -p .github/skills; \
		for d in .claude/skills/*/; do n=$$(basename "$$d"); \
			case ' $(SKIP_SKILLS) ' in *" $$n "*) continue;; esac; \
			cp -r "$$d" ".github/skills/$$n"; \
		done; \
		python3 scripts/harness_integrity/copilot_cli_commands.py

link-skills:
	@set -e; \
		for target in .opencode/skills .agents/skills; do \
			mkdir -p "$$target"; \
			for d in .claude/skills/*/; do n=$$(basename "$$d"); \
				case ' $(SKIP_SKILLS) ' in *" $$n "*) continue;; esac; \
				if [ -e "$$target/$$n" ] && [ ! -L "$$target/$$n" ]; then \
					echo "$$n already exists in $$target" >&2; exit 1; \
				fi; \
			done; \
			find "$$target" -maxdepth 1 -type l -delete; \
			for d in .claude/skills/*/; do n=$$(basename "$$d"); \
				case ' $(SKIP_SKILLS) ' in *" $$n "*) continue;; esac; \
				ln -s "../../.claude/skills/$$n" "$$target/$$n"; \
			done; \
		done

inventory:
	python3 scripts/harness_integrity/ai_tools_inventory.py $(SKIP_SKILLS)

test:
	uvx --with pydantic --with openai pytest -q scripts/tests

lint:
	uvx ruff check scripts/
	uvx ruff format --check scripts/
	python3 scripts/check_conventions.py
