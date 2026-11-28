"""Give native recipe libraries GNU build IDs in a pinned p4a checkout."""

from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

ARCH_SOURCE_PATH = "pythonforandroid/archs.py"
ENV_RETURN = b"                    env[k] = environ[k]\n\n        return env\n"
BUILD_ID_FLAG = b"        env['LDFLAGS'] += ' -Wl,--build-id=sha1'\n"


def prepare_p4a(p4a_dir: Path, commit: str) -> None:
    """Apply the diagnostic-build linker flag without accepting upstream drift."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("The p4a pin must be a full Git commit ID")

    def git(*args: str) -> bytes:
        return subprocess.check_output(["git", "-C", str(p4a_dir), *args])

    head = git("rev-parse", "HEAD").decode("ascii").strip()
    if head != commit:
        raise ValueError(f"p4a checkout {head} does not match the requested pin {commit}")

    original = git("show", f"{commit}:{ARCH_SOURCE_PATH}")
    if original.count(ENV_RETURN) != 1:
        raise ValueError("Unexpected p4a arch linker environment; update the pinned-source patch")
    updated = original.replace(
        ENV_RETURN,
        ENV_RETURN.replace(b"        return env\n", BUILD_ID_FLAG + b"        return env\n"),
    )
    source = p4a_dir / ARCH_SOURCE_PATH
    current = source.read_text(encoding="utf-8").encode("utf-8")
    if current == updated:
        return
    if current != original:
        raise ValueError(f"{source} differs from the pinned source")
    source.write_bytes(updated)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--p4a-dir", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    try:
        prepare_p4a(args.p4a_dir, args.commit)
    except ValueError as error:
        parser.error(str(error))
    print(f"p4a {args.commit}: recipe LDFLAGS include -Wl,--build-id=sha1")


if __name__ == "__main__":
    main()
