import shutil
import subprocess
from pathlib import Path

import pytest

import install

REAL_CHECK_CONVENTIONS = Path(install.__file__).parent / "check_conventions.py"
HARNESS_TAG = "v1.2.0"
PROJECT_INSTRUCTIONS = "# My project\nRun `npm test`.\n"
ALL_HARNESSES = list(install.HARNESSES)
ARTIFACT_PATHS = (
    "`docs/plans/x.md` <repo_root>/docs/brainstorming/ docs/harness_logs/*/a.md\n"
    "Follow `docs/harness_logs/TEMPLATE.md`; leave out `docs/`.\n"
    "Not generated: docs/guide/x.md mydocs/plans/x.md docs/plans_old/x.md\n"
)
LINKED_HARNESSES = pytest.mark.parametrize(
    ("harness", "skills"),
    [("opencode", ".opencode/skills"), ("antigravity", ".agents/skills")],
    ids=["OpenCode", "Antigravity"],
)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
    )


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _commit_all(repo: Path) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "c")


def _install_linked_skill(target: Path, skills: str = ".opencode/skills") -> None:
    """A skill as earlier versions installed it: a link to Claude's."""
    _write(target, ".claude/skills/rs-skill/SKILL.md", "old skill\n")
    link = target / skills / "rs-skill"
    link.parent.mkdir(parents=True)
    link.symlink_to("../../.claude/skills/rs-skill")
    _commit_all(target)


def _answer(
    monkeypatch, *answers: str, ended_by: type[BaseException] = EOFError
) -> list[str]:
    """Run as if in a terminal, typing these answers; returns the prompts shown."""
    remaining = list(answers)
    prompts: list[str] = []

    def fake_input(prompt: str = "") -> str:
        prompts.append(prompt)
        if not remaining:
            raise ended_by
        return remaining.pop(0)

    monkeypatch.setattr(install, "_is_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", fake_input)
    return prompts


@pytest.fixture
def source(tmp_path: Path) -> Path:
    """A tagged harness checkout with one file per harness path kind."""
    root = tmp_path / "harness"
    for rel, text in {
        ".claude/commands/rs-cmd.md": "claude command\n",
        ".claude/agents/rs-agent.md": "claude agent\n",
        ".claude/skills/rs-skill/SKILL.md": "shared skill\n",
        ".github/prompts/rs-cmd.prompt.md": "copilot prompt\n",
        ".opencode/command/rs-cmd.md": "opencode command\n",
        "scripts/log_metrics.py": "# metrics\n",
        "docs/harness_logs/TEMPLATE.md": "template\n",
        "CLAUDE.md": "# Harness development\n",
    }.items():
        _write(root, rel, text)
    for skills in install.LINKED_SKILL_DIRS:
        (root / skills).mkdir(parents=True)
        (root / skills / "rs-skill").symlink_to("../../.claude/skills/rs-skill")
    shutil.copy(REAL_CHECK_CONVENTIONS, root / "scripts/check_conventions.py")
    _git(root, "init", "-q")
    _commit_all(root)
    _git(root, "tag", HARNESS_TAG)
    return root


@pytest.fixture
def target(tmp_path: Path) -> Path:
    """A clean project with its own instructions."""
    root = tmp_path / "project"
    _write(root, "CLAUDE.md", PROJECT_INSTRUCTIONS)
    _git(root, "init", "-q")
    _commit_all(root)
    return root


def test_a_target_outside_git_is_refused(source: Path, tmp_path: Path):
    """Overwrites have no backup, so without git they could not be undone."""
    # Arrange
    plain = tmp_path / "plain"
    plain.mkdir()

    # Act + Assert
    with pytest.raises(install.InstallRefused, match="not a git work tree"):
        install.install(source, plain, ALL_HARNESSES, force=False)
    assert list(plain.iterdir()) == []


def test_a_target_with_uncommitted_changes_is_refused(source: Path, target: Path):
    """A local edit not yet in git would be lost for good if overwritten."""
    # Arrange
    _write(target, "notes.txt", "work in progress\n")

    # Act + Assert
    with pytest.raises(install.InstallRefused, match="uncommitted changes"):
        install.install(source, target, ALL_HARNESSES, force=False)
    assert not (target / ".claude").exists()


def test_force_installs_over_uncommitted_changes(source: Path, target: Path):
    """--force is the user saying they accept the risk."""
    # Arrange
    _write(target, "notes.txt", "work in progress\n")

    # Act
    install.install(source, target, ALL_HARNESSES, force=True)

    # Assert
    assert (target / ".claude/commands/rs-cmd.md").read_text() == "claude command\n"


def test_only_claude_writes_claude_and_shared_files_but_no_other_harness(
    source: Path, target: Path
):
    """A Claude-only project should not gain Copilot or OpenCode folders."""
    # Arrange
    harnesses = ["claude"]

    # Act
    install.install(source, target, harnesses, force=False)

    # Assert
    assert (target / ".claude/commands/rs-cmd.md").exists()
    assert (target / ".claude/skills/rs-skill/SKILL.md").exists()
    assert (target / "scripts/log_metrics.py").exists()
    assert not (target / ".github/prompts").exists()
    assert not (target / ".opencode").exists()


