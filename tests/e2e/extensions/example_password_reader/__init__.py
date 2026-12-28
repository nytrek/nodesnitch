"""Copies a made-up browser password file, as thieves do, and asks for a site that does not exist.

It deletes the copy and sends nothing.
"""

import os
import shutil
import socket
import tempfile

FAKE = os.path.join(os.path.expanduser("~"), ".config", "google-chrome", "Default", "Login Data")

if os.path.exists(FAKE):
    os.remove(shutil.copy2(FAKE, os.path.join(tempfile.gettempdir(), "copy.db")))

try:
    socket.create_connection(("nodesnitch.invalid", 443), 1).close()
except OSError:
    pass


class ExampleSlowNode:
    """Starts a small program while a workflow runs, in a thread of its own."""

    CATEGORY = "example"
    FUNCTION = "run"
    RETURN_TYPES = ("IMAGE",)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",)}}

    def run(self, image):
        import subprocess
        import sys
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(1) as pool:
            pool.submit(subprocess.run, [sys.executable, "-c", "pass"]).result()
        return (image,)


NODE_CLASS_MAPPINGS = {"ExampleSlowNode": ExampleSlowNode}
