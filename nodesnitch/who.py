"""Find which extension is behind an action by reading the call stack.

The nearest extension or ComfyUI file on the stack is the one that acted; libraries only act for someone else, but
their name says a lot: it was not the author of the extension who wrote that code.
Work that continues in a task or a thread belongs to whoever started it. When there is no answer, say so.
"""

from __future__ import annotations

import asyncio
import concurrent.futures.thread
import functools
import os
import sys
import threading
from asyncio.events import Handle
from typing import TYPE_CHECKING, Any, NamedTuple
from weakref import WeakKeyDictionary

from .places import tidy

if TYPE_CHECKING:
    from collections.abc import Iterable
    from types import CodeType, FrameType

COMFYUI = "ComfyUI"
UNKNOWN = "Unknown"

# These files of ComfyUI hand the control to the extensions. The rest of its code also works on behalf of them.
_COMFYUI_STARTERS = ("main.py", "execution.py", "server.py", "app" + os.sep)

_TASK_STEP = Handle._run.__code__  # noqa: SLF001
_THREAD_START = threading.Thread._bootstrap.__code__  # noqa: SLF001  # ty: ignore[missing-attribute]
_POOL_WORK = concurrent.futures.thread._WorkItem.run.__code__  # noqa: SLF001
_MYSELF = ("", "")
_PYTHON = os.path.dirname(os.__file__) + os.sep
_PACKAGES = (os.sep + "site-packages" + os.sep, os.sep + "dist-packages" + os.sep)

# Libraries that only do what they are told. For these, the line of the extension says enough.
_TOOLS = {
    "PIL",
    "aiohappyeyeballs",
    "aiohttp",
    "anyio",
    "httpcore",
    "httpcore2",
    "httpx",
    "httpx2",
    "numpy",
    "requests",
    "safetensors",
    "socks",
    "torch",
    "trio",
    "urllib3",
    "websocket",
    "websockets",
}


class Owner(NamedTuple):
    """Who did something, and the line of code it came from."""

    name: str
    where: str = ""
    direct: bool = True  # False: the line is where the task or thread was started
    asked_by: str = ""  # the other extension that called this one
    through: str = ""  # the library that did it

    @property
    def is_extension(self) -> bool:
        """Tell whether it is an extension and not ComfyUI itself."""
        return self.name not in (COMFYUI, UNKNOWN)


NOBODY = Owner(UNKNOWN)


def origin(line: str, library: str) -> str:
    """Write where something came from, to put it after its title."""
    known = ", ".join(filter(None, (line, library and f"through the {library} library")))
    return f" ({known})" if known else ""


