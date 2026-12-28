"""Listens to what Python announces before it acts, and writes down what matters.

Python raises an audit event (PEP 578) before it opens a file, starts a program or connects to a site. This module
only listens: it never stops or changes an action. It is not a sandbox: an extension made to hide from it can do so.
"""

from __future__ import annotations

import asyncio.base_events
import concurrent.futures.thread
import ctypes.util
import functools
import ipaddress
import logging
import os
import platform
import socket
import subprocess
import sys
import threading
import time
import uuid
import weakref
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote

from . import commands, rules
from .places import Place
from .who import COMFYUI, origin

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import FrameType

    from .ledger import Ledger
    from .places import Places, Spot
    from .who import Owner, Stack

    _Address = ipaddress.IPv4Address | ipaddress.IPv6Address

log = logging.getLogger("nodesnitch")

_WRITING = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
_MODEL_FILES = (".pt", ".pth", ".ckpt", ".bin", ".pkl", ".pickle", ".pt2", ".joblib", ".npy", ".npz")
_MANAGER = "comfyui-manager"  # installing, updating and downloading is its job
_LOOKUP_IS_RECENT = 5.0
_REGISTRY_WRITE = 0x0002  # KEY_SET_VALUE
_MAX_ERRORS = 20
_MAX_PROGRAMS = 20  # in one command


def _file_of(function: Any) -> str:
    return function.__code__.co_filename


_OS = _file_of(os.makedirs)
_SUBPROCESS = _file_of(subprocess.Popen.__init__)
_SOCKET = _file_of(socket.create_connection)
# Parts of Python and of matplotlib that start small programs to learn about the computer. Nobody asked for them.
_CURIOUS = {_file_of(platform.platform), _file_of(uuid.getnode), _file_of(ctypes.util.find_library)}
_FONTS = os.path.join("matplotlib", "font_manager.py")


