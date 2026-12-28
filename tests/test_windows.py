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
    ("command", "found"),
    [
        (r'"C:\Program Files\Git\cmd\git.exe" pull', [[r"C:\Program Files\Git\cmd\git.exe", "pull"]]),
        ("cmd /c nvidia-smi -L", [["nvidia-smi", "-L"]]),
        (r"cmd.exe /C start C:\x.bat", [["start", r"C:\x.bat"]]),
        (r'call "C:\My Tools\x.exe" a', [[r"C:\My Tools\x.exe", "a"]]),
        (["cmd", "/c", "pip", "install", "a"], [["pip", "install", "a"]]),
        (["powershell", "-Command", "Get-Process"], [["powershell", "-Command", "Get-Process"]]),
        (r"set PATH=C:\a;%PATH% && pip install b", [["pip", "install", "b"]]),
        (r"C:\dir(x86)\tool.exe a", [[r"C:\dir(x86)\tool.exe", "a"]]),
        (r"cd /d D:\Joe's && git pull", [["git", "pull"]]),
        (r"if exist x (rd /s/q x) else (md x)", [["rd", "/s/q", "x"], ["md", "x"]]),
        # This is how Python wraps a command for the shell
        (
            r'C:\Windows\system32\cmd.exe /c ""C:\My ComfyUI\python.exe" -m pip install "a b" > x.txt"',
            [[r"C:\My ComfyUI\python.exe", "-m", "pip", "install", "a b"]],
        ),
    ],
)
def test_commands(command, found):
    assert [program.words for program in commands.split(command)] == found


def test_what_is_part_of_the_shell():
    assert commands.is_there(commands.Program(["RD", "/s/q", "x"]))
    assert commands.is_there(commands.Program(["start", "https://x"]))


def test_a_program_after_going_to_its_folder(monkeypatch):
    monkeypatch.setattr(commands.shutil, "which", lambda file, **_: file if file == r"C:\tools\run.bat" else None)
    assert commands.is_there(commands.split(r"cd C:\tools && run.bat")[0])
    assert not commands.is_there(commands.split("run.bat")[0])


def test_the_text_of_a_command():
    wrapped = r'C:\Windows\system32\cmd.exe /c "cd C:\x && pip install a"'
    assert commands.text(wrapped) == r"cd C:\x && pip install a"
    assert commands.text(["ffmpeg", "-i", "my video.mp4"]) == 'ffmpeg -i "my video.mp4"'
