#!/usr/bin/env python3
"""A writer's output on a corpus, main against a branch: how many files are
identical, and which differ.

    # with main's bngsim (a main worktree's venv), then the branch's:
    ~/work/bngsim-main/.venv/bin/python writer_ab.py dump --kind protocol --repo ~/work/bngsim-N --out main.json
    ~/work/bngsim-N/.venv/bin/python    writer_ab.py dump --kind protocol --repo ~/work/bngsim-N --out branch.json
    python writer_ab.py compare main.json branch.json --log ~/work/ab-N/writer_ab.log

``dump`` writes a digest of each output for each file of the corpus, read from
--repo (the same files for both runs: pass the branch's checkout to both);
the bngsim that writes them is the one the running Python imports, or the one
in --package DIR (a directory holding a ``bngsim`` package, such as
``git archive main python/bngsim`` with the branch's compiled core copied in):
an editable install's import hook outranks PYTHONPATH, so PYTHONPATH alone
reads the branch twice. Each dump records which bngsim it read, and
``compare`` refuses two dumps of one bngsim's code. ``compare``
counts them; its log, passed to prepr_check.py with --evidence, answers "a
writer change is checked on a corpus". A file a writer refuses is recorded by
its error's type, so a new refusal shows as a difference too.

Kinds:
  protocol   every tracked .bngl with actions: the parsed protocol written back
             (write_bngl_protocol), as SED-ML (write_sedml_protocol), and as the
             actions block for its network (_on_its_network, where the bngsim
             has it)
  sbml       every .xml/.sbml under --corpus: sbml_to_net's .net and
             sbml_to_bngl's .bngl
  call       --call MODULE:FUNCTION, called with each file's path under
             --corpus (--glob), its return value (text) digested

#1791: reusing the code generator's sort rewrote 521 of 1,291 files with
nothing wrong; only a corpus showed it. #1829: 984 protocol files, identical.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


def _attempt(make) -> str:
    try:
        return _digest(make())
    except Exception as exc:  # noqa: BLE001 — a refusal is an outcome to compare
        return f"ERR {type(exc).__name__}"


def _tracked(repo: Path, pattern: str) -> list[Path]:
    out = subprocess.run(["git", "ls-files", "-z", pattern], cwd=repo, capture_output=True, text=True, check=True)
    return [repo / f for f in out.stdout.split("\0") if f]


def use_package(directory: Path) -> None:
    """Import bngsim from *directory*: ahead of sys.path, and past the import
    hooks of an editable install (scikit-build's, setuptools'), which would
    otherwise answer for ``bngsim`` whatever sys.path says."""
    if not (directory / "bngsim" / "__init__.py").is_file():
        raise SystemExit(f"writer_ab: no bngsim package in {directory}")
    sys.meta_path[:] = [
        f for f in sys.meta_path if "editable" not in (type(f).__module__ + type(f).__name__).lower()
    ]
    for name in [m for m in sys.modules if m == "bngsim" or m.startswith("bngsim.")]:
        del sys.modules[name]
    sys.path.insert(0, str(directory))


def which_bngsim() -> dict[str, str]:
    """Where the imported bngsim is, its version, and a digest of its Python
    source: what tells two dumps' code apart."""
    import bngsim

    root = Path(bngsim.__file__).resolve().parent
    h = hashlib.sha256()
    for f in sorted(root.rglob("*.py")):
        h.update(str(f.relative_to(root)).encode())
        h.update(f.read_bytes())
    return {"file": str(root), "version": str(bngsim.__version__), "source": h.hexdigest()[:16]}


def dump_protocol(repo: Path) -> dict[str, dict[str, str]]:
    from bngsim.convert import parse_bngl_protocol, write_bngl_protocol, write_sedml_protocol

    try:
        from bngsim.convert._protocol import _on_its_network
    except ImportError:  # a bngsim before #1687
        _on_its_network = None
    out: dict[str, dict[str, str]] = {}
    for path in _tracked(repo, "*.bngl"):
        text = path.read_text(encoding="utf-8", errors="replace")
        if "begin actions" not in text and "simulate" not in text:
            continue
        key = str(path.relative_to(repo))
        try:
            p = parse_bngl_protocol(str(path))
        except Exception as exc:  # noqa: BLE001
            out[key] = {"parse": f"ERR {type(exc).__name__}"}
            continue
        rec = {"bngl": _attempt(lambda p=p: write_bngl_protocol(p))}
        if p.experiments:
            rec["sedml"] = _attempt(lambda p=p: write_sedml_protocol(p, model_source="model.xml"))
        if _on_its_network is not None:
            rec["network_actions"] = _attempt(
                lambda p=p: (lambda spec_notes: write_bngl_protocol(spec_notes[0]) + "|" + "|".join(spec_notes[1]))(
                    _on_its_network(p)
                )
            )
        out[key] = rec
    return out


