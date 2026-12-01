from pathlib import Path

PREAMBLES = Path(__file__).resolve().parents[2] / "harness_eval" / "preambles"


def test_implement_preamble_limits_work_to_the_fixture_units():
    # Arrange
    text = (PREAMBLES / "implement.md").read_text()

    # Act
    needles = ["only the units named below", "PRs: none", "Do not push"]

    # Assert
    for needle in needles:
        assert needle in text


def test_plan_preamble_still_forbids_implementing():
    # Arrange
    text = (PREAMBLES / "plan.md").read_text()

    # Act
    found = "Do not implement it" in text

    # Assert
    assert found