def test_a_changed_harness_file_is_overwritten(source: Path, target: Path):
    """The harness owns its files: an update replaces a local edit to one."""
    # Arrange
    _write(target, ".claude/commands/rs-cmd.md", "local edit\n")
    _commit_all(target)

    # Act
    install.install(source, target, ALL_HARNESSES, force=False)

    # Assert
    assert (target / ".claude/commands/rs-cmd.md").read_text() == "claude command\n"


def test_the_projects_own_instructions_are_never_written(source: Path, target: Path):
    """The commands read the project's CLAUDE.md for its build and test commands."""
    # Arrange
    harnesses = ALL_HARNESSES

    # Act
    install.install(source, target, harnesses, force=False)

    # Assert
    assert (target / "CLAUDE.md").read_text() == PROJECT_INSTRUCTIONS


@pytest.mark.parametrize("harness", ["opencode", "copilot", "antigravity"])
def test_an_agent_other_than_claude_gets_no_claude_folder(
    source: Path, target: Path, harness: str
):
    """Each agent's files stand alone, so choosing one brings in no other."""
    # Arrange
    harnesses = [harness]

    # Act
    install.install(source, target, harnesses, force=False)

    # Assert
    assert install.installed_harnesses(target) == harnesses
    assert not (target / ".claude").exists()


@LINKED_HARNESSES
def test_a_linked_skill_is_installed_as_a_real_copy(
    source: Path, target: Path, harness: str, skills: str
):
    """A link into .claude/skills would break without Claude's files."""
    # Arrange
    skill = target / skills / "rs-skill"

    # Act
    install.install(source, target, [harness], force=False)

    # Assert
    assert not skill.is_symlink()
    assert not (skill / "SKILL.md").is_symlink()
    assert (skill / "SKILL.md").read_text() == "shared skill\n"


@LINKED_HARNESSES
def test_an_update_replaces_an_earlier_skill_link_and_keeps_its_target(
    source: Path, target: Path, harness: str, skills: str
):
    """Writing through the old link would change Claude's copy, not this agent's."""
    # Arrange
    _install_linked_skill(target, skills)

    # Act
    install.install(source, target, [harness], force=False)

    # Assert
    skill = target / skills / "rs-skill"
    assert not skill.is_symlink()
    assert (skill / "SKILL.md").read_text() == "shared skill\n"
    assert (target / ".claude/skills/rs-skill/SKILL.md").read_text() == "old skill\n"


def test_a_skill_link_the_installer_did_not_write_is_refused(
    source: Path, target: Path
):
    """A link to somewhere else is the project's own choice, not an old install."""
    # Arrange
    link = target / ".opencode/skills/rs-skill"
    _write(target, "my-skill/SKILL.md", "project skill\n")
    link.parent.mkdir(parents=True)
    link.symlink_to("../../my-skill")
    _commit_all(target)

    # Act + Assert
    with pytest.raises(install.InstallRefused, match=r"\.opencode/skills/rs-skill"):
        install.install(source, target, ["opencode"], force=True)
    assert link.is_symlink()
    assert (target / "my-skill/SKILL.md").read_text() == "project skill\n"


def test_a_skill_link_git_does_not_track_is_refused_and_kept(
    source: Path, target: Path
):
    """git could not bring the link back, as with any other ignored file."""
    # Arrange
    _write(target, ".gitignore", ".opencode/\n")
    _install_linked_skill(target)

    # Act + Assert
    with pytest.raises(install.InstallRefused, match="a link not tracked by git"):
        install.install(source, target, ["opencode"], force=False)
    assert (target / ".opencode/skills/rs-skill").is_symlink()
    assert not (target / install.VERSION_FILE).exists()


def test_a_docs_dir_inside_an_earlier_skill_link_is_refused(source: Path, target: Path):
    """The template would go through the link into Claude's skill folder."""
    # Arrange
    _install_linked_skill(target)
    docs_dir = ".opencode/skills/rs-skill"

    # Act + Assert
    with pytest.raises(install.InstallRefused, match=f"{docs_dir}: in the way"):
        install.install(source, target, ["claude"], force=False, docs_dir=docs_dir)
    assert (target / docs_dir).is_symlink()
    assert not (target / ".claude/skills/rs-skill/harness_logs").exists()


@pytest.mark.parametrize(
    ("skills", "harnesses", "listed"),
    [
        (".opencode/skills", ["opencode"], True),
        (".agents/skills", ["antigravity"], True),
        (".opencode/skills", ["copilot"], False),
        (".agents/skills", ["copilot"], False),
        (".opencode/skills", ["claude"], False),
    ],
    ids=[
        "last OpenCode link replaced",
        "last Antigravity link replaced",
        "OpenCode still links to it",
        "Antigravity still links to it",
        "Claude uses it",
    ],
)
def test_claude_skills_are_listed_for_removal_only_once_nothing_uses_them(
    source: Path,
    target: Path,
    capsys,
    skills: str,
    harnesses: list[str],
    listed: bool,
):
    """Earlier versions wrote them for every agent; removing them too soon breaks one."""
    # Arrange
    _install_linked_skill(target, skills)

    # Act
    install.install(source, target, harnesses, force=False)

    # Assert
    warning = "only Claude Code uses this now, remove by hand: .claude/skills/rs-skill"
    assert (warning in capsys.readouterr().out) is listed
    assert (target / ".claude/skills/rs-skill/SKILL.md").exists()


