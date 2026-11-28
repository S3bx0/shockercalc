"""Prepare a pinned p4a checkout to retain exact-build native symbols."""

from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

ARCH_SOURCE_PATH = "pythonforandroid/archs.py"
BUILD_SOURCE_PATH = "pythonforandroid/build.py"
ENV_RETURN = b"                    env[k] = environ[k]\n\n        return env\n"
BUILD_ID_FLAG = b"        env['LDFLAGS'] += ' -Wl,--build-id=sha1'\n"
STRIP_CALL = (
    b"            standard_recipe.strip_object_files(\n"
    b"                arch, env, build_dir=ctx.build_dir\n"
    b"            )\n"
)
SAVE_PRE_STRIP_LIBRARIES = b"""\
            from pathlib import Path
            from shutil import copy2

            native_tree = Path(ctx.build_dir)
            snapshots = native_tree.parent / 'native-symbol-sources'
            for library in native_tree.rglob('lib*.so'):
                if library.is_file():
                    destination = snapshots / library.relative_to(native_tree)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    copy2(library, destination)
"""


def prepare_p4a(p4a_dir: Path, commit: str) -> None:
    """Apply diagnostic-build changes without accepting upstream drift."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("The p4a pin must be a full Git commit ID")

    def git(*args: str) -> bytes:
        return subprocess.check_output(["git", "-C", str(p4a_dir), *args])

    head = git("rev-parse", "HEAD").decode("ascii").strip()
    if head != commit:
        raise ValueError(f"p4a checkout {head} does not match the requested pin {commit}")

    patches = (
        (
            ARCH_SOURCE_PATH,
            ENV_RETURN,
            ENV_RETURN.replace(b"        return env\n", BUILD_ID_FLAG + b"        return env\n"),
        ),
        (BUILD_SOURCE_PATH, STRIP_CALL, SAVE_PRE_STRIP_LIBRARIES + STRIP_CALL),
    )
    changes = {}
    for path, anchor, replacement in patches:
        original = git("show", f"{commit}:{path}")
        if original.count(anchor) != 1:
            raise ValueError(f"Unexpected p4a source in {path}; update the pinned-source patch")
        updated = original.replace(anchor, replacement)
        source = p4a_dir / path
        current = source.read_text(encoding="utf-8").encode("utf-8")
        if current == updated:
            continue
        if current != original:
            raise ValueError(f"{source} differs from the pinned source")
        changes[source] = updated
    for source, updated in changes.items():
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
    print(f"p4a {args.commit}: linker Build IDs and pre-strip native symbol capture enabled")


if __name__ == "__main__":
    main()
