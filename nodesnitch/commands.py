"""Reads a command line: which programs it runs, what they install, and which passwords to hide in it."""

from __future__ import annotations

import os
import re
import shlex
import shutil
from typing import Any, NamedTuple
from urllib.parse import urlsplit

_SHELLS = ("sh", "bash", "zsh", "dash", "fish", "cmd")
# What can go before the program that really runs.
_BEFORE = frozenset("sudo env nohup nice time exec call command if elif while until then else do not !".split())
# The shell does these on its own. They only get a mention when there is nothing else.
_IN_THE_SHELL = frozenset(
    "cd echo exit export set source test true false type if elif while until then else do not for case function done"
    " fi esac exist pause cls clear".split()
)
# Windows always has these.
_IN_WINDOWS = frozenset("copy del dir explorer md mkdir move rd ren rmdir start ver".split())
_MAX_LENGTH = 20_000

# Where the input or the output goes, what separates two programs, or a word with its quotes.
_POSIX = re.compile(
    r"""(?P<into>[\d&]?[<>]+(?:&[\d-])?)|(?P<between>[;&|()\n]+)"""
    r"""|(?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^\s;&|()<>])+""",
    re.DOTALL,
)
_WINDOWS = re.compile(
    r"""(?P<into>[\d&]?[<>]+(?:&[\d-])?)|(?P<between>(?:[&|()\n]|;(?=\s))+)"""
    r"""|(?:"[^"]*"|'[^']*'|(?<=\w)\([^()\s]*\)|;(?!\s)|[^\s;&|()<>])+"""
)
_WRAPPED_BY_CMD = re.compile(
    r'"?[^"]*\bcmd(?:\.exe)?"?\s+(?:/[^ck\s]\S*\s+)*/[ck]\s+"(.*)"', re.IGNORECASE | re.DOTALL
)

_TAKES_A_VALUE = frozenset(
    "-r --requirement -c --constraint --channel -n --name -i --index-url --extra-index-url --index --default-index"
    " --index-strategy -f --find-links --trusted-host --proxy --timeout --retries -t --target -p --prefix --root"
    " --python --python-version --platform --only-binary --no-binary --upgrade-strategy --prerelease --torch-backend"
    " --cache-dir --log --progress-bar".split()
)
_NAME = r"[\w-]*(?:token|key|password|secret)"
_PASSWORDS = (
    re.compile(rf"""(?<=["'])({_NAME}=)[^"']+""", re.IGNORECASE),
    re.compile(
        rf"""(://[^/\s:@]+:|(?<![\w-])(?:-{_NAME}\s+|{_NAME}=)|authorization:\s*\w+\s+)"""
        r"""(?:"[^"]*"|'[^']*'|[^\s@&"']+)""",
        re.IGNORECASE,
    ),
    re.compile(r"\b()(?:hf_|sk-|ghp_|gho_|github_pat_|xox[bp]-|AKIA)[\w-]{8,}"),
)


class Program(NamedTuple):
    """A program in a command, with its options."""

    words: list[str]
    sure: bool = True  # what comes after || only runs when the one before fails
    folder: str = ""  # where the command went before, with cd


def split(command: Any) -> list[Program]:
    """Find the programs that a command runs, also inside a shell."""
    if isinstance(command, (str, bytes, os.PathLike)):
        return _read(_without_cmd(os.fsdecode(command)))
    return _programs([os.fsdecode(word) for word in command])


def _read(line: str) -> list[Program]:
    """Find the programs in a line for the shell. It understands what people usually write, not the whole language."""
    line = line[:_MAX_LENGTH].replace("^\n" if os.name == "nt" else "\\\n", " ")
    found: list[Program] = []
    words: list[str] = []
    sure, folder, skip = True, "", ""
    for piece in (_WINDOWS if os.name == "nt" else _POSIX).finditer(line):
        part = piece[0]
        if piece["into"]:
            if part.endswith("<<") and not part.endswith("<<<"):
                break  # the rest is not commands, but the text that the program reads
            skip = skip or ("" if re.search(r"&[\d-]$", part) else "word")
        elif piece["between"]:
            found += _programs(words, sure=sure, folder=folder)
            if words[:1] == ["cd"]:
                folder = os.path.join(folder, words[-1])
            words = []
            sure = "||" not in part and (sure or ";" in part or "\n" in part)
            skip = "rest" if part.endswith(")") else ""
        elif skip == "word":
            skip = ""
        elif not skip:
            words.append(_without_quotes(part))
    found += _programs(words, sure=sure, folder=folder)
    return [program for program in found if name(program.words) not in _IN_THE_SHELL] or found[:1]