class Watcher:
    """Turns audit events into facts."""

    def __init__(self, stack: Stack, places: Places, ledger: Ledger, own_port: int = 0) -> None:
        """Take what is needed to know who acted, where, and where to write it."""
        self.stack = stack
        self.places = places
        self.ledger = ledger
        self.own_port = own_port
        self.errors: list[str] = []
        self._thread = threading.local()
        self._looked_up: dict[str, float] = {}  # when each one last asked for the address of a name
        self._ports: list[tuple[weakref.ref[Any], Owner, str, int]] = []  # not known yet whether they stay open
        self._this_computer = {"localhost", socket.gethostname().lower()}
        self._off = False

    def start(self) -> None:
        """Start listening. Python offers no way to remove a listener."""
        handlers = self._handlers()
        run = self._run

        def listen(event: str, args: tuple[Any, ...]) -> None:
            handler = handlers.get(event)
            if handler is not None:
                run(event, handler, args)

        self._follow_tasks()
        self._follow_pools()
        if sys.version_info < (3, 12):
            self._follow_threads()
        if hasattr(os, "register_at_fork"):
            os.register_at_fork(after_in_child=self.stop)
        sys.addaudithook(listen)

    def stop(self) -> None:
        """Ignore everything from now on. Used in copies of the process, which would write over each other."""
        self._off = True

    def ignore_this_thread(self) -> None:
        """Do not watch the current thread, which belongs to NodeSnitch."""
        self._thread.busy = True

    def _run(self, event: str, handler: Callable[..., None], args: tuple[Any, ...]) -> None:
        """Call a handler. Whatever goes wrong in it must never reach the code that is being watched."""
        if self._off or getattr(self._thread, "busy", False):
            return
        self._thread.busy = True
        try:
            handler(*args)
        except Exception as error:  # noqa: BLE001
            if len(self.errors) < _MAX_ERRORS:
                self.errors.append(f"{event}: {type(error).__name__}: {error}")
        finally:
            self._thread.busy = False

    def _handlers(self) -> dict[str, Callable[..., None]]:
        return {
            "open": self._on_open,
            "sqlite3.connect": lambda path: self._on_open(path, "r", os.O_RDONLY),
            "os.rename": lambda source, target, *_: self._on_move(source, target),
            "os.link": lambda source, target, *_: self._on_move(source, target),
            "os.symlink": lambda source, target, *_: self._on_move(source, target),
            "_winapi.CopyFile2": lambda source, target, *_: self._on_copy(source, target),
            "os.remove": self._on_remove,
            "shutil.rmtree": lambda path, *_: self._on_open(os.path.join(path, ""), "delete", os.O_WRONLY),
            "subprocess.Popen": lambda program, args, cwd, env: self._on_program(args or program, cwd, env),
            "os.system": self._on_program,
            "os.posix_spawn": lambda _path, args, _env: self._on_spawn(args),
            "os.exec": lambda _path, args, _env: self._on_spawn(args),
            "os.spawn": lambda _mode, _path, args, _env: self._on_spawn(args),
            "pty.spawn": self._on_program,
            "os.startfile": lambda path, *_: self._on_program(["explorer", os.fspath(path)]),
            "_winapi.CreateProcess": lambda program, command, cwd: self._on_spawn(command or program, cwd),
            "winreg.CreateKey": lambda _key, path, access: self._on_registry(path, access),
            "winreg.OpenKey": lambda _key, path, access: self._on_registry(path, access),
            "socket.getaddrinfo": lambda host, port, *_: self._on_lookup(host, port),
            "socket.gethostbyname": lambda host: self._on_lookup(host, None),
            "socket.connect": self._on_connect,
            "socket.sendto": lambda _socket, target: self._on_connect(None, target),
            "socket.bind": self._on_bind,
            "pickle.find_class": self._on_model_import,
            "ctypes.dlopen": self._on_native,
            "import": lambda _module, path, *_: self._on_native(path),
            "exec": self._on_exec,
            "_thread.start_new_thread": lambda function, *_: self.stack.remember_thread(function),
            "_thread.start_joinable_thread": lambda function, *_: self.stack.remember_thread(function),
        }

    def _follow_tasks(self) -> None:
        """Remember who creates each task: asyncio runs it later, from its own code."""
        loop = asyncio.base_events.BaseEventLoop
        create_task = loop.create_task

        @functools.wraps(create_task)
        def create_task_and_remember(self_: Any, *args: Any, **kwargs: Any) -> Any:
            task = create_task(self_, *args, **kwargs)
            self._run("create_task", self.stack.remember_task, (task,))
            return task

        loop.create_task = create_task_and_remember  # ty: ignore[invalid-assignment]

    def _follow_pools(self) -> None:
        """Remember who hands each function to a pool of threads. asyncio.to_thread also uses one, shared by all."""
        pool = concurrent.futures.thread.ThreadPoolExecutor
        submit = pool.submit

        @functools.wraps(submit)
        def submit_and_remember(self_: Any, fn: Any, /, *args: Any, **kwargs: Any) -> Any:
            if not callable(fn):
                return submit(self_, fn, *args, **kwargs)
            work = functools.partial(fn, *args, **kwargs)  # an object of its own, to tell it from other calls
            self._run("submit", self.stack.remember_work, (work,))
            return submit(self_, work)

        pool.submit = submit_and_remember  # ty: ignore[invalid-assignment]

    def _follow_threads(self) -> None:
        """Remember who starts each thread. Since version 3.12, Python announces it."""
        start = threading._start_new_thread  # noqa: SLF001  # ty: ignore[missing-attribute]

        def start_and_remember(function: Any, *args: Any) -> Any:
            self._run("start_new_thread", self.stack.remember_thread, (function,))
            return start(function, *args)

        threading._start_new_thread = start_and_remember  # noqa: SLF001  # ty: ignore[missing-attribute]

    def _note(self, owner: Owner, kind: str, target: str, text: str, level: int = 0, detail: str = "") -> None:
        text = _clean(text)
        fact = self.ledger.note(owner, kind, target, text, level, _clean(detail))
        if fact is not None and level > 1:
            log.warning("[NodeSnitch] %s: %s%s", owner.name, text, origin(owner.where, owner.through))

    # Files

    def _on_open(self, path: object, mode: str | None, flags: object) -> None:
        if isinstance(path, bytes):
            path = os.fsdecode(path)
        if not isinstance(path, (str, os.PathLike)):
            return
        path = _plain_path(os.fspath(path))
        if not path or path == ":memory:":
            return
        path = os.path.join(os.getcwd(), path)
        writing = isinstance(flags, int) and bool(flags & _WRITING)
        if not writing and path.lower().endswith(_MODEL_FILES):
            self._thread.model = path
        spot = self.places.of(path)
        if spot.private:
            self._on_private_file(spot, os.path.join(spot.folder, os.path.basename(path)), mode, writing=writing)
        elif writing and spot.place is not Place.INSIDE and "__pycache__" not in path:
            self._on_changed_code(spot, path)

    def _on_remove(self, path: object, folder: int = -1) -> None:
        """Note a deleted file. shutil.rmtree has its own event, and then gives bare names inside an open folder."""
        if folder == -1:
            self._on_open(path, "delete", os.O_WRONLY)

    def _on_copy(self, source: object, target: object) -> None:
        """Windows copies a file in one step, and Python does not announce that it opens it."""
        self._on_open(source, "r", os.O_RDONLY)
        self._on_open(target, "w", os.O_WRONLY)

    def _on_move(self, source: Any, target: object) -> None:
        if rules.secret_in(os.fsdecode(source)):
            self._on_open(source, "r", os.O_RDONLY)
        self._on_open(target, "w", os.O_WRONLY)

    def _on_registry(self, path: object, access: int) -> None:
        if isinstance(path, str) and access & _REGISTRY_WRITE and rules.is_startup_key(path):
            text = "Changed the programs that start with your computer"
            self._note(self.stack.owner(), "startup", "registry", text, 2, path)

    def _on_private_file(self, spot: Spot, path: str, mode: str | None, *, writing: bool) -> None:
        secret = rules.secret_in(path)
        startup = writing and rules.is_startup_file(path)
        personal = spot.place is Place.OUTSIDE or (spot.place is Place.SYSTEM and writing)
        if not (secret or startup or personal):
            return
        # Python announces what it is about to try. A file has to be there to read or delete it.
        if (mode == "delete" or not writing) and not os.path.exists(path):
            if secret and not rules.is_often_missing(secret):
                self._note(
                    self.stack.owner(), "search", secret, f"Looked for your {secret}", 2, self.places.short(path)
                )
        elif mode != "delete" and os.path.isdir(path):
            return  # opening a folder touches no file, and for temporary files Python first announces their folder
        elif startup:
            shown = self.places.short(path)
            text = f"Changed a file that runs when your computer starts: {shown}"
            self._note(self.stack.owner(), "startup", os.path.normcase(shown), text, 2, shown)
        elif secret:
            self._on_secret(secret, path, writing=writing)
        else:
            self._on_personal_file(path, mode, writing=writing)

    def _on_secret(self, secret: str, path: str, *, writing: bool) -> None:
        owner, shown = self.stack.owner(), self.places.short(path)
        if any(rules.is_usual_reader(secret, reader) for reader in self.stack.nearest()):
            self._note(owner, "login", secret, f"Used your {secret}", 0, shown)
        else:
            self._note(owner, "secret", secret, f"{'Changed' if writing else 'Opened'} your {secret}", 2, shown)

    def _on_personal_file(self, path: str, mode: str | None, *, writing: bool) -> None:
        settings = self.places.is_settings(path)
        if settings and not writing:
            return  # programs read their own settings all the time
        owner = self.stack.owner()
        if not owner.is_extension:
            return
        shown = self.places.short(path)
        folder = self.places.short(os.path.dirname(path), 1 if settings else 2)
        target = os.path.normcase(folder)
        if mode == "delete" and not settings:
            self._note(owner, "delete", target, f"Deleted files in {folder}", 1, shown)
        elif writing:
            self._note(owner, "save", target, f"Saved files in {folder}", 0, shown)
        else:
            self._note(owner, "read", target, f"Read files in {folder}", 0, shown)

    def _on_changed_code(self, spot: Spot, path: str) -> None:
        owner, changed = self.stack.owner(), os.path.normcase(spot.extension)
        if not owner.is_extension or os.path.normcase(owner.name) == changed:
            return
        level = 0 if owner.name.lower() == _MANAGER else 1
        shown = self.places.short(path)
        if not rules.is_code(path):  # caches, settings and downloads
            if spot.place is Place.EXTENSION:
                text = f"Saved data in the folder of another extension: {spot.extension}"
                self._note(owner, "save-extension", changed, text, 0, shown)
        elif spot.place is Place.EXTENSION:
            text = f"Changed files of another extension: {spot.extension}"
            self._note(owner, "change-extension", changed, text, level, shown)
        elif spot.place is Place.COMFYUI:
            self._note(owner, "change-comfyui", "", "Changed ComfyUI's own files", level, shown)
        else:
            self._note(owner, "change-python", "", "Changed installed Python packages", level, shown)

    # Programs

    def _on_spawn(self, command: object, folder: object = None) -> None:
        if self.stack.caller() != _SUBPROCESS:  # subprocess announces its programs on its own
            self._on_program(command, folder)

    def _on_program(self, command: object, folder: object = None, env: Any = None) -> None:
        caller = self.stack.caller(_SUBPROCESS, _OS)
        if caller in _CURIOUS or caller.endswith(_FONTS):
            return
        programs, full = commands.split(command), commands.text(command)
        if not programs:
            return
        owner, warning = self.stack.owner(), rules.suspicious(full)
        for program in programs[: 1 if warning else _MAX_PROGRAMS]:
            name = commands.name(program.words)
            change = commands.changed_packages(program.words)
            kind, target, what, level = "program", name, name, 0
            if warning:
                kind, target, what, level = "command", warning, f"a command that {warning}", 2
            elif change is not None:
                kind, packages = change
                target = ", ".join(packages) or "a list of packages"
                what = f"{name} to {kind} {target}"
                level = 0 if owner.name == COMFYUI or owner.name.lower() == _MANAGER else 1
            elif sys.argv and sys.argv[0] and sys.argv[0] in program.words and name == "python":
                self._note(owner, "program", "ComfyUI", "Restarted ComfyUI", 0, full)
                continue
            if not program.sure:
                ran = "May have run"
            else:
                ran = "Ran" if commands.is_there(program, folder, env) else "Tried to run"
            # If it really runs another day, that is another fact
            self._note(owner, kind, target if ran == "Ran" else f"{ran} {target}", f"{ran} {what}", level, full)

    # Network

    def _on_lookup(self, host: object, port: object) -> None:
        if isinstance(host, bytes):
            host = host.decode("ascii", "replace")
        if not isinstance(host, str) or not host:
            return
        owner, address = self.stack.owner(), _address(host)
        if address is None:
            self._looked_up[owner.name] = time.monotonic()
        self._contact(owner, host.lower(), address, port)

    def _on_connect(self, sock: Any, target: object) -> None:
        if not isinstance(target, tuple) or len(target) < 2:
            return
        if sock is not None and sock.type != socket.SOCK_STREAM:
            return  # connecting a UDP socket sends nothing; programs do it to learn their own address
        host, port = str(target[0]).lower(), target[1]
        address = _address(host)
        if address is not None and address.is_loopback and _is_socketpair():
            return
        owner = self.stack.owner()
        if address is None or not address.is_global or self._skipped_the_name(owner):
            self._contact(owner, host, address, port)

    def _skipped_the_name(self, owner: Owner) -> bool:
        """Tell whether an address was used as it is. Otherwise its name was noted when it was looked up."""
        last = self._looked_up.get(owner.name)
        if last is None:
            return True
        return self.stack.is_extension_code() and time.monotonic() - last > _LOOKUP_IS_RECENT

    def _contact(self, owner: Owner, host: str, address: _Address | None, port: object) -> None:
        if address is not None and (address.is_multicast or address.is_unspecified or address.is_link_local):
            return  # how programs look for printers, screens and the like
        detail = f"{host}:{port}" if port else host
        if host in self._this_computer or (address is not None and address.is_loopback):
            if port and port != self.own_port:
                text = f"Talked to a program on this computer, port {port}"
                self._note(owner, "local", str(port), text, 0, detail)
        elif address is None and not host.endswith((".local", ".lan", ".home")):
            self._note(owner, "network", host, f"Contacted {host}", 0, detail)
        elif address is not None and address.is_global:
            self._note(owner, "address", host, f"Contacted {host}, an address without a name", 1, detail)
        else:
            self._note(owner, "lan", host, f"Contacted a device in your network: {host}", 0, detail)

    def _on_bind(self, sock: Any, target: object) -> None:
        if not isinstance(target, tuple) or sock.type != socket.SOCK_STREAM or not target[1]:
            return
        address = _address(target[0])
        if target[0] == "localhost" or (address is not None and address.is_loopback):
            return
        owner = self.stack.owner()
        if owner.is_extension and target[1] != self.own_port:
            self._ports.append((weakref.ref(sock), owner, str(target[0]), target[1]))
            self.ledger.wake()

    def check_ports(self) -> None:
        """Note the ports that stay open. Taking one for a moment is only a way to see if it is free."""
        ports, self._ports = self._ports, []
        for reference, owner, host, port in ports:
            sock = reference()
            if sock is not None and sock.fileno() >= 0:
                self._note(owner, "port", str(port), f"Opened port {port} to your network", 1, f"{host}:{port}")

    # Code

    def _on_model_import(self, module: str, name: str) -> None:
        if not rules.is_risky_import(module, name):
            return
        file = os.path.basename(getattr(self._thread, "model", ""))
        text = f"Loaded a model file that runs code: {file}" if file else "Loaded saved data that runs code"
        self._note(self.stack.owner(), "model", file, text, 2, f"{module}.{name}")

    def _on_native(self, path: object) -> None:
        if not isinstance(path, (str, os.PathLike)) or os.path.basename(path) == path:
            return
        path = os.path.join(os.getcwd(), path)
        there = os.path.exists(path) or os.path.exists(f"{path}.dll")  # Windows completes the name
        if there and self.places.of(path).place is Place.EXTENSION:
            file = os.path.basename(path)
            text = f"Loaded compiled code: {file}"
            self._note(self.stack.owner(), "native", file, text, 1, self.places.short(path))

    def _on_exec(self, _code: object) -> None:
        if self.stack.is_extension_code():
            owner = self.stack.owner()
            self._note(owner, "eval", "", "Ran code that it builds as text (eval or exec)", 1, owner.where)


def _clean(text: str) -> str:
    """Replace what cannot be shown, such as the codes that move the cursor or half a letter in a broken file name."""
    if text.isprintable():
        return text
    return "".join(letter if letter.isprintable() else "\N{REPLACEMENT CHARACTER}" for letter in text)


def _plain_path(path: str) -> str:
    """Return the path inside a `file:` address, which sqlite accepts."""
    if not path.startswith("file:"):
        return path
    path = unquote(path[5:].split("?", 1)[0])
    return path.lstrip("/") if os.name == "nt" else path


def _address(host: object) -> _Address | None:
    try:
        return ipaddress.ip_address(str(host).split("%", 1)[0])
    except ValueError:
        return None


def _is_socketpair() -> bool:
    """Tell whether Windows is making a pair of sockets, which it does by connecting to itself."""
    frame: FrameType | None = sys._getframe(1)  # noqa: SLF001
    while frame is not None:
        if frame.f_code.co_filename == _SOCKET and "socketpair" in frame.f_code.co_name:
            return True
        frame = frame.f_back
    return False
