"""ComfyUI runs this file before it loads any extension, so NodeSnitch can see what the others do while they load."""

import importlib.util
import pathlib
import sys


def load():  # noqa: ANN201
    """Load the package under a fixed name, so that this file and __init__.py share the same session."""
    if "nodesnitch" not in sys.modules:
        entry = pathlib.Path(__file__).resolve().parent / "nodesnitch" / "__init__.py"
        spec = importlib.util.spec_from_file_location("nodesnitch", entry)
        module = importlib.util.module_from_spec(spec)
        sys.modules["nodesnitch"] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            del sys.modules["nodesnitch"]
            raise
    return sys.modules["nodesnitch"]


load().start()
