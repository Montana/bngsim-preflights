"""writer_ab.py: a writer's output on a corpus, main against a branch, and the log the gate reads."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _helpers import pc, result  # noqa: E402

import writer_ab  # noqa: E402


def _meta(source):
    return {"file": f"/x/{source}", "version": "1", "source": source}


def test_compare_counts_identical_and_differing_files():
    main = {"a.bngl": {"bngl": "1", "sedml": "2"}, "b.bngl": {"bngl": "3"}, "c.bngl": {"parse": "ERR X"}}
    branch = {"a.bngl": {"bngl": "1", "sedml": "9"}, "b.bngl": {"bngl": "3"}, "c.bngl": {"parse": "ERR X"}}
    lines, counts = writer_ab.compare(main, branch)
    assert counts == {"files": 3, "identical": 2, "differ": 1}
    assert lines[0] == "corpus: 3 files, 2 identical, 1 differ"
    assert any("differs: a.bngl (sedml: 2 -> 9)" in ln for ln in lines)


def test_a_new_refusal_is_a_difference():
    lines, counts = writer_ab.compare({"a.xml": {"net": "abc"}}, {"a.xml": {"net": "ERR ConversionError"}})
    assert counts["differ"] == 1 and "ERR ConversionError" in "\n".join(lines)


def test_a_file_only_one_side_has_is_a_difference():
    _, counts = writer_ab.compare({"a": {"out": "1"}}, {"a": {"out": "1"}, "b": {"out": "2"}})
    assert counts == {"files": 2, "identical": 1, "differ": 1}


def test_dump_call_digests_each_file_and_records_a_refusal(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "one.txt").write_text("one")
    (corpus / "two.txt").write_text("two")
    (tmp_path / "w.py").write_text(
        "def write(path):\n    if path.name == 'two.txt':\n        raise ValueError('no')\n    return path.read_text().upper()\n"
    )
    sys.path.insert(0, str(tmp_path))
    try:
        out = writer_ab.dump_call(corpus, "w:write", "*.txt")
    finally:
        sys.path.remove(str(tmp_path))
    assert set(out) == {"one.txt", "two.txt"}
    assert out["two.txt"] == {"out": "ERR ValueError"} and len(out["one.txt"]["out"]) == 16


def test_the_compare_log_answers_the_gate_s_writer_check(tmp_path, make_branch):
    main, branch, log = tmp_path / "m.json", tmp_path / "b.json", tmp_path / "ev" / "writer_ab.log"
    main.write_text(json.dumps({"_bngsim": _meta("m"), "a.bngl": {"bngl": "1"}}))
    branch.write_text(json.dumps({"_bngsim": _meta("b"), "a.bngl": {"bngl": "1"}}))
    assert writer_ab.main(["compare", str(main), str(branch), "--log", str(log)]) == 0
    b = make_branch({"python/bngsim/convert/_sedml.py": "x = 1\n"}, {"python/bngsim/convert/_sedml.py": "x = 2\n"})
    pc.check_writer_corpus(b, [log.parent])
    assert result("a writer change is checked on a corpus")[0] == "PASS"


def test_strict_exits_1_where_a_file_differs(tmp_path):
    main, branch = tmp_path / "m.json", tmp_path / "b.json"
    main.write_text(json.dumps({"_bngsim": _meta("m"), "a": {"out": "1"}}))
    branch.write_text(json.dumps({"_bngsim": _meta("b"), "a": {"out": "2"}}))
    assert writer_ab.main(["compare", str(main), str(branch), "--strict"]) == 1
    assert writer_ab.main(["compare", str(main), str(branch)]) == 0


def _dumps(tmp_path, m_source, b_source, with_meta=True):
    main, branch = tmp_path / "m.json", tmp_path / "b.json"
    meta = lambda s: {"_bngsim": _meta(s)} if with_meta else {}  # noqa: E731
    main.write_text(json.dumps({**meta(m_source), "a": {"out": "1"}}))
    branch.write_text(json.dumps({**meta(b_source), "a": {"out": "1"}}))
    return main, branch


def test_two_dumps_of_one_bngsim_are_refused(tmp_path, capsys):
    """#1829's first run: PYTHONPATH lost to the editable install's import hook,
    and 'main' was the branch: 984 identical, saying nothing."""
    main, branch = _dumps(tmp_path, "abc", "abc")
    assert writer_ab.main(["compare", str(main), str(branch)]) == 2
    assert "same bngsim source" in capsys.readouterr().err


def test_a_dump_without_its_bngsim_s_record_is_refused(tmp_path, capsys):
    """A failed dump leaves the last good one in place: it is not read as new."""
    main, branch = _dumps(tmp_path, "abc", "def", with_meta=False)
    assert writer_ab.main(["compare", str(main), str(branch)]) == 2
    assert "dump both again" in capsys.readouterr().err


def test_two_bngsims_are_compared_and_named(tmp_path, capsys):
    main, branch = _dumps(tmp_path, "abc", "def")
    assert writer_ab.main(["compare", str(main), str(branch)]) == 0
    out = capsys.readouterr().out
    assert "main: bngsim 1 from /x/abc (source abc)" in out and "branch: bngsim 1 from /x/def" in out


def test_use_package_reads_bngsim_from_the_directory_past_an_editable_hook(tmp_path, monkeypatch):
    import types

    pkg = tmp_path / "pkg" / "bngsim"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("__version__ = 'from-dir'\n")

    class _EditableFinder:  # what scikit-build's editable install puts on sys.meta_path
        def find_spec(self, name, path=None, target=None):
            if name == "bngsim":
                raise AssertionError("the editable hook was asked")
            return None

    monkeypatch.setattr(sys, "meta_path", [_EditableFinder(), *sys.meta_path])
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setitem(sys.modules, "bngsim", types.ModuleType("bngsim"))
    writer_ab.use_package(tmp_path / "pkg")
    import bngsim

    assert bngsim.__version__ == "from-dir"
    meta = writer_ab.which_bngsim()
    assert meta["version"] == "from-dir" and len(meta["source"]) == 16
    sys.modules.pop("bngsim", None)
