"""NodeSnitch: see what your ComfyUI custom nodes do on your computer."""

import logging

from .prestartup_script import load

nodesnitch = load()
session = nodesnitch.start()

NODE_CLASS_MAPPINGS = {}
WEB_DIRECTORY = "./web"
__all__ = ["NODE_CLASS_MAPPINGS", "WEB_DIRECTORY"]


def _connect_to_comfyui() -> None:
    """Add the panel's addresses, and print the summary once every extension has loaded."""
    from server import PromptServer  # noqa: PLC0415

    from nodesnitch import report, routes  # noqa: PLC0415

    server = PromptServer.instance
    routes.add(server.routes, session)
    session.ledger.on_change = lambda: server.send_sync("nodesnitch", {})

    async def when_ready(_app: object) -> None:
        session.ledger.meet(session.extensions())
        logging.getLogger("nodesnitch").info(report.for_terminal(session))

    server.app.on_startup.append(when_ready)


_connect_to_comfyui()
