"""Puts what was seen into words: for the panel, for the terminal and to paste it somewhere else."""

from __future__ import annotations

import platform
import time
from typing import TYPE_CHECKING, Any

from . import rules
from .who import COMFYUI, UNKNOWN, origin

if TYPE_CHECKING:
    from . import Session
    from .ledger import Fact

_MAX_LINES = 12


def by_extension(session: Session) -> dict[str, list[Fact]]:
    """Group the facts by extension, the most serious first.

    Those of a removed extension go away with it, except the serious ones that nobody has reviewed yet.
    """
    shown = {*session.extensions(), COMFYUI, UNKNOWN}
    groups: dict[str, list[Fact]] = {}
    for fact in list(session.ledger.facts.values()):
        if fact.extension in shown or (fact.level > 1 and not fact.seen):
            groups.setdefault(fact.extension, []).append(fact)
    for facts in groups.values():
        facts.sort(key=lambda fact: (-fact.level, fact.first))
    order = sorted(groups, key=lambda name: (name in (COMFYUI, UNKNOWN), -groups[name][0].level, name.lower()))
    return {name: groups[name] for name in order}


def for_panel(session: Session) -> dict[str, Any]:
    """Return everything that the panel shows."""
    groups = by_extension(session)
    return {
        "extensions": len(session.extensions()),
        "quiet": [name for name in session.extensions() if name not in groups],
        "missed": session.missed,
        "errors": session.watcher.errors,
        "started": session.started,
        "groups": [{"name": name, "facts": [_fact(fact) for fact in facts]} for name, facts in groups.items()],
    }


def _fact(fact: Fact) -> dict[str, Any]:
    return {
        "id": fact.id,
        "text": fact.text,
        "level": fact.level,
        "look": fact.needs_a_look,
        "new": fact.new,
        "why": rules.WHY.get(fact.kind, ""),
        "where": fact.where,
        "direct": fact.direct,
        "asked_by": fact.asked_by,
        "through": fact.through,
        "version": fact.version,
        "count": fact.count,
        "first": fact.first,
        "last": fact.last,
        "details": fact.details,
    }


def for_terminal(session: Session) -> str:
    """Return a short summary for when ComfyUI has finished loading."""
    groups = {name: facts for name, facts in by_extension(session).items() if name not in (COMFYUI, UNKNOWN)}
    total = len(session.extensions())
    if not groups:
        return f"[NodeSnitch] Watching {total} extensions. None did anything outside ComfyUI while loading."
    lines = [f"[NodeSnitch] Watching {total} extensions. {len(groups)} of them did something outside ComfyUI:"]
    width = min(32, max(len(name) for name in groups))
    for name, facts in list(groups.items())[:_MAX_LINES]:
        more = f" (+{len(facts) - 2} more)" if len(facts) > 2 else ""
        lines.append(f"  {name:{width}}  {'; '.join(fact.text for fact in facts[:2])}{more}")
    if len(groups) > _MAX_LINES:
        lines.append(f"  and {len(groups) - _MAX_LINES} more")
    lines.append("  Details in the NodeSnitch tab of the sidebar.")
    return "\n".join(lines)


def for_pasting(session: Session, version: str) -> str:
    """Return a Markdown report with the titles of the panel, without the details."""
    groups = by_extension(session)
    quiet = [name for name in session.extensions() if name not in groups]
    today, system = time.strftime("%Y-%m-%d"), platform.system()
    about = f"{len(session.extensions())} extensions on {system}, {today}, NodeSnitch {version}."
    lines = [
        "## What my ComfyUI extensions did on my computer",
        "",
        about,
        "These are facts, not accusations: most of them have a good reason.",
    ]
    for name, facts in groups.items():
        lines += ["", f"### {name}"]
        lines += [f"- {fact.text}{origin(fact.where and f'`{fact.where}`', fact.through)}" for fact in facts]
    if quiet:
        lines += ["", f"Nothing outside ComfyUI: {', '.join(quiet)}."]
    return "\n".join(lines) + "\n"
