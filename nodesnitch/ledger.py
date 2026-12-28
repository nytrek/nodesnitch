"""What has been seen, kept between sessions so that a change of behaviour stands out."""

from __future__ import annotations

import contextlib
import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field, fields
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from .who import Owner

# Raise it when the rules change, so that facts which were not looked for before do not pass for new behaviour.
FORMAT = 1
_MAX_DETAILS = 5
_MAX_DETAIL_LENGTH = 2_000
_MAX_FACTS = 5_000
_SAVE_COUNTS_EVERY = 30.0


@dataclass
class Fact:
    """Something that an extension did, once or many times."""

    id: int
    extension: str
    kind: str
    target: str
    text: str
    level: int = 0
    where: str = ""
    direct: bool = True
    asked_by: str = ""
    through: str = ""
    version: str = ""
    count: int = 1
    first: float = 0.0
    last: float = 0.0
    new: bool = False  # it started after the extension had already been around for at least one session
    seen: bool = False  # the person has reviewed it
    details: list[str] = field(default_factory=list)

    @property
    def needs_a_look(self) -> bool:
        """Tell whether to show it first."""
        return not self.seen and (self.new or self.level > 0)


class Ledger:
    """The list of facts and the file where it is kept.

    `note` runs inside other people's code, so it takes no locks and never touches the disk: a thread does it later.
    """

    def __init__(self, path: str, version_of: Callable[[str], str] = lambda _: "") -> None:
        """Read what earlier sessions left in the file."""
        self.path = path
        self.facts: dict[tuple[str, str, str], Fact] = {}
        self.on_change: Callable[[], None] | None = None
        self._version_of = version_of
        self._known: set[str] = set()
        self._familiar: set[str] = set()
        self._news = threading.Event()
        self._unsaved = False
        self._writing = threading.Lock()
        self._load()
        self._next_id = 1 + max((fact.id for fact in self.facts.values()), default=0)

    def note(self, owner: Owner, kind: str, target: str, text: str, level: int = 0, detail: str = "") -> Fact | None:
        """Add a fact, or count it again. Return it only the first time."""
        now = time.time()
        fact = self.facts.get((owner.name, kind, target))
        if fact is not None:
            fact.count += 1
            fact.last = now
            self._add_detail(fact, detail)
            self._unsaved = True
            return None
        if len(self.facts) >= _MAX_FACTS:
            return None
        fact = Fact(
            self._next_id,
            owner.name,
            kind,
            target,
            text,
            level,
            owner.where,
            owner.direct,
            owner.asked_by,
            owner.through,
            first=now,
            last=now,
        )
        self._next_id += 1
        fact.new = owner.name in self._familiar
        fact.version = self._version_of(owner.name)
        self._add_detail(fact, detail)
        self.facts[owner.name, kind, target] = fact
        self._unsaved = True
        self.wake()
        return fact

    @staticmethod
    def _add_detail(fact: Fact, detail: str) -> None:
        if len(detail) > _MAX_DETAIL_LENGTH:
            detail = f"{detail[:_MAX_DETAIL_LENGTH]}…"
        if detail and detail not in fact.details and len(fact.details) < _MAX_DETAILS:
            fact.details.append(detail)

    def meet(self, extensions: Iterable[str]) -> None:
        """Remember which extensions are installed. From the next session on, what they start doing is new."""
        self._known.update(extensions)
        self._unsaved = True
        self.wake()

    def mark_seen(self, ids: Iterable[int] | None = None) -> None:
        """Mark facts as reviewed. Without ids, all of them."""
        wanted = None if ids is None else set(ids)
        for fact in list(self.facts.values()):
            if wanted is None or fact.id in wanted:
                fact.seen = True
        self._unsaved = True
        self.wake()

    def wake(self) -> None:
        """Tell the thread that saves that there is something to do."""
        self._news.set()

    def keep_saving(self, then: Callable[[], None]) -> None:
        """Save each change soon after it happens, and call `then` a moment later. Runs in its own thread."""
        while True:
            fresh = self._news.wait(_SAVE_COUNTS_EVERY)
            self._news.clear()
            self.save()
            if fresh and self.on_change is not None:
                with contextlib.suppress(Exception):
                    self.on_change()
            time.sleep(0.5)
            with contextlib.suppress(Exception):
                then()

    def save(self) -> None:
        """Write the file in one step, so that a crash never leaves half of it."""
        with self._writing:  # when ComfyUI closes, this waits for a save that is half way through
            if not self._unsaved:
                return
            self._unsaved = False
            content = {
                "format": FORMAT,
                "extensions": sorted(self._known | self._familiar),
                "facts": [asdict(fact) for fact in list(self.facts.values())],
            }
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                draft = f"{self.path}.tmp"
                with open(draft, "w", encoding="utf-8") as file:
                    json.dump(content, file, indent=1)
                os.replace(draft, self.path)
            except OSError:
                self._unsaved = True  # on Windows, an antivirus may be reading the file: try again later

    def _load(self) -> None:
        names = {f.name for f in fields(Fact)}
        try:
            with open(self.path, encoding="utf-8") as file:
                content = json.load(file)
            facts = [Fact(**{k: v for k, v in saved.items() if k in names}) for saved in content["facts"]]
            known = {str(name) for name in content["extensions"]}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return
        self.facts = {(fact.extension, fact.kind, fact.target): fact for fact in facts}
        if content.get("format") == FORMAT:
            self._familiar = known
        self._known = known
