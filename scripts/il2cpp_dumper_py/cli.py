#!/usr/bin/env python3
"""
IL2CPP Dumper - Python Port

Command-line interface for extracting metadata from Unity IL2CPP compiled games.

Usage:
    il2cpp_dumper <executable-file> <global-metadata> [output-directory]
    il2cpp_dumper -h | --help
    il2cpp_dumper --version

Arguments:
    executable-file    Path to the IL2CPP binary (libil2cpp.so, GameAssembly.dll, etc.)
    global-metadata    Path to global-metadata.dat
    output-directory   Output directory for dump files (default: current directory)

Options:
    -h --help          Show this help message
    --version          Show version
"""

import sys
import argparse
from tempfile import TemporaryDirectory
from pathlib import Path
from typing import Optional, Tuple

from . import __version__
from .config import Config
from .il2cpp.metadata import Metadata
from .il2cpp.base import Il2Cpp
from .formats.elf import Elf, Elf64
from .formats.pe import PE
from .formats.macho import Macho, Macho64, MachoFat
from .formats.nso import NSO
from .formats.wasm import WebAssembly
from .executor.il2cpp_executor import Il2CppExecutor
from .output.decompiler import Il2CppDecompiler
from .output.struct_generator import StructGenerator


# Magic numbers for format detection
MAGIC_METADATA = 0xFAB11BAF
MAGIC_ELF = 0x464C457F
MAGIC_MACHO_FAT_BE = 0xCAFEBABE
MAGIC_MACHO_FAT_LE = 0xBEBAFECA
MAGIC_MACHO64 = 0xFEEDFACF
MAGIC_MACHO32 = 0xFEEDFACE
MAGIC_NSO = 0x304F534E
MAGIC_WASM = 0x6D736100


def detect_files(args: list) -> Tuple[Optional[str], Optional[str], str]:
    """
    Detect which file is the IL2CPP binary and which is the metadata.

    Args:
        args: List of file paths

    Returns:
        Tuple of (il2cpp_path, metadata_path, output_dir)
    """
    il2cpp_path = None
    metadata_path = None
    output_dir = "."

    for arg in args:
        path = Path(arg)

        if path.is_file():
            # Read first 4 bytes to detect file type
            try:
                with open(path, 'rb') as f:
                    magic = int.from_bytes(f.read(4), 'little')

                if magic == MAGIC_METADATA:
                    metadata_path = str(path)
                else:
                    il2cpp_path = str(path)
            except Exception:
                # Treat as potential output directory if unreadable
                pass
        else:
            # Accept non-existent paths as output directories
            # (will be created later)
            output_dir = str(path)

    return il2cpp_path, metadata_path, output_dir


def create_il2cpp_parser(data: bytes) -> Il2Cpp:
    """
    Create the appropriate IL2CPP parser based on file format.

    Args:
        data: Binary data

    Returns:
        IL2CPP parser instance

    Raises:
        ValueError: If format is not supported
    """
    if len(data) < 4:
        raise ValueError("IL2CPP binary header is truncated")
    if data.startswith(b'MZ'):
        print("Detected PE format")
        return PE(data)

    magic = int.from_bytes(data[:4], 'little')

    if magic == MAGIC_ELF:
        # Check if 32-bit or 64-bit
        if len(data) < 5:
            raise ValueError("ELF header is truncated")
        if data[4] == 2:  # ELF64
            print("Detected ELF64 format")
            return Elf64(data)
        if data[4] == 1:
            print("Detected ELF32 format")
            return Elf(data)
        raise ValueError("Unsupported ELF class")

    elif magic in (MAGIC_MACHO_FAT_BE, MAGIC_MACHO_FAT_LE):
        # FAT Mach-O (iOS/macOS universal binary)
        print("Detected FAT Mach-O (Universal binary) format")
        fat = MachoFat(data)
        print(f"Found {len(fat.fats)} architectures:")
        for i, (slice_magic, arch) in enumerate(fat.fats):
            arch_name = {MAGIC_MACHO64: "64-bit", MAGIC_MACHO32: "32-bit"}.get(slice_magic, "unsupported")
            print(f"  {i}: {arch_name} (cputype: 0x{arch.cputype:x})")

        supported = {MAGIC_MACHO64: Macho64, MAGIC_MACHO32: Macho}
        candidates = [i for i, (magic, _) in enumerate(fat.fats) if magic in supported]
        if not candidates:
            raise ValueError("FAT Mach-O has no supported architecture slice")
        chosen_idx = next((i for i in candidates if fat.fats[i][0] == MAGIC_MACHO64), candidates[0])
        print(f"Using architecture {chosen_idx}")
        slice_data = fat.get_macho(chosen_idx)
        slice_magic, _ = fat.fats[chosen_idx]

        return supported[slice_magic](slice_data)

    elif magic == MAGIC_MACHO64:
        # 64-bit Mach-O
        print("Detected Mach-O 64-bit format")
        return Macho64(data)

    elif magic == MAGIC_MACHO32:
        # 32-bit Mach-O
        print("Detected Mach-O 32-bit format")
        return Macho(data)

    elif magic == MAGIC_NSO:
        # Nintendo Switch NSO
        print("Detected NSO (Nintendo Switch) format")
        return NSO(data)

    elif magic == MAGIC_WASM:
        # WebAssembly
        print("Detected WebAssembly (WASM) format")
        return WebAssembly(data)

    else:
        raise ValueError(f"Unsupported IL2CPP binary format (magic: 0x{magic:08X})")