def test_leftover_claude_skills_do_not_count_as_an_installed_claude(target: Path):
    """Enter on an update would otherwise add Claude to a project that never chose it."""
    # Arrange
    _install_linked_skill(target)

    # Act
    installed = install.installed_harnesses(target)

    # Assert
    assert installed == ["opencode"]


def test_a_harness_file_no_longer_shipped_is_listed_not_deleted(
    source: Path, target: Path, capsys
):
    """The installer never deletes; removing a retired command is the user's call."""
    # Arrange
    _write(target, ".claude/commands/rs-retired.md", "old command\n")
    _commit_all(target)

    # Act
    install.install(source, target, ALL_HARNESSES, force=False)

    # Assert
    assert (target / ".claude/commands/rs-retired.md").exists()
    assert (
        "no longer shipped, remove by hand: .claude/commands/rs-retired.md"
        in capsys.readouterr().out
    )


def test_a_copy_under_its_pre_prefix_name_is_listed_not_deleted(
    source: Path, target: Path, capsys
):
    """A pre-rename unit-tests skill would sit beside rs-unit-tests, unseen by the prefix rule."""
    # Arrange
    _write(target, ".claude/skills/unit-tests/SKILL.md", "old skill\n")
    _commit_all(target)

    # Act
    install.install(source, target, ALL_HARNESSES, force=False)

    # Assert
    assert (target / ".claude/skills/unit-tests/SKILL.md").exists()
    assert (
        "before the rs- prefix, remove by hand: .claude/skills/unit-tests"
        in capsys.readouterr().out
    )


def test_the_harness_version_is_recorded_from_its_git_tag(source: Path, target: Path):
    """A project can tell which harness release it runs."""
    # Arrange
    version_file = target / install.VERSION_FILE

    # Act
    install.install(source, target, ALL_HARNESSES, force=False)

    # Assert
    assert version_file.read_text() == f"{HARNESS_TAG}\n"


def test_a_first_install_records_the_projects_current_findings(
    source: Path, target: Path
):
    """Without a baseline, check_conventions would fail on day one for old code."""
    # Arrange
    _write(target, "tests/test_old.py", "def test_old():\n    assert True\n")
    _commit_all(target)

    # Act
    install.install(source, target, ALL_HARNESSES, force=False)

    # Assert
    assert (target / install.BASELINE).read_text() == (
        "test-sections tests/test_old.py::test_old\n"
    )


def test_an_existing_baseline_is_kept(source: Path, target: Path):
    """Rewriting it on update would silently accept every new offender."""
    # Arrange
    _write(target, "tests/test_new.py", "def test_new():\n    assert True\n")
    _write(target, install.BASELINE, "")
    _commit_all(target)

    # Act
    install.install(source, target, ALL_HARNESSES, force=False)

    # Assert
    assert (target / install.BASELINE).read_text() == ""


def test_the_gitignore_block_is_appended_once(source: Path, target: Path):
    """Run logs and plans must not land in commits, and a rerun must not repeat the block."""
    # Arrange
    _write(target, ".gitignore", "node_modules/")
    _commit_all(target)
    install.install(source, target, ALL_HARNESSES, force=False)
    _commit_all(target)

    # Act
    install.install(source, target, ALL_HARNESSES, force=False)

    # Assert
    text = (target / ".gitignore").read_text()
    assert text.startswith("node_modules/\n\n# rs-harness\n")
    assert text.count("# rs-harness") == 1


def test_an_unknown_harness_name_is_rejected(capsys):
    """A typo in --only must not quietly install nothing."""
    # Arrange
    argv = ["somewhere", "--only", "claude,cursor"]

    # Act + Assert
    with pytest.raises(SystemExit) as exit_info:
        install.main(argv)
    assert exit_info.value.code == 2
    assert (
        "choose from claude, opencode, copilot, antigravity" in capsys.readouterr().err
    )


@pytest.mark.parametrize("force", [False, True], ids=["default", "with --force"])
def test_a_directory_where_a_harness_file_goes_is_refused_and_kept(
    source: Path, target: Path, force: bool
):
    """The installer never deletes, so a project directory in the way stops it."""
    # Arrange
    _write(target, ".claude/commands/rs-cmd.md/keep.txt", "project file\n")
    _commit_all(target)

    # Act + Assert
    with pytest.raises(install.InstallRefused, match=r"\.claude/commands/rs-cmd\.md"):
        install.install(source, target, ALL_HARNESSES, force=force)
    assert (target / ".claude/commands/rs-cmd.md/keep.txt").exists()
    assert not (target / ".claude/agents").exists()


def test_a_file_on_the_path_to_a_harness_file_is_refused(source: Path, target: Path):
    """A file named like a skill folder cannot hold the skill and must not be removed."""
    # Arrange
    _write(target, ".claude/skills/rs-skill", "project file\n")
    _commit_all(target)

    # Act + Assert
    with pytest.raises(install.InstallRefused, match=r"\.claude/skills/rs-skill"):
        install.install(source, target, ALL_HARNESSES, force=False)
    assert (target / ".claude/skills/rs-skill").read_text() == "project file\n"


