"""--list-touched-tests (the Linux run's list, for bngsim-docker's --tests-from) and
the BNGPATH check's export line for this platform's BioNetGen."""

from __future__ import annotations

import pytest
from _helpers import pc, result
from test_prepr_check import HILL_BASE, HILL_HEAD

# --- --list-touched-tests -------------------------------------------------------------


def test_the_list_is_the_branch_s_tests_then_the_ones_it_touches(make_branch):
    # #1636's shape: the feature's old test file is touched by the change.
    b = make_branch(HILL_BASE, HILL_HEAD)
    assert pc.list_touched_tests(b) == [
        "python/tests/test_hill_guard_for_every_h.py",
        "python/tests/test_net_hill_below_one.py",
    ]


def test_the_list_is_what_the_linux_check_asks_for(make_branch, tmp_path):
    # A run of exactly the printed list leaves nothing out.
    b = make_branch(HILL_BASE, HILL_HEAD)
    listed = pc.list_touched_tests(b)
    out = tmp_path / "suite"
    out.mkdir()
    cases = "".join(f'<testcase classname="python.tests.{p.split("/")[-1][:-3]}" name="test_a"/>' for p in listed)
    (out / "junit.xml").write_text(f"<testsuites><testsuite>{cases}</testsuite></testsuites>")
    pc.check_linux_list(b, [out])
    assert result("Linux run covers the touched tests")[0] == "PASS"


def test_a_branch_that_touches_no_test_lists_nothing(make_branch):
    b = make_branch({"README.md": "a\n"}, {"README.md": "b\n"})
    assert pc.list_touched_tests(b) == []


def test_the_flag_prints_one_path_a_line_and_runs_no_check(make_branch, capsys, monkeypatch):
    b = make_branch(HILL_BASE, HILL_HEAD)
    monkeypatch.setattr(pc, "check_bngpath", lambda *a, **k: pytest.fail("a check ran"))
    monkeypatch.setattr("sys.argv", ["prepr_check.py", "--repo", str(b.repo), "--base", "main",
                                     "--list-touched-tests"])
    assert pc.main() == 0
    assert capsys.readouterr().out.split() == [
        "python/tests/test_hill_guard_for_every_h.py",
        "python/tests/test_net_hill_below_one.py",
    ]


# --- BNGPATH --------------------------------------------------------------------------


def _bng(repo, folder):
    d = repo / ".venv" / "lib" / "python3.13" / "site-packages" / "bionetgen" / folder
    d.mkdir(parents=True)
    (d / "BNG2.pl").write_text("# BioNetGen\n")
    return d


@pytest.fixture
def venv(tmp_path):
    for folder in ("bng-mac", "bng-linux", "bng-win"):
        _bng(tmp_path, folder)
    return tmp_path


def _check(monkeypatch, repo, value, system="Darwin"):
    pc.RESULTS[:] = [r for r in pc.RESULTS if r[1] != "absolute BNGPATH"]
    if value is None:
        monkeypatch.delenv("BNGPATH", raising=False)
    else:
        monkeypatch.setenv("BNGPATH", str(value))
    pc.check_bngpath(repo, system)
    return result("absolute BNGPATH")


def test_this_platform_s_bionetgen_is_found(venv):
    assert pc.find_bngpath(venv, "Darwin").name == "bng-mac"
    assert pc.find_bngpath(venv, "Linux").name == "bng-linux"
    assert pc.find_bngpath(venv, "Windows").name == "bng-win"


def test_unset_says_the_export_line(monkeypatch, venv):
    status, detail = _check(monkeypatch, venv, None)
    assert status == "WARN" and f"export BNGPATH={venv.resolve()}" in detail and detail.endswith("bng-mac")


def test_another_platform_s_build_fails(monkeypatch, venv):
    # A Windows BioNetGen on a Mac fails the BNG2 tests rather than skipping them.
    status, detail = _check(monkeypatch, venv, venv / ".venv/lib/python3.13/site-packages/bionetgen/bng-win")
    assert status == "FAIL" and "bng-win build" in detail and detail.endswith("bng-mac")


def test_a_directory_without_bng2_fails(monkeypatch, venv, tmp_path_factory):
    empty = tmp_path_factory.mktemp("empty")
    status, detail = _check(monkeypatch, venv, empty)
    assert status == "FAIL" and "holds no BNG2.pl" in detail


def test_a_relative_path_still_fails(monkeypatch, venv):
    status, detail = _check(monkeypatch, venv, "bng-mac")
    assert status == "FAIL" and "relative" in detail and "export BNGPATH=" in detail


def test_this_platform_s_build_passes(monkeypatch, venv):
    good = venv / ".venv/lib/python3.13/site-packages/bionetgen/bng-mac"
    assert _check(monkeypatch, venv, good)[0] == "PASS"
    assert _check(monkeypatch, venv, venv / ".venv/lib/python3.13/site-packages/bionetgen/bng-linux",
                  system="Linux")[0] == "PASS"


def test_no_venv_says_what_bngpath_is_for(monkeypatch, tmp_path):
    status, detail = _check(monkeypatch, tmp_path, None)
    assert status == "WARN" and "the directory holding BNG2.pl" in detail
