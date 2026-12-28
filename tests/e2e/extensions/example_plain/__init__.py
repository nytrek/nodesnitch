"""An ordinary extension: one node, and its own settings file."""

import json
import pathlib

(pathlib.Path(__file__).parent / "settings.json").write_text(json.dumps({"strength": 1.0}))


class ExamplePlainNode:
    """Returns the image as it came."""

    CATEGORY = "example"
    FUNCTION = "run"
    RETURN_TYPES = ("IMAGE",)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",)}}

    def run(self, image):
        return (image,)


NODE_CLASS_MAPPINGS = {"ExamplePlainNode": ExamplePlainNode}
