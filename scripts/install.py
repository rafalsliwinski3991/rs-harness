"""Install or update the rs-harness in another project.

Run from anywhere, with this repository's copy of the script:

    python3 scripts/install.py <target> [--only claude,opencode,copilot,antigravity]
        [--docs-dir tmp/docs] [--force]

In a terminal, the script asks for what `--only` and `--docs-dir` leave open:
which coding agents to install for, and the directory for generated docs. Enter
keeps what the target already has. Outside a terminal it never asks, and installs
for all agents unless `--only` says otherwise.

Each agent gets its own files and needs no other agent's folder. Where this
repository links a skill to `.claude/skills/`, the install writes a real copy,
and replaces the links that earlier versions installed.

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

`--docs-dir` moves the generated brainstorms, plans and run logs, and the run-log
template, from `docs/` to another directory of the target. The paths are
rewritten in the installed files, and a directory other than `docs` is recorded
in `.rs-harness-version`, so an update without the option keeps it. When the
project ignores that directory, git does not see the template; the install says
so, since a fresh clone would lack it.

Stdlib only.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
HARNESSES = {
    "claude": [".claude/commands", ".claude/agents", ".claude/skills"],
    "opencode": [
        ".opencode/command",
        ".opencode/agent",
        ".opencode/agents",
        ".opencode/skills",
    ],
    "copilot": [".github/prompts", ".github/agents", ".github/skills"],
    "antigravity": [".agents/skills"],
}
HARNESS_LABELS = {
    "claude": "Claude Code",
    "opencode": "OpenCode",
    "copilot": "GitHub Copilot",
    "antigravity": "Antigravity",
}
ALL_CHOICE = "all"
CLAUDE_SKILLS = ".claude/skills"
# Earlier versions installed the skills here as links into CLAUDE_SKILLS.
LINKED_SKILL_DIRS = [".opencode/skills", ".agents/skills"]
LOG_TEMPLATE = "docs/harness_logs/TEMPLATE.md"
SHARED_FILES = [
    "scripts/log_metrics.py",
    "scripts/check_conventions.py",
    LOG_TEMPLATE,
]
PREFIX = "rs-"
VERSION_FILE = ".rs-harness-version"
BASELINE = "scripts/conventions_baseline.txt"
GITIGNORE = ".gitignore"
# Written in place rather than replaced, so a symlink here would redirect the write.
METADATA_FILES = [VERSION_FILE, BASELINE, GITIGNORE]
GITIGNORE_MARKER = "# rs-harness"
DEFAULT_DOCS_DIR = "docs"
DOCS_DIR_KEY = "docs-dir: "
ARTIFACT_DIRS = ["brainstorming", "plans", "harness_logs"]
# The paths in the harness files that move with the docs directory.
_ARTIFACT_PATH_RE = re.compile(rf"\bdocs/(?=(?:{'|'.join(ARTIFACT_DIRS)})\b)".encode())
# Kept to characters that need no quoting in a shell, Markdown or .gitignore, and
# no leading "-", which a command would read as an option.
_DOCS_DIR_RE = re.compile(r"(?!-)[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*")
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


def parse_docs_dir(value: str) -> str:
    """The normalized directory, relative to the target, for generated docs."""
    path = PurePosixPath(value).as_posix()
    # Lowercased because git also protects .GIT, the same folder on some systems.
    if not _DOCS_DIR_RE.fullmatch(path) or {".", "..", ".git"} & set(
        path.lower().split("/")
    ):
        raise ValueError(
            "the docs directory must be relative to the project root, inside it and "
            "outside .git, using only letters, digits, '.', '_', '-' and '/', and "
            f"not starting with '-'; got {value!r}"
        )
    return path


def recorded_docs_dir(target: Path) -> str | None:
    """The docs directory of the installed harness; None on a first install."""
    path = target / VERSION_FILE
    if path.is_symlink() or not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines()[1:]:
        if line.startswith(DOCS_DIR_KEY):
            try:
                return parse_docs_dir(line.removeprefix(DOCS_DIR_KEY).strip())
            except ValueError as exc:
                raise InstallRefused(
                    f"nothing was written: {VERSION_FILE}: {exc}; "
                    "to replace it, pass --docs-dir"
                ) from None
    return DEFAULT_DOCS_DIR


def _version_text(version: str, docs_dir: str) -> str:
    if docs_dir == DEFAULT_DOCS_DIR:
        return f"{version}\n"
    return f"{version}\n{DOCS_DIR_KEY}{docs_dir}\n"


def _installed_path(rel: str, docs_dir: str) -> str:
    """Where a harness file goes in the target: only the template moves."""
    if rel == LOG_TEMPLATE:
        return docs_dir + rel.removeprefix(DEFAULT_DOCS_DIR)
    return rel


def _gitignore_block(docs_dir: str) -> list[str]:
    """The ignore lines for this docs directory, under a marker of their own."""
    is_default = docs_dir == DEFAULT_DOCS_DIR
    return [
        GITIGNORE_MARKER if is_default else f"{GITIGNORE_MARKER} ({docs_dir})",
        f"{docs_dir}/brainstorming/",
        f"{docs_dir}/plans/",
        f"{docs_dir}/harness_logs/*",
        f"!{_installed_path(LOG_TEMPLATE, docs_dir)}",
        ".claude/settings.local.json",
    ]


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


def harness_files(source: Path, harnesses: list[str]) -> dict[str, Path]:
    """Each path an install of these harnesses writes, mapped to its source file.

    A linked skill folder is listed file by file, so every harness gets its own
    copy. From a git checkout, untracked and ignored files under the harness
    paths are left out: they are not part of the release the version file names.
    """
    source = source.resolve()
    entries = _entries(source, [d for h in harnesses for d in HARNESSES[h]])
    entries += [f for f in SHARED_FILES if (source / f).is_file()]
    tracked = _git_tracked_in_source(source)
    files = {}
    for rel in entries:
        if tracked is not None and rel not in tracked:
            continue
        path = source / rel
        if not path.exists():
            raise InstallRefused(
                f"nothing was written: {rel} in the harness checkout is a broken link"
            )
        if not path.is_dir():
            files[rel] = path
            continue
        folder = path.resolve()
        for src in folder.rglob("*"):
            if src.is_file() and (
                tracked is None or src.relative_to(source).as_posix() in tracked
            ):
                files[f"{rel}/{src.relative_to(folder).as_posix()}"] = src
    return dict(sorted(files.items()))


def _rendered(src: Path, docs_dir: str) -> bytes:
    """The file as installed, its generated-artifact paths under docs_dir."""
    return _ARTIFACT_PATH_RE.sub(f"{docs_dir}/".encode(), src.read_bytes())


def _same(src: Path, dest: Path, docs_dir: str) -> bool:
    return (
        not dest.is_symlink()
        and dest.is_file()
        and dest.read_bytes() == _rendered(src, docs_dir)
    )


def linked_skills(target: Path) -> list[str]:
    """Skill links, as earlier versions installed them, still in the target."""
    return [
        rel
        for rel in _entries(target, LINKED_SKILL_DIRS)
        if (target / rel).is_symlink()
        and os.readlink(target / rel) == f"../../{CLAUDE_SKILLS}/{Path(rel).name}"
    ]


def _replaced_links(target: Path, paths: Iterable[str]) -> set[str]:
    """The skill links that give way to a folder holding some of these paths."""
    parents = {
        parent.as_posix() for rel in paths for parent in PurePosixPath(rel).parents
    }
    return parents & set(linked_skills(target))


def _tracked(target: Path) -> set[str]:
    listed = _git(target, "ls-files", "-z")
    if listed.returncode != 0:
        raise InstallRefused(
            f"git ls-files failed in {target}: {listed.stderr.strip()}"
        )
    return {name for name in listed.stdout.split("\0") if name}


def _blocking(target: Path, rel: str, replaced: set[str]) -> str | None:
    """The path that stops a file from being written at rel, if any."""
    dest = target / rel
    for parent in reversed(dest.relative_to(target).parents[:-1]):
        if parent.as_posix() in replaced:
            return None
        here = target / parent
        if here.is_symlink() or (here.exists() and not here.is_dir()):
            return parent.as_posix()
    if dest.is_dir() and not dest.is_symlink():
        return rel
    return None


def find_conflicts(
    target: Path, planned: dict[str, bool], replaced: set[str], force: bool
) -> list[str]:
    """Problems with the planned writes and with the skill links they replace.

    Each planned path maps to whether it differs from the target.
    """
    conflicts = []
    for rel in sorted(planned):
        for parent in PurePosixPath(rel).parents:
            if parent.as_posix() in planned:
                conflicts.append(
                    f"{rel}: would go inside {parent}, which the installer writes as "
                    "a file; choose another --docs-dir"
                )
        blocker = _blocking(target, rel, replaced)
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
    for link in sorted(replaced - tracked):
        conflicts.append(
            f"{link}: a link not tracked by git, so replacing it could not be undone"
        )
    for rel, differs in sorted(planned.items()):
        # Behind a replaced link is the file in CLAUDE_SKILLS, which stays.
        if replaced & {parent.as_posix() for parent in PurePosixPath(rel).parents}:
            continue
        if differs and os.path.lexists(target / rel) and rel not in tracked:
            conflicts.append(
                f"{rel}: not tracked by git, so overwriting it could not be undone"
            )
    return conflicts


def planned_writes(
    target: Path, files: dict[str, Path], version: str, docs_dir: str
) -> dict[str, bool]:
    """Every path the install writes, mapped to whether it differs from the target."""
    planned = {}
    for rel, src in files.items():
        dest_rel = _installed_path(rel, docs_dir)
        planned[dest_rel] = not _same(src, target / dest_rel, docs_dir)
    version_path = target / VERSION_FILE
    planned[VERSION_FILE] = not (
        not version_path.is_symlink()
        and version_path.is_file()
        and version_path.read_bytes()
        == _version_text(version, docs_dir).encode("utf-8")
    )
    # Same test write_baseline_if_missing makes: a dangling link counts as missing.
    if not (target / BASELINE).exists():
        planned[BASELINE] = True
    if _gitignore_needs_block(target, docs_dir):
        planned[GITIGNORE] = True
    return planned


def _gitignore_needs_block(target: Path, docs_dir: str) -> bool:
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
    return _gitignore_block(docs_dir)[0] not in text.splitlines()


def _remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()


def copy_files(
    target: Path, files: dict[str, Path], replaced: set[str], docs_dir: str
) -> list[str]:
    """Write every file that is missing or differs; return the paths written."""
    for link in replaced:
        (target / link).unlink()
    written = []
    for rel, src in files.items():
        dest_rel = _installed_path(rel, docs_dir)
        dest = target / dest_rel
        if _same(src, dest, docs_dir):
            continue
        _remove(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(_rendered(src, docs_dir))
        shutil.copymode(src, dest)
        written.append(dest_rel)
    return written


def stale_files(
    target: Path, harnesses: list[str], shipped: Iterable[str]
) -> list[str]:
    """rs- harness files in the target that this version does not ship."""
    dirs = [d for h in harnesses for d in HARNESSES[h]]
    return sorted(set(_entries(target, dirs)) - set(shipped))


def unused_claude_skills(target: Path) -> list[str]:
    """Skill folders an earlier version installed for agents other than Claude."""
    if "claude" in installed_harnesses(target) or linked_skills(target):
        return []
    found = _entries(target, [CLAUDE_SKILLS])
    return sorted({"/".join(PurePosixPath(rel).parts[:3]) for rel in found})


def legacy_files(target: Path) -> list[str]:
    """Pre-prefix harness names still present in the target."""
    return [rel for rel in LEGACY_PATHS if os.path.lexists(target / rel)]


def artifacts_left_behind(target: Path, docs_dir: str) -> list[str]:
    """Directories under docs_dir that still hold documents or the template."""
    dirs = [target / docs_dir / name for name in ARTIFACT_DIRS]
    return [
        path.relative_to(target).as_posix()
        for path in dirs
        if path.is_dir() and any(path.iterdir())
    ]


def installed_harnesses(target: Path) -> list[str]:
    """Harnesses the target already has files of.

    CLAUDE_SKILLS does not count: earlier versions wrote it for every harness.
    """
    return [
        name
        for name, dirs in HARNESSES.items()
        if _entries(target, [d for d in dirs if d != CLAUDE_SKILLS])
    ]


def harnesses_left_behind(target: Path, harnesses: list[str]) -> list[str]:
    """Harnesses the target has installed that are not among these."""
    return [name for name in installed_harnesses(target) if name not in harnesses]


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


def append_gitignore_block(target: Path, docs_dir: str) -> bool:
    path = target / GITIGNORE
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    block = _gitignore_block(docs_dir)
    if block[0] in text.splitlines():
        return False
    if text and not text.endswith("\n"):
        text += "\n"
    if text:
        text += "\n"
    path.write_text(text + "\n".join(block) + "\n", encoding="utf-8")
    return True


def install(
    source: Path,
    target: Path,
    harnesses: list[str],
    force: bool,
    docs_dir: str | None = None,
) -> int:
    """Install into target; docs_dir None keeps the directory recorded there."""
    check_target(target, force)
    replaces_invalid = False
    try:
        previous = recorded_docs_dir(target)
    except InstallRefused:
        if docs_dir is None:
            raise
        previous, replaces_invalid = None, True
    docs_dir = docs_dir or previous or DEFAULT_DOCS_DIR
    files = harness_files(source, harnesses)
    version = harness_version(source)
    # From the harness files alone: the moved template must not replace a skill link.
    replaced = _replaced_links(target, files)
    conflicts = find_conflicts(
        target, planned_writes(target, files, version, docs_dir), replaced, force
    )
    if conflicts:
        raise InstallRefused("nothing was written:\n  " + "\n  ".join(conflicts))
    written = copy_files(target, files, replaced, docs_dir)
    (target / VERSION_FILE).write_text(
        _version_text(version, docs_dir), encoding="utf-8"
    )
    print(f"rs-harness {version}: {len(written)} of {len(files)} files written")
    for rel in written:
        print(f"  wrote {rel}")
    if write_baseline_if_missing(target):
        print(f"  wrote {BASELINE} (first install: current findings recorded)")
    if append_gitignore_block(target, docs_dir):
        print("  appended the rs-harness block to .gitignore")
    if docs_dir != DEFAULT_DOCS_DIR:
        print(f"  brainstorms, plans and run logs go to {docs_dir}/")
    if previous not in (None, docs_dir):
        for rel in artifacts_left_behind(target, previous):
            print(f"warning: the docs directory changed, move or remove by hand: {rel}")
        left = harnesses_left_behind(target, harnesses)
        if left:
            print(
                f"warning: {', '.join(left)} files still use {previous}/; "
                f"to update them: rerun with --only {','.join(left)}"
            )
    if replaces_invalid:
        print(
            f"warning: replaced an invalid docs-dir in {VERSION_FILE}; documents may "
            "remain in the directory used before"
        )
        left = harnesses_left_behind(target, harnesses)
        if left:
            print(
                f"warning: {', '.join(left)} files may still use another directory; "
                f"to update them: rerun with --only {','.join(left)}"
            )
    template = _installed_path(LOG_TEMPLATE, docs_dir)
    if _git(target, "check-ignore", "-q", template).returncode == 0:
        print(
            f"warning: git ignores {template}, so a fresh clone would lack it; "
            f"to track it: git add -f {template}"
        )
    for rel in stale_files(target, harnesses, files):
        print(f"warning: no longer shipped, remove by hand: {rel}")
    for rel in unused_claude_skills(target):
        print(f"warning: only Claude Code uses this now, remove by hand: {rel}")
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


def _docs_dir_option(value: str) -> str:
    try:
        return parse_docs_dir(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def _is_interactive() -> bool:
    """Whether a person can see a question and answer it."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def parse_harness_choice(value: str) -> list[str]:
    """The harnesses named by an answer: menu numbers, names, or "all"."""
    names = list(HARNESSES)
    by_answer = {str(number): name for number, name in enumerate(names, start=1)}
    by_answer |= {name: name for name in names}
    answers = value.replace(",", " ").lower().split()
    if answers == [ALL_CHOICE]:
        return names
    unknown = [answer for answer in answers if answer not in by_answer]
    if unknown or not answers:
        raise ValueError(
            f"choose from 1-{len(names)}, {', '.join(names)} or {ALL_CHOICE}; "
            f"got {value!r}"
        )
    chosen = {by_answer[answer] for answer in answers}
    return [name for name in names if name in chosen]


