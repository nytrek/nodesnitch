"""The rules of Windows for paths and commands, checked on any system. The automatic tests also run on Windows itself."""

import ntpath
import os
import types

import pytest

from nodesnitch import commands, places, who
from nodesnitch.places import Place, Places
from nodesnitch.who import Stack

HOME = r"C:\Users\Ana"
COMFYUI = HOME + r"\ComfyUI_windows_portable\ComfyUI"
PACKS = COMFYUI + r"\custom_nodes"


@pytest.fixture(autouse=True)
def windows(monkeypatch):
    fake = types.SimpleNamespace(
        path=ntpath, sep="\\", name="nt", PathLike=os.PathLike, fsdecode=os.fsdecode, listdir=lambda _: []
    )
    for module in (places, who, commands):
        monkeypatch.setattr(module, "os", fake)
    monkeypatch.setattr(who, "_COMFYUI_STARTERS", ("main.py", "execution.py", "server.py", "app\\"))


@pytest.mark.parametrize(
    ("path", "place", "extension"),
    [
        (PACKS + r"\Some-Pack\cache\x.json", Place.EXTENSION, "Some-Pack"),
        (PACKS.upper() + r"\Some-Pack\x.json", Place.EXTENSION, "Some-Pack"),
        (PACKS.replace("\\", "/") + "/Some-Pack/x.json", Place.EXTENSION, "Some-Pack"),
        (COMFYUI + r"\nodes.py", Place.COMFYUI, ""),
        (COMFYUI + r"\output\a.png", Place.INSIDE, ""),
        (r"D:\models\loras\x.safetensors", Place.INSIDE, ""),
        (r"C:\Windows\System32\drivers\etc\hosts", Place.SYSTEM, ""),
        (HOME + r"\AppData\Local\Temp\x", Place.INSIDE, ""),
        (HOME + r"\Documents\taxes.pdf", Place.OUTSIDE, ""),
        (r"D:\models-old\x.pt", Place.OUTSIDE, ""),
        ("E:\\x.txt", Place.OUTSIDE, ""),
    ],
)
def test_places(path, place, extension):
    roots = [
        (r"C:\Windows", Place.SYSTEM),
        (COMFYUI, Place.COMFYUI),
        (COMFYUI + r"\output", Place.INSIDE),
        ("D:\\models\\", Place.INSIDE),
        (HOME + r"\AppData\Local\Temp", Place.INSIDE),
        (PACKS, Place.EXTENSION),
    ]
    spot = Places(roots, HOME).of(path)
    assert (spot.place, spot.extension) == (place, extension)


def test_folders_keep_their_capital_letters():
    assert Places([], HOME).of(HOME + r"\Pictures\Trip\a.png").folder == HOME + r"\Pictures\Trip"


def test_a_whole_disk_can_be_a_models_folder():
    assert Places([("E:\\", Place.INSIDE)], HOME).of("E:\\x.pt").place is Place.INSIDE


def test_settings_and_short_paths():
    computer = Places([], HOME)
    assert computer.is_settings(HOME + r"\AppData\Roaming\Blender\x")
    assert not computer.is_settings(HOME + r"\Desktop\x")
    assert computer.short(HOME.upper() + r"\Desktop\a.png") == r"~\Desktop\a.png"
    assert computer.short(HOME + r"\Desktop\2026\june\a", 2) == r"~\Desktop\2026"
    assert computer.short(r"D:\art\2026\june", 1) == r"D:\art"


def test_who_a_source_file_belongs_to():
    stack = Stack(COMFYUI, [PACKS], PACKS + r"\nodesnitch")
    assert stack._side(PACKS + r"\Some-Pack\py\nodes.py") == ("Some-Pack", r"py\nodes.py")
    assert stack._side(PACKS + r"\single.py") == ("single.py", "single.py")
    assert stack._side(COMFYUI + r"\execution.py") == ("ComfyUI", "execution.py")
    assert stack._side(COMFYUI + r"\comfy\utils.py") is None
    assert stack._side(PACKS + r"\nodesnitch\nodesnitch\who.py") is who._MYSELF


@pytest.mark.parametrize(
    ("command", "words"),
    [
        (r'"C:\Program Files\Git\cmd\git.exe" pull', [r"C:\Program Files\Git\cmd\git.exe", "pull"]),
        ("cmd /c nvidia-smi -L", ["nvidia-smi", "-L"]),
        (r"cmd.exe /C start C:\x.bat", ["start", r"C:\x.bat"]),
        (["powershell", "-Command", "Get-Process"], ["powershell", "-Command", "Get-Process"]),
    ],
)
def test_commands(command, words):
    assert commands.split(command) == words
