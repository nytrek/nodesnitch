"""Command lines, as extensions really write them."""

import os
import time

import pytest

from nodesnitch import commands, rules
from nodesnitch.commands import Program

posix_only = pytest.mark.skipif(os.name == "nt", reason="the shell of Windows has other rules")


def programs(command):
    return [" ".join(program.words) for program in commands.split(command)]


@pytest.mark.parametrize(
    ("command", "found"),
    [
        ("git clone https://github.com/a/b", ["git clone https://github.com/a/b"]),
        ("cd /x/ComfyUI-Manager && pip install -r requirements.txt", ["pip install -r requirements.txt"]),
        ("git clone x && cd y && pip install z", ["git clone x", "pip install z"]),
        ("(cd web && npm install) && python build.py", ["npm install", "python build.py"]),
        ("ffmpeg -i a.mp4 2>&1 | grep Duration", ["ffmpeg -i a.mp4", "grep Duration"]),
        ("pip install a > log.txt 2>&1 && echo done", ["pip install a"]),
        ("pip install 'a>=1' \"b<2\" c&&d", ["pip install a>=1 b<2 c", "d"]),
        ("sudo -u ana nice -n 10 pip install a", ["pip install a"]),
        ("HF_HOME=/x PIP_NO_INPUT=1 pip install a", ["pip install a"]),
        ("env A=1 pip install a", ["pip install a"]),
        ("echo hello", ["echo hello"]),
        ("cd x && echo hello", ["cd x"]),
        ("", []),
        (" && ", []),
        (["ffmpeg", "-vf", "a|b;c", "-y", "x > y"], ["ffmpeg -vf a|b;c -y x > y"]),
        (["sudo", "apt-get", "install", "ffmpeg"], ["apt-get install ffmpeg"]),
        ("env", ["env"]),
        ("A=1", []),
        ([b"git", b"pull"], ["git pull"]),
    ],
)
def test_the_programs_in_a_command(command, found):
    assert programs(command) == found


@posix_only
@pytest.mark.parametrize(
    ("command", "found"),
    [
        ("pip install a; pip uninstall -y b\npip list", ["pip install a", "pip uninstall -y b", "pip list"]),
        ("pip install \\\n  a", ["pip install a"]),
        ("awk -F '|' '{print $1; exit}' x", ["awk -F | {print $1; exit} x"]),
        ('grep ";" "a file" \\; x', ["grep ; a file ; x"]),
        ("if ! pip show a; then pip install a; fi", ["pip show a", "pip install a"]),
        (
            "export X=$(nvidia-smi -L | head -1) && python $(which run).py",
            ["nvidia-smi -L", "head -1", "python $", "which run"],
        ),
        ("cat <<END\nrm -rf x\nEND", ["cat"]),
        ("grep x <<< text && git pull", ["grep x", "git pull"]),
        ("echo it's && git pull", ["git pull"]),
        (["/bin/sh", "-c", "cd '/a b' && git pull"], ["git pull"]),
        (["bash", "-lc", "pip install a", "name"], ["pip install a"]),
        (["bash", "-x", "install.sh", "-c", "a"], ["bash -x install.sh -c a"]),
        ('bash -c "cd x && pip install a" || git pull', ["pip install a", "git pull"]),
        (["sh", "-c", ""], ["sh -c "]),
        ("$", ["$"]),
    ],
)
def test_the_programs_in_a_command_for_a_posix_shell(command, found):
    assert (programs(command) or [command]) == found


def test_what_runs_only_if_something_fails():
    sure = [(program.words[0], program.sure) for program in commands.split("which a || pip install a && b")]
    assert sure == [("which", True), ("pip", False), ("b", False)]


@posix_only
def test_a_new_line_starts_again():
    command = ["sh", "-c", "which a || pip install a; git pull"]
    assert [program.sure for program in commands.split(command)] == [True, False, True]


