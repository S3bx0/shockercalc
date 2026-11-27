import gzip
import io
import tarfile
import zipfile
from pathlib import Path

import pytest

from tools.verify_android_python_packages import verify_python_packages


def _package(tmp_path: Path, members: dict[str, bytes]) -> Path:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as bundle:
        for name, content in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            bundle.addfile(info, io.BytesIO(content))

    package = tmp_path / "app.aab"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr(
            "base/lib/arm64-v8a/libpybundle.so",
            gzip.compress(raw.getvalue(), mtime=0),
        )
    return package


def _pillow_members(version: str = "13.0.0") -> dict[str, bytes]:
    root = "_python_bundle/site-packages"
    return {
        f"{root}/pillow-{version}.dist-info/METADATA": b"metadata",
        f"{root}/PIL/__init__.pyc": b"python",
        f"{root}/PIL/_imaging.so": b"native",
        f"{root}/PIL/_imagingft.so": b"native-font",
    }


def _certifi_members(version: str = "2026.11.20") -> dict[str, bytes]:
    root = "_python_bundle/site-packages"
    return {
        f"{root}/certifi-{version}.dist-info/METADATA": (
            f"Name: certifi\nVersion: {version}\n".encode()
        ),
        f"{root}/certifi/cacert.pem": b"fixture trust store",
    }


def test_accepts_expected_python_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "tools.verify_android_python_packages.EXPECTED_CERTIFI_CA_SHA256",
        "c912341ebcc1f2d87bc157a8e4eb995549b06d470671e106aee959ac664f5071",
    )
    package = _package(tmp_path, _pillow_members() | _certifi_members())
    assert verify_python_packages(package) == {"13.0.0"}


def test_rejects_stale_pillow_version(tmp_path):
    package = _package(tmp_path, _pillow_members("12.3.0"))

    with pytest.raises(ValueError, match=r"expected Pillow 13\.0\.0, found 12\.3\.0"):
        verify_python_packages(package)


def test_rejects_incomplete_pillow_runtime(tmp_path):
    members = _pillow_members()
    del members["_python_bundle/site-packages/PIL/_imagingft.so"]
    package = _package(tmp_path, members)

    with pytest.raises(ValueError, match="incomplete Pillow runtime"):
        verify_python_packages(package)


def test_rejects_stale_certifi_version(tmp_path):
    package = _package(tmp_path, _pillow_members() | _certifi_members("2026.6.17"))
    with pytest.raises(ValueError, match=r"expected certifi 2026\.11\.20, found 2026\.6\.17"):
        verify_python_packages(package)


def test_rejects_missing_certifi_ca_bundle(tmp_path):
    members = _pillow_members() | _certifi_members()
    del members["_python_bundle/site-packages/certifi/cacert.pem"]
    package = _package(tmp_path, members)
    with pytest.raises(ValueError, match="missing certifi CA bundle"):
        verify_python_packages(package)


def test_rejects_wrong_certifi_ca_bundle_despite_current_metadata(tmp_path):
    package = _package(tmp_path, _pillow_members() | _certifi_members())
    with pytest.raises(ValueError, match="certifi CA bundle SHA-256 mismatch"):
        verify_python_packages(package)
