"""Install or update the rs-harness in another project.

Run from anywhere, with this repository's copy of the script:

    python3 scripts/install.py <target> [--only claude,opencode,copilot,antigravity] [--force]

The target must be a git work tree with no uncommitted changes (`--force` skips
both checks), because git is the only way back: harness files that differ are
overwritten without a backup. The target's own instructions (`CLAUDE.md`,
`AGENTS.md`, `.github/copilot-instructions.md`) and every file outside the
harness paths below are never written. Nothing is deleted: harness files the
target still has but this version no longer ships, and copies left under their
names from before the `rs-` prefix, are listed for you to remove.

The script also records the harness version in `.rs-harness-version`, writes a
conventions baseline when the target has none, and appends an `# rs-harness`
block to the target's `.gitignore` once.

Stdlib only.
"""

import argparse
import filecmp
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARNESSES = {
    "claude": [".claude/commands", ".claude/agents"],
    "opencode": [
        ".opencode/command",
        ".opencode/agent",
        ".opencode/agents",
        ".opencode/skills",
    ],
    "copilot": [".github/prompts", ".github/agents", ".github/skills"],
    "antigravity": [".agents/skills"],
}
SHARED_DIRS = [".claude/skills"]
SHARED_FILES = [
    "scripts/log_metrics.py",
    "scripts/check_conventions.py",
    "docs/harness_logs/TEMPLATE.md",
]
PREFIX = "rs-"
VERSION_FILE = ".rs-harness-version"
BASELINE = "scripts/conventions_baseline.txt"
GITIGNORE_MARKER = "# rs-harness"
GITIGNORE_BLOCK = [
    GITIGNORE_MARKER,
    "docs/brainstorming/",
    "docs/plans/",
    "docs/harness_logs/*",
    "!docs/harness_logs/TEMPLATE.md",
    ".claude/settings.local.json",
]
_OLD_SKILLS = [
    "codebase-design",
    "pr-description",
    "unit-tests",
    "writing-for-agents",
    "writing-for-people",
]
_OLD_CLAUDE_AGENTS = [
    "architecture-scout",
    "commit-auditor",
    "correctness-lens",
    "framework-lens",
    "guidance-compliance-lens",
    "plan-implementer",
    "preflight-scout",
    "structure-scout",
]
_OLD_OPENCODE_AGENTS = [
    "architecture-scout",
    "plan-final-review",
    "plan-implementer",
    "plan-retry",
    "plan-unit-auditor",
    "structure-scout",
]
_OLD_COPILOT_AGENTS = [
    "architecture-scout",
    "plan-auditor",
    "plan-explainer",
    "structure-scout",
]
# Names from before every harness skill and agent carried the rs- prefix. The
# installer cannot see these as stale by prefix, so it names them outright.
LEGACY_PATHS = sorted(
    [
        f"{skills}/{name}"
        for skills in (
            ".claude/skills",
            ".opencode/skills",
            ".github/skills",
            ".agents/skills",
        )
        for name in _OLD_SKILLS
    ]
    + [f".claude/agents/{name}.md" for name in _OLD_CLAUDE_AGENTS]
    + [f".opencode/agents/{name}.md" for name in _OLD_OPENCODE_AGENTS]
    + [".opencode/agent/plan-auditor.md"]
    + [f".github/agents/{name}.agent.md" for name in _OLD_COPILOT_AGENTS]
)


class InstallRefused(Exception):
    """The target is not in a state the installer may write to."""


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def check_target(target: Path, force: bool) -> None:
    """Refuse a target outside git or with uncommitted changes, unless forced."""
    if not target.is_dir():
        raise InstallRefused(f"{target} is not a directory")
    if force:
        return
    inside = _git(target, "rev-parse", "--is-inside-work-tree")
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        raise InstallRefused(
            f"{target} is not a git work tree, so an overwrite could not be undone; "
            "use --force to install anyway"
        )
    if _git(target, "status", "--porcelain").stdout.strip():
        raise InstallRefused(
            f"{target} has uncommitted changes; commit or stash them, "
            "or use --force to install anyway"
        )


def _entries(source: Path, dirs: list[str]) -> list[str]:
    """Every file or symlink under the rs- entries of dirs, relative to source."""
    found: list[str] = []
    for rel_dir in dirs:
        base = source / rel_dir
        if not base.is_dir():
            continue
        for entry in sorted(base.iterdir()):
            if not entry.name.startswith(PREFIX):
                continue
            if entry.is_symlink() or entry.is_file():
                found.append(entry.relative_to(source).as_posix())
                continue
            for dirpath, dirnames, filenames in os.walk(entry):
                dirnames.sort()
                for name in sorted(
                    filenames
                    + [d for d in dirnames if (Path(dirpath) / d).is_symlink()]
                ):
                    found.append((Path(dirpath) / name).relative_to(source).as_posix())
    return found