def _programs(words: list[str], *, sure: bool = True, folder: str = "") -> list[Program]:
    """Return the program of a command, or the ones that it gives to a shell."""
    words = _from_the_program(words)
    if not words or not re.search(r"\w", words[0]):
        return []
    inside = _read(_script(words))
    if inside:
        return [Program(each.words, sure and each.sure, os.path.join(folder, each.folder)) for each in inside]
    return [Program(words, sure, folder)]


def _from_the_program(words: list[str]) -> list[str]:
    """Drop what goes before the program: variables, sudo and the like, with their options."""
    before = ""
    for index, word in enumerate(words):
        if word.lower() in _BEFORE:
            before = word
        elif before == "-u" or (before and re.fullmatch(r"-.*|/\w{0,5}|\d*", word)):
            before = "-u" if word == "-u" else "option"
        elif not re.match(r"\w+=", word):
            return words[index:]
    return words if before else []


def _script(words: list[str]) -> str:
    """Return what a shell has to run, or nothing if this is not a shell or it runs a file."""
    if name(words) in _SHELLS:
        for index, word in enumerate(words[1:], 2):
            if word.lower() in ("/c", "/k"):
                return " ".join(words[index:])
            if re.fullmatch(r"-[eilx]*c", word):
                return "".join(words[index : index + 1])
            if word[:1] not in ("-", "/"):
                break
    return ""


def _without_cmd(line: str) -> str:
    """Drop the shell of Windows, which Python writes before the command."""
    wrapped = _WRAPPED_BY_CMD.fullmatch(line.strip()) if os.name == "nt" else None
    return wrapped[1] if wrapped else line


def _without_quotes(word: str) -> str:
    if os.name == "nt":
        return word.replace('"', "").strip("'")
    try:
        return "".join(shlex.split(word))
    except ValueError:  # a quote that does not close
        return word


def text(command: Any) -> str:
    """Write a command as a person would, without the shell that wraps it and with its passwords hidden."""
    if isinstance(command, (str, bytes, os.PathLike)):
        line = _without_cmd(os.fsdecode(command))
    else:
        words = [os.fsdecode(word) for word in command]
        line = _script(words) or " ".join(word if re.fullmatch(r"\S+", word) else f'"{word}"' for word in words)
    if len(line) > _MAX_LENGTH:
        line = f"{line[: _MAX_LENGTH // 2]} … {line[-_MAX_LENGTH // 2 :]}"
    for password in _PASSWORDS:
        line = password.sub(r"\1•••", line)
    return line


def name(words: list[str]) -> str:
    """Return the name people know a program by."""
    program = words[0].replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower().removesuffix(".exe")
    if program != "py" and not program.startswith("python"):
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


def is_there(program: Program, folder: Any = None, env: Any = None) -> bool:
    """Tell whether this computer has a program, for a command that starts in a folder with an environment."""
    file = os.path.expanduser(program.words[0])
    moved = os.path.join(os.fsdecode(folder or ""), os.path.expanduser(program.folder), file)
    path = env.get("PATH") if isinstance(env, dict) else None
    if file.lower() in _IN_THE_SHELL or (os.name == "nt" and file.lower() in _IN_WINDOWS):
        return True
    if os.path.dirname(file):  # Windows looks for it from the current folder, unless there was a cd
        return shutil.which(moved if program.folder or os.name != "nt" else file) is not None
    return shutil.which(file, path=path) is not None or (bool(program.folder) and shutil.which(moved) is not None)


def changed_packages(words: list[str]) -> tuple[str, list[str]] | None:
    """Return what pip, uv or conda do to which packages, or None when the command does something else."""
    action = next((word for word in words if word in ("install", "uninstall")), "")
    if not action or not re.fullmatch(r"pip[\d.]*|uv|(micro)?mamba|conda", name(words)):
        return None
    packages, skip = [], False
    for word in words[words.index(action) + 1 :]:
        if skip:
            skip = False
        elif word in _TAKES_A_VALUE:
            skip = True
        elif not word.startswith("-"):
            packages.append(_package(word) if "://" in word else word)
    return action, packages


def _package(address: str) -> str:
    """Name a package that comes from an address, which can have a password inside."""
    try:
        parts = urlsplit("//" + address.split("://", 1)[1])
        name = parts.path.rstrip("/").rsplit("/", 1)[-1].split("@")[0].removesuffix(".git")
    except ValueError:
        return "a package from an address"
    return f"{name} from {parts.hostname}" if parts.hostname else name
