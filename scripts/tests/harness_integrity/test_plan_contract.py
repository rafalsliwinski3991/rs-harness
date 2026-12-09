from pathlib import Path

from harness_integrity import plan_contract

REPO_ROOT = Path(__file__).resolve().parents[3]


def _write_ports(root: Path, name: str, text: str) -> None:
    for port in plan_contract.PORT_PATHS:
        target = root / port.format(name=name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def _complete_tree(root: Path) -> None:
    for name, phrases in plan_contract.REQUIRED_PHRASES.items():
        _write_ports(root, name, "\n".join(phrases))


def test_complete_ports_have_no_gaps(tmp_path):
    """Every port holding every required phrase reports nothing."""
    # Arrange
    _complete_tree(tmp_path)

    # Act
    gaps = plan_contract.find_contract_gaps(tmp_path)

    # Assert
    assert gaps == []


def test_port_without_base_sha_phrase_is_reported(tmp_path):
    """A planning port that stops writing the base-SHA line is named with the phrase."""
    # Arrange
    _complete_tree(tmp_path)
    port = tmp_path / ".opencode/command/rs-plan-from-brainstorm.md"
    port.write_text(
        port.read_text(encoding="utf-8").replace(plan_contract.BASE_SHA_LINE, ""),
        encoding="utf-8",
    )

    # Act
    gaps = plan_contract.find_contract_gaps(tmp_path)

    # Assert
    assert gaps == [
        ".opencode/command/rs-plan-from-brainstorm.md: "
        "missing 'Repo state planned against:'"
    ]


def test_port_without_dirty_mark_is_reported(tmp_path):
    """A planning port that stops marking uncommitted changes is named with the mark."""
    # Arrange
    _complete_tree(tmp_path)
    port = tmp_path / ".claude/commands/rs-improve-plan.md"
    port.write_text(
        port.read_text(encoding="utf-8").replace(plan_contract.DIRTY_MARK, ""),
        encoding="utf-8",
    )

    # Act
    gaps = plan_contract.find_contract_gaps(tmp_path)

    # Assert
    assert gaps == [
        ".claude/commands/rs-improve-plan.md: missing '+ uncommitted changes'"
    ]


def test_implement_port_without_ruling_is_reported(tmp_path):
    """An rs-implement-plan port that drops the Ruling line format is reported."""
    # Arrange
    _complete_tree(tmp_path)
    port = tmp_path / ".github/prompts/rs-implement-plan.prompt.md"
    port.write_text(
        port.read_text(encoding="utf-8").replace("Ruling:", "Decision:"),
        encoding="utf-8",
    )

    # Act
    gaps = plan_contract.find_contract_gaps(tmp_path)

    # Assert
    assert gaps == [".github/prompts/rs-implement-plan.prompt.md: missing 'Ruling:'"]


def test_missing_port_file_is_reported(tmp_path):
    """A port that does not exist is one gap, not one per phrase."""
    # Arrange
    _complete_tree(tmp_path)
    (tmp_path / ".agents/skills/rs-implement-plan/SKILL.md").unlink()

    # Act
    gaps = plan_contract.find_contract_gaps(tmp_path)

    # Assert
    assert gaps == [".agents/skills/rs-implement-plan/SKILL.md: missing file"]


def test_repository_ports_keep_plan_contract():
    """The checked-in harness itself satisfies the contract."""
    # Arrange
    root = REPO_ROOT

    # Act
    gaps = plan_contract.find_contract_gaps(root)

    # Assert
    assert gaps == []
