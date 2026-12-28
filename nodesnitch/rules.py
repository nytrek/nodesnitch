"""What deserves attention, and why.

Levels: 0 is ordinary, 1 is worth a look, 2 is serious. Paths are compared with forward slashes, ignoring case.
"""

from __future__ import annotations

import re

# Shown when the person opens a fact.
WHY = {
    "secret": "Few extensions need this. If you did not ask for it, remove it and change those passwords or keys.",
    "search": "It is not on this computer, so nothing was read. But few extensions have a reason to look for it.",
    "startup": "What is there runs every time you turn on the computer or open a terminal.",
    "command": "This is how malware usually downloads itself, hides or stays installed.",
    "model": "Opening this file does more than read numbers: it uses these functions on your computer.",
    "install": "ComfyUI's registry does not allow extensions to install packages while they run.",
    "uninstall": "All your extensions share these packages, so this can break the others.",
    "eval": "ComfyUI's registry does not allow eval or exec: they can run text that comes from a workflow.",
    "change-comfyui": "An extension should only change the files in its own folder.",
    "change-extension": "An extension should only change the files in its own folder.",
    "change-python": "All your extensions share these packages, so this can break the others.",
    "delete": "These files are not part of ComfyUI.",
    "port": "Other devices in your network can connect to it.",
    "address": "Most services have a name. A bare number is worth checking.",
    "native": "NodeSnitch cannot see what compiled code does.",
}

_CHROMIUM = (
    r"/(google-chrome|Google/Chrome|chromium|BraveSoftware|Microsoft/Edge|microsoft-edge"
    r"|Opera Software|opera|vivaldi)/.*/"
)
_FIREFOX = r"/(firefox|librewolf|zen)/.*/"

# Files that hold passwords or keys.
_SECRETS = {
    "browser passwords": (_CHROMIUM + r"Login Data[^/]*$", _FIREFOX + r"(logins\.json|key4\.db)$"),
    "browser cookies": (_CHROMIUM + r"Cookies$", _FIREFOX + r"cookies\.sqlite$"),
    "saved cards": (_CHROMIUM + r"Web Data$",),
    "SSH keys": (r"/\.ssh/(?!known_hosts|config$|[^/]*\.pub$)[^/]+$",),
    "GPG keys": (r"/\.gnupg/",),
    "cloud keys": (
        r"/\.aws/credentials$",
        r"/\.config/gcloud/.*(credentials|\.db)",
        r"/\.azure/.*token",
        r"/\.kube/config$",
        r"/\.docker/config\.json$",
    ),
    "Git passwords": (r"/\.git-credentials$", r"/\.config/git/credentials$", r"/\.config/gh/hosts\.yml$"),
    "saved logins": (r"/[._]netrc$", r"/\.npmrc$", r"/\.pypirc$"),
    "Hugging Face login": (r"/huggingface/(token|stored_tokens)$",),
    "crypto wallet": (
        r"/wallet\.dat$",
        r"/\.ethereum/keystore/",
        r"/Exodus/exodus\.wallet/",
        r"/Electrum/wallets/",
        r"/\.config/solana/id\.json$",
        r"/Local Extension Settings/nkbihfbeogaeaoehlefnkodbefgpgknn/",  # MetaMask
    ),
    "password manager": (r"\.kdbx$", r"/Bitwarden( CLI)?/data\.json$", r"/1Password/.*\.sqlite$"),
    "Discord login": (r"/discord(canary|ptb)?/Local Storage/leveldb/",),
    "Telegram login": (r"/Telegram ?Desktop/tdata/",),
    "system passwords": (
        r"^/etc/shadow$",
        r"/\.local/share/keyrings/",
        r"/Library/Keychains/",
        r"/Microsoft/(Credentials|Protect|Vault)/",
    ),
    "project secrets (.env)": (r"/\.env(\.local|\.production)?$",),
    "terminal history": (r"/\.(bash|zsh|python)_history$", r"/fish_history$", r"/ConsoleHost_history\.txt$"),
}

# Many programs look for these just in case. It says nothing about them when there is no such file.
_OFTEN_MISSING = frozenset(
    (
        "cloud keys",
        "Git passwords",
        "saved logins",
        "Hugging Face login",
        "project secrets (.env)",
        "terminal history",
    )
)

# Libraries whose normal job is to open one of those files for somebody else.
_USUAL_READERS = {
    "Hugging Face login": ("huggingface_hub",),
    "cloud keys": ("botocore", "google/auth", "azure"),
    "saved logins": ("netrc.py", "requests", "aiohttp"),
}

# Files that run on their own when the computer starts or a terminal opens.
_STARTUP = (
    r"/\.(bashrc|bash_profile|profile|zshrc|zprofile|xinitrc)$",
    r"/\.config/(autostart|systemd/user|fish)/",
    r"/Library/LaunchAgents/",
    r"/Start Menu/Programs/Startup/",
    r"^/etc/(cron|systemd|profile)",
)