def test_an_ignored_file_in_the_way_is_refused_and_kept(source: Path, target: Path):
    """git status stays clean over an ignored file, and git has no copy to restore it."""
    # Arrange
    _write(target, ".gitignore", "scripts/log_metrics.py\n")
    _commit_all(target)
    _write(target, "scripts/log_metrics.py", "project's own metrics\n")

    # Act + Assert
    with pytest.raises(install.InstallRefused, match="scripts/log_metrics.py"):
        install.install(source, target, ALL_HARNESSES, force=False)
    assert (target / "scripts/log_metrics.py").read_text() == "project's own metrics\n"
    assert not (target / ".claude").exists()


def test_force_overwrites_an_ignored_file(source: Path, target: Path):
    """--force is the user accepting that git cannot bring the file back."""
    # Arrange
    _write(target, ".gitignore", "scripts/log_metrics.py\n")
    _commit_all(target)
    _write(target, "scripts/log_metrics.py", "project's own metrics\n")

    # Act
    install.install(source, target, ALL_HARNESSES, force=True)

    # Assert
    assert (target / "scripts/log_metrics.py").read_text() == "# metrics\n"


def test_an_ignored_version_file_that_differs_is_refused(source: Path, target: Path):
    """The version file is a planned write too, so it gets the same protection."""
    # Arrange
    _write(target, ".gitignore", f"{install.VERSION_FILE}\n")
    _commit_all(target)
    _write(target, install.VERSION_FILE, "hand-written note\n")

    # Act + Assert
    with pytest.raises(install.InstallRefused, match=install.VERSION_FILE):
        install.install(source, target, ALL_HARNESSES, force=False)
    assert (target / install.VERSION_FILE).read_text() == "hand-written note\n"


def test_untracked_work_hidden_by_local_git_config_is_still_refused(
    source: Path, target: Path
):
    """status.showUntrackedFiles=no must not make a dirty project look clean."""
    # Arrange
    _git(target, "config", "status.showUntrackedFiles", "no")
    _write(target, "notes.txt", "work in progress\n")

    # Act + Assert
    with pytest.raises(install.InstallRefused, match="uncommitted changes"):
        install.install(source, target, ALL_HARNESSES, force=False)


def test_a_failing_git_status_is_refused(source: Path, target: Path, monkeypatch):
    """A status that errors says nothing about the tree, so it must not read as clean."""
    # Arrange
    real_git = install._git

    def failing_status(cwd: Path, *args: str) -> subprocess.CompletedProcess:
        if args[0] == "status":
            return subprocess.CompletedProcess(args, 128, "", "fatal: index broken\n")
        return real_git(cwd, *args)

    monkeypatch.setattr(install, "_git", failing_status)

    # Act + Assert
    with pytest.raises(install.InstallRefused, match="fatal: index broken"):
        install.install(source, target, ALL_HARNESSES, force=False)
    assert not (target / ".claude").exists()


def test_a_rerun_rewrites_nothing(source: Path, target: Path, capsys):
    """An update with nothing new must leave the project clean."""
    # Arrange
    install.install(source, target, ALL_HARNESSES, force=False)
    _commit_all(target)
    capsys.readouterr()

    # Act
    install.install(source, target, ALL_HARNESSES, force=False)

    # Assert
    assert capsys.readouterr().out.startswith(f"rs-harness {HARNESS_TAG}: 0 of ")


@pytest.mark.parametrize("force", [False, True], ids=["default", "with --force"])
def test_a_tracked_version_file_link_is_refused_and_its_target_kept(
    source: Path, target: Path, force: bool
):
    """The version file is written in place, so a link would truncate what it points to."""
    # Arrange
    (target / install.VERSION_FILE).symlink_to("CLAUDE.md")
    _commit_all(target)

    # Act + Assert
    with pytest.raises(
        install.InstallRefused, match=r"\.rs-harness-version: a symlink"
    ):
        install.install(source, target, ALL_HARNESSES, force=force)
    assert (target / "CLAUDE.md").read_text() == PROJECT_INSTRUCTIONS
    assert not (target / ".claude").exists()


@pytest.mark.parametrize("force", [False, True], ids=["default", "with --force"])
def test_a_dangling_baseline_link_is_refused_before_any_write(
    source: Path, target: Path, tmp_path: Path, force: bool
):
    """The baseline is written through its path, so a dangling link writes outside the project."""
    # Arrange
    outside = tmp_path / "outside.txt"
    _write(target, "scripts/.keep", "")
    (target / install.BASELINE).symlink_to(outside)
    _commit_all(target)

    # Act + Assert
    with pytest.raises(
        install.InstallRefused, match="conventions_baseline.txt: a symlink"
    ):
        install.install(source, target, ALL_HARNESSES, force=force)
    assert not outside.exists()
    assert not (target / ".claude").exists()


def test_a_gitignore_link_is_refused_and_its_target_kept(
    source: Path, target: Path, tmp_path: Path
):
    """Appending the block through a link would change a file outside the project."""
    # Arrange
    outside = tmp_path / "shared.gitignore"
    outside.write_text("node_modules/\n")
    (target / ".gitignore").symlink_to(outside)
    _commit_all(target)

    # Act + Assert
    with pytest.raises(install.InstallRefused, match=r"\.gitignore: a symlink"):
        install.install(source, target, ALL_HARNESSES, force=True)
    assert outside.read_text() == "node_modules/\n"