def init(
    il2cpp_path: str,
    metadata_path: str,
    config: Config,
    *,
    registration: Optional[Tuple[int, int]] = None,
    non_interactive: bool = False,
    dump_address: Optional[int] = None,
) -> Tuple[Metadata, Il2Cpp]:
    """
    Initialize metadata and IL2CPP binary.

    Args:
        il2cpp_path: Path to IL2CPP binary
        metadata_path: Path to metadata file
        config: Configuration
        registration: Optional pair of explicit code and metadata addresses
        non_interactive: Fail instead of prompting for missing addresses
        dump_address: Optional ELF memory dump base address

    Returns:
        Tuple of (Metadata, Il2Cpp)
    """
    print("Initializing metadata...")
    metadata_bytes = Path(metadata_path).read_bytes()
    metadata = Metadata(metadata_bytes)
    print(f"Metadata Version: {metadata.version}")
    from .il2cpp.unity_version import unity_version_range
    print(f"Detected Unity Version: {unity_version_range(metadata.version)}")
    if metadata.version >= 38:
        print("Unity 6 metadata detected - using variable-width index mode")

    print("Initializing il2cpp file...")
    il2cpp_bytes = Path(il2cpp_path).read_bytes()
    il2cpp = create_il2cpp_parser(il2cpp_bytes)

    # Set version
    version = config.force_version if config.force_il2cpp_version else metadata.version
    il2cpp.set_properties(version, metadata.metadata_usages_count, metadata)
    print(f"Il2Cpp Version: {il2cpp.version}")

    # Check for memory dump
    if config.force_dump or il2cpp.check_dump():
        from .formats.elf import ElfBase
        if isinstance(il2cpp, ElfBase):
            print("Detected this may be a dump file.")
            if dump_address is None:
                if non_interactive:
                    raise ValueError("ELF memory dump requires --dump-address (use 0 to continue without rebasing)")
                dump_address = read_hex_input("Input il2cpp dump address or 0 to continue: ", allow_zero=True)
            if dump_address:
                il2cpp.image_base = dump_address
                il2cpp.is_dumped = True
                if not config.no_redirected_pointer:
                    il2cpp.reload()
        else:
            il2cpp.is_dumped = True

    if registration is None:
        print("Searching...")
        method_count = sum(1 for m in metadata.method_defs if m.method_index >= 0)
        found = (
            il2cpp.plus_search(method_count, len(metadata.type_defs), len(metadata.image_defs))
            or il2cpp.search()
            or il2cpp.symbol_search()
        )
        if not found:
            if non_interactive:
                raise ValueError("Automatic registration search failed. Supply both registration addresses.")
            print("Automatic registration search failed.")
            registration = (
                read_hex_input("Input CodeRegistration: "),
                read_hex_input("Input MetadataRegistration: "),
            )
    if registration is not None:
        il2cpp.init(*registration)

    # Handle v27+ dumped files
    if il2cpp.version >= 27 and il2cpp.is_dumped:
        type_def = metadata.type_defs[0]
        il2cpp_type = il2cpp.types[type_def.byval_type_index]
        metadata.image_base = il2cpp_type.type_handle - metadata.header.type_definitions_offset

    return metadata, il2cpp


