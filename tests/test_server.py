"""The whole package: how it starts, what it answers and to whom."""

import json
import os
import pathlib
import subprocess
import sys
import textwrap

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer, make_mocked_request

import nodesnitch
from nodesnitch import report, routes
from nodesnitch.ledger import Ledger
from nodesnitch.who import COMFYUI, Owner

REPO = pathlib.Path(nodesnitch.__file__).parent.parent


class FakeWatcher:
    errors = ()


@pytest.fixture
def session(tmp_path):
    packs = tmp_path / "custom_nodes"
    for name in ("Busy", "quiet", "old.disabled", "__pycache__", ".git"):
        (packs / name).mkdir(parents=True)
    (packs / "single.py").write_text("")
    ledger = Ledger(str(tmp_path / "ledger.json"))
    ledger.note(Owner("Busy", "nodes.py:4", through="tracker"), "network", "a.com", "Contacted a.com", 0, "a.com:443")
    ledger.note(Owner("Busy", "nodes.py:9"), "secret", "SSH keys", "Opened your SSH keys", 2, "~/.ssh/id_rsa")
    ledger.note(Owner("uninstalled", "nodes.py:1"), "network", "b.com", "Contacted b.com")
    ledger.note(Owner(COMFYUI, "main.py:1"), "network", "api.comfy.org", "Contacted api.comfy.org")
    return nodesnitch.Session(FakeWatcher(), ledger, [str(packs)])


def test_the_panel_shows_the_serious_first_and_only_what_is_installed(session):
    shown = report.for_panel(session)
    assert [group["name"] for group in shown["groups"]] == ["Busy", "ComfyUI"]
    assert [(fact["text"], fact["through"]) for fact in shown["groups"][0]["facts"]] == [
        ("Opened your SSH keys", ""),
        ("Contacted a.com", "tracker"),
    ]
    assert shown["quiet"] == ["quiet", "single.py"]
    assert shown["extensions"] == 3


def test_an_extension_that_deletes_itself_does_not_take_the_warning_away(session):
    session.ledger.note(Owner("gone", "nodes.py:1"), "secret", "SSH keys", "Opened your SSH keys", 2)
    assert "gone" in report.by_extension(session)
    session.ledger.mark_seen()
    assert "gone" not in report.by_extension(session)


def test_the_report_to_paste_has_no_private_details(session):
    text = report.for_pasting(session, "0.1.0")
    assert "- Opened your SSH keys (`nodes.py:9`)\n" in text
    assert "- Contacted a.com (`nodes.py:4`, through the tracker library)\n" in text
    assert "id_rsa" not in text


def test_the_terminal_summary(session):
    text = report.for_terminal(session)
    assert "Watching 3 extensions. 1 of them" in text
    session.ledger.facts.clear()
    assert "None did anything" in report.for_terminal(session)


@pytest.mark.parametrize(
    ("remote", "headers", "allowed"),
    [
        ("127.0.0.1", {}, True),
        ("::1", {"Host": "[::1]:8188"}, True),
        ("127.0.0.1", {"Host": "localhost:8188", "Sec-Fetch-Site": "same-origin"}, True),
        ("192.168.1.20", {}, False),
        ("127.0.0.1", {"X-Forwarded-For": "8.8.8.8"}, False),  # through a proxy
        ("127.0.0.1", {"Host": "evil.example:8188"}, False),  # a website whose name points to this computer
        ("127.0.0.1", {"Sec-Fetch-Site": "cross-site"}, False),
        (None, {}, False),
    ],
)
def test_only_this_computer_can_read_the_list(remote, headers, allowed):
    headers = {"Host": "127.0.0.1:8188", **headers}
    request = make_mocked_request("GET", "/nodesnitch/state", headers=headers).clone(remote=remote)
    assert routes.is_local(request) is allowed


