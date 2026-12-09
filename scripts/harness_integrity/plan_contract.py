"""Fail when a harness port drops a phrase the plan format depends on.

Plans are an interface between commands. The planning commands write a
`Repo state planned against:` line, ending it with `+ uncommitted changes` when
the working tree was dirty, and rs-implement-plan reads it to measure
staleness, warning with `Plan has no usable base SHA` when it cannot. It also
writes `Ruling:` lines that its report and pull requests list. Each port of
these commands must keep these phrases, or the commands stop understanding each
other in that harness. Only the phrases are checked; the instructions
around them are reviewed by hand and by the harness audit.

Run from the repository root: `make inventory`.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PORT_PATHS = [
    ".claude/commands/{name}.md",
    ".opencode/command/{name}.md",
    ".github/prompts/{name}.prompt.md",
    ".agents/skills/{name}/SKILL.md",
]
BASE_SHA_LINE = "Repo state planned against:"
DIRTY_MARK = "+ uncommitted changes"
REQUIRED_PHRASES = {
    "rs-plan-from-brainstorm": [BASE_SHA_LINE, DIRTY_MARK],
    "rs-improve-plan": [BASE_SHA_LINE, DIRTY_MARK],
    "rs-implement-plan": [
        BASE_SHA_LINE,
        DIRTY_MARK,
        "Plan has no usable base SHA",
        "Ruling:",
    ],
}


def find_contract_gaps(root: Path) -> list[str]:
    """Return one line per port that is missing or lacks a required phrase."""
    gaps = []
    for name, phrases in REQUIRED_PHRASES.items():
        for port in PORT_PATHS:
            path = port.format(name=name)
            target = root / path
            if not target.is_file():
                gaps.append(f"{path}: missing file")
                continue
            text = target.read_text(encoding="utf-8")
            gaps += [
                f"{path}: missing '{phrase}'"
                for phrase in phrases
                if phrase not in text
            ]
    return gaps


def main() -> None:
    gaps = find_contract_gaps(ROOT)
    for gap in gaps:
        print(gap, file=sys.stderr)
    if gaps:
        sys.exit(1)
    print("every port keeps the plan-format phrases")


if __name__ == "__main__":
    main()