def ask_harnesses(target: Path) -> list[str]:
    """Ask which coding agents to install for, until the answer is valid."""
    default = installed_harnesses(target) or list(HARNESSES)
    shown = ALL_CHOICE if default == list(HARNESSES) else ",".join(default)
    print("Which coding agents should the harness be installed for?")
    for number, name in enumerate(HARNESSES, start=1):
        print(f"  {number}) {HARNESS_LABELS[name]} ({name})")
    while True:
        answer = input(f'Numbers or names, e.g. "1,3", or "{ALL_CHOICE}" [{shown}]: ')
        if not answer.strip():
            return default
        try:
            return parse_harness_choice(answer)
        except ValueError as exc:
            print(f"  {exc}")


def ask_docs_dir(target: Path) -> str:
    """Ask where generated docs go, until the answer is a valid directory."""
    try:
        default = recorded_docs_dir(target) or DEFAULT_DOCS_DIR
    except InstallRefused:
        print(f"The docs directory recorded in {VERSION_FILE} is invalid; choose one.")
        default = DEFAULT_DOCS_DIR
    print("Where should generated brainstorms, plans and run logs go?")
    while True:
        answer = input(f"Directory, relative to the project root [{default}]: ").strip()
        if not answer:
            return default
        try:
            return parse_docs_dir(answer)
        except ValueError as exc:
            print(f"  {exc}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("target", type=Path, help="the project to install into")
    parser.add_argument(
        "--only",
        type=_harness_list,
        help="comma-separated harnesses: "
        f"{', '.join(HARNESSES)} (default: ask in a terminal, otherwise all four)",
    )
    parser.add_argument(
        "--docs-dir",
        type=_docs_dir_option,
        help="directory, relative to the target, for generated brainstorms, plans "
        "and run logs (default: ask in a terminal, otherwise the one of the last "
        "install, or docs)",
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
    harnesses, docs_dir = args.only, args.docs_dir
    try:
        if _is_interactive() and (harnesses is None or docs_dir is None):
            # Refuse before asking, so the answers are not thrown away.
            check_target(target, args.force)
            try:
                if harnesses is None:
                    harnesses = ask_harnesses(target)
                if docs_dir is None:
                    docs_dir = ask_docs_dir(target)
            except (EOFError, KeyboardInterrupt):
                print("\ncancelled: nothing was written", file=sys.stderr)
                return 130
        return install(ROOT, target, harnesses or list(HARNESSES), args.force, docs_dir)
    except InstallRefused as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