def harness_files(source: Path, harnesses: list[str]) -> list[str]:
    """Paths, relative to source, that an install of these harnesses writes."""
    dirs = SHARED_DIRS + [d for h in harnesses for d in HARNESSES[h]]
    files = _entries(source, dirs)
    files += [f for f in SHARED_FILES if (source / f).is_file()]
    return sorted(set(files))


def _same(src: Path, dest: Path) -> bool:
    if src.is_symlink() or dest.is_symlink():
        return (
            src.is_symlink()
            and dest.is_symlink()
            and os.readlink(src) == os.readlink(dest)
        )
    return dest.is_file() and filecmp.cmp(src, dest, shallow=False)


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.is_symlink() or path.exists():
        path.unlink()


def copy_files(source: Path, target: Path, files: list[str]) -> list[str]:
    """Write every file that is missing or differs; return the paths written."""
    written = []
    for rel in files:
        src, dest = source / rel, target / rel
        if (dest.exists() or dest.is_symlink()) and _same(src, dest):
            continue
        _remove(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.is_symlink():
            dest.symlink_to(os.readlink(src))
        else:
            shutil.copy2(src, dest)
        written.append(rel)
    return written


def stale_files(target: Path, harnesses: list[str], shipped: list[str]) -> list[str]:
    """rs- harness files in the target that this version does not ship."""
    dirs = SHARED_DIRS + [d for h in harnesses for d in HARNESSES[h]]
    return sorted(set(_entries(target, dirs)) - set(shipped))


def legacy_files(target: Path) -> list[str]:
    """Pre-prefix harness names still present in the target."""
    return [rel for rel in LEGACY_PATHS if os.path.lexists(target / rel)]


def harness_version(source: Path) -> str:
    """`git describe` of the harness checkout, e.g. v1.0.0-3-ga69eeee."""
    described = _git(source, "describe", "--tags", "--always", "--dirty")
    return described.stdout.strip() or "unknown"


def write_baseline_if_missing(target: Path) -> bool:
    if (target / BASELINE).exists():
        return False
    subprocess.run(
        [
            sys.executable,
            str(target / "scripts/check_conventions.py"),
            "--root",
            str(target),
            "--write-baseline",
        ],
        check=True,
        capture_output=True,
    )
    return True


def append_gitignore_block(target: Path) -> bool:
    path = target / ".gitignore"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if GITIGNORE_MARKER in text.splitlines():
        return False
    if text and not text.endswith("\n"):
        text += "\n"
    if text:
        text += "\n"
    path.write_text(text + "\n".join(GITIGNORE_BLOCK) + "\n", encoding="utf-8")
    return True


def install(source: Path, target: Path, harnesses: list[str], force: bool) -> int:
    check_target(target, force)
    files = harness_files(source, harnesses)
    written = copy_files(source, target, files)
    version = harness_version(source)
    (target / VERSION_FILE).write_text(version + "\n", encoding="utf-8")
    print(f"rs-harness {version}: {len(written)} of {len(files)} files written")
    for rel in written:
        print(f"  wrote {rel}")
    if write_baseline_if_missing(target):
        print(f"  wrote {BASELINE} (first install: current findings recorded)")
    if append_gitignore_block(target):
        print("  appended the rs-harness block to .gitignore")
    for rel in stale_files(target, harnesses, files):
        print(f"warning: no longer shipped, remove by hand: {rel}")
    for rel in legacy_files(target):
        print(f"warning: name from before the rs- prefix, remove by hand: {rel}")
    return 0


def _harness_list(value: str) -> list[str]:
    names = [n.strip() for n in value.split(",") if n.strip()]
    unknown = [n for n in names if n not in HARNESSES]
    if unknown or not names:
        raise argparse.ArgumentTypeError(
            f"choose from {', '.join(HARNESSES)}; got {value!r}"
        )
    return names


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("target", type=Path, help="the project to install into")
    parser.add_argument(
        "--only",
        type=_harness_list,
        default=list(HARNESSES),
        help="comma-separated harnesses (default: all four)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="install outside git or over uncommitted changes",
    )
    args = parser.parse_args(argv)
    target = args.target.resolve()
    if target == ROOT:
        print("error: the target is the harness repository itself", file=sys.stderr)
        return 2
    try:
        return install(ROOT, target, args.only, args.force)
    except InstallRefused as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