def dump(metadata: Metadata, il2cpp: Il2Cpp, output_dir: str, config: Config) -> None:
    """
    Perform the dump operation.

    Args:
        metadata: Parsed metadata
        il2cpp: Parsed IL2CPP binary
        output_dir: Output directory
        config: Configuration
    """
    executor = Il2CppExecutor(metadata, il2cpp)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    filenames = ["dump.cs"]
    if config.generate_struct:
        filenames.extend(("script.json", "stringliteral.json", "il2cpp.h"))

    # Generate the complete set before replacing any existing output.
    with TemporaryDirectory(prefix=".il2cpp-dump-", dir=output_path) as staging_dir:
        Il2CppDecompiler(executor).decompile(config, staging_dir)
        if config.generate_struct:
            StructGenerator(executor).write_script(staging_dir)
        for filename in filenames:
            if not (Path(staging_dir) / filename).is_file():
                raise ValueError(f"Expected output was not generated: {filename}")
            if (output_path / filename).is_dir():
                raise IsADirectoryError(output_path / filename)
        for filename in filenames:
            (Path(staging_dir) / filename).replace(output_path / filename)

    print("Generated " + ", ".join(filenames))
    if config.generate_dummy_dll:
        from .output.dummy import export as export_dummy_dll
        print("Generate dummy dll...")
        export_dummy_dll(executor, output_path, config.dummy_dll_add_token)
        print("Done!")


def parse_hex_address(value: str, *, allow_zero: bool = False) -> int:
    try:
        address = int(value, 16)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid hexadecimal address: {value}") from exc
    if not (0 if allow_zero else 1) <= address <= 0xFFFFFFFFFFFFFFFF:
        raise argparse.ArgumentTypeError(f"address out of range: {value}")
    return address


def read_hex_input(prompt: str, *, allow_zero: bool = False) -> int:
    try:
        return parse_hex_address(input(prompt), allow_zero=allow_zero)
    except EOFError as exc:
        raise ValueError("Address input unavailable. Supply addresses on the command line.") from exc


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="IL2CPP Dumper - Extract metadata from Unity IL2CPP games",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('files', nargs='*', help='IL2CPP binary, metadata file, and/or output directory')
    parser.add_argument('--version', action='version', version=f'il2cpp_dumper {__version__}')
    parser.add_argument('--config', type=str, help='Path to config.json')
    parser.add_argument('--code-registration', type=parse_hex_address, help='Manual CodeRegistration address (hex, e.g. 0x12345678)')
    parser.add_argument('--metadata-registration', type=parse_hex_address, help='Manual MetadataRegistration address (hex)')
    parser.add_argument('--no-key', action='store_true', help='Do not wait for Enter at the end')

    parser.add_argument('--non-interactive', action='store_true', help='Never prompt for input')
    parser.add_argument('--dump-address', type=lambda value: parse_hex_address(value, allow_zero=True),
                        help='Hexadecimal ELF dump base address (0 to continue without rebasing)')
    parser.add_argument('--debug', action='store_true', help='Show the full traceback on failure')
    args = parser.parse_args()
    registration = None
    if args.code_registration is not None or args.metadata_registration is not None:
        if args.code_registration is None or args.metadata_registration is None:
            parser.error('--code-registration and --metadata-registration must be supplied together')
        registration = (args.code_registration, args.metadata_registration)

    if len(args.files) < 2:
        parser.print_help()
        print("\nERROR: Both IL2CPP binary and global-metadata.dat are required")
        sys.exit(1)

    try:
        config_path = Path(args.config) if args.config else None
        config = Config.load(config_path)
        il2cpp_path, metadata_path, output_dir = detect_files(args.files)
        if il2cpp_path is None:
            raise ValueError("IL2CPP binary not found")
        if metadata_path is None:
            raise ValueError("Metadata file not found or has an invalid signature")

        metadata, il2cpp = init(
            il2cpp_path, metadata_path, config,
            registration=registration,
            non_interactive=args.non_interactive,
            dump_address=args.dump_address,
        )
        dump(metadata, il2cpp, output_dir, config)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        if args.debug:
            import traceback
            traceback.print_exc()
        sys.exit(1)

    if config.require_any_key and not (args.no_key or args.non_interactive):
        try:
            input("Press Enter to exit...")
        except EOFError:
            pass  # Standard input is closed


if __name__ == "__main__":
    main()
