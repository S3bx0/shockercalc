"""Collect Android native crash symbols whose build IDs match the signed AAB."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import partial
from pathlib import Path, PurePosixPath

ELF_MAGIC = b"\x7fELF"
BUNDLE_DEBUG_METADATA = "BUNDLE-METADATA/com.android.tools.build.debugsymbols/"
ANDROID_ELF_ABIS = {"arm64-v8a": (2, 183), "armeabi-v7a": (1, 40), "x86": (1, 3), "x86_64": (2, 62)}
SHT_PROGBITS = 1
SHT_SYMTAB = 2
SHT_NOTE = 7
PT_NOTE = 4
GNU_BUILD_ID = 3
SYMBOL_STRENGTH = {None: 0, "symbol_table": 1, "dwarf": 2}


@dataclass(frozen=True)
class ElfInfo:
    architecture: tuple[int, int]
    build_id: str | None
    symbol_kind: str | None


@dataclass(frozen=True)
class ElfSection:
    name_offset: int
    kind: int
    offset: int
    size: int
    entry_size: int


@dataclass(frozen=True)
class SymbolSource:
    origin: str
    name: str
    elf: ElfInfo
    read: Callable[[], bytes]
    embedded: bool = False


def _gnu_build_id(notes: bytes, endian: str) -> str | None:
    offset = 0
    while offset + 12 <= len(notes):
        name_size, desc_size, kind = struct.unpack_from(endian + "III", notes, offset)
        name_start = offset + 12
        desc_start = name_start + ((name_size + 3) & ~3)
        desc_end = desc_start + desc_size
        if desc_end > len(notes):
            return None
        if (
            kind == GNU_BUILD_ID
            and notes[name_start : name_start + name_size] == b"GNU\0"
            and desc_size
        ):
            return notes[desc_start:desc_end].hex()
        offset = desc_start + ((desc_size + 3) & ~3)
    return None


def _has_function_symbols(data: bytes, section: ElfSection, endian: str, elf_class: int) -> bool:
    entry = struct.Struct(endian + ("IBBHQQ" if elf_class == 2 else "IIIBBH"))
    if section.entry_size != entry.size:
        return False
    entries = memoryview(data)[section.offset : section.offset + section.size]
    if len(entries) % entry.size:
        return False
    for values in entry.iter_unpack(entries):
        name_index = values[0]
        info, defined_in = (values[1], values[3]) if elf_class == 2 else (values[3], values[5])
        if name_index and defined_in and info & 0xF in (2, 10):  # STT_FUNC and STT_GNU_IFUNC
            return True
    return False


def inspect_elf(data: bytes) -> ElfInfo | None:
    """Read GNU build IDs and useful debug sections from ELF32/ELF64."""
    if len(data) < 16 or not data.startswith(ELF_MAGIC):
        return None
    elf_class, byte_order = data[4:6]
    if elf_class not in (1, 2) or byte_order not in (1, 2):
        return None
    is_64_bit = elf_class == 2
    endian = "<" if byte_order == 1 else ">"
    header_struct = struct.Struct(
        endian + ("16sHHIQQQIHHHHHH" if is_64_bit else "16sHHIIIIIHHHHHH")
    )
    section_struct = struct.Struct(endian + ("IIQQQQIIQQ" if is_64_bit else "IIIIIIIIII"))
    program_struct = struct.Struct(endian + ("IIQQQQQQ" if is_64_bit else "IIIIIIII"))
    try:
        (
            _,
            _,
            machine,
            _,
            _,
            program_offset,
            section_offset,
            _,
            _,
            program_entry_size,
            program_count,
            section_entry_size,
            section_count,
            names_index,
        ) = header_struct.unpack_from(data)
        sections = []
        if section_entry_size == section_struct.size and section_offset:
            for index in range(section_count):
                header = section_struct.unpack_from(
                    data, section_offset + index * section_entry_size
                )
                sections.append(ElfSection(header[0], header[1], header[4], header[5], header[9]))
        names = b""
        if names_index < len(sections):
            names_section = sections[names_index]
            names = data[names_section.offset : names_section.offset + names_section.size]

        build_id = None
        symbol_kind = None
        for section in sections:
            if section.offset + section.size > len(data):
                continue
            if section.kind == SHT_NOTE and build_id is None:
                build_id = _gnu_build_id(
                    data[section.offset : section.offset + section.size], endian
                )
            if section.kind == SHT_PROGBITS and section.size:
                name_end = names.find(b"\0", section.name_offset)
                if names[section.name_offset : name_end] in (b".debug_info", b".zdebug_info"):
                    symbol_kind = "dwarf"
            if symbol_kind is None and section.kind == SHT_SYMTAB:
                if _has_function_symbols(data, section, endian, elf_class):
                    symbol_kind = "symbol_table"

        if build_id is None and program_entry_size == program_struct.size and program_offset:
            for index in range(program_count):
                program = program_struct.unpack_from(
                    data, program_offset + index * program_entry_size
                )
                if program[0] == PT_NOTE:
                    offset, size = (
                        (program[2], program[5]) if is_64_bit else (program[1], program[4])
                    )
                    build_id = _gnu_build_id(data[offset : offset + size], endian)
                    if build_id is not None:
                        break
    except struct.error:
        return None
    return ElfInfo((elf_class, machine), build_id, symbol_kind)


def _library_name(name: str) -> str:
    for suffix in (".sym", ".dbg"):
        if name.endswith(suffix):
            return name.removesuffix(suffix)
    return name


def _candidate_sources(
    archive: zipfile.ZipFile, roots: list[Path], library_names: set[str]
) -> Iterator[SymbolSource]:
    for entry in sorted(archive.namelist()):
        is_embedded = entry.startswith(BUNDLE_DEBUG_METADATA)
        if not is_embedded and not entry.startswith("base/lib/"):
            continue
        name = PurePosixPath(entry).name
        if _library_name(name) in library_names:
            info = inspect_elf(archive.read(entry))
            if info is not None and info.build_id and info.symbol_kind:
                yield SymbolSource(
                    f"bundle:{entry}", name, info, partial(archive.read, entry), is_embedded
                )

    for root in roots:
        for pattern in ("*.so", "*.so.sym", "*.so.dbg"):
            for path in sorted(root.rglob(pattern)):
                if _library_name(path.name) not in library_names or not path.is_file():
                    continue
                info = inspect_elf(path.read_bytes())
                if info is not None and info.build_id and info.symbol_kind:
                    yield SymbolSource(path.as_posix(), path.name, info, path.read_bytes)


def _sha256(path: Path) -> str:
    checksum = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(partial(file.read, 1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def collect_symbols(bundle: Path, roots: list[Path], output: Path, report: Path) -> tuple[int, int]:
    if len({path.resolve() for path in (bundle, output, report)}) != 3:
        raise ValueError("The bundle, symbols ZIP and coverage report paths must be distinct")
    packaged = {}
    excluded = []
    details = []
    selected: list[tuple[str, SymbolSource]] = []
    embedded = 0
    with zipfile.ZipFile(bundle) as archive:
        for entry in sorted(archive.namelist()):
            parts = PurePosixPath(entry).parts
            if len(parts) != 4 or parts[:2] != ("base", "lib") or not parts[-1].endswith(".so"):
                continue
            abi = parts[2]
            data = archive.read(entry)
            if not data.startswith(ELF_MAGIC) and parts[-1] == "libpybundle.so":
                excluded.append(entry)
                continue
            elf = inspect_elf(data)
            if elf is None or ANDROID_ELF_ABIS.get(abi) != elf.architecture:
                raise ValueError(f"{entry}: invalid ELF for {abi}")
            packaged[entry] = elf

        names = {PurePosixPath(entry).name for entry in packaged}
        sources: dict[tuple[str, tuple[int, int], str | None], list[SymbolSource]] = {}
        for source in _candidate_sources(archive, roots, names):
            key = (_library_name(source.name), source.elf.architecture, source.elf.build_id)
            sources.setdefault(key, []).append(source)
        for entry, elf in packaged.items():
            abi, name = PurePosixPath(entry).parts[-2:]
            matching = sources.get((name, elf.architecture, elf.build_id), [])
            embedded += any(source.embedded for source in matching)
            best = max(
                matching,
                key=lambda item: (SYMBOL_STRENGTH[item.elf.symbol_kind], item.embedded),
                default=None,
            )
            zip_entry = None
            status = "missing_build_id" if elf.build_id is None else "no_matching_symbols"
            if best is not None:
                zip_entry = f"{abi}/{best.name}"
                selected.append((zip_entry, best))
                status = "matched"
            details.append(
                {
                    "package_path": entry,
                    "build_id": elf.build_id,
                    "status": status,
                    "symbol_kind": best.elf.symbol_kind if best else None,
                    "symbol_source": best.origin if best else None,
                    "zip_entry": zip_entry,
                }
            )
        output.unlink(missing_ok=True)
        if selected:
            output.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as symbols:
                for zip_entry, source in selected:
                    symbols.writestr(zip_entry, source.read())

    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(
        json.dumps(
            {
                "bundle_sha256": _sha256(bundle),
                "packaged_elf_count": len(packaged),
                "covered_count": len(selected),
                "missing_count": len(packaged) - len(selected),
                "embedded_covered_count": embedded,
                "excluded_non_elf": excluded,
                "libraries": details,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return len(selected), len(packaged)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--search-root", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    covered, total = collect_symbols(args.bundle, args.search_root, args.output, args.report)
    print(f"Exact-build native symbols: {covered}/{total} packaged ELF libraries")


if __name__ == "__main__":
    main()