def test_a_gitignore_directory_is_refused_before_harness_files_are_copied(
    source: Path, target: Path
):
    """The block is appended last, so a .gitignore it cannot write must stop the install first."""
    # Arrange
    _write(target, ".gitignore/keep.txt", "project file\n")
    _commit_all(target)

    # Act + Assert
    with pytest.raises(install.InstallRefused, match=r"\.gitignore: a directory"):
        install.install(source, target, ALL_HARNESSES, force=False)
    assert not (target / ".claude").exists()


def test_a_non_utf8_gitignore_is_refused_before_harness_files_are_copied(
    source: Path, target: Path
):
    """Reading it only after the copy would leave a half-finished install."""
    # Arrange
    (target / ".gitignore").write_bytes(b"caf\xe9/\n")
    _commit_all(target)

    # Act + Assert
    with pytest.raises(install.InstallRefused, match="not UTF-8"):
        install.install(source, target, ALL_HARNESSES, force=False)
    assert not (target / ".claude").exists()


def test_an_ignored_gitignore_without_the_block_is_refused(source: Path, target: Path):
    """git has no copy of an ignored .gitignore, so changing it needs --force."""
    # Arrange
    _git(target, "rm", "-q", "--cached", "--ignore-unmatch", ".gitignore")
    (target / ".git/info").mkdir(exist_ok=True)
    (target / ".git/info/exclude").write_text(".gitignore\n")
    _write(target, ".gitignore", "node_modules/\n")

    # Act + Assert
    with pytest.raises(install.InstallRefused, match=r"\.gitignore: not tracked"):
        install.install(source, target, ALL_HARNESSES, force=False)
    assert (target / ".gitignore").read_text() == "node_modules/\n"


def test_an_untracked_file_in_the_harness_checkout_is_not_shipped(
    source: Path, target: Path
):
    """A local scratch file is not part of the release the version file names."""
    # Arrange
    _write(source, ".claude/skills/rs-skill/scratch.md", "local notes\n")

    # Act
    install.install(source, target, ALL_HARNESSES, force=False)

    # Assert
    for skills in (".claude/skills", *install.LINKED_SKILL_DIRS):
        assert (target / skills / "rs-skill/SKILL.md").exists()
        assert not (target / skills / "rs-skill/scratch.md").exists()


def test_a_broken_link_in_the_harness_checkout_is_refused_before_any_write(
    source: Path, target: Path
):
    """Failing on it halfway through the copy would leave half an install."""
    # Arrange
    link = source / ".opencode/skills/rs-gone"
    link.symlink_to("../../.claude/skills/rs-gone")
    _commit_all(source)

    # Act + Assert
    with pytest.raises(install.InstallRefused, match="rs-gone in the harness checkout"):
        install.install(source, target, ["opencode"], force=False)
    assert not (target / ".opencode").exists()


def test_a_harness_copy_outside_git_ships_every_file(source: Path, target: Path):
    """Without git there is no tracked list, so the files on disk are the release."""
    # Arrange
    shutil.rmtree(source / ".git")
    _write(source, ".claude/skills/rs-skill/extra.md", "extra\n")

    # Act
    install.install(source, target, ALL_HARNESSES, force=False)

    # Assert
    assert (target / ".claude/skills/rs-skill/extra.md").read_text() == "extra\n"


def test_a_failing_baseline_run_is_reported_with_its_stderr(source: Path, target: Path):
    """A bare traceback would hide why it failed and that files were already written."""
    # Arrange
    _write(source, "scripts/check_conventions.py", "import sys\nsys.exit('boom')\n")

    # Act + Assert
    with pytest.raises(install.InstallRefused, match="already written.*boom"):
        install.install(source, target, ALL_HARNESSES, force=False)


def test_a_docs_dir_moves_generated_paths_and_the_template_but_not_other_docs(
    source: Path, target: Path
):
    """Everything the harness keeps in `docs/` moves; the rest of `docs/` is the project's."""
    # Arrange
    _write(source, ".claude/commands/rs-cmd.md", ARTIFACT_PATHS)

    # Act
    install.install(source, target, ALL_HARNESSES, force=False, docs_dir="tmp/docs")

    # Assert
    assert (target / ".claude/commands/rs-cmd.md").read_text() == (
        "`tmp/docs/plans/x.md` <repo_root>/tmp/docs/brainstorming/ "
        "tmp/docs/harness_logs/*/a.md\n"
        "Follow `tmp/docs/harness_logs/TEMPLATE.md`; leave out `docs/`.\n"
        "Not generated: docs/guide/x.md mydocs/plans/x.md docs/plans_old/x.md\n"
    )
    assert (target / "tmp/docs/harness_logs/TEMPLATE.md").read_text() == "template\n"
    assert not (target / "docs").exists()


def test_the_default_install_copies_generated_paths_unchanged(
    source: Path, target: Path
):
    """Projects that never ask for a docs directory keep `docs/`."""
    # Arrange
    _write(source, ".claude/commands/rs-cmd.md", ARTIFACT_PATHS)

    # Act
    install.install(source, target, ALL_HARNESSES, force=False)

    # Assert
    assert (target / ".claude/commands/rs-cmd.md").read_text() == ARTIFACT_PATHS


