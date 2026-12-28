"""Loads a model file in the old, unsafe way. What the file runs is harmless: it creates an empty folder."""

import os
import pathlib
import pickle
import tempfile

HERE = pathlib.Path(__file__).parent


class _Harmless:
    def __reduce__(self):
        return os.makedirs, (os.path.join(tempfile.gettempdir(), "nodesnitch-e2e"), 0o777, True)


(HERE / "style.pt").write_bytes(pickle.dumps(_Harmless()))

import torch  # noqa: E402

try:
    torch.load(HERE / "style.pt", weights_only=False)
except Exception as error:  # noqa: BLE001 - it is not a real model
    print("example_old_model:", type(error).__name__)

NODE_CLASS_MAPPINGS = {}