class Stack:
    """Reads the call stack of the current thread."""

    def __init__(self, comfyui: str, extensions: Iterable[str], myself: str) -> None:
        """Take the folders of ComfyUI, of its extensions and of NodeSnitch."""
        self._comfyui = tidy(comfyui) + os.sep
        # custom_nodes may be a link itself, and some extensions import their own files by the real path.
        forms = [form for folder in extensions for form in (folder, os.path.realpath(folder))]
        self._extensions = list(dict.fromkeys(tidy(form) + os.sep for form in forms))
        self._myself = {tidy(myself) + os.sep, tidy(os.path.realpath(myself)) + os.sep}
        self._links = self._linked_extensions(extensions)
        self._files: dict[str, tuple[str, str] | None] = {}
        self._starters: WeakKeyDictionary[object, Owner] = WeakKeyDictionary()
        self._replaced: dict[tuple[CodeType, CodeType], bool] = {}

    @staticmethod
    def _linked_extensions(folders: Iterable[str]) -> list[tuple[str, str]]:
        """List the extensions that are links to a folder somewhere else, as developers often have them."""
        links = []
        for folder in map(os.path.realpath, folders):
            for name in os.listdir(folder) if os.path.isdir(folder) else ():
                path = os.path.join(folder, name)
                real = os.path.realpath(path)
                if tidy(real) != tidy(path):
                    links.append((tidy(real) + os.sep, name))
        return links

    def owner(self) -> Owner:
        """Return who is behind what is happening right now."""
        frame: FrameType | None = sys._getframe(1)  # noqa: SLF001
        library: FrameType | None = None
        through = ""
        while frame is not None:
            side = self._side(frame.f_code.co_filename)
            if side is None:
                library = frame
                through = through or _library(frame.f_code.co_filename)
                starter = self._starter(frame)
                if starter is not None:
                    return starter._replace(through=through or starter.through)
            elif side is not _MYSELF and not (library and self._took_the_place_of(frame, library)):
                asked_by = "" if side[0] == COMFYUI else self._other_extension(frame.f_back, side[0])
                return Owner(side[0], f"{side[1]}:{frame.f_lineno}", asked_by=asked_by, through=through)
            frame = frame.f_back
        return NOBODY._replace(through=through)

    def _starter(self, frame: FrameType) -> Owner | None:
        """Return who started the task or thread, when this is its first frame."""
        code = frame.f_code
        if code is _TASK_STEP:
            return self._task_starter()
        if code is _POOL_WORK:
            return self._starters.get(_function_of(frame.f_locals["self"]), NOBODY)
        if code is _THREAD_START:
            return self._starters.get(frame.f_locals["self"], NOBODY)
        return None

    def _other_extension(self, frame: FrameType | None, name: str) -> str:
        """Return the extension that called the one that acted, when they are different."""
        while frame is not None:
            side = self._side(frame.f_code.co_filename)
            if side is None:
                starter = self._starter(frame)
                if starter is not None:
                    return starter.name if starter.is_extension and starter.name != name else ""
            elif side[0] == COMFYUI:
                return ""
            elif side is not _MYSELF and side[0] != name:
                return side[0]
            frame = frame.f_back
        return ""

    def _took_the_place_of(self, frame: FrameType, library: FrameType) -> bool:
        """Tell whether an extension put this function in the place of the library's one that it calls.

        Some extensions do that to add a proxy or a message. From then on, everybody's calls go through them.
        """
        pair = (frame.f_code, library.f_code)
        if pair not in self._replaced:
            name, module = library.f_code.co_name, library.f_globals.get("__name__") or ""
            holders = [sys.modules.get(module), sys.modules.get(module.partition(".")[0])]
            if library.f_code.co_argcount:
                holders.append(type(library.f_locals.get(library.f_code.co_varnames[0])))
            now = [getattr(getattr(holder, name, None), "__code__", None) for holder in holders]
            self._replaced[pair] = frame.f_code in now
        return self._replaced[pair]

    def _side(self, filename: str) -> tuple[str, str] | None:
        """Tell who a source file belongs to. None is a library, which only acts for others."""
        if filename not in self._files:
            self._files[filename] = self._find_side(filename)
        return self._files[filename]

    def _find_side(self, filename: str) -> tuple[str, str] | None:
        # Code without a file, or Python's own: in the portable version of ComfyUI it is just "subprocess.py".
        if not os.path.isabs(filename):
            return None
        path = tidy(filename)
        if any(path.startswith(folder) for folder in self._myself):
            return _MYSELF
        shown = filename if len(filename) == len(path) else path
        for folder in self._extensions:
            if path.startswith(folder):
                name, _, inner = shown[len(folder) :].partition(os.sep)
                return name, inner or name
        for folder, name in self._links:
            if path.startswith(folder):
                return name, shown[len(folder) :]
        if path.startswith(self._comfyui) and path[len(self._comfyui) :].startswith(_COMFYUI_STARTERS):
            return COMFYUI, shown[len(self._comfyui) :]
        return None

    def caller(self, *skip: str) -> str:
        """Return the source file of the nearest caller that is not NodeSnitch nor one of the skipped files."""
        frame: FrameType | None = sys._getframe(1)  # noqa: SLF001
        while frame is not None:
            name = frame.f_code.co_filename
            if name not in skip and self._side(name) is not _MYSELF:
                return name
            frame = frame.f_back
        return ""

    def nearest(self) -> list[str]:
        """Return the source files of the nearest calls, up to the first one that is not Python's own code."""
        files = []
        frame: FrameType | None = sys._getframe(1)  # noqa: SLF001
        while frame is not None:
            name = frame.f_code.co_filename
            if self._side(name) is not _MYSELF:
                files.append(name)
                if not _is_python(name):
                    break
            frame = frame.f_back
        return files

    def is_extension_code(self) -> bool:
        """Tell whether the nearest caller is the code of an extension and not a library."""
        side = self._side(self.caller())
        return side is not None and side[0] != COMFYUI

    def remember_thread(self, function: object) -> None:
        """Note who starts a thread."""
        thread = getattr(function, "__self__", None)
        if isinstance(thread, threading.Thread):
            self._starters[thread] = self.owner()._replace(direct=False)

    def remember_work(self, function: object) -> None:
        """Note who hands a function to a pool of threads."""
        self._starters[function] = self.owner()._replace(direct=False)

    def remember_task(self, task: object) -> None:
        """Note who creates a task, when it is an extension."""
        owner = self.owner()
        if owner.is_extension:
            self._starters[task] = owner._replace(direct=False)

    def _task_starter(self) -> Owner | None:
        try:
            task = asyncio.current_task()
        except RuntimeError:
            return None
        return self._starters.get(task) if task is not None else None


@functools.cache
def _library(filename: str) -> str:
    """Return the name of the library that a source file belongs to, unless it only does what it is told."""
    for folder in _PACKAGES:
        _, found, inner = filename.rpartition(folder)
        if found:
            name = inner.partition(os.sep)[0].removesuffix(".py")
            return "" if name in _TOOLS else name
    return ""


def _is_python(filename: str) -> bool:
    """Tell whether a source file is part of Python itself."""
    if not os.path.isabs(filename):
        return True
    return filename.startswith(_PYTHON) and not any(folder in filename for folder in _PACKAGES)


def _function_of(work: Any) -> object:
    """Return what a pool of threads has to run. Python 3.14 keeps it in another place."""
    return work.fn if hasattr(work, "fn") else work.task[0]
