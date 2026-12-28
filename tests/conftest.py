"""A small copy of ComfyUI's folders, with extensions written on the spot."""

import asyncio.base_events
import concurrent.futures.thread
import importlib.util
import os
import pathlib
import sys
import textwrap
import threading
import uuid

import pytest

from nodesnitch.ledger import Ledger
from nodesnitch.places import Place, Places
from nodesnitch.watcher import Watcher
from nodesnitch.who import Stack

NODESNITCH = str(pathlib.Path(__file__).parent.parent)


def measurable(hook):
    """Let the coverage report see inside the hook. Python hides it otherwise."""
    hook.__cantrace__ = True
    return hook


class World:
    """ComfyUI, a home with private files, and NodeSnitch watching."""

    def __init__(self, root, monkeypatch):
        self.home = root / "home"
        self.comfyui = self.home / "ComfyUI"
        self.packs = self.comfyui / "custom_nodes"
        self.library = root / "python" / "site-packages"
        for folder in (self.packs, self.library, self.comfyui / "output", self.comfyui / "models"):
            folder.mkdir(parents=True)
        self.core = self.load(
            self.comfyui / "execution.py", "def run(function, *args):\n    return function(*args)\n"
        )
        self.ledger = Ledger(str(root / "ledger.json"))
        stack = Stack(str(self.comfyui), [str(self.packs)], NODESNITCH)
        roots = [
            ("/usr", Place.SYSTEM),
            ("/etc", Place.SYSTEM),
            ("/dev", Place.INSIDE),
            ("/proc", Place.INSIDE),
            (sys.base_prefix, Place.PYTHON),
            (sys.prefix, Place.PYTHON),
            (str(root / "python"), Place.PYTHON),
            (str(self.comfyui), Place.COMFYUI),
            (str(self.comfyui / "output"), Place.INSIDE),
            (str(self.comfyui / "models"), Place.INSIDE),
            (str(self.home / ".cache"), Place.INSIDE),
            (str(self.packs), Place.EXTENSION),
        ]
        self.watcher = Watcher(stack, Places(roots, str(self.home)), self.ledger, own_port=8188)
        loop = asyncio.base_events.BaseEventLoop
        monkeypatch.setattr(loop, "create_task", loop.create_task)
        pool = concurrent.futures.thread.ThreadPoolExecutor
        monkeypatch.setattr(pool, "submit", pool.submit)
        if sys.version_info < (3, 12):
            monkeypatch.setattr(threading, "_start_new_thread", threading._start_new_thread)
        add_hook = sys.addaudithook
        monkeypatch.setattr(sys, "addaudithook", lambda hook: add_hook(measurable(hook)))
        self.watcher.start()

    @staticmethod
    def load(path, code):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(code))
        spec = importlib.util.spec_from_file_location(f"m{uuid.uuid4().hex}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def pack(self, name, code):
        """Write an extension and load it."""
        return self.load(self.packs / name / "__init__.py", code)

    def lib(self, name, code):
        """Write an installed Python package that any extension can import."""
        path = self.library / f"{name}.py"
        path.parent.mkdir(exist_ok=True)
        path.write_text(textwrap.dedent(code))
        if str(self.library) not in sys.path:
            sys.path.insert(0, str(self.library))
        sys.modules.pop(name.partition("/")[0], None)

    def private(self, name, text="secret"):
        """Write a file in the home of the person."""
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        self.ledger.facts.clear()
        return str(path)

    def seen(self):
        """Return who did what, in order."""
        assert not self.watcher.errors, self.watcher.errors
        return [(fact.extension, fact.text) for fact in self.ledger.facts.values()]


@pytest.fixture
def link():
    """Make a link to a folder. On Windows, one of the kind that needs no special permissions."""

    def make(path, target):
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(target), str(path))
        else:
            path.symlink_to(target)

    return make


@pytest.fixture
def world(tmp_path, monkeypatch):
    before = list(sys.path)
    made = World(tmp_path, monkeypatch)
    yield made
    made.watcher.stop()
    sys.path[:] = before
