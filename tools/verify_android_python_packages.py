"""Verify security-sensitive Python packages embedded in an APK or AAB."""

from __future__ import annotations

import argparse
import hashlib
import io
import re
import tarfile
import zipfile
from collections.abc import Collection
from pathlib import Path

EXPECTED_PILLOW_VERSION = "13.0.0"
PILLOW_DIST_INFO = re.compile(
    r"(?:^|/)pillow-([^/]+)\.dist-info(?:/|$)", re.IGNORECASE
)
REQUIRED_PILLOW_RUNTIME = (
    "PIL/__init__.pyc",
    "PIL/_imaging.so",
    "PIL/_imagingft.so",
)
EXPECTED_CERTIFI_VERSION = "2026.11.20"
# SHA-256 of certifi/cacert.pem from the PyPI wheel for this version.
EXPECTED_CERTIFI_CA_SHA256 = "bb92c6ac31c92f4f553bffd6bf093db02c858c23e111b0b4df9bafa3fdbe00d1"
CERTIFI_DIST_INFO = re.compile(
    r"_python_bundle/site-packages/certifi-([^/]+)\.dist-info/METADATA"
)
CERTIFI_CA_BUNDLE = "_python_bundle/site-packages/certifi/cacert.pem"


def _python_bundle_payload(package_path: Path) -> bytes:
    with zipfile.ZipFile(package_path) as package:
        bundle_name = next(
            (name for name in package.namelist() if name.endswith("libpybundle.so")),
            None,
        )
        if bundle_name is None:
            raise ValueError(f"{package_path}: missing libpybundle.so")
        return package.read(bundle_name)


def _verify_pillow(
    package_path: Path, members: Collection[str], expected_pillow: str
) -> set[str]:
    versions = {
        match.group(1)
        for name in members
        if (match := PILLOW_DIST_INFO.search(name)) is not None
    }
    if versions != {expected_pillow}:
        found = ", ".join(sorted(versions)) or "none"
        raise ValueError(
            f"{package_path}: expected Pillow {expected_pillow}, found {found}"
        )

    missing = [
        marker
        for marker in REQUIRED_PILLOW_RUNTIME
        if not any(name.endswith(marker) for name in members)
    ]
    if missing:
        raise ValueError(
            f"{package_path}: incomplete Pillow runtime: {', '.join(missing)}"
        )
    return versions


def _verify_certifi(
    package_path: Path, bundle: tarfile.TarFile, members: dict[str, tarfile.TarInfo]
) -> None:
    versions = {
        match.group(1)
        for name in members
        if (match := CERTIFI_DIST_INFO.fullmatch(name)) is not None
    }
    if versions != {EXPECTED_CERTIFI_VERSION}:
        found = ", ".join(sorted(versions)) or "none"
        raise ValueError(
            f"{package_path}: expected certifi {EXPECTED_CERTIFI_VERSION}, found {found}"
        )

    ca_member = members.get(CERTIFI_CA_BUNDLE)
    ca_bundle = bundle.extractfile(ca_member) if ca_member is not None else None
    if ca_bundle is None:
        raise ValueError(f"{package_path}: missing certifi CA bundle")
    with ca_bundle:
        digest = hashlib.sha256(ca_bundle.read()).hexdigest()
    if digest != EXPECTED_CERTIFI_CA_SHA256:
        raise ValueError(f"{package_path}: certifi CA bundle SHA-256 mismatch: {digest}")


def verify_python_packages(
    package_path: Path, expected_pillow: str = EXPECTED_PILLOW_VERSION
) -> set[str]:
    """Verify Pillow and certifi in the bundle, then return the Pillow versions."""
    payload = _python_bundle_payload(package_path)
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:*") as bundle:
        members = {
            member.name.removeprefix("./"): member
            for member in bundle.getmembers()
            if member.isfile()
        }
        versions = _verify_pillow(package_path, members.keys(), expected_pillow)
        _verify_certifi(package_path, bundle, members)
    return versions


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("--pillow-version", default=EXPECTED_PILLOW_VERSION)
    args = parser.parse_args()

    versions = verify_python_packages(args.package, args.pillow_version)
    print(f"Python bundle verified: {args.package}")
    print(f"  Pillow: {', '.join(sorted(versions))}")
    print(f"  certifi: {EXPECTED_CERTIFI_VERSION} (CA bundle SHA-256 verified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
