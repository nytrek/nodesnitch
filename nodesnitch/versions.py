"""Finds which version of an extension is installed, by reading its files."""

from __future__ import annotations

import contextlib
import os
import re

_VERSION = re.compile(r"""^version\s*=\s*["']([^"'\n]{1,40})["']""", re.MULTILINE)


def version_of(name: str, extension_dirs: list[str]) -> str:
    """Return the version in pyproject.toml and the commit, whichever there is."""
    for folder in extension_dirs:
        path = os.path.join(folder, name)
        if os.path.isdir(path):
            found = _VERSION.search(_read(os.path.join(path, "pyproject.toml")))
            return " ".join(filter(None, [found.group(1) if found else "", _commit(path)]))
    return ""


def _commit(path: str) -> str:
    git = os.path.join(path, ".git")
    head = _read(os.path.join(git, "HEAD")).strip()
    if not head.startswith("ref: "):
        return head[:7]
    branch = head[5:]
    commit = _read(os.path.join(git, *branch.split("/"))).strip()
    if not commit:
        packed = re.search(
            rf"^([0-9a-f]{{40}}) {re.escape(branch)}$", _read(os.path.join(git, "packed-refs")), re.MULTILINE
        )
        commit = packed.group(1) if packed else ""
    return commit[:7]


def _read(path: str) -> str:
    with contextlib.suppress(OSError), open(path, encoding="utf-8", errors="replace") as file:
        return file.read(200_000)
    return ""