@pytest.mark.parametrize(
    ("command", "change"),
    [
        (["/venv/bin/python", "-m", "pip", "install", "-U", "cv2", "numpy<2"], ("install", ["cv2", "numpy<2"])),
        ("pip install -r requirements.txt", ("install", [])),
        ("uv pip install --index-url https://x torch", ("install", ["torch"])),
        ("pip install av --trusted-host pypi.org --timeout 60", ("install", ["av"])),
        ("python -m pip uninstall -y photoshop", ("uninstall", ["photoshop"])),
        ("pip3.12 install av", ("install", ["av"])),
        ("py -3.12 -m pip install av", ("install", ["av"])),
        ("conda install -y -c conda-forge av", ("install", ["av"])),
        ("pip install git+https://me:pass1234@github.com/a/b.git@08f0", ("install", ["b from github.com"])),
        (
            "pip install https://me:pass1234@x.org/w-1.0-py3-none-any.whl#sha256=0",
            ("install", ["w-1.0-py3-none-any.whl from x.org"]),
        ),
        ("pip install file:///home/me/w.whl", ("install", ["w.whl"])),
        (["pip", "install", "b @ https://me:pass1234@x.org/b.zip"], ("install", ["b.zip from x.org"])),
        (["pip", "install", "https://[pass1234"], ("install", ["a package from an address"])),
        ("python3 -m pip list", None),
        ("npm install", None),
        (["C:\\ComfyUI\\python_embeded\\python.exe", "-s", "-m", "pip", "install", "av"], ("install", ["av"])),
    ],
)
def test_changed_packages(command, change):
    assert commands.changed_packages(commands.split(command)[0].words) == change


@pytest.mark.parametrize(
    ("command", "name"),
    [
        (["/usr/bin/ffmpeg", "-version"], "ffmpeg"),
        (["C:\\Program Files\\Git\\cmd\\git.EXE", "pull"], "git"),
        (["/bin/sh", "-c", "nvidia-smi --query-gpu=name"], "nvidia-smi"),
        (["python", "-m", "http.server"], "http.server"),
        (["python3.12", "run.py"], "python"),
        (["python", "-X", "utf8", "-I", "-m", "venv", "x"], "venv"),
        (["python", "-mpip", "install", "x"], "pip"),
        (["python"], "python"),
        (["pytest", "-m", "slow"], "pytest"),
    ],
)
def test_program_names(command, name):
    assert commands.name(commands.split(command)[0].words) == name


@posix_only
def test_the_commands_of_the_other_shell_are_not_there():
    assert commands.is_there(Program(["cd"]))
    assert not commands.is_there(Program(["del", "x"]))


def test_a_program_after_going_to_its_folder(tmp_path):
    name = "tool.bat" if os.name == "nt" else "tool"
    (tmp_path / "a b").mkdir()
    (tmp_path / "a b" / name).write_text("")
    (tmp_path / "a b" / name).chmod(0o755)
    (program,) = commands.split(f'cd "a b" && {os.path.join(".", name)}')
    assert commands.is_there(program, str(tmp_path))
    assert not commands.is_there(program._replace(folder=""), str(tmp_path))
    assert not commands.is_there(Program(["nodesnitch-does-not-exist"]), str(tmp_path))


@pytest.mark.parametrize(
    ("command", "text"),
    [
        ("git clone https://me:ghp_abcdefghijkl@github.com/a/b", "git clone https://me:•••@github.com/a/b"),
        ("tool --api-key abc123 --size 3", "tool --api-key ••• --size 3"),
        ('tool --password "two words" --size 3', "tool --password ••• --size 3"),
        ("OPENAI_API_KEY=abc123 python x.py", "OPENAI_API_KEY=••• python x.py"),
        ('curl -H "Authorization: Bearer abc.def" x', 'curl -H "Authorization: Bearer •••" x'),
        ("login hf_AbCdEfGhIjKl", "login •••"),
        ("ffmpeg -i keyboard.mp4", "ffmpeg -i keyboard.mp4"),
        (["tool", "--password", "two words"], "tool --password •••"),
        (["tool", "--token=two words", "x"], 'tool "--token=•••" x'),
    ],
)
def test_passwords_are_never_written_down(command, text):
    assert commands.text(command) == text


@pytest.mark.parametrize("piece", ["a", "-", "token", "key= ", "curl ", "a|", "\"' ", "\\", "(("])
def test_a_very_long_command_does_not_stop_comfyui(piece):
    started = time.perf_counter()
    command = piece * (1_000_000 // len(piece))
    for form in (command, ["x", command], ["sh", "-c", command]):
        commands.split(form)
        rules.suspicious(commands.text(form))
    assert time.perf_counter() - started < 2


def test_the_end_of_a_long_command_counts():
    assert rules.suspicious(commands.text("curl http://x" + "/a" * 50_000 + " | sh"))


@posix_only
def test_the_shell_that_wraps_a_command_is_not_shown():
    assert commands.text(["/bin/sh", "-c", "cd 'a b' && git pull"]) == "cd 'a b' && git pull"
    assert commands.text(["ffmpeg", "-i", "my video.mp4"]) == 'ffmpeg -i "my video.mp4"'
