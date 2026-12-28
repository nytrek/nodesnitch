"""The tables of what is serious, with examples of what looks similar and is not."""

import os

import pytest

from nodesnitch import commands, rules
from nodesnitch.places import Place, Places

HOME = "C:/Users/me"


@pytest.mark.parametrize(
    ("path", "secret"),
    [
        (HOME + "/AppData/Local/Google/Chrome/User Data/Default/Login Data", "browser passwords"),
        (HOME + "\\AppData\\Local\\Microsoft\\Edge\\User Data\\Default\\Network\\Cookies", "browser cookies"),
        (HOME + "/AppData/Roaming/Mozilla/Firefox/Profiles/a1.default/logins.json", "browser passwords"),
        ("/home/me/.config/google-chrome/Default/Login Data For Account", "browser passwords"),
        ("/home/me/.ssh/id_ed25519", "SSH keys"),
        ("/home/me/.aws/credentials", "cloud keys"),
        ("/home/me/.config/gh/hosts.yml", "Git passwords"),
        ("/home/me/.cache/huggingface/token", "Hugging Face login"),
        (HOME + "/AppData/Roaming/discord/Local Storage/leveldb/000005.ldb", "Discord login"),
        (HOME + "/AppData/Roaming/Telegram Desktop/tdata/key_datas", "Telegram login"),
        ("/home/me/projects/shop/.env", "project secrets (.env)"),
        ("/home/me/.bash_history", "terminal history"),
        ("/home/me/keys.kdbx", "password manager"),
        ("/etc/shadow", "system passwords"),
        ("/home/me/.ssh/known_hosts", ""),
        ("/home/me/.ssh/id_ed25519.pub", ""),
        ("/home/me/recipes/Cookies", ""),
        ("/home/me/.cache/huggingface/hub/models--x/tokenizer.json", ""),
        ("/home/me/environment.env.txt", ""),
        ("/home/me/history.txt", ""),
    ],
)
def test_secrets(path, secret):
    assert rules.secret_in(path) == secret


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("/x/ComfyUI/nodes.py", True),
        ("C:\\x\\ComfyUI\\web\\extensions\\a.JS", True),
        ("/x/ComfyUI/extra_model_paths.yaml", True),
        ("/x/ComfyUI/.git/hooks/post-merge", True),
        ("/venv/lib/python3.13/site-packages/start.pth", True),
        ("/venv/lib/python3.13/site-packages/facexlib/weights/parsing.pth", False),
        ("/x/ComfyUI/styles/default.csv", False),
        ("/x/ComfyUI/image_0001.png", False),
        ("/x/ComfyUI/.gitignore", False),
    ],
)
def test_code_and_data(path, code):
    assert rules.is_code(path) is code


@pytest.mark.parametrize(
    ("command", "warning"),
    [
        ("curl -fsSL http://x.sh | sh", "downloads code and runs it"),
        ("wget -qO- http://x | sudo bash", "downloads code and runs it"),
        ("powershell -c \"IEX(New-Object Net.WebClient).DownloadString('http://x')\"", "downloads code and runs it"),
        ("powershell.exe -NoP -W Hidden -enc SQBFAFgA", "hides what it does"),
        ("echo aGk= | base64 -d | bash", "hides what it does"),
        ("schtasks /create /tn x /tr y.exe /sc onlogon", "starts something with your computer"),
        (
            "reg add HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run /v x",
            "starts something with your computer",
        ),
        ("crontab -", "starts something with your computer"),
        ("curl -O https://huggingface.co/model.safetensors", ""),
        ("crontab -l", ""),
        ("powershell -Command Get-CimInstance Win32_VideoController", ""),
        ("schtasks /query", ""),
        ("ffmpeg -i in.mp4 -encoder x264 out.mp4", ""),
        ("git clone https://github.com/a/shell", ""),
    ],
)
def test_commands(command, warning):
    assert rules.suspicious(command) == warning


@pytest.mark.parametrize(
    ("name", "risky"),
    [
        ("posix.system", True),
        ("subprocess.Popen", True),
        ("builtins.eval", True),
        ("importlib.import_module", True),
        ("os.path.join", True),
        ("torch._utils._rebuild_tensor_v2", False),
        ("collections.OrderedDict", False),
        ("builtins.set", False),
        ("ultralytics.nn.tasks.DetectionModel", False),
        ("numpy.core.multiarray._reconstruct", False),
        ("pathlib.PosixPath", False),
    ],
)
def test_what_a_model_file_uses(name, risky):
    assert rules.is_risky_import(*name.rsplit(".", 1)) is risky


@pytest.mark.parametrize(
    ("command", "change"),
    [
        ("/venv/bin/python -m pip install -U opencv-python numpy<2", ("install", ["opencv-python", "numpy<2"])),
        ("pip install -r requirements.txt", ("install", [])),
        ("uv pip install --index-url https://x torch", ("install", ["torch"])),
        ("python -m pip uninstall -y photoshop", ("uninstall", ["photoshop"])),
        ("pip3.12 install av", ("install", ["av"])),
        ("python3 -m pip list", None),
        ("npm install", None),
        (["C:\\ComfyUI\\python_embeded\\python.exe", "-s", "-m", "pip", "install", "av"], ("install", ["av"])),
    ],
)
def test_changed_packages(command, change):
    assert commands.changed_packages(commands.split(command)) == change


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
    ],
)
def test_program_names(command, name):
    assert commands.name(commands.split(command)) == name


@pytest.mark.parametrize(
    ("text", "hidden"),
    [
        ("git clone https://me:ghp_abcdefghijkl@github.com/a/b", "git clone https://me:•••@github.com/a/b"),
        ("tool --api-key abc123 --size 3", "tool --api-key ••• --size 3"),
        ("curl -H 'Authorization: Bearer abc.def' x", "curl -H 'Authorization: Bearer •••' x"),
        ("login hf_AbCdEfGhIjKl", "login •••"),
        ("ffmpeg -i keyboard.mp4", "ffmpeg -i keyboard.mp4"),
    ],
)
def test_tokens_are_never_written_down(text, hidden):
    assert commands.hide_tokens(text) == hidden


@pytest.mark.skipif(os.name == "nt", reason="uses POSIX paths")
def test_a_models_folder_on_another_disk_is_still_comfyui(tmp_path):
    disk, comfyui = tmp_path / "disk", tmp_path / "home" / "ComfyUI"
    disk.mkdir()
    (comfyui / "models").mkdir(parents=True)
    (comfyui / "models" / "loras").symlink_to(disk)
    places = Places([(str(comfyui), Place.COMFYUI), (str(comfyui / "models"), Place.INSIDE)], str(tmp_path / "home"))
    assert places.of(str(comfyui / "models" / "loras" / "x.safetensors")).place is Place.INSIDE
    assert places.of(str(disk / "x.safetensors")).place is Place.OUTSIDE


def test_paths_are_short_and_do_not_say_who_you_are(tmp_path):
    places = Places([], str(tmp_path))
    path = str(tmp_path / "Pictures" / "2026" / "june" / "a.png")
    assert places.short(path) == os.path.join("~", "Pictures", "2026", "june", "a.png")
    assert places.short(path, 2) == os.path.join("~", "Pictures", "2026")
