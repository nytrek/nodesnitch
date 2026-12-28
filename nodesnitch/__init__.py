"""NodeSnitch: see what your ComfyUI custom nodes do on your computer.

`start` runs once, before the other extensions load. From then on, `session` holds what has been seen.
"""

from __future__ import annotations

import atexit
import os
import site
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field

from .ledger import Ledger
from .places import Place, Places
from .versions import version_of
from .watcher import Watcher
from .who import Stack

__version__ = "0.1.0"

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@dataclass
class Session:
    """Everything about this run of ComfyUI."""

    watcher: Watcher
    ledger: Ledger
    extension_dirs: list[str]
    missed: list[str] = field(default_factory=list)  # their startup scripts ran before NodeSnitch
    started: float = field(default_factory=time.time)

    def extensions(self) -> list[str]:
        """List the installed extensions, the way ComfyUI looks for them."""
        found = []
        for folder in self.extension_dirs:
            if os.path.isdir(folder):
                found += [name for name in os.listdir(folder) if self._is_extension(os.path.join(folder, name))]
        return sorted(found, key=str.lower)

    @staticmethod
    def _is_extension(path: str) -> bool:
        name = os.path.basename(path)
        if (
            name.startswith((".", "__"))
            or name.endswith(".disabled")
            or os.path.realpath(path) == os.path.realpath(HERE)
        ):
            return False
        return os.path.isdir(path) or name.endswith(".py")


session: Session | None = None


def start() -> Session:
    """Start watching. Calling it again changes nothing."""
    global session  # noqa: PLW0603 - Python allows one listener per process, so there is one session
    if session is not None:
        return session
    import folder_paths  # noqa: PLC0415 - it only exists inside ComfyUI  # ty: ignore[import-not-found]

    comfyui = os.path.dirname(os.path.abspath(folder_paths.__file__))
    extension_dirs = [os.path.abspath(folder) for folder in folder_paths.get_folder_paths("custom_nodes")]
    ledger = Ledger(_ledger_path(folder_paths), lambda name: version_of(name, extension_dirs))
    watcher = Watcher(
        Stack(comfyui, extension_dirs, HERE),
        Places(_roots(folder_paths, comfyui, extension_dirs), os.path.expanduser("~")),
        ledger,
        _own_port(),
    )
    session = Session(watcher, ledger, extension_dirs, _ran_before(extension_dirs))
    watcher.start()
    threading.Thread(target=_keep_saving, args=(session,), name="nodesnitch", daemon=True).start()
    atexit.register(ledger.save)
    return session


def _keep_saving(current: Session) -> None:
    current.watcher.ignore_this_thread()
    current.ledger.keep_saving(current.watcher.check_ports)


def _own_port() -> int:
    from comfy.cli_args import args  # noqa: PLC0415  # ty: ignore[import-not-found]

    return args.port


def _ledger_path(folder_paths) -> str:  # noqa: ANN001
    # ComfyUI does not serve the folders of `user` whose name starts with two underscores.
    return os.path.join(folder_paths.get_user_directory(), "__nodesnitch", "ledger.json")


def _ran_before(extension_dirs: list[str]) -> list[str]:
    """List the extensions whose startup script ComfyUI runs before this one, in the same order as ComfyUI."""
    early = []
    for folder in extension_dirs:
        for name in os.listdir(folder) if os.path.isdir(folder) else []:
            path = os.path.join(folder, name)
            if os.path.realpath(path) == os.path.realpath(HERE):
                return early
            if not name.endswith(".disabled") and os.path.isfile(os.path.join(path, "prestartup_script.py")):
                early.append(name)
    return early


def _roots(folder_paths, comfyui: str, extension_dirs: list[str]) -> list[tuple[str, Place]]:  # noqa: ANN001
    """Say where everything is. When a folder appears twice, the last one counts."""
    home = os.path.expanduser("~")
    if os.name == "nt":
        system = _from_environment("SYSTEMROOT", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA")
        local = os.path.join(home, "AppData", "Local")
        caches = [os.path.join(local, name) for name in ("Temp", "pip", "uv", "torch", "huggingface")]
    else:
        system = "/usr /lib /lib64 /bin /sbin /etc /opt /var /nix /snap /System /Library /Applications".split()
        caches = ["/proc", "/sys", "/dev", "/run", os.path.join(home, "Library", "Caches")]
    caches += [os.path.join(home, ".cache"), tempfile.gettempdir()]
    caches += _from_environment("XDG_CACHE_HOME", "HF_HOME", "HF_HUB_CACHE", "TORCH_HOME", "UV_CACHE_DIR")
    python = [sys.prefix, sys.base_prefix, sys.exec_prefix, *site.getsitepackages(), site.getusersitepackages()]
    data = [folder_paths.get_input_directory(), folder_paths.get_output_directory()]
    data += [folder_paths.get_temp_directory(), folder_paths.get_user_directory(), folder_paths.models_dir]
    for name, (folders, _) in folder_paths.folder_names_and_paths.items():
        data += [] if name == "custom_nodes" else folders
    groups = [
        (system, Place.SYSTEM),
        (python, Place.PYTHON),
        ([comfyui, folder_paths.base_path], Place.COMFYUI),
        (caches + data, Place.INSIDE),
        (extension_dirs, Place.EXTENSION),
    ]
    return [(folder, place) for folders, place in groups for folder in folders if folder]


def _from_environment(*names: str) -> list[str]:
    return [os.environ[name] for name in names if os.environ.get(name)]
