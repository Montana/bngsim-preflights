"""The README's count of the gate's checks is the number the code records."""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check_names() -> set[str]:
    """Every check name prepr_check.py can record: a literal second argument to
    record(), or a literal assigned to a check's ``name`` before it records."""
    tree = ast.parse((ROOT / "prepr_check.py").read_text())
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "record" and len(node.args) >= 2:
            if isinstance(node.args[1], ast.Constant):
                names.add(node.args[1].value)
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
            if getattr(target, "id", None) == "name" and isinstance(value, ast.Constant):
                names.add(value.value)
            elif (isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple) and target.elts
                  and getattr(target.elts[0], "id", None) == "name" and isinstance(value.elts[0], ast.Constant)):
                names.add(value.elts[0].value)
    return names


def test_the_readme_states_how_many_checks_there_are():
    stated = re.search(r"The pre-PR gate: (\d+) checks", (ROOT / "README.md").read_text())
    assert stated, "README.md no longer states the gate's count"
    assert int(stated.group(1)) == len(check_names()), sorted(check_names())


def test_the_count_sees_each_way_a_check_is_named():
    names = check_names()
    # A literal record(), a `name = ...` check, a `name, why = ...` check, and one main() records.
    assert {"no attribution", "runs reported are of HEAD's code", "absolute BNGPATH",
            "worktree outside /tmp"} <= names


# Each check the gate records, and the row of README.md's "What it checks" tables
# that says what it catches. A new check needs a row, and an entry here.
ROWS = {
    "on current main": "On current main",
    "changelog fragment": "Changelog fragment",
    "skip reasons declared": "Skip reasons declared",
    "no fixed stacklevel": "No fixed stack level",
    "new files tracked (git add -N)": "New files tracked",
    "in-flight PRs on the same files": "Overlapping pull requests",
    "issue free and named alike": "Issue free and named alike",
    "no attribution": "No attribution",
    "no deleted files staged or committed": "No deleted files staged or committed",
    "tracked tree committed": "Tracked tree committed",
    "no stdlib-named scripts": "No stdlib-named scripts",
    "worktree outside /tmp": "Worktree outside /tmp",
    "absolute BNGPATH": "Absolute BNGPATH",
    "clang-format tests/": "clang-format tests/",
    "new tests fail on main": "New tests fail on main",
    "new tests fail on main (main build)": "New tests fail on main",
    "new tests fail before this change": "New tests fail before this change",
    "main build is current main": "New tests fail before this change",
    "CI legs table": "CI legs",
    "Linux run covers the touched tests": "Linux run covers the touched tests",
    "new-test and portability hygiene": "New-test hygiene",
    "an on/off comparison shows the new path ran": "An on/off comparison shows the new path ran",
    "a speedup is timed where it cannot pay": "A speedup is timed where it cannot pay",
    "built from this tree": "Built from this tree",
    "no stale xfail for the issue": "No stale xfail for the issue",
    "collected count in bounds": "Collected count in bounds",
    "collected floor arithmetic": "Collected floor arithmetic",
    "message remedies run as written": "Message remedies run as written",
    "no placeholders in the body": "No placeholders",
    "PR template (title, Review, Testing)": "Template",
    "body numbers backed by logs": "Numbers backed by logs",
    "body counts match the measured ones": "Counts match the measured ones",
    "evidence newer than the code": "Evidence newer than the code",
    "claims cite the current main": "Cites the current main",
    "claims to recount": "Claims to recount",
    "scope claims backed by a run": "Scope claims backed by a run",
    "PR body format": "PR body format",
    "body names overlaps and uncovered legs": "Body names overlaps and uncovered legs",
    "thread read since the last push": "Thread read",
    "pre-commit --all-files": "`--full`",
    "sphinx -W": "`--full`",
    "tests pass merged with main (Docker)": "`--merged`",
    "no one else pushed to the PR": "No one else pushed",
    "untouched readers of changed functions": "Untouched readers",
    "nothing newer than Python 3.10": "Nothing newer than Python 3.10",
    "model math read as the engine reads it": "Model math read as the engine reads it",
    "every new test can fail": "Every new test can fail",
    "BNGPATH resolved before a cwd= subprocess": "BNGPATH resolved",
    "changelog claims hold at every site": "Changelog claims hold at every site",
    "parse bindings before the model's names": "Parse bindings before the model's names",
    "% spelled before a new parse": "`%` spelled before a new parse",
    "review covers the head": "Review covers the head",
    "a writer change is checked on a corpus": "A writer change is checked on a corpus",
    "stacked on another open PR": "Stacked on another open PR",
    "no private paths in the diff": "No private paths",
    "vendored NFsim tree is the carry queue's": "Vendored NFsim tree is the carry queue's",
    "no wall-clock bound in a new test": "No wall-clock bound in a new test",
    "text I/O names its encoding": "Text I/O names its encoding (WARN)",
    "referee constants hold their tolerance": "Referee constants hold their tolerance (WARN)",
    "asserted messages hold on every route": "Asserted messages hold on every route (WARN)",
    "no issue number in a message": "no issue number in a message",
    "runs reported are of HEAD's code": "runs reported are of HEAD's code",
}


def readme_rows() -> set[str]:
    """The first cell of each row of the tables under "What it checks, and why"."""
    text = (ROOT / "README.md").read_text()
    section = text.split("## What it checks, and why", 1)[1].split("\n## ", 1)[0]
    rows = set()
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and cells[0] and cells[0] != "Check" and not set(cells[0]) <= set("-: "):
            rows.add(cells[0])
    return rows


def test_every_check_has_a_row_in_the_readme():
    names = check_names()
    assert set(ROWS) == names, {"no entry": sorted(names - set(ROWS)), "no such check": sorted(set(ROWS) - names)}
    missing = {name: row for name, row in ROWS.items() if row not in readme_rows()}
    assert not missing, missing
