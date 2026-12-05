import subprocess
from pathlib import Path

import check_conventions

GOOD_TEST = """
def test_good():
    # Arrange
    x = 1
    # Act
    y = x + 1
    # Assert
    assert y == 2
"""

ACT_PLUS_ASSERT_TEST = """
def test_raises():
    # Arrange
    x = None
    # Act + Assert
    assert x is None
"""

NO_ARRANGE_TEST = """
def test_no_arrange():
    # Act
    y = 1
    # Assert
    assert y == 1
"""

OUT_OF_ORDER_TEST = """
def test_out_of_order():
    # Arrange
    x = 1
    # Assert
    assert x
    # Act
    x += 1
"""

MARKERS_IN_A_STRING_TEST = '''
def test_markers_in_a_string():
    fixture = """
    # Arrange
    # Act
    # Assert
    """
    assert fixture
'''


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_a_test_with_all_three_sections_is_not_a_finding(tmp_path: Path):
    """The rs-unit-tests skill's rule: every test reads as Arrange, Act, Assert."""
    # Arrange
    _write(tmp_path, "tests/test_a.py", GOOD_TEST + NO_ARRANGE_TEST)

    # Act
    findings = check_conventions.find(tmp_path)

    # Assert
    assert findings == ["test-sections tests/test_a.py::test_no_arrange"]


def test_act_plus_assert_after_arrange_is_not_a_finding(tmp_path: Path):
    """An act inside pytest.raises cannot stand apart from its assert."""
    # Arrange
    _write(tmp_path, "tests/test_a.py", ACT_PLUS_ASSERT_TEST + NO_ARRANGE_TEST)

    # Act
    findings = check_conventions.find(tmp_path)

    # Assert
    assert findings == ["test-sections tests/test_a.py::test_no_arrange"]


def test_a_test_missing_arrange_is_a_finding(tmp_path: Path):
    """Auditors failed units for this; the check catches it before review."""
    # Arrange
    _write(tmp_path, "pkg/tests/test_b.py", NO_ARRANGE_TEST)

    # Act
    findings = check_conventions.find(tmp_path)

    # Assert
    assert findings == ["test-sections pkg/tests/test_b.py::test_no_arrange"]


def test_sections_out_of_order_are_a_finding(tmp_path: Path):
    """The sections exist to make a test read top to bottom."""
    # Arrange
    _write(tmp_path, "tests/test_c.py", OUT_OF_ORDER_TEST)

    # Act
    findings = check_conventions.find(tmp_path)

    # Assert
    assert findings == ["test-sections tests/test_c.py::test_out_of_order"]


def test_section_markers_inside_a_string_are_a_finding(tmp_path: Path):
    """Only real comments mark sections; a fixture's text does not."""
    # Arrange
    _write(tmp_path, "tests/test_f.py", MARKERS_IN_A_STRING_TEST)

    # Act
    findings = check_conventions.find(tmp_path)

    # Assert
    assert findings == ["test-sections tests/test_f.py::test_markers_in_a_string"]


def test_a_method_finding_names_its_class(tmp_path: Path):
    """A baseline line must say which class's test lacks sections."""
    # Arrange
    body = "\n".join("    " + line for line in NO_ARRANGE_TEST.splitlines())
    _write(tmp_path, "tests/test_d.py", "class TestThing:\n" + body + "\n")

    # Act
    findings = check_conventions.find(tmp_path)

    # Assert
    assert findings == ["test-sections tests/test_d.py::TestThing.test_no_arrange"]


def test_a_helper_in_a_test_file_is_ignored(tmp_path: Path):
    """Only test functions carry sections; helpers and fixtures do not."""
    # Arrange
    _write(tmp_path, "tests/test_e.py", "def build():\n    return 1\n")

    # Act
    findings = check_conventions.find(tmp_path)

    # Assert
    assert findings == []


def test_a_test_function_outside_a_tests_directory_is_ignored(tmp_path: Path):
    """The rule covers test suites, not code that happens to use the prefix."""
    # Arrange
    _write(tmp_path, "pkg/module.py", NO_ARRANGE_TEST)

    # Act
    findings = check_conventions.find(tmp_path)

    # Assert
    assert findings == []


def test_skipped_directories_are_not_read(tmp_path: Path):
    """Vendored and generated code is not the project's to fix."""
    # Arrange
    for rel in (
        ".venv/lib/tests/test_x.py",
        "node_modules/p/tests/test_x.py",
        "app/migrations/tests/test_x.py",
        "db/alembic/versions/tests/test_x.py",
    ):
        _write(tmp_path, rel, NO_ARRANGE_TEST)

    # Act
    findings = check_conventions.find(tmp_path)

    # Assert
    assert findings == []


