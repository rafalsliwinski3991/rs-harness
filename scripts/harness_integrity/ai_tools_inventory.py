"""Fail when a Claude command or skill has no counterpart in another harness.

Claude Code's tree is canonical. Every command in `.claude/commands/` needs a
port under OpenCode, Copilot, and Antigravity, and every skill in
`.claude/skills/` needs a copy or link under all three. Only existence is
checked: whether a port's body still matches the original is reviewed by hand
and by the harness audit. Agents are left out because each harness keeps a
deliberately different set.

Every command, skill and agent in any harness must also carry the `rs-`
prefix: `scripts/install.py` recognises harness files in a target by it.

Run from the repository root: `make inventory`.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMAND_PORTS = [
    ".opencode/command/{name}.md",
    ".github/prompts/{name}.prompt.md",
    ".github/skills/{name}/SKILL.md",
    ".agents/skills/{name}/SKILL.md",
]
HARNESS_DIRS = [
    ".claude/commands",
    ".claude/agents",
    ".claude/skills",
    ".opencode/command",
    ".opencode/agent",
    ".opencode/agents",
    ".opencode/skills",
    ".github/prompts",
    ".github/agents",
    ".github/skills",
    ".agents/skills",
]
PREFIX = "rs-"
SKILL_COPIES = [
    ".opencode/skills/{name}",
    ".github/skills/{name}",
    ".agents/skills/{name}",
]


def find_missing(root: Path) -> list[str]:
    """Return every expected port or skill path that does not exist under root."""
    expected = [
        port.format(name=command.stem)
        for command in sorted((root / ".claude/commands").glob("*.md"))
        for port in COMMAND_PORTS
    ]
    expected += [
        copy.format(name=skill.name)
        for skill in sorted((root / ".claude/skills").iterdir())
        if skill.is_dir()
        for copy in SKILL_COPIES
    ]
    # exists() follows symlinks, so a dangling OpenCode or Antigravity link counts as missing.
    return [path for path in expected if not (root / path).exists()]


def find_unprefixed(root: Path) -> list[str]:
    """Return every harness entry whose name lacks the rs- prefix."""
    return [
        f"{rel_dir}/{entry.name}"
        for rel_dir in HARNESS_DIRS
        if (root / rel_dir).is_dir()
        for entry in sorted((root / rel_dir).iterdir())
        if not entry.name.startswith(PREFIX)
    ]


def main() -> None:
    missing = find_missing(ROOT)
    unprefixed = find_unprefixed(ROOT)
    for path in missing:
        print(f"missing: {path}", file=sys.stderr)
    for path in unprefixed:
        print(f"name lacks the {PREFIX} prefix: {path}", file=sys.stderr)
    if missing or unprefixed:
        sys.exit(1)
    print("every Claude command and skill exists in OpenCode, Copilot, and Antigravity")


if __name__ == "__main__":
    main()
