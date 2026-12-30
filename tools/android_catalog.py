"""Prepare product previews for p4a's ASCII-only tar reader and check final APK/AAB files."""

import argparse
import tarfile
import zipfile
from collections.abc import Iterable
from pathlib import Path

from tpof.core import load_products
from tpof.mobile.catalog import _ascii_image_stem, _mobile_product_names
from tpof.mobile.paths import ASSETS_DIR


def image_paths(names: Iterable[str]) -> dict[str, str]:
    """Map each Android lookup path to its original image, relative to assets/."""
    paths = {}
    seen: dict[str, str] = {}
    for name in sorted(set(names)):
        stem = _ascii_image_stem(name)
        if not stem or not stem.isascii() or "/" in stem or "\\" in stem:
            raise ValueError(f"Invalid ASCII image name for {name!r}")
        previous = seen.setdefault(stem.casefold(), name)
        if previous != name:
            raise ValueError(f"Ambiguous Android image names: {previous!r}, {name!r}")
        source = f"images/{name}.webp"
        target = source if name.isascii() else f"images/mobile_ascii/{stem}.webp"
        # jtar only reads the 100-byte name field of the USTAR header.
        if len("assets/" + target) > 100:
            raise ValueError(f"Android image path too long: {target}")
        paths[target] = source
    return paths


def catalog_paths(assets: Path) -> dict[str, str]:
    products = load_products(assets / "Table3.json")
    paths = image_paths(
        name for category in products for name in _mobile_product_names(products, category)
    )
    if not paths:
        raise ValueError("Empty Android product catalog")
    return paths


def stage_images(assets: Path) -> None:
    """Only write to Buildozer's temporary app tree. Refresh aliases on every build."""
    if assets.resolve() == ASSETS_DIR.resolve():
        raise ValueError("Refusing to stage images in the source tree")
    paths = catalog_paths(assets)
    (assets / "images/mobile_ascii").mkdir(exist_ok=True)
    for target, source in paths.items():
        if target != source:
            (assets / target).write_bytes((assets / source).read_bytes())
    print(f"Prepared {len(paths)} Android product previews")


def verify_package(package: Path) -> None:
    """Check what the app can actually find after extraction against the checkout."""
    paths = catalog_paths(ASSETS_DIR)
    expected = {f"assets/{target}": ASSETS_DIR / source for target, source in paths.items()}
    for extra in ("Table3.json", "product-crate.webp"):
        expected[f"assets/{extra}"] = ASSETS_DIR / extra
    missing = set(expected)
    private = "base/assets/private.tar" if package.suffix == ".aab" else "assets/private.tar"
    with zipfile.ZipFile(package) as bundle, bundle.open(private) as data, tarfile.open(
        fileobj=data, mode="r|*"
    ) as archive:
        for member in archive:
            if not member.isfile():
                continue
            name = member.name.removeprefix("./")
            if name not in expected:
                continue
            stream = archive.extractfile(member)
            if name not in missing or stream is None:
                raise ValueError(f"Invalid Android catalog entry: {name}")
            packed, original = stream.read(), expected[name].read_bytes()
            if name == "assets/Table3.json":
                # Windows and CI may have different checkout line endings.
                packed = packed.replace(b"\r\n", b"\n")
                original = original.replace(b"\r\n", b"\n")
            if packed != original:
                raise ValueError(f"Wrong Android catalog file: {name}")
            missing.remove(name)
    if missing:
        raise ValueError(f"Missing Android catalog files: {', '.join(sorted(missing))}")
    print(f"Verified {len(paths)} Android product previews in {package.name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--stage", type=Path, help="Buildozer --private directory")
    mode.add_argument("--verify", type=Path, help="Final APK or AAB")
    args = parser.parse_args()
    if args.stage:
        stage_images(args.stage / "assets")
    else:
        verify_package(args.verify)
