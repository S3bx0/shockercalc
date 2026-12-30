"""Regression tests for product images after python-for-android unpacks private.tar."""

import io
import shutil
import tarfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

import p4a_hooks
from tpof.core import load_products
from tpof.mobile import catalog
from tpof.mobile.paths import ASSETS_DIR


@pytest.fixture
def staged(tmp_path):
    assets = tmp_path / "android app" / "assets"
    shutil.copytree(ASSETS_DIR / "images", assets / "images")
    for name in ("Table3.json", "product-crate.webp"):
        shutil.copyfile(ASSETS_DIR / name, assets / name)
    return assets


def test_p4a_stages_all_visible_images_for_ascii_only_lookup(staged, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # p4a invokes the hook inside the distribution directory
    for flag in ("CFLAGS", "CXXFLAGS", "LDFLAGS", "APP_LDFLAGS"):
        monkeypatch.delenv(flag, raising=False)
    toolchain = SimpleNamespace(args=SimpleNamespace(private=str(staged.parent)))
    images = staged / "images"
    aliases = images / "mobile_ascii"
    (aliases / "Baklazan.webp").write_bytes(b"old build")
    p4a_hooks.before_apk_build(toolchain)
    assert (aliases / "Brokuly.webp").is_file()
    assert (aliases / "Losos rozowy.webp").read_bytes() == (images / "Łosoś różowy.webp").read_bytes()
    assert not (aliases / "Agrest.webp").exists()
    # jtar in p4a does not preserve UTF-8 filenames. Only ASCII paths survive.
    for image in images.glob("*.webp"):
        if not image.name.isascii():
            image.unlink()
    monkeypatch.setattr(catalog, "IMAGES_DIR", images)
    monkeypatch.setattr(catalog, "_MOBILE_ASCII_IMAGES_DIR", aliases)
    products = load_products(staged / "Table3.json")
    for category in products:
        for name in catalog._mobile_product_names(products, category):
            path = catalog._safe_image_path(name)
            assert path and Path(path).relative_to(staged).as_posix().isascii(), name
            assert Path(path).read_bytes() == (ASSETS_DIR / "images" / f"{name}.webp").read_bytes()


@pytest.mark.parametrize("names", [("Łosoś", "Losos"), ("Łosoś", "Łosoš"), ("桃",)])
def test_ambiguous_or_unrepresentable_names_stop_packaging(names):
    from tools.android_catalog import image_paths

    with pytest.raises(ValueError):
        image_paths(names)


def package(path, assets, prefix, arcname="assets"):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", format=tarfile.USTAR_FORMAT) as archive:
        archive.add(assets, arcname=arcname)
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr(prefix + "assets/private.tar", buf.getvalue())


@pytest.mark.parametrize(("filename", "prefix"), [("release.aab", "base/"), ("debug.apk", "")])
def test_package_requires_fresh_ascii_images(staged, tmp_path, filename, prefix):
    from tools.android_catalog import stage_images, verify_package

    path = tmp_path / filename
    alias = staged / "images/mobile_ascii/Brokuly.webp"
    alias.unlink(missing_ok=True)
    package(path, staged, prefix)
    with pytest.raises(ValueError, match="Brokuly"):
        verify_package(path)
    stage_images(staged)
    alias.write_bytes(b"wrong preview")
    package(path, staged, prefix)
    with pytest.raises(ValueError, match="Brokuly"):
        verify_package(path)
    stage_images(staged)
    package(path, staged, prefix)
    verify_package(path)


def test_verification_matches_android_layout_and_accepts_lf_checkout(staged, tmp_path):
    from tools.android_catalog import stage_images, verify_package

    stage_images(staged)
    path = tmp_path / "release.aab"
    package(path, staged, "base/", arcname="")
    with pytest.raises(ValueError, match="Missing"):
        verify_package(path)
    table = staged / "Table3.json"
    unix = table.read_bytes().replace(b"\r\n", b"\n")
    for data in (unix, unix.replace(b"\n", b"\r\n")):
        table.write_bytes(data)
        package(path, staged, "base/")
        verify_package(path)
