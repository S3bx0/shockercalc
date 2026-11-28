from __future__ import annotations

import json
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "tools" / "collect_android_native_symbols.py"
BUILD_ID = b"\x01" * 20
OTHER_BUILD_ID = b"\x02" * 20
ABI_PATH = "arm64-v8a/libcalc.so"
METADATA = "BUNDLE-METADATA/com.android.tools.build.debugsymbols"


def _elf(
    build_id: bytes | None,
    *,
    symbol_table: bool = False,
    dwarf: bool = False,
    machine: int = 183,
) -> bytes:
    """Build the ELF sections a stripped library or symbol file exposes."""
    contents = bytearray(64)
    names = bytearray(b"\0.shstrtab\0")
    headers = [bytes(64), bytes(64)]

    def section(name: bytes, kind: int, data: bytes, *, link: int = 0, entry: int = 0) -> None:
        headers.append(
            struct.pack(
                "<IIQQQQIIQQ", len(names), kind, 0, 0, len(contents), len(data), link, 0, 1, entry
            )
        )
        names.extend(name + b"\0")
        contents.extend(data)

    if build_id is not None:
        section(
            b".note.gnu.build-id", 7, struct.pack("<III", 4, len(build_id), 3) + b"GNU\0" + build_id
        )
    section(b".text", 1, b"\xc0\x03\x5f\xd6")
    text_index = len(headers) - 1
    section(b".strtab", 3, b"\0example_function\0")
    if symbol_table:
        section(
            b".symtab",
            2,
            bytes(24) + struct.pack("<IBBHQQ", 1, 2, 0, text_index, 4096, 4),
            link=len(headers) - 1,
            entry=24,
        )
    if dwarf:
        section(b".debug_info", 1, bytes.fromhex("080000000400000000000801"))
    headers[1] = struct.pack("<IIQQQQIIQQ", 1, 3, 0, 0, len(contents), len(names), 0, 0, 1, 0)
    contents.extend(names)
    section_offset = len(contents)
    contents.extend(b"".join(headers))
    struct.pack_into(
        "<16sHHIQQQIHHHHHH",
        contents,
        0,
        b"\x7fELF\x02\x01\x01" + bytes(9),
        3,
        machine,
        1,
        0,
        0,
        section_offset,
        0,
        64,
        0,
        0,
        64,
        len(headers),
        1,
    )
    return bytes(contents)


def _collect(tmp_path: Path, entries: dict[str, bytes]) -> tuple[Path, dict]:
    bundle = tmp_path / "test.aab"
    with zipfile.ZipFile(bundle, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    output = tmp_path / "native-debug-symbols.zip"
    report = tmp_path / "native-symbol-coverage.json"
    completed = subprocess.run(
        [
            sys.executable,
            str(TOOL),
            "--bundle",
            str(bundle),
            "--search-root",
            str(tmp_path / "p4a"),
            "--output",
            str(output),
            "--report",
            str(report),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    return output, json.loads(report.read_text(encoding="utf-8"))


def _candidate(tmp_path: Path, directory: str, data: bytes) -> None:
    path = tmp_path / "p4a" / directory / ABI_PATH
    path.parent.mkdir(parents=True)
    path.write_bytes(data)


def test_symbols_must_have_the_packaged_build_id_architecture_and_debug_data(
    tmp_path: Path,
) -> None:
    packaged = _elf(BUILD_ID)
    correct = _elf(BUILD_ID, symbol_table=True)
    _candidate(tmp_path, "a-different-build", _elf(OTHER_BUILD_ID, dwarf=True))
    _candidate(tmp_path, "b-different-machine", _elf(BUILD_ID, dwarf=True, machine=62))
    _candidate(tmp_path, "c-stripped", packaged)
    _candidate(tmp_path, "d-unstripped", correct)

    output, report = _collect(
        tmp_path,
        {f"base/lib/{ABI_PATH}": packaged, "base/lib/arm64-v8a/libpybundle.so": b"tar data"},
    )

    with zipfile.ZipFile(output) as symbols:
        assert symbols.namelist() == [ABI_PATH]
        assert symbols.read(ABI_PATH) == correct
    assert report["packaged_elf_count"] == report["covered_count"] == 1
    assert report["missing_count"] == report["embedded_covered_count"] == 0
    assert report["excluded_non_elf"] == ["base/lib/arm64-v8a/libpybundle.so"]
    [library] = report["libraries"]
    assert library["package_path"] == f"base/lib/{ABI_PATH}"
    assert library["build_id"] == "01" * 20
    assert library["status"] == "matched"
    assert library["symbol_kind"] == "symbol_table"


def test_accepts_matching_embedded_agp_debug_metadata(tmp_path: Path) -> None:
    symbols_name = ABI_PATH + ".dbg"
    debug = _elf(BUILD_ID, dwarf=True)
    output, report = _collect(
        tmp_path, {f"base/lib/{ABI_PATH}": _elf(BUILD_ID), f"{METADATA}/{symbols_name}": debug}
    )

    with zipfile.ZipFile(output) as symbols:
        assert symbols.read(symbols_name) == debug
    assert report["covered_count"] == report["embedded_covered_count"] == 1
    assert report["libraries"][0]["symbol_kind"] == "dwarf"


def test_reports_missing_symbols_and_removes_stale_zip(tmp_path: Path) -> None:
    (tmp_path / "native-debug-symbols.zip").write_bytes(b"stale")
    _candidate(tmp_path, "a-matching-but-stripped", _elf(BUILD_ID))
    _candidate(tmp_path, "b-unidentifiable", _elf(None, symbol_table=True))
    missing_id_path = "base/lib/arm64-v8a/libmissing-id.so"

    output, report = _collect(
        tmp_path,
        {
            f"base/lib/{ABI_PATH}": _elf(BUILD_ID),
            missing_id_path: _elf(None),
            f"{METADATA}/{ABI_PATH}.sym": _elf(OTHER_BUILD_ID, symbol_table=True),
        },
    )

    assert not output.exists()
    assert report["packaged_elf_count"] == report["missing_count"] == 2
    assert report["covered_count"] == report["embedded_covered_count"] == 0
    assert {row["package_path"]: row["status"] for row in report["libraries"]} == {
        f"base/lib/{ABI_PATH}": "no_matching_symbols",
        missing_id_path: "missing_build_id",
    }


def test_rejects_an_output_path_that_points_to_the_bundle(tmp_path: Path) -> None:
    bundle = tmp_path / "signed.aab"
    with zipfile.ZipFile(bundle, "w") as archive:
        archive.writestr(f"base/lib/{ABI_PATH}", _elf(BUILD_ID, symbol_table=True))
    before = bundle.read_bytes()
    completed = subprocess.run(
        [
            sys.executable,
            str(TOOL),
            "--bundle",
            str(bundle),
            "--output",
            str(bundle),
            "--report",
            str(tmp_path / "report.json"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode != 0
    assert "must be distinct" in completed.stderr
    assert bundle.read_bytes() == before
