"""A message the branch adds cites no issue, and each run the body reports is of HEAD's code (#1829)."""

from __future__ import annotations

from _helpers import git, pc, result, write

BASE = {"python/bngsim/convert/_sedml.py": 'def say():\n    raise ValueError("cannot go back")\n'}


# --- check_message_issue_refs ---------------------------------------------------------


def test_an_issue_number_added_to_a_message_fails(make_branch):
    # #1829's rewording of a SED-ML note, as first written.
    b = make_branch(BASE, {"python/bngsim/convert/_sedml.py": (
        "def say():\n"
        '    raise ValueError("SED-ML cannot set it again (issue #1829); the standard elements go back")\n')})
    pc.check_message_issue_refs(b)
    status, detail = result("no issue number in a message")
    assert status == "FAIL" and "#1829" in detail


def test_a_comment_and_a_docstring_may_cite_an_issue(make_branch):
    b = make_branch(BASE, {"python/bngsim/convert/_sedml.py": (
        "def say():\n"
        '    """Say it (issue #1829)."""\n'
        "    # put back at its moment (#1829)\n"
        '    raise ValueError("cannot go back")\n')})
    pc.check_message_issue_refs(b)
    assert result("no issue number in a message")[0] == "PASS"


def test_a_reference_main_already_had_is_not_the_branch_s(make_branch):
    old = 'def say():\n    raise ValueError("see GH-12")\n'
    b = make_branch({"python/bngsim/convert/_sedml.py": old}, {"python/bngsim/convert/_sedml.py": old + "x = 1\n"})
    pc.check_message_issue_refs(b)
    assert result("no issue number in a message")[0] == "PASS"


def test_generated_code_s_comments_are_left_alone(make_branch):
    b = make_branch(BASE, {"python/bngsim/convert/_sedml.py": (
        'C = "/* the guard of #1829 */ double f(double x) { return x; }"\n'
        'NET = "# from #1829\\nbegin parameters\\n"\n')})
    pc.check_message_issue_refs(b)
    assert result("no issue number in a message")[0] == "PASS"


def test_a_test_file_s_strings_are_not_read(make_branch):
    b = make_branch(BASE, {"python/tests/test_x.py": 'def test_x():\n    assert "issue #1829"\n'})
    pc.check_message_issue_refs(b)
    assert result("no issue number in a message")[0] == "PASS"


# --- check_runs_cite_head ---------------------------------------------------------------


def _two_commits(make_branch):
    """A branch of two commits: the first, then one that changes the code."""
    b = make_branch({"python/bngsim/x.py": "a = 1\n"}, {"python/bngsim/x.py": "a = 2\n"}, message="first")
    first = git(b.repo, "rev-parse", "--short", "HEAD").strip()
    write(b.repo, {"python/bngsim/x.py": "a = 3\n"})
    git(b.repo, "commit", "-q", "-am", "second")
    return pc.Branch(b.repo, "main"), first


def test_a_run_on_an_older_commit_of_the_branch_fails(make_branch):
    b, first = _two_commits(make_branch)
    pc.check_runs_cite_head(b, f"Full suite on Linux, `{first}`: 25,265 passed, 1 failed.", None)
    status, detail = result("runs reported are of HEAD's code")
    assert status == "FAIL" and first in detail


def test_a_run_on_head_passes(make_branch):
    b, _ = _two_commits(make_branch)
    head = git(b.repo, "rev-parse", "--short", "HEAD").strip()
    pc.check_runs_cite_head(b, f"Full suite on Linux, `{head}`: 25,265 passed.", None)
    assert result("runs reported are of HEAD's code")[0] == "PASS"


def test_an_older_commit_with_head_s_code_passes(make_branch):
    """A squash or a prose-only commit after the run leaves the code the same."""
    b, _ = _two_commits(make_branch)
    head = git(b.repo, "rev-parse", "--short", "HEAD").strip()
    write(b.repo, {"README.md": "more prose\n", "changelog.d/1.fixed.md": "- fixed\n"})
    git(b.repo, "add", "-A")
    git(b.repo, "commit", "-q", "-m", "prose")
    b = pc.Branch(b.repo, "main")
    pc.check_runs_cite_head(b, f"The suite on `{head}`: 120 passed.", None)
    assert result("runs reported are of HEAD's code")[0] == "PASS"


