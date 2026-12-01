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