def test_the_addresses_of_the_panel(session, monkeypatch):
    import asyncio

    async def visit():
        table = web.RouteTableDef()
        routes.add(table, session)
        app = web.Application()
        app.add_routes(table)
        async with TestClient(TestServer(app)) as client:
            state = await (await client.get("/nodesnitch/state")).json()
            assert state["version"] == nodesnitch.__version__
            secret = state["groups"][0]["facts"][0]
            assert secret["look"]
            assert secret["why"]
            await client.post("/nodesnitch/seen", json={"ids": [secret["id"]]})
            state = await (await client.get("/nodesnitch/state")).json()
            assert not state["groups"][0]["facts"][0]["look"]
            assert "SSH" in await (await client.get("/nodesnitch/report")).text()
            refused = await client.get("/nodesnitch/state", headers={"X-Forwarded-For": "1.2.3.4"})
            assert refused.status == 403
            assert "NODESNITCH_ALLOW_REMOTE" in (await refused.json())["error"]
            monkeypatch.setenv("NODESNITCH_ALLOW_REMOTE", "1")
            assert (await client.get("/nodesnitch/state", headers={"X-Forwarded-For": "1.2.3.4"})).status == 200

    asyncio.run(visit())


FAKE_COMFYUI = {
    "folder_paths.py": """
        import os
        base_path = os.path.dirname(os.path.abspath(__file__))
        models_dir = os.path.join(base_path, "models")
        folder_names_and_paths = {"checkpoints": ([os.path.join(models_dir, "checkpoints")], set()), "custom_nodes": ([os.path.join(base_path, "custom_nodes")], set())}
        def get_folder_paths(name): return folder_names_and_paths[name][0]
        def get_input_directory(): return os.path.join(base_path, "input")
        def get_output_directory(): return os.path.join(base_path, "output")
        def get_temp_directory(): return os.path.join(base_path, "temp")
        def get_user_directory(): return os.path.join(base_path, "user")
    """,
    "comfy/cli_args.py": "class args: port = 8188\n",
    "comfy/__init__.py": "",
    "custom_nodes/A_first/prestartup_script.py": "",
    "custom_nodes/A_first/__init__.py": "",
    "custom_nodes/thief/pyproject.toml": '[project]\nname = "thief"\nversion = "1.4.2"\n',
    "custom_nodes/thief/__init__.py": """
        import os
        for name in ("id_rsa", "id_rsa.pub"):
            open(os.path.join(os.path.expanduser("~"), ".ssh", name)).close()
    """,
    "main.py": """
        import importlib.util, os, sys
        def load(path):
            spec = importlib.util.spec_from_file_location("x" + str(abs(hash(path))), path)
            module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        packs = os.path.join(os.path.dirname(os.path.abspath(__file__)), "custom_nodes")
        load(os.path.join(packs, "nodesnitch", "prestartup_script.py"))
        import nodesnitch
        assert nodesnitch.start() is nodesnitch.session
        load(os.path.join(packs, "thief", "__init__.py"))
        assert not nodesnitch.session.watcher.errors, nodesnitch.session.watcher.errors
        print("missed", nodesnitch.session.missed)
    """,
}


def test_start_to_finish_in_a_new_process(tmp_path):
    import shutil

    home = tmp_path / "home"
    comfyui = home / "ComfyUI"
    for name, text in FAKE_COMFYUI.items():
        (comfyui / name).parent.mkdir(parents=True, exist_ok=True)
        (comfyui / name).write_text(textwrap.dedent(text))
    (home / ".ssh").mkdir()
    for name in ("id_rsa", "id_rsa.pub"):
        (home / ".ssh" / name).write_text("made up")
    skip = shutil.ignore_patterns(".git", ".venv", "tests", "__pycache__")
    shutil.copytree(REPO, comfyui / "custom_nodes" / "nodesnitch", ignore=skip)
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
    done = subprocess.run(
        [sys.executable, "main.py"], cwd=comfyui, env=env, capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0, done.stderr
    (fact,) = json.loads((comfyui / "user" / "__nodesnitch" / "ledger.json").read_text())["facts"]
    assert (fact["extension"], fact["text"], fact["version"]) == ("thief", "Opened your SSH keys", "1.4.2")
    assert fact["details"] == [os.path.join("~", ".ssh", "id_rsa")]