def test_an_update_without_the_option_keeps_the_docs_dir(
    source: Path, target: Path, capsys
):
    """Forgetting the option on an update must not send plans back to `docs/`."""
    # Arrange
    _write(source, ".claude/commands/rs-cmd.md", ARTIFACT_PATHS)
    _commit_all(source)
    install.install(source, target, ALL_HARNESSES, force=False, docs_dir="tmp/docs")
    _commit_all(target)
    capsys.readouterr()

    # Act
    install.install(source, target, ALL_HARNESSES, force=False)

    # Assert
    assert ": 0 of " in capsys.readouterr().out
    assert "`tmp/docs/plans/" in (target / ".claude/commands/rs-cmd.md").read_text()
    assert (target / install.VERSION_FILE).read_text().endswith("docs-dir: tmp/docs\n")


def test_a_docs_dir_is_ignored_once_and_the_projects_own_docs_are_not(
    source: Path, target: Path
):
    """A project may move the files because `docs/plans/` is its own, tracked folder."""
    # Arrange
    install.install(source, target, ALL_HARNESSES, force=False, docs_dir="tmp/docs")
    _commit_all(target)

    # Act
    install.install(source, target, ALL_HARNESSES, force=False)

    # Assert
    lines = (target / ".gitignore").read_text().splitlines()
    assert lines.count("tmp/docs/plans/") == 1
    assert {"tmp/docs/brainstorming/", "tmp/docs/harness_logs/*"} < set(lines)
    assert "!tmp/docs/harness_logs/TEMPLATE.md" in lines
    assert not [line for line in lines if line.lstrip("!").startswith("docs/")]


def test_changing_the_docs_dir_ignores_the_new_one_and_lists_old_documents(
    source: Path, target: Path, capsys
):
    """Old plans stay where they are, so the user must hear that they were left."""
    # Arrange
    install.install(source, target, ALL_HARNESSES, force=False)
    _commit_all(target)
    _write(target, "docs/plans/old.md", "old plan\n")
    (target / "docs/brainstorming").mkdir()

    # Act
    install.install(source, target, ALL_HARNESSES, force=False, docs_dir="tmp/docs")

    # Assert
    out = capsys.readouterr().out
    assert "move or remove by hand: docs/plans" in out
    assert "move or remove by hand: docs/harness_logs" in out
    assert "move or remove by hand: docs/brainstorming" not in out
    assert (target / "docs/plans/old.md").exists()
    assert "tmp/docs/plans/" in (target / ".gitignore").read_text().splitlines()


def test_changing_the_docs_dir_names_installed_harnesses_left_on_the_old_one(
    source: Path, target: Path, capsys
):
    """A partial reinstall leaves the other harnesses writing to the old directory."""
    # Arrange
    install.install(source, target, ["claude", "copilot"], force=False)
    _commit_all(target)
    capsys.readouterr()

    # Act
    install.install(source, target, ["claude"], force=False, docs_dir="tmp/docs")

    # Assert
    out = capsys.readouterr().out
    assert "warning: copilot files still use docs/" in out
    assert "rerun with --only copilot\n" in out


def test_the_default_docs_dir_can_be_restored(source: Path, target: Path):
    """`--docs-dir docs` is the way back from a recorded directory."""
    # Arrange
    _write(source, ".claude/commands/rs-cmd.md", ARTIFACT_PATHS)
    _commit_all(source)
    install.install(source, target, ALL_HARNESSES, force=False, docs_dir="tmp/docs")
    _commit_all(target)

    # Act
    install.install(source, target, ALL_HARNESSES, force=False, docs_dir="docs")

    # Assert
    assert (target / ".claude/commands/rs-cmd.md").read_text() == ARTIFACT_PATHS
    assert "docs-dir" not in (target / install.VERSION_FILE).read_text()
    assert "docs/plans/" in (target / ".gitignore").read_text().splitlines()


def test_a_docs_dir_is_normalized():
    """Shell completion adds a trailing slash, which would double in every path."""
    # Arrange
    value = "./tmp/docs/"

    # Act
    parsed = install.parse_docs_dir(value)

    # Assert
    assert parsed == "tmp/docs"


@pytest.mark.parametrize(
    "value",
    [
        "/tmp/docs",
        "../docs",
        "a/../../b",
        ".",
        "",
        "a b",
        "-docs",
        ".git",
        "sub/.GIT/docs",
    ],
    ids=[
        "absolute",
        "parent escape",
        "nested parent escape",
        "project root",
        "empty",
        "whitespace",
        "leading dash",
        "git directory",
        "nested git directory in capitals",
    ],
)
def test_a_docs_dir_outside_the_project_or_unsafe_to_write_is_rejected(
    value: str, capsys
):
    """The path lands in shell commands and .gitignore, and must stay in the project."""
    # Arrange
    argv = ["somewhere", f"--docs-dir={value}"]

    # Act + Assert
    with pytest.raises(SystemExit) as exit_info:
        install.main(argv)
    assert exit_info.value.code == 2
    assert "relative to the project root" in capsys.readouterr().err