_STARTUP_KEY = re.compile(r"\\CurrentVersion\\(Policies\\Explorer\\)?Run(Once)?\\?$", re.IGNORECASE)

_COMMANDS = {
    "downloads code and runs it": (
        r"\b(curl|wget|iwr|invoke-webrequest)\b.*\|\s*(sudo\s+)?((ba|z|da|fi)?sh|python\d?|iex)\b",
        r"\bdownloadstring\b|\binvoke-expression\b|\bmshta\b|\bbitsadmin\b|\bcertutil\b.*\burlcache\b",
    ),
    "hides what it does": (
        r"\bpowershell(\.exe)?\b.*\s-(e|enc|encodedcommand)\s",
        r"\bbase64\s+(-d|--decode)\b.*\|\s*(ba|z)?sh\b",
    ),
    "starts something with your computer": (
        r"\bschtasks(\.exe)?\b.*/create\b",
        r"\breg(\.exe)?\s+add\b.*\\run\b",
        r"\bcrontab\s+(-e\b|-$|[^-\s])",
        r"\blaunchctl\s+(load|bootstrap)\b",
        r"\bsystemctl\b.*\benable\b",
    ),
}

# Files that change what ComfyUI, an extension or Python do. The rest is data.
_CODE = re.compile(
    r"\.(py|pyc|pyd|so|dll|dylib|exe|js|mjs|html|sh|bat|cmd|ps1|toml|ya?ml)$"
    r"|/(site|dist)-packages/[^/]+\.pth$|/\.git/",
    re.IGNORECASE,
)

# What a harmless model file has no reason to use.
_RISKY_MODULES = frozenset(
    "_ctypes _pickle _posixsubprocess _winapi aiohttp bdb cPickle cProfile code codeop commands ctypes"
    " distutils doctest ensurepip ftplib http httpx imp importlib marshal nodesnitch nt os pdb pickle pip"
    " popen2 posix profile pty requests runpy setuptools shutil smtplib socket ssl subprocess sys telnetlib"
    " timeit trace types urllib venv webbrowser winreg".split()
)
_RISKY_BUILTINS = frozenset("__import__ breakpoint compile delattr eval exec globals input open setattr vars".split())
_RISKY_NAMES = frozenset(
    ("torch.hub.load", "torch.hub.load_state_dict_from_url", "numpy.testing._private.utils.runstring")
)


def _compile(table: dict[str, tuple[str, ...]]) -> dict[str, re.Pattern[str]]:
    return {label: re.compile("|".join(patterns), re.IGNORECASE | re.DOTALL) for label, patterns in table.items()}


_SECRET_PATTERNS = _compile(_SECRETS)
_ANY_SECRET = _compile({"any": tuple(pattern for patterns in _SECRETS.values() for pattern in patterns)})["any"]
_STARTUP_PATTERN = _compile({"any": _STARTUP})["any"]
_COMMAND_PATTERNS = _compile(_COMMANDS)


def _first_match(patterns: dict[str, re.Pattern[str]], text: str) -> str:
    return next((label for label, pattern in patterns.items() if pattern.search(text)), "")


def secret_in(path: str) -> str:
    """Return what kind of password or key a file holds, or an empty string."""
    path = path.replace("\\", "/")
    return _first_match(_SECRET_PATTERNS, path) if _ANY_SECRET.search(path) else ""


def is_often_missing(secret: str) -> bool:
    """Tell whether it is normal to look for a secret that is not there."""
    return secret in _OFTEN_MISSING


def is_usual_reader(secret: str, reader: str) -> bool:
    """Tell whether the source file that opens a secret is part of a library made for that."""
    reader = reader.replace("\\", "/")
    return any(reader.endswith(name) or f"/{name}/" in reader for name in _USUAL_READERS.get(secret, ()))


def is_startup_file(path: str) -> bool:
    """Tell whether a file runs on its own when the computer starts."""
    return bool(_STARTUP_PATTERN.search(path.replace("\\", "/")))


def is_code(path: str) -> bool:
    """Tell whether a file changes what a program does, and does not just hold data."""
    return bool(_CODE.search(path.replace("\\", "/")))


def is_startup_key(key: str) -> bool:
    """Tell whether a key of the Windows registry lists programs that start with the computer."""
    return bool(_STARTUP_KEY.search(key))


def suspicious(command: str) -> str:
    """Say what is suspicious about a command, or return an empty string."""
    return _first_match(_COMMAND_PATTERNS, command)


def is_risky_import(module: str, name: str) -> bool:
    """Tell whether a model file that uses this can act on the computer."""
    if module in ("builtins", "__builtin__"):
        return name in _RISKY_BUILTINS
    return module.split(".", 1)[0] in _RISKY_MODULES or f"{module}.{name}" in _RISKY_NAMES
