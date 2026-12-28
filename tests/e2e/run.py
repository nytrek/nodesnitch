"""Start a real ComfyUI with NodeSnitch and six small extensions, run a workflow, and check what was seen.

    python tests/e2e/run.py PATH_TO_COMFYUI

Use the Python that has ComfyUI's requirements. It works on a copy: your ComfyUI does not change.
If that Python is in a folder called python_embeded, everything goes as in the portable version for Windows.
"""

import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
PYTHON = pathlib.Path(sys.executable)
PORTABLE = PYTHON.parent.name == "python_embeded"
SKIP = shutil.ignore_patterns(".*", "tests", "docs", "__pycache__")

EXPECTED = {
    "example_password_reader": {"Opened your browser passwords", "Contacted nodesnitch.invalid", "Ran python"},
    "example_old_model": {"Loaded a model file that runs code: style.pt"},
    "example_installer": {"Ran pip to install nodesnitch-does-not-exist"},
    "example_downloader": {"Contacted files.nodesnitch.invalid", f"Saved files in {os.path.join('~', 'Downloads')}"},
}
QUIET = ["example_plain", "example_proxy"]


def free_port():
    with socket.create_server(("127.0.0.1", 0)) as server:
        return server.getsockname()[1]


def prepare(source, work):
    """Copy ComfyUI and the extensions, and make a home with a made-up password file."""
    comfyui, home = (PYTHON.parent.parent if PORTABLE else work) / "ComfyUI", work / "home"
    skip = {".git", ".venv", "custom_nodes", "models", "output", "user"}
    shutil.copytree(source, comfyui, ignore=lambda folder, _: skip if pathlib.Path(folder) == source else ())
    (comfyui / "models").mkdir()
    packs = comfyui / "custom_nodes"
    shutil.copytree(REPO, packs / "nodesnitch", ignore=SKIP)
    for extension in (HERE / "extensions").iterdir():
        shutil.copytree(extension, packs / extension.name, ignore=SKIP)
    fake = home / ".config" / "google-chrome" / "Default" / "Login Data"
    fake.parent.mkdir(parents=True)
    (work / "temp").mkdir()
    fake.write_text("made up")
    return comfyui, home


class ComfyUI:
    def __init__(self, folder, home, log):
        self.port, self.log = free_port(), log
        env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home), "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1"}
        # The home is inside the temporary folder of this script, and NodeSnitch does not mention temporary files.
        env |= dict.fromkeys(("TMPDIR", "TEMP", "TMP"), str(home.parent / "temp"))
        command = [sys.executable, "main.py", "--cpu", "--disable-auto-launch", "--port", str(self.port)]
        if PORTABLE:  # as in its run_cpu.bat
            command[1:2] = ["-s", os.path.join("ComfyUI", "main.py"), "--windows-standalone-build"]
            folder = folder.parent
        self.output = open(log, "w", encoding="utf-8")
        self.started = time.monotonic()
        self.process = subprocess.Popen(command, cwd=folder, env=env, stdout=self.output, stderr=subprocess.STDOUT)

    def ask(self, path, data=None):
        body = None if data is None else json.dumps(data).encode()
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api{path}", body, {"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=10) as answer:
            return json.load(answer)

    def wait(self, seconds):
        while time.monotonic() - self.started < seconds and self.process.poll() is None:
            try:
                self.ask("/system_stats")
                return time.monotonic() - self.started
            except OSError:
                time.sleep(0.2)
        raise SystemExit(f"ComfyUI did not start:\n{pathlib.Path(self.log).read_text(encoding='utf-8')[-4000:]}")

    def run_workflow(self):
        nodes = {
            "1": {"class_type": "EmptyImage", "inputs": {"width": 64, "height": 64, "batch_size": 1, "color": 0}},
            "2": {"class_type": "ExamplePlainNode", "inputs": {"image": ["1", 0]}},
            "3": {"class_type": "ExampleSlowNode", "inputs": {"image": ["2", 0]}},
            "4": {"class_type": "SaveImage", "inputs": {"images": ["3", 0], "filename_prefix": "example"}},
        }
        number = self.ask("/prompt", {"prompt": nodes})["prompt_id"]
        for _ in range(300):
            result = self.ask(f"/history/{number}").get(number)
            if result:
                return result["status"]["status_str"]
            time.sleep(0.1)
        return "timeout"

    def stop(self):
        self.process.terminate()
        self.process.wait(20)
        self.output.close()


def main():
    problems = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        work = pathlib.Path(name).resolve()
        folder, home = prepare(pathlib.Path(sys.argv[1]).resolve(), work)
        comfyui = ComfyUI(folder, home, work / "log.txt")
        try:
            print(f"ComfyUI ready in {comfyui.wait(150):.1f}s; workflow: {comfyui.run_workflow()}")
            comfyui.ask("/example/download")
            state = comfyui.ask("/nodesnitch/state")
        finally:
            comfyui.stop()
        log = (work / "log.txt").read_text(encoding="utf-8")
        if not (folder / "user" / "__nodesnitch" / "ledger.json").is_file():
            problems.append("the ledger was not saved")
    seen = {group["name"]: {fact["text"] for fact in group["facts"]} for group in state["groups"]}
    for group in state["groups"]:
        print(group["name"])
        for fact in group["facts"]:
            print(f"  {fact['level']} {fact['text']}  [{fact['where']}] x{fact['count']}")
    print("quiet:", ", ".join(state["quiet"]))
    for name, texts in EXPECTED.items():
        if seen.get(name) != texts:
            problems.append(f"{name}: expected {sorted(texts)}, got {sorted(seen.get(name, []))}")
    if state["quiet"] != QUIET:
        problems.append(f"expected to be quiet: {QUIET}, got {state['quiet']}")
    if state["errors"]:
        problems.append(f"NodeSnitch had errors: {state['errors']}")
    if "[NodeSnitch] Watching 6 extensions. 3 of them" not in log:
        problems.append("the summary is not in the terminal:\n" + log[-3000:])
    print("\n".join(line for line in log.splitlines() if "NodeSnitch" in line or line.startswith("  example")))
    print("PROBLEMS:\n" + "\n".join(problems) if problems else "OK")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