def test_a_file_that_is_not_utf8_is_skipped_not_fatal(tmp_path: Path, capsys):
    """One stray Latin-1 file must not stop the check for the whole project."""
    # Arrange
    _write(tmp_path, "tests/test_a.py", NO_ARRANGE_TEST)
    (tmp_path / "tests/test_latin1.py").write_bytes(b'NAME = "caf\xe9"\n')

    # Act
    findings = check_conventions.find(tmp_path)

    # Assert
    assert findings == ["test-sections tests/test_a.py::test_no_arrange"]
    assert "skipped, not UTF-8: tests/test_latin1.py" in capsys.readouterr().err


def test_in_a_git_repo_gitignored_files_are_not_read(tmp_path: Path):
    """A virtualenv the project ignores is not the project's code, whatever its name."""
    # Arrange
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    _write(tmp_path, ".gitignore", "env/\n")
    _write(tmp_path, "env/lib/tests/test_x.py", NO_ARRANGE_TEST)
    _write(tmp_path, "tests/test_new.py", NO_ARRANGE_TEST)

    # Act
    findings = check_conventions.find(tmp_path)

    # Assert
    assert findings == ["test-sections tests/test_new.py::test_no_arrange"]


def test_a_constant_after_a_function_is_a_finding(tmp_path: Path):
    """Module constants belong after the imports, where a reader looks for them."""
    # Arrange
    _write(tmp_path, "pkg/mod.py", "def f():\n    pass\n\nLIMIT = 3\n")

    # Act
    findings = check_conventions.find(tmp_path)

    # Assert
    assert findings == ["constant-placement pkg/mod.py:LIMIT"]


def test_a_constant_built_from_a_class_above_it_is_allowed(tmp_path: Path):
    """LIMITS = Limits(...) cannot move above the class it instantiates."""
    # Arrange
    text = "class Limits:\n    pass\n\nLIMITS = Limits()\nOTHER = 2\n"
    _write(tmp_path, "pkg/config.py", text)

    # Act
    findings = check_conventions.find(tmp_path)

    # Assert
    assert findings == ["constant-placement pkg/config.py:OTHER"]


def test_a_constant_before_the_first_definition_is_allowed(tmp_path: Path):
    """The expected placement is never a finding."""
    # Arrange
    _write(tmp_path, "pkg/mod.py", "import os\n\nLIMIT = 3\n\n\ndef f():\n    pass\n")

    # Act
    findings = check_conventions.find(tmp_path)

    # Assert
    assert findings == []


def test_a_finding_listed_in_the_baseline_passes(tmp_path: Path):
    """Today's offenders are recorded so the check can start green."""
    # Arrange
    _write(tmp_path, "tests/test_a.py", NO_ARRANGE_TEST)
    _write(
        tmp_path,
        check_conventions.BASELINE,
        "test-sections tests/test_a.py::test_no_arrange\n",
    )

    # Act
    status = check_conventions.main(["--root", str(tmp_path)])

    # Assert
    assert status == 0


def test_a_finding_missing_from_the_baseline_fails(tmp_path: Path):
    """New code must follow the rules; only old code is excused."""
    # Arrange
    _write(tmp_path, "tests/test_a.py", NO_ARRANGE_TEST)
    _write(tmp_path, check_conventions.BASELINE, "")

    # Act
    status = check_conventions.main(["--root", str(tmp_path)])

    # Assert
    assert status == 1


def test_a_baseline_line_with_no_matching_finding_fails(tmp_path: Path):
    """The baseline only shrinks: a fixed offender must leave it."""
    # Arrange
    _write(tmp_path, "tests/test_a.py", GOOD_TEST)
    _write(
        tmp_path,
        check_conventions.BASELINE,
        "test-sections tests/test_a.py::test_good\n",
    )

    # Act
    status = check_conventions.main(["--root", str(tmp_path)])

    # Assert
    assert status == 1


def test_write_baseline_records_every_current_finding(tmp_path: Path):
    """Installing the check in a project starts from its current offenders."""
    # Arrange
    _write(tmp_path, "tests/test_a.py", NO_ARRANGE_TEST)
    _write(tmp_path, "pkg/mod.py", "def f():\n    pass\n\nLIMIT = 3\n")

    # Act
    status = check_conventions.main(["--root", str(tmp_path), "--write-baseline"])

    # Assert
    assert status == 0
    assert (tmp_path / check_conventions.BASELINE).read_text() == (
        "constant-placement pkg/mod.py:LIMIT\n"
        "test-sections tests/test_a.py::test_no_arrange\n"
    )
