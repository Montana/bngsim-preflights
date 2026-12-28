"""clang-format on tests/: a branch answers for the lines it adds, not the file."""

from __future__ import annotations

import shutil

import pytest
from _helpers import pc, result, write

pytestmark = pytest.mark.skipif(shutil.which("clang-format") is None, reason="no clang-format on PATH")

UNFORMATTED = "int   f( ){return 1;}\n"
BASE = UNFORMATTED + "\nint g() { return 2; }\n"


def _check(b):
    pc.check_clang_format_tests(b)
    return result("clang-format tests/")


def test_lines_main_never_formatted_are_not_the_branchs(make_branch):
    b = make_branch({"tests/t.cpp": BASE}, {"tests/t.cpp": BASE + "\nint h() { return 3; }\n"})
    assert _check(b)[0] == "PASS"


def test_an_unformatted_added_line_fails(make_branch):
    b = make_branch({"tests/t.cpp": BASE}, {"tests/t.cpp": BASE + "\nint   h( ){return 3;}\n"})
    status, detail = _check(b)
    assert status == "FAIL" and "t.cpp" in detail


def test_a_new_file_is_read_whole(make_branch):
    b = make_branch({}, {"tests/new.cpp": UNFORMATTED})
    assert _check(b)[0] == "FAIL"


def test_an_untracked_file_is_read_whole(make_branch):
    b = make_branch({}, {"a.txt": "x\n"})
    write(b.repo, {"tests/loose.cpp": UNFORMATTED})
    assert _check(pc.Branch(b.repo, "main"))[0] == "FAIL"


def test_a_branch_that_only_takes_lines_out_passes(make_branch):
    b = make_branch({"tests/t.cpp": BASE}, {"tests/t.cpp": UNFORMATTED})
    assert _check(b)[0] == "PASS"


def test_no_cpp_under_tests_is_skipped(make_branch):
    b = make_branch({}, {"src/a.cpp": UNFORMATTED})
    assert _check(b)[0] == "SKIP"
