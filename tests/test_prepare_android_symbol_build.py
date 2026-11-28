from __future__ import annotations

import runpy
import subprocess
from pathlib import Path

import pytest

from tools.prepare_android_symbol_build import prepare_p4a

ARCH_SOURCE = """\
from os import environ


class Arch:
    def get_env(self):
        env = {"LDFLAGS": "-existing-native-flag"}
        # for reproducible builds
        if 'SOURCE_DATE_EPOCH' in environ:
            for k in 'LC_ALL TZ SOURCE_DATE_EPOCH PYTHONHASHSEED BUILD_DATE BUILD_TIME'.split():
                if k in environ:
                    env[k] = environ[k]

        return env
"""


def _pinned_checkout(tmp_path: Path, source: str = ARCH_SOURCE) -> tuple[Path, str]:
    def git(*args: str) -> str:
        return subprocess.check_output(
            ["git", "-C", str(tmp_path), "-c", "core.autocrlf=false", *args], text=True
        ).strip()

    archs = tmp_path / "pythonforandroid" / "archs.py"
    archs.parent.mkdir()
    archs.write_bytes(source.encode())
    git("init", "-q")
    git("add", ".")
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "Pin")
    return archs, git("rev-parse", "HEAD")


def test_valid_pin_adds_linker_build_id_once_without_discarding_existing_flags(
    tmp_path: Path,
) -> None:
    archs, commit = _pinned_checkout(tmp_path)

    prepare_p4a(tmp_path, commit)
    prepare_p4a(tmp_path, commit)

    arch = runpy.run_path(str(archs))["Arch"]()
    assert arch.get_env()["LDFLAGS"] == "-existing-native-flag -Wl,--build-id=sha1"


def test_preparation_rejects_wrong_git_head_and_preserves_source(tmp_path: Path) -> None:
    archs, _ = _pinned_checkout(tmp_path)

    with pytest.raises(ValueError, match="does not match"):
        prepare_p4a(tmp_path, "0" * 40)

    assert archs.read_text(encoding="utf-8") == ARCH_SOURCE


def test_preparation_rejects_a_modified_working_file(tmp_path: Path) -> None:
    archs, commit = _pinned_checkout(tmp_path)
    altered = ARCH_SOURCE + "\n# Local edits\n"
    archs.write_bytes(altered.encode())

    with pytest.raises(ValueError, match="differs from the pinned source"):
        prepare_p4a(tmp_path, commit)

    assert archs.read_text(encoding="utf-8") == altered
