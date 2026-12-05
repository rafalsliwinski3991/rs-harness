from pathlib import Path

from harness_integrity import ai_tools_inventory


def _touch(root: Path, *paths: str) -> None:
    for path in paths:
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("")


def _complete_tree(root: Path) -> None:
    _touch(
        root,
        ".claude/commands/rs-foo.md",
        ".opencode/command/rs-foo.md",
        ".github/prompts/rs-foo.prompt.md",
        ".github/skills/rs-foo/SKILL.md",
        ".agents/skills/rs-foo/SKILL.md",
        ".claude/skills/rs-bar/SKILL.md",
        ".github/skills/rs-bar/SKILL.md",
    )
    (root / ".opencode/skills").mkdir(parents=True)
    (root / ".opencode/skills/rs-bar").symlink_to("../../.claude/skills/rs-bar")
    (root / ".agents/skills").mkdir(parents=True, exist_ok=True)
    (root / ".agents/skills/rs-bar").symlink_to("../../.claude/skills/rs-bar")


def test_complete_tree_has_nothing_missing(tmp_path):
    """A tree with every command port and skill copy/link reports nothing missing."""
    # Arrange
    _complete_tree(tmp_path)

    # Act
    missing = ai_tools_inventory.find_missing(tmp_path)

    # Assert
    assert missing == []


def test_missing_command_port_is_reported(tmp_path):
    """A command missing from any non-Claude harness is returned by path."""
    # Arrange
    _complete_tree(tmp_path)
    (tmp_path / ".github/prompts/rs-foo.prompt.md").unlink()
    (tmp_path / ".github/skills/rs-foo/SKILL.md").unlink()
    (tmp_path / ".agents/skills/rs-foo/SKILL.md").unlink()

    # Act
    missing = ai_tools_inventory.find_missing(tmp_path)

    # Assert
    assert missing == [
        ".github/prompts/rs-foo.prompt.md",
        ".github/skills/rs-foo/SKILL.md",
        ".agents/skills/rs-foo/SKILL.md",
    ]


def test_dangling_skill_link_is_reported(tmp_path):
    """A broken symlink under .opencode/skills or .agents/skills counts as missing."""
    # Arrange
    _complete_tree(tmp_path)
    (tmp_path / ".opencode/skills/rs-bar").unlink()
    (tmp_path / ".opencode/skills/rs-bar").symlink_to("../../.claude/skills/gone")
    (tmp_path / ".agents/skills/rs-bar").unlink()
    (tmp_path / ".agents/skills/rs-bar").symlink_to("../../.claude/skills/gone")

    # Act
    missing = ai_tools_inventory.find_missing(tmp_path)

    # Assert
    assert missing == [".opencode/skills/rs-bar", ".agents/skills/rs-bar"]


def test_a_skill_missing_all_ports_is_reported(tmp_path):
    """Every canonical skill needs all three ports, even if it is newly added."""
    # Arrange
    _complete_tree(tmp_path)
    _touch(tmp_path, ".claude/skills/new-skill/SKILL.md")

    # Act
    missing = ai_tools_inventory.find_missing(tmp_path)

    # Assert
    assert missing == [
        ".opencode/skills/new-skill",
        ".github/skills/new-skill",
        ".agents/skills/new-skill",
    ]


def test_a_harness_entry_without_the_rs_prefix_is_reported(tmp_path):
    """The installer tells harness files from the project's own by the rs- prefix."""
    # Arrange
    _complete_tree(tmp_path)
    _touch(tmp_path, ".claude/agents/reviewer.md")

    # Act
    unprefixed = ai_tools_inventory.find_unprefixed(tmp_path)

    # Assert
    assert unprefixed == [".claude/agents/reviewer.md"]
