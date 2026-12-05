import shutil
import subprocess
from pathlib import Path

import pytest

import install

REAL_CHECK_CONVENTIONS = Path(install.__file__).parent / "check_conventions.py"
HARNESS_TAG = "v1.2.0"
PROJECT_INSTRUCTIONS = "# My project\nRun `npm test`.\n"
ALL_HARNESSES = list(install.HARNESSES)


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
    (root / ".opencode/skills").mkdir(parents=True)
    (root / ".opencode/skills/rs-skill").symlink_to("../../.claude/skills/rs-skill")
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


def test_a_skill_link_is_installed_as_the_same_relative_link(
    source: Path, target: Path
):
    """OpenCode reads shared skills through links into .claude/skills."""
    # Arrange
    link = target / ".opencode/skills/rs-skill"

    # Act
    install.install(source, target, ["opencode"], force=False)

    # Assert
    assert link.is_symlink()
    assert str(link.readlink()) == "../../.claude/skills/rs-skill"
    assert (link / "SKILL.md").read_text() == "shared skill\n"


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
