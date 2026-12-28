"""The version is read from the files, without running git."""

import pytest

from nodesnitch.versions import version_of

COMMIT = "0123456789abcdef0123456789abcdef01234567"


@pytest.mark.parametrize(
    ("files", "version"),
    [
        ({"pyproject.toml": '[project]\nname = "x"\nversion = "1.2.3"\n'}, "1.2.3"),
        ({".git/HEAD": "ref: refs/heads/dev/new\n", ".git/refs/heads/dev/new": COMMIT + "\n"}, "0123456"),
        (
            {".git/HEAD": "ref: refs/heads/main\n", ".git/packed-refs": f"# pack\n{COMMIT} refs/heads/main\n"},
            "0123456",
        ),
        ({".git/HEAD": COMMIT, "pyproject.toml": "version = '2.0'"}, "2.0 0123456"),
        ({".git": "gitdir: ../elsewhere"}, ""),
        ({}, ""),
    ],
)
def test_versions(tmp_path, files, version):
    (tmp_path / "pack").mkdir()
    for name, text in files.items():
        path = tmp_path / "pack" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    assert version_of("pack", [str(tmp_path / "nothing"), str(tmp_path)]) == version


def test_an_extension_that_is_a_single_file_has_none(tmp_path):
    (tmp_path / "pack.py").write_text("")
    assert version_of("pack.py", [str(tmp_path)]) == ""