def test_main_s_commit_is_not_the_branch_s(make_branch):
    """'merged with main <sha>' names main, not the run's own commit: the line
    names no branch commit, and the body is told to name one."""
    b, _ = _two_commits(make_branch)
    main = git(b.repo, "rev-parse", "--short", "main").strip()
    pc.check_runs_cite_head(b, f"Full suite, merged with main `{main}`: 25,265 passed.", None)
    status, detail = result("runs reported are of HEAD's code")
    assert status == "WARN" and "name no branch commit" in detail


def test_a_docker_log_on_an_older_commit_fails(make_branch, tmp_path):
    b, first = _two_commits(make_branch)
    log = tmp_path / "suite.log"
    log.write_text(f"testing {first} merged with origin's main 1234567\nsummary: 10 passed\n")
    pc.check_runs_cite_head(b, "", [log])
    status, detail = result("runs reported are of HEAD's code")
    assert status == "FAIL" and "suite.log" in detail


def test_a_body_with_no_run_is_skipped(make_branch):
    b, _ = _two_commits(make_branch)
    pc.check_runs_cite_head(b, "Fixes #1. A description with no numbers.", None)
    assert result("runs reported are of HEAD's code")[0] == "SKIP"


def _then(b, files: dict[str, str], message: str = "more"):
    write(b.repo, files)
    git(b.repo, "add", "-A")
    git(b.repo, "commit", "-q", "-m", message)
    return pc.Branch(b.repo, "main")


def test_a_comment_only_commit_after_the_run_passes(make_branch):
    """#2077: an amend that changed only comments made two suite runs read as stale."""
    b, _ = _two_commits(make_branch)
    head = git(b.repo, "rev-parse", "--short", "HEAD").strip()
    b = _then(b, {"python/bngsim/x.py": "# why a is 3\na = 3  # the value\n\n"})
    pc.check_runs_cite_head(b, f"Full suite on `{head}`: 120 passed.", None)
    assert result("runs reported are of HEAD's code")[0] == "PASS"


def test_a_docstring_change_after_the_run_fails(make_branch):
    # Docs and doctests read a docstring: it is code here.
    b = make_branch({"python/bngsim/x.py": "a = 1\n"},
                    {"python/bngsim/x.py": 'def f():\n    """One."""\n'}, message="first")
    first = git(b.repo, "rev-parse", "--short", "HEAD").strip()
    b = _then(b, {"python/bngsim/x.py": 'def f():\n    """Two."""\n'})
    pc.check_runs_cite_head(b, f"Full suite on `{first}`: 120 passed.", None)
    assert result("runs reported are of HEAD's code")[0] == "FAIL"


def test_a_comment_change_beside_a_code_change_fails(make_branch):
    b, _ = _two_commits(make_branch)
    head = git(b.repo, "rev-parse", "--short", "HEAD").strip()
    b = _then(b, {"python/bngsim/x.py": "# why\na = 4\n"})
    pc.check_runs_cite_head(b, f"Full suite on `{head}`: 120 passed.", None)
    status, detail = result("runs reported are of HEAD's code")
    assert status == "FAIL" and "x.py" in detail


def test_a_comment_in_a_non_python_file_still_counts(make_branch):
    # Only Python is read token by token; a C++ comment is a difference.
    b, _ = _two_commits(make_branch)
    head = git(b.repo, "rev-parse", "--short", "HEAD").strip()
    b = _then(b, {"src/x.cpp": "// a note\nint a = 3;\n"})
    pc.check_runs_cite_head(b, f"Full suite on `{head}`: 120 passed.", None)
    assert result("runs reported are of HEAD's code")[0] == "FAIL"


def test_a_review_s_commit_is_not_read_as_a_run(make_branch):
    """#2077: a review round's sha beside 'a mutant ... passed it' read as a stale run."""
    b, first = _two_commits(make_branch)
    head = git(b.repo, "rev-parse", "--short", "HEAD").strip()
    body = (f"## Review\n\nA round on `{first}`: a mutant wiring the row wrong passed the test; fixed.\n\n"
            f"## How this was checked\n\n1. Full suite on `{head}`: 120 passed.\n")
    pc.check_runs_cite_head(b, body, None)
    assert result("runs reported are of HEAD's code")[0] == "PASS"


def test_a_stale_run_after_the_review_section_still_fails(make_branch):
    b, first = _two_commits(make_branch)
    body = (f"## Review\n\nOne round.\n\n## Testing\n\nFull suite on `{first}`: 120 passed.\n")
    pc.check_runs_cite_head(b, body, None)
    assert result("runs reported are of HEAD's code")[0] == "FAIL"
