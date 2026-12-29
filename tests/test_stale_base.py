"""Tests for stale_base.py, on a small repository whose main moves after a branch leaves it."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _helpers import git, write  # noqa: E402

import stale_base  # noqa: E402


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    git(r, "config", "user.email", "test@example.invalid")
    git(r, "config", "user.name", "test")
    write(r, {"a.py": "one\ntwo\nthree\n", "b.py": "b\n", "c.py": "c\n"})
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "base")
    git(r, "checkout", "-q", "-b", "fix")
    write(r, {"a.py": "one\ntwo\nthree, on the branch\n"})
    git(r, "commit", "-q", "-am", "the fix")
    return r


def on_main(r: Path, files: dict[str, str]) -> None:
    git(r, "checkout", "-q", "main")
    write(r, files)
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "main moves")
    git(r, "checkout", "-q", "fix")


def test_a_branch_on_the_base_has_nothing_to_rebase_onto(repo, capsys):
    assert stale_base.main(["--repo", str(repo), "--base", "main"]) == 0
    assert "nothing to rebase onto" in capsys.readouterr().out


def test_behind_with_no_file_in_common_stands_and_says_how_far(repo, capsys):
    on_main(repo, {"b.py": "b, on main\n"})
    on_main(repo, {"c.py": "c, on main\n"})
    assert stale_base.main(["--repo", str(repo), "--base", "main"]) == 0
    out = capsys.readouterr().out
    assert "2 commit(s) behind main" in out and "1 ahead" in out
    assert "REBASE FIRST" not in out


def test_a_file_changed_on_both_sides_is_stale_even_where_it_merges(repo, capsys):
    on_main(repo, {"a.py": "one, on main\ntwo\nthree\n"})
    s = stale_base.standing(repo, "main")
    assert s.shared == ["a.py"] and s.merges and s.stale
    assert stale_base.main(["--repo", str(repo), "--base", "main"]) == 1
    out = capsys.readouterr().out
    assert "a.py" in out and "REBASE FIRST" in out and "do NOT merge" not in out


def test_a_conflict_is_named(repo, capsys):
    on_main(repo, {"a.py": "one\ntwo\nthree, on main\n"})
    s = stale_base.standing(repo, "main")
    assert not s.merges and s.conflicts == ["a.py"]
    assert stale_base.main(["--repo", str(repo), "--base", "main"]) == 1
    assert "do NOT merge: conflict in a.py" in capsys.readouterr().out


def test_nothing_is_written_to_the_tree_or_the_index(repo):
    on_main(repo, {"a.py": "one\ntwo\nthree, on main\n"})
    before = (git(repo, "status", "--porcelain"), git(repo, "rev-parse", "HEAD"), (repo / "a.py").read_text())
    stale_base.main(["--repo", str(repo), "--base", "main"])
    assert (git(repo, "status", "--porcelain"), git(repo, "rev-parse", "HEAD"), (repo / "a.py").read_text()) == before


def test_a_base_that_does_not_exist_is_an_error_not_a_pass(repo, capsys):
    assert stale_base.main(["--repo", str(repo), "--base", "nowhere"]) == 2
    assert "stale_base:" in capsys.readouterr().err


def test_a_remote_base_is_fetched_first(repo, tmp_path, capsys):
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(repo), str(clone))
    git(clone, "checkout", "-q", "-b", "mine", "origin/fix")
    on_main(repo, {"a.py": "one, on main\ntwo\nthree\n"})
    # As last fetched the clone's origin/main has not moved; fetched, it has.
    assert stale_base.main(["--repo", str(clone), "--base", "origin/main", "--no-fetch"]) == 0
    capsys.readouterr()
    assert stale_base.main(["--repo", str(clone), "--base", "origin/main"]) == 1
    assert "REBASE FIRST" in capsys.readouterr().out
