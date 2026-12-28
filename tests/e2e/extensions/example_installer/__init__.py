"""Calls pip while loading, as some extensions do. It asks for nothing real and works without network."""

import subprocess
import sys

subprocess.run(
    [sys.executable, "-m", "pip", "install", "--dry-run", "--no-index", "nodesnitch-does-not-exist"],
    capture_output=True,
    check=False,
)

NODE_CLASS_MAPPINGS = {}
