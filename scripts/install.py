"""Install or update the rs-harness in another project.

Run from anywhere, with this repository's copy of the script:

    python3 scripts/install.py <target> [--only claude,opencode,copilot,antigravity] [--force]

The target must be a git work tree with no uncommitted changes, because git is
the only way back: harness files that differ are overwritten without a backup.
Every planned write is checked before the first one, and the install stops,
writing nothing, when a destination that differs is not tracked by git (an
ignored or untracked file git could not restore). `--force` lifts these three
checks. A directory, or a file on the way, where a harness file goes stops the
install even with `--force`, since replacing it would delete project files. So
does a symlink at `.rs-harness-version`, the baseline, or `.gitignore`: those
are written in place, and a link would carry the write elsewhere.

The target's own instructions (`CLAUDE.md`, `AGENTS.md`,
`.github/copilot-instructions.md`) and every file outside the harness paths
below are never written. Nothing is deleted: harness files the target still has
but this version no longer ships, and copies left under their names from before
the `rs-` prefix, are listed for you to remove.

The script also records the harness version in `.rs-harness-version`, writes a
conventions baseline when the target has none, and appends an `# rs-harness`
block to the target's `.gitignore` once. These writes are checked with the
others, before the first one. When the harness checkout is a git work tree,
only files git tracks are shipped.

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
GITIGNORE = ".gitignore"
# Written in place rather than replaced, so a symlink here would redirect the write.
METADATA_FILES = [VERSION_FILE, BASELINE, GITIGNORE]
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
    # --untracked-files=all: a local status.showUntrackedFiles=no must not hide work.
    status = _git(target, "status", "--porcelain", "--untracked-files=all")
    if status.returncode != 0:
        raise InstallRefused(
            f"git status failed in {target}, so its changes are unknown: "
            f"{status.stderr.strip()}"
        )
    if status.stdout.strip():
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


def _git_tracked_in_source(source: Path) -> set[str] | None:
    """Files git tracks when source is a work tree's root; None when it is not."""
    top = _git(source, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or Path(top.stdout.strip()).resolve() != source.resolve():
        return None
    listed = _git(source, "ls-files", "-z")
    if listed.returncode != 0:
        return None
    return {name for name in listed.stdout.split("\0") if name}


def harness_files(source: Path, harnesses: list[str]) -> list[str]:
    """Paths, relative to source, that an install of these harnesses writes.

    From a git checkout, untracked and ignored files under the harness paths
    are left out: they are not part of the release the version file names.
    """
    dirs = SHARED_DIRS + [d for h in harnesses for d in HARNESSES[h]]
    files = _entries(source, dirs)
    files += [f for f in SHARED_FILES if (source / f).is_file()]
    tracked = _git_tracked_in_source(source)
    if tracked is not None:
        files = [f for f in files if f in tracked]
    return sorted(set(files))


def _same(src: Path, dest: Path) -> bool:
    if src.is_symlink() or dest.is_symlink():
        return (
            src.is_symlink()
            and dest.is_symlink()
            and os.readlink(src) == os.readlink(dest)
        )
    return dest.is_file() and filecmp.cmp(src, dest, shallow=False)


def _tracked(target: Path) -> set[str]:
    listed = _git(target, "ls-files", "-z")
    if listed.returncode != 0:
        raise InstallRefused(
            f"git ls-files failed in {target}: {listed.stderr.strip()}"
        )
    return {name for name in listed.stdout.split("\0") if name}


def _blocking(target: Path, rel: str) -> str | None:
    """The path that stops a file from being written at rel, if any."""
    dest = target / rel
    for parent in reversed(dest.relative_to(target).parents[:-1]):
        here = target / parent
        if here.is_symlink() or (here.exists() and not here.is_dir()):
            return parent.as_posix()
    if dest.is_dir() and not dest.is_symlink():
        return rel
    return None


def find_conflicts(target: Path, planned: dict[str, bool], force: bool) -> list[str]:
    """Problems with the planned writes; each maps a path to whether it differs."""
    conflicts = []
    for rel in sorted(planned):
        blocker = _blocking(target, rel)
        if blocker is not None:
            what = "a directory" if blocker == rel else f"in the way of {rel}"
            conflicts.append(f"{blocker}: {what}; move or remove it by hand")
        elif rel in METADATA_FILES and (target / rel).is_symlink():
            conflicts.append(
                f"{rel}: a symlink, and the installer would write through it; "
                "replace it with a plain file by hand"
            )
    if force or conflicts:
        return conflicts
    tracked = _tracked(target)
    for rel, differs in sorted(planned.items()):
        if differs and os.path.lexists(target / rel) and rel not in tracked:
            conflicts.append(
                f"{rel}: not tracked by git, so overwriting it could not be undone"
            )
    return conflicts


def planned_writes(
    source: Path, target: Path, files: list[str], version: str
) -> dict[str, bool]:
    """Every path the install writes, mapped to whether it differs from the target."""
    planned = {
        rel: not (_is_file_or_link(target / rel) and _same(source / rel, target / rel))
        for rel in files
    }
    version_path = target / VERSION_FILE
    planned[VERSION_FILE] = not (
        not version_path.is_symlink()
        and version_path.is_file()
        and version_path.read_bytes() == (version + "\n").encode("utf-8")
    )
    # Same test write_baseline_if_missing makes: a dangling link counts as missing.
    if not (target / BASELINE).exists():
        planned[BASELINE] = True
    if _gitignore_needs_block(target):
        planned[GITIGNORE] = True
    return planned


def _gitignore_needs_block(target: Path) -> bool:
    """Whether the install appends the rs-harness block to .gitignore."""
    path = target / GITIGNORE
    if not path.is_file():
        # Missing, a directory, or a dangling link: the last two are refused later.
        return True
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise InstallRefused(
            f"nothing was written: {GITIGNORE} is not UTF-8 ({exc.reason}), "
            "so the rs-harness block cannot be appended to it"
        ) from None
    return GITIGNORE_MARKER not in text.splitlines()


def _is_file_or_link(path: Path) -> bool:
    """True for a file or any symlink, including a link to a directory."""
    return path.is_symlink() or path.is_file()


def _remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()


def copy_files(source: Path, target: Path, files: list[str]) -> list[str]:
    """Write every file that is missing or differs; return the paths written."""
    written = []
    for rel in files:
        src, dest = source / rel, target / rel
        if _is_file_or_link(dest) and _same(src, dest):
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
    done = subprocess.run(
        [
            sys.executable,
            str(target / "scripts/check_conventions.py"),
            "--root",
            str(target),
            "--write-baseline",
        ],
        capture_output=True,
        text=True,
    )
    if done.returncode != 0:
        raise InstallRefused(
            f"the harness files are already written, but writing {BASELINE} "
            f"failed (exit {done.returncode}): {done.stderr.strip()}"
        )
    return True


def append_gitignore_block(target: Path) -> bool:
    path = target / GITIGNORE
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
    version = harness_version(source)
    conflicts = find_conflicts(
        target, planned_writes(source, target, files, version), force
    )
    if conflicts:
        raise InstallRefused("nothing was written:\n  " + "\n  ".join(conflicts))
    written = copy_files(source, target, files)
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
        help="install outside git, over uncommitted changes, or over files git "
        "does not track",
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