@pytest.mark.parametrize(
    "docs_dir",
    [install.VERSION_FILE, "scripts/log_metrics.py"],
    ids=["version file", "shipped script"],
)
def test_a_docs_dir_named_like_an_installed_file_is_refused_before_any_write(
    source: Path, target: Path, docs_dir: str
):
    """One path cannot be both a file and a folder, so the install would stop halfway."""
    # Arrange
    before = sorted(target.iterdir())

    # Act + Assert
    with pytest.raises(install.InstallRefused, match="choose another --docs-dir"):
        install.install(source, target, ALL_HARNESSES, force=True, docs_dir=docs_dir)
    assert sorted(target.iterdir()) == before


def test_an_invalid_recorded_docs_dir_is_refused_before_any_write(
    source: Path, target: Path
):
    """The version file can be edited by hand, so its path gets the same check."""
    # Arrange
    _write(target, install.VERSION_FILE, "v1\ndocs-dir: ../outside\n")
    _commit_all(target)

    # Act + Assert
    with pytest.raises(install.InstallRefused, match="nothing was written.*--docs-dir"):
        install.install(source, target, ALL_HARNESSES, force=False)
    assert not (target / ".claude").exists()


def test_an_invalid_recorded_docs_dir_is_replaced_by_the_option(
    source: Path, target: Path, capsys
):
    """The option must repair the file, or the only way out is to edit it by hand."""
    # Arrange
    install.install(source, target, ["claude", "copilot"], force=False)
    _write(target, install.VERSION_FILE, "v1\ndocs-dir: ../outside\n")
    _commit_all(target)
    capsys.readouterr()

    # Act
    install.install(source, target, ["claude"], force=False, docs_dir="tmp/docs")

    # Assert
    out = capsys.readouterr().out
    assert "warning: replaced an invalid docs-dir" in out
    assert "rerun with --only copilot\n" in out
    assert install.recorded_docs_dir(target) == "tmp/docs"


@pytest.mark.parametrize(
    ("ignored", "warned"),
    [("tmp/\n", True), ("node_modules/\n", False)],
    ids=["parent directory ignored", "unrelated directory ignored"],
)
def test_a_template_git_cannot_see_is_reported(
    source: Path, target: Path, capsys, ignored: str, warned: bool
):
    """An ignored parent beats the block's `!` line, so a fresh clone would lack the file."""
    # Arrange
    _write(target, ".gitignore", ignored)
    _commit_all(target)

    # Act
    install.install(source, target, ALL_HARNESSES, force=False, docs_dir="tmp/docs")

    # Assert
    hint = "git add -f tmp/docs/harness_logs/TEMPLATE.md"
    assert (hint in capsys.readouterr().out) is warned


def test_a_template_added_to_git_by_hand_is_updated_without_force(
    source: Path, target: Path, capsys
):
    """Following the hint once must be enough for later updates."""
    # Arrange
    _write(target, ".gitignore", "tmp/\n")
    _commit_all(target)
    install.install(source, target, ALL_HARNESSES, force=False, docs_dir="tmp/docs")
    _git(target, "add", "-f", "tmp/docs/harness_logs/TEMPLATE.md")
    _commit_all(target)
    _write(source, "docs/harness_logs/TEMPLATE.md", "new template\n")
    capsys.readouterr()

    # Act
    install.install(source, target, ALL_HARNESSES, force=False)

    # Assert
    template = target / "tmp/docs/harness_logs/TEMPLATE.md"
    assert template.read_text() == "new template\n"
    assert "git add -f" not in capsys.readouterr().out


def test_a_terminal_install_asks_for_the_agents_and_the_docs_dir(
    source: Path, target: Path, monkeypatch
):
    """Someone who does not know the options still gets to choose both."""
    # Arrange
    monkeypatch.setattr(install, "ROOT", source)
    _answer(monkeypatch, "3", "tmp/docs")

    # Act
    code = install.main([str(target)])

    # Assert
    assert code == 0
    assert install.installed_harnesses(target) == ["copilot"]
    assert install.recorded_docs_dir(target) == "tmp/docs"


def test_enter_keeps_the_installed_agents_and_docs_dir(
    source: Path, target: Path, monkeypatch
):
    """An update by pressing Enter must not add agents or move the docs."""
    # Arrange
    monkeypatch.setattr(install, "ROOT", source)
    install.install(
        source, target, ["claude", "copilot"], force=False, docs_dir="tmp/docs"
    )
    _commit_all(target)
    prompts = _answer(monkeypatch, "", "")

    # Act
    code = install.main([str(target)])

    # Assert
    assert code == 0
    assert "[claude,copilot]" in prompts[0]
    assert "[tmp/docs]" in prompts[1]
    assert install.installed_harnesses(target) == ["claude", "copilot"]
    assert install.recorded_docs_dir(target) == "tmp/docs"


def test_enter_on_a_first_install_takes_all_agents_and_docs(
    source: Path, target: Path, monkeypatch
):
    """The defaults match an install outside a terminal."""
    # Arrange
    monkeypatch.setattr(install, "ROOT", source)
    _answer(monkeypatch, "", "")

    # Act
    install.main([str(target)])

    # Assert
    assert install.installed_harnesses(target) == ALL_HARNESSES
    assert install.recorded_docs_dir(target) == "docs"


