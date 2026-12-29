#!/usr/bin/env python3
"""Has the base moved under this branch? Ask before a long run, not after it.

    python stale_base.py                      # the repo here, against origin/main
    python stale_base.py --repo ~/src/bngsim --base origin/main
    python stale_base.py --no-fetch           # judge against the base as last fetched

A full suite, a Linux run and a set of mutants take an hour or more, and their
numbers are of the commit they ran on. Where the base gained commits meanwhile
and one of them changed a file the branch changes, the branch is rebased and
all of it is run again. Run first, this says so while a rebase is still cheap.

It fetches the base, then reports: how many commits the branch is behind; the
files both the branch and those commits changed; and whether the two merge
(`git merge-tree`, which writes nothing to the work tree or the index).

Exit status 0 where the branch is on the base's head, or behind it with no
file in common and a clean merge (a note says how far behind); 1 where a
commit on the base changed a file the branch changes, or the two do not merge:
rebase before the long run. 2 where git could not answer.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path


def git(repo: Path, *args: str, timeout: float = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=timeout)


@dataclass
class Standing:
    behind: int = 0
    ahead: int = 0
    shared: list[str] = field(default_factory=list)  # files both sides changed since they parted
    conflicts: list[str] = field(default_factory=list)  # files a merge would leave in conflict
    merges: bool = True
    base_head: str = ""

    @property
    def stale(self) -> bool:
        return bool(self.shared) or not self.merges


def _names(repo: Path, a: str, b: str) -> set[str]:
    r = git(repo, "diff", "--name-only", a, b)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:300])
    return {ln for ln in r.stdout.splitlines() if ln.strip()}


def standing(repo: Path, base: str, head: str = "HEAD") -> Standing:
    """Where *head* stands against *base*, from the commits each has that the
    other has not."""
    mb = git(repo, "merge-base", head, base)
    if mb.returncode:
        raise RuntimeError(f"no merge base of {head} and {base}: {mb.stderr.strip()[:200]}")
    fork = mb.stdout.strip()
    counts = git(repo, "rev-list", "--left-right", "--count", f"{head}...{base}")
    if counts.returncode:
        raise RuntimeError(counts.stderr.strip()[:300])
    ahead, behind = (int(x) for x in counts.stdout.split())
    s = Standing(behind=behind, ahead=ahead,
                 base_head=git(repo, "rev-parse", "--short=8", base).stdout.strip())
    if not behind:
        return s
    s.shared = sorted(_names(repo, fork, head) & _names(repo, fork, base))
    merge = git(repo, "merge-tree", "--write-tree", "--name-only", head, base)
    if merge.returncode not in (0, 1):
        raise RuntimeError(f"git merge-tree: {merge.stderr.strip()[:300]}")
    s.merges = merge.returncode == 0
    if not s.merges:
        # After the tree's id: the conflicted files, up to the first blank line.
        for ln in merge.stdout.splitlines()[1:]:
            if not ln.strip():
                break
            s.conflicts.append(ln.strip())
    return s


def report(s: Standing, base: str) -> str:
    if not s.behind:
        return f"on {base} ({s.base_head}): nothing to rebase onto"
    lines = [f"{s.behind} commit(s) behind {base} ({s.base_head}), {s.ahead} ahead"]
    if s.shared:
        lines.append(f"{len(s.shared)} file(s) changed on both sides:")
        lines += [f"  {p}" for p in s.shared[:20]]
        if len(s.shared) > 20:
            lines.append(f"  and {len(s.shared) - 20} more")
    if not s.merges:
        lines.append("the two do NOT merge" + (": conflict in " + ", ".join(s.conflicts) if s.conflicts else ""))
    if s.stale:
        lines.append("REBASE FIRST: a run made now is of code that will change before it is merged")
    else:
        lines.append("no file in common and a clean merge: a run made now stands, "
                     "but its numbers are of a base that has moved; say which")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", type=Path, default=Path("."))
    ap.add_argument("--base", default="origin/main", help="the ref the branch will merge into")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--no-fetch", action="store_true", help="do not fetch the base's remote first")
    a = ap.parse_args(argv)
    repo = a.repo.resolve()
    if not a.no_fetch and "/" in a.base:
        remote, _, branch = a.base.partition("/")
        fetched = git(repo, "fetch", "-q", remote, branch, timeout=300)
        if fetched.returncode:
            print(f"could not fetch {a.base}: {fetched.stderr.strip()[:200]}", file=sys.stderr)
            return 2
    try:
        s = standing(repo, a.base, a.head)
    except (RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
        print(f"stale_base: {e}", file=sys.stderr)
        return 2
    print(report(s, a.base))
    return 1 if s.stale else 0


if __name__ == "__main__":
    sys.exit(main())
