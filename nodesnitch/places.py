"""Where a file lives, seen from the person who runs ComfyUI."""

from __future__ import annotations

import os
from enum import Enum, auto
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Iterable

_CACHE_LIMIT = 20_000


class Place(Enum):
    """The parts of a computer that matter here."""

    INSIDE = auto()  # models, images and settings of ComfyUI, temporary files and download caches
    EXTENSION = auto()  # custom_nodes/<name>
    COMFYUI = auto()  # ComfyUI's own code
    PYTHON = auto()  # Python and its installed packages
    SYSTEM = auto()  # programs and settings of the operating system
    OUTSIDE = auto()  # everything else: the person's own files


class Spot(NamedTuple):
    """The place of a folder, with links already followed."""

    place: Place
    extension: str  # folder name inside custom_nodes, or empty
    folder: str
    private: bool  # passwords and keys may live here


def tidy(path: str) -> str:
    """Return an absolute path that can be compared with another one."""
    return os.path.normcase(os.path.abspath(path))


class Places:
    """A map of the computer."""

    def __init__(self, roots: Iterable[tuple[str, Place]], home: str) -> None:
        """Take the known folders. A folder inside another one wins."""
        self.home = tidy(home)
        known = {tidy(form): place for path, place in roots for form in (path, os.path.realpath(path))}
        self._roots = sorted(known.items(), key=lambda root: -len(root[0]))
        self._cache: dict[str, Spot] = {}

    def of(self, path: str) -> Spot:
        """Return the spot of the folder that holds a file."""
        folder = os.path.dirname(path)
        spot = self._cache.get(folder)
        if spot is None:
            if len(self._cache) >= _CACHE_LIMIT:
                self._cache.clear()
            spot = self._cache[folder] = self._find(folder)
        return spot

    def _find(self, folder: str) -> Spot:
        plain, real = tidy(folder), tidy(os.path.realpath(folder))
        place, extension = self._match(real)
        private = place in (Place.OUTSIDE, Place.SYSTEM) or (
            place is Place.INSIDE and self._is_under(real, self.home)
        )
        if plain != real:
            named, name = self._match(plain)
            # A models folder that is a link to another disk still belongs to ComfyUI.
            if named is Place.INSIDE:
                place, extension = named, ""
            # Developers often have the whole extension as a link to a folder somewhere else.
            elif named is Place.EXTENSION and self._is_linked_extension(plain, name, real):
                place, extension = named, name
        return Spot(place, extension, real, private)

    def _is_linked_extension(self, plain: str, name: str, real: str) -> bool:
        for root, place in self._roots:
            if place is Place.EXTENSION and self._is_under(plain, root):
                return self._is_under(real, tidy(os.path.realpath(os.path.join(root, name))))
        return False

    def _match(self, folder: str) -> tuple[Place, str]:
        for root, place in self._roots:
            if self._is_under(folder, root):
                if place is not Place.EXTENSION:
                    return place, ""
                name = folder[len(root) :].strip(os.sep).split(os.sep, 1)[0]
                return (place, name) if name else (Place.COMFYUI, "")
        return Place.OUTSIDE, ""

    @staticmethod
    def _is_under(folder: str, root: str) -> bool:
        return folder == root or folder.startswith(root.rstrip(os.sep) + os.sep)

    def is_settings(self, path: str) -> bool:
        """Tell whether a file is in a hidden or settings folder of the home, where programs keep their own things."""
        path = tidy(path)
        if not self._is_under(path, self.home):
            return False
        first = path[len(self.home) :].strip(os.sep).split(os.sep, 1)[0]
        return first.startswith(".") or first.lower() in ("appdata", "library")

    def short(self, path: str, parts: int = 0) -> str:
        """Write a path with ~ for the home. With `parts`, keep only that many folders."""
        full = os.path.abspath(path)
        if self._is_under(tidy(full), self.home):
            full = "~" + full[len(self.home) :]
        if parts:
            pieces = full.split(os.sep)
            full = os.sep.join(pieces[: parts + 1]) or os.sep
        return full