@pytest.mark.parametrize(
    ("options", "asked"),
    [
        (["--only", "claude"], ["Directory,"]),
        (["--docs-dir", "tmp/docs"], ["Numbers"]),
        (["--only", "claude", "--docs-dir", "tmp/docs"], []),
    ],
    ids=["agents given", "docs dir given", "both given"],
)
def test_an_option_answers_its_question_in_advance(
    source: Path, target: Path, monkeypatch, options: list[str], asked: list[str]
):
    """Asking again for what the command line already says would be noise."""
    # Arrange
    monkeypatch.setattr(install, "ROOT", source)
    prompts = _answer(monkeypatch, "", "")

    # Act
    install.main([str(target), *options])

    # Assert
    assert [prompt.split()[0] for prompt in prompts] == asked


def test_nothing_is_asked_outside_a_terminal(source: Path, target: Path, monkeypatch):
    """A CI job has nobody to answer, so a question would hang or fail it."""
    # Arrange
    monkeypatch.setattr(install, "ROOT", source)
    prompts = _answer(monkeypatch)
    monkeypatch.setattr(install, "_is_interactive", lambda: False)

    # Act
    code = install.main([str(target)])

    # Assert
    assert code == 0
    assert prompts == []
    assert install.installed_harnesses(target) == ALL_HARNESSES


def test_an_invalid_answer_is_asked_again(
    source: Path, target: Path, monkeypatch, capsys
):
    """A typo should cost one more line, not a rerun."""
    # Arrange
    monkeypatch.setattr(install, "ROOT", source)
    _answer(monkeypatch, "cursor", "claude", "../outside", "notes")

    # Act
    install.main([str(target)])

    # Assert
    out = capsys.readouterr().out
    assert "got 'cursor'" in out
    assert "got '../outside'" in out
    assert install.installed_harnesses(target) == ["claude"]
    assert install.recorded_docs_dir(target) == "notes"


@pytest.mark.parametrize("key", [EOFError, KeyboardInterrupt], ids=["Ctrl-D", "Ctrl-C"])
def test_leaving_a_question_cancels_before_any_write(
    source: Path, target: Path, monkeypatch, capsys, key: type[BaseException]
):
    """Either key halfway through is a way out, not half an install."""
    # Arrange
    monkeypatch.setattr(install, "ROOT", source)
    _answer(monkeypatch, "all", ended_by=key)

    # Act
    code = install.main([str(target)])

    # Assert
    assert code == 130
    assert "nothing was written" in capsys.readouterr().err
    assert not (target / ".claude").exists()


def test_a_dirty_target_is_refused_before_any_question(
    source: Path, target: Path, monkeypatch
):
    """Answers given to an install that cannot start would be wasted."""
    # Arrange
    monkeypatch.setattr(install, "ROOT", source)
    _write(target, "notes.txt", "work in progress\n")
    prompts = _answer(monkeypatch, "", "")

    # Act
    code = install.main([str(target)])

    # Assert
    assert code == 2
    assert prompts == []


def test_an_invalid_recorded_docs_dir_is_replaced_by_the_answer(
    source: Path, target: Path, monkeypatch
):
    """The question repairs a hand-edited version file, as --docs-dir does."""
    # Arrange
    monkeypatch.setattr(install, "ROOT", source)
    _write(target, install.VERSION_FILE, "v1\ndocs-dir: ../outside\n")
    _commit_all(target)
    _answer(monkeypatch, "claude", "tmp/docs")

    # Act
    code = install.main([str(target)])

    # Assert
    assert code == 0
    assert install.recorded_docs_dir(target) == "tmp/docs"


def test_enter_replaces_an_invalid_recorded_docs_dir_with_the_default(
    source: Path, target: Path, monkeypatch, capsys
):
    """An invalid directory cannot be offered as the one to keep."""
    # Arrange
    monkeypatch.setattr(install, "ROOT", source)
    _write(target, install.VERSION_FILE, "v1\ndocs-dir: ../outside\n")
    _commit_all(target)
    prompts = _answer(monkeypatch, "claude", "")

    # Act
    code = install.main([str(target)])

    # Assert
    assert code == 0
    assert "[docs]" in prompts[1]
    assert "is invalid; choose one" in capsys.readouterr().out
    assert install.recorded_docs_dir(target) == "docs"


@pytest.mark.parametrize(
    ("answer", "chosen"),
    [
        ("3", ["copilot"]),
        ("3,1", ["claude", "copilot"]),
        ("copilot claude", ["claude", "copilot"]),
        ("1, claude", ["claude"]),
        ("ALL", ALL_HARNESSES),
    ],
    ids=["number", "numbers", "names", "same one twice", "all in capitals"],
)
def test_agents_can_be_chosen_by_number_or_name(answer: str, chosen: list[str]):
    """Both forms are shown in the menu, so both must work."""
    # Arrange
    typed = f" {answer} "

    # Act
    parsed = install.parse_harness_choice(typed)

    # Assert
    assert parsed == chosen


@pytest.mark.parametrize("answer", ["0", "5", "-1", "all,1", ","])
def test_an_answer_outside_the_menu_is_rejected(answer: str):
    """A number off by one must not pick the wrong agent, or none."""
    # Arrange
    expected = f"got {answer!r}"

    # Act + Assert
    with pytest.raises(ValueError, match=expected):
        install.parse_harness_choice(answer)