def dump_sbml(corpus: Path) -> dict[str, dict[str, str]]:
    from bngsim.convert import sbml_to_bngl, sbml_to_net

    out: dict[str, dict[str, str]] = {}
    files = sorted(p for p in corpus.rglob("*") if p.suffix in (".xml", ".sbml") and p.is_file())
    with tempfile.TemporaryDirectory() as tmp:
        for path in files:
            key = str(path.relative_to(corpus))

            def write(fn, suffix, path=path):
                dest = Path(tmp) / f"out{suffix}"
                fn(str(path), str(dest))
                return dest.read_text(encoding="utf-8", errors="replace")

            out[key] = {
                "net": _attempt(lambda: write(sbml_to_net, ".net")),
                "bngl": _attempt(lambda: write(sbml_to_bngl, ".bngl")),
            }
    return out


def dump_call(corpus: Path, call: str, glob: str) -> dict[str, dict[str, str]]:
    module, _, name = call.partition(":")
    fn = getattr(importlib.import_module(module), name)
    return {
        str(p.relative_to(corpus)): {"out": _attempt(lambda p=p: str(fn(p)))}
        for p in sorted(corpus.rglob(glob))
        if p.is_file()
    }


def compare(main: dict, branch: dict) -> tuple[list[str], dict]:
    """The log's lines, and the counts they report."""
    files = sorted(set(main) | set(branch))
    same = [f for f in files if main.get(f) == branch.get(f)]
    differ = [f for f in files if main.get(f) != branch.get(f)]
    outputs: dict[str, list[int]] = {}
    for f in files:
        a, b = main.get(f, {}), branch.get(f, {})
        for part in sorted(set(a) | set(b)):
            outputs.setdefault(part, [0, 0])[a.get(part) != b.get(part)] += 1
    lines = [f"corpus: {len(files)} files, {len(same)} identical, {len(differ)} differ"]
    lines += [f"  {part}: {s} identical, {d} differ" for part, (s, d) in outputs.items()]
    for f in differ[:40]:
        a, b = main.get(f, {}), branch.get(f, {})
        parts = [p for p in sorted(set(a) | set(b)) if a.get(p) != b.get(p)]
        lines.append(f"  differs: {f} ({', '.join(f'{p}: {a.get(p)} -> {b.get(p)}' for p in parts)})")
    if len(differ) > 40:
        lines.append(f"  and {len(differ) - 40} more")
    return lines, {"files": len(files), "identical": len(same), "differ": len(differ)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dump", help="digest each output of the corpus with the bngsim this Python imports")
    d.add_argument("--kind", choices=("protocol", "sbml", "call"), required=True)
    d.add_argument("--repo", type=Path, default=Path("."), help="the checkout whose tracked .bngl files are the corpus")
    d.add_argument("--corpus", type=Path, help="a directory of files (sbml, call)")
    d.add_argument("--call", help="MODULE:FUNCTION for --kind call")
    d.add_argument("--glob", default="*", help="the files under --corpus for --kind call")
    d.add_argument("--package", type=Path, help="a directory holding the bngsim package to read")
    d.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("compare", help="count identical and differing files")
    c.add_argument("main", type=Path)
    c.add_argument("branch", type=Path)
    c.add_argument("--log", type=Path, help="also write the report here, for prepr_check.py --evidence")
    c.add_argument("--strict", action="store_true", help="exit 1 where any file differs")
    a = ap.parse_args(argv)
    if a.cmd == "dump":
        warnings.simplefilter("ignore")
        if a.package:
            use_package(a.package.resolve())
        if a.kind == "protocol":
            data = dump_protocol(a.repo.resolve())
        elif a.kind == "sbml":
            if not a.corpus:
                ap.error("--kind sbml needs --corpus")
            data = dump_sbml(a.corpus.resolve())
        else:
            if not (a.corpus and a.call):
                ap.error("--kind call needs --corpus and --call")
            data = dump_call(a.corpus.resolve(), a.call, a.glob)
        meta = which_bngsim()
        a.out.write_text(json.dumps({"_bngsim": meta, **data}, indent=0, sort_keys=True), encoding="utf-8")
        print(f"{len(data)} files, bngsim {meta['version']} from {meta['file']} (source {meta['source']})")
        return 0
    main_data, branch_data = json.loads(a.main.read_text()), json.loads(a.branch.read_text())
    m, b = main_data.pop("_bngsim", None), branch_data.pop("_bngsim", None)
    if not (m and b):
        print("writer_ab: a dump without the record of the bngsim that wrote it (an old dump, or a "
              "failed one left over): dump both again", file=sys.stderr)
        return 2
    if m["source"] == b["source"]:
        print(f"writer_ab: both dumps read the same bngsim source ({m['source']}, {m['file']}): "
              "the comparison would say nothing; read main's with --package", file=sys.stderr)
        return 2
    lines, counts = compare(main_data, branch_data)
    lines.insert(1, f"  main: bngsim {m['version']} from {m['file']} (source {m['source']})")
    lines.insert(2, f"  branch: bngsim {b['version']} from {b['file']} (source {b['source']})")
    text = "\n".join(lines) + "\n"
    print(text, end="")
    if a.log:
        a.log.parent.mkdir(parents=True, exist_ok=True)
        a.log.write_text(text, encoding="utf-8")
    return 1 if a.strict and counts["differ"] else 0


if __name__ == "__main__":
    sys.exit(main())
