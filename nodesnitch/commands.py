"""Reads a command line: which program it runs, what it installs, and which passwords to hide in it."""

from __future__ import annotations

import os
import re
import shlex
import shutil
from typing import Any

_SHELLS = ("sh", "bash", "zsh", "cmd")
_TAKES_A_VALUE = frozenset(
    "-r --requirement -c --constraint -i --index-url --extra-index-url -f --find-links -t --target -p".split()
)
# The shell has these inside, and Windows always has explorer. There is no need to look for them.
_ALWAYS_THERE = frozenset(
    "explorer cd copy del dir echo exec exit export md mkdir move rd ren rmdir set source start test type ver".split()
)
_TOKEN = re.compile(
    r"(?P<keep>://[^/\s:@]+:|--?[\w-]*(?:token|key|password|secret)[=\s]+|\b(?:token|key|password|secret)="
    r"|authorization:\s*\w+\s+)[^\s@&\"']+"
    r"|\b(?:hf_|sk-|ghp_|gho_|github_pat_|xox[bp]-|AKIA)[\w-]{8,}",
    re.IGNORECASE,
)


def split(command: Any) -> list[str]:
    """Split a command into words, without the shell that wraps it."""
    if isinstance(command, (str, bytes, os.PathLike)):
        text = os.fsdecode(command)
        try:
            words = shlex.split(text, posix=os.name != "nt")
        except ValueError:
            words = text.split()
    else:
        words = [os.fsdecode(word) for word in command]
    words = [word.strip('"') for word in words]
    if len(words) > 2 and name(words[:1]) in _SHELLS and words[1].lower() in ("-c", "/c", "-lc"):
        return split(" ".join(words[2:]).strip('"')) or words
    return words


def name(words: list[str]) -> str:
    """Return the name people know a program by."""
    program = words[0].replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower().removesuffix(".exe")
    if not program.startswith("python"):
        return program
    options = iter(words[1:])
    for word in options:
        if word.startswith("-m"):
            return word[2:] or next(options, "python")
        if word in ("-X", "-W"):
            next(options, None)
        elif not word.startswith("-"):
            break
    return "python"


def is_there(words: list[str], folder: Any = None, env: Any = None) -> bool:
    """Tell whether this computer has the program of a command, which starts in a folder with an environment."""
    program = words[0]
    if os.path.dirname(program) and os.name != "nt":  # Windows looks for it from the current folder
        program = os.path.join(os.fsdecode(folder or ""), program)
    path = env.get("PATH") if isinstance(env, dict) else None
    return program in _ALWAYS_THERE or shutil.which(program, path=path) is not None


def changed_packages(words: list[str]) -> tuple[str, list[str]] | None:
    """Return what a pip or uv command does to which packages, or None when it does something else."""
    action = next((word for word in words if word in ("install", "uninstall")), "")
    if not action or not re.fullmatch(r"pip[\d.]*|uv", name(words)):
        return None
    packages, skip = [], False
    for word in words[words.index(action) + 1 :]:
        if skip:
            skip = False
        elif word in _TAKES_A_VALUE:
            skip = True
        elif not word.startswith("-"):
            packages.append(word)
    return action, packages


def hide_tokens(text: str) -> str:
    """Replace passwords and tokens with dots."""
    return _TOKEN.sub(lambda match: (match.group("keep") or "") + "•••", text)
