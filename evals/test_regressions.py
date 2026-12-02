"""Regression tests using self-contained input fixtures."""
import shutil
import struct
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from il2cpp_dumper_py import Config, cli
from il2cpp_dumper_py.formats.elf import ElfBase
from il2cpp_dumper_py.formats.macho import MachoFat
from il2cpp_dumper_py.formats.pe import PE
from il2cpp_dumper_py.il2cpp.enums import FieldAttributes, Il2CppTypeEnum
from il2cpp_dumper_py.output.decompiler import Il2CppDecompiler
from il2cpp_dumper_py.output.struct_generator import StructGenerator


class CliTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.binary = self.temp / "fixture.dll"
        self.binary.write_bytes(b"MZ\x00\x00")
        self.metadata = self.temp / "global-metadata.dat"
        self.metadata.write_bytes(struct.pack("<I", cli.MAGIC_METADATA))
        self.destination = self.temp / "output"
        self.parsed_metadata = SimpleNamespace(
            version=24, metadata_usages_count=0, method_defs=[], type_defs=[], image_defs=[],
        )

    def run_cli(self, parser, *options):
        args = ["dumper", str(self.binary), str(self.metadata), str(self.destination), *options]
        stderr = StringIO()
        stdout = StringIO()
        with (
            patch.object(sys, "argv", args),
            patch.object(cli, "Metadata", return_value=self.parsed_metadata),
            patch.object(cli, "create_il2cpp_parser", return_value=parser),
            patch("builtins.input", side_effect=AssertionError("unexpected prompt")),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            try:
                cli.main()
            except SystemExit as exc:
                return exc.code, stderr.getvalue()
        return 0, stderr.getvalue()

    @staticmethod
    def parser():
        return Mock(
            version=24, is_dumped=False, types=[], check_dump=Mock(return_value=False),
            plus_search=Mock(return_value=False), search=Mock(return_value=False),
            symbol_search=Mock(return_value=False),
        )

    def test_registration_pair_initializes_and_writes_outputs(self):
        parser = self.parser()
        self.parsed_metadata.string_literals = []
        status, stderr = self.run_cli(
            parser, "--non-interactive", "--code-registration", "0x1234", "--metadata-registration", "5678",
        )
        self.assertEqual(status, 0, stderr)
        parser.init.assert_called_once_with(0x1234, 0x5678)
        parser.plus_search.assert_not_called()
        self.assertEqual(
            {path.name for path in self.destination.iterdir()},
            {"dump.cs", "script.json", "stringliteral.json", "il2cpp.h"},
        )

    def test_registration_requires_two_valid_addresses(self):
        for options in [
            ("--code-registration", "0x1234"),
            ("--code-registration", "invalid", "--metadata-registration", "0x5678"),
            ("--code-registration", "0", "--metadata-registration", "0x5678"),
        ]:
            with self.subTest(options=options):
                parser = self.parser()
                status, _ = self.run_cli(parser, "--non-interactive", *options)
                self.assertEqual(status, 2)
                parser.init.assert_not_called()

    def test_failed_noninteractive_search_returns_error_without_prompting(self):
        status, stderr = self.run_cli(self.parser(), "--non-interactive")
        self.assertEqual(status, 1)
        self.assertIn("Automatic registration search failed", stderr)
        self.assertFalse(self.destination.exists())

    def test_noninteractive_elf_dump_requires_base_address(self):
        parser = Mock(spec=ElfBase, version=24)
        parser.check_dump.return_value = True
        parser.custom_attribute_generators = []
        status, stderr = self.run_cli(parser, "--non-interactive")
        self.assertEqual(status, 1)
        self.assertIn("--dump-address", stderr)
        self.parsed_metadata.string_literals = []
        parser.is_dumped = False
        status, stderr = self.run_cli(
            parser, "--non-interactive", "--dump-address", "0x4000",
            "--code-registration", "0x1234", "--metadata-registration", "0x5678",
        )
        self.assertEqual(status, 0, stderr)
        self.assertEqual(parser.image_base, 0x4000)
        parser.reload.assert_called_once()

    def test_missing_explicit_config_fails(self):
        missing = self.temp / "missing.json"
        status, stderr = self.run_cli(self.parser(), "--config", str(missing))
        self.assertEqual(status, 1)
        self.assertIn(missing.name, stderr)
        self.assertFalse(Config.load().generate_dummy_dll)

    def test_failed_assembly_returns_error_and_does_not_replace_existing_outputs(self):
        self.destination.mkdir()
        old_file = self.destination / "dump.cs"
        old_file.write_text("previous dump", encoding="utf-8")
        self.parsed_metadata.image_defs = [SimpleNamespace(name_index=0, type_start=0)]
        self.parsed_metadata.get_string_from_index = lambda index: "SampleAssembly.dll"
        parser = self.parser()
        parser.plus_search.return_value = True
        with patch.object(Il2CppDecompiler, "_dump_image", side_effect=ValueError("bad sample type")):
            status, stderr = self.run_cli(parser, "--non-interactive")
        self.assertEqual(status, 1)
        self.assertIn("SampleAssembly.dll: bad sample type", stderr)
        self.assertEqual(old_file.read_text(encoding="utf-8"), "previous dump")
        self.assertEqual(list(self.destination.iterdir()), [old_file])

    def test_failed_header_preserves_preexisting_output_set(self):
        self.destination.mkdir()
        existing = {"dump.cs": "old dump", "script.json": "old script", "il2cpp.h": "old header"}
        for name, content in existing.items():
            (self.destination / name).write_text(content, encoding="utf-8")
        self.parsed_metadata.string_literals = []
        parser = self.parser()
        parser.plus_search.return_value = True
        with patch.object(StructGenerator, "_write_header", side_effect=ValueError("header failure")):
            status, stderr = self.run_cli(parser, "--non-interactive")
        self.assertEqual(status, 1)
        self.assertIn("header failure", stderr)
        self.assertEqual(
            {p.name: p.read_text(encoding="utf-8") for p in self.destination.iterdir()}, existing,
        )


class FormatTests(unittest.TestCase):
    @staticmethod
    def fat_fixture(byte_order=">", second_slice_size=4):
        first = struct.pack(byte_order + "5I", 7, 3, 48, 4, 2)
        second = struct.pack(byte_order + "5I", 0x100000C, 0, 52, second_slice_size, 2)
        return (
            struct.pack(byte_order + "2I", 0xCAFEBABE, 2)
            + first + second + struct.pack("<2I", cli.MAGIC_MACHO32, cli.MAGIC_MACHO64)
        )

    def test_fat_macho_reads_two_slices_in_both_byte_orders(self):
        for order in (">", "<"):
            with self.subTest(order=order):
                binary = self.fat_fixture(order)
                fat = MachoFat(binary)
                self.assertEqual([arch.offset for _, arch in fat.fats], [48, 52])
                self.assertEqual(fat.get_macho(1), binary[52:56])
                with patch.object(cli, "Macho64") as parser, redirect_stdout(StringIO()):
                    cli.create_il2cpp_parser(binary)
                parser.assert_called_once_with(binary[52:56])

    def test_fat_macho_rejects_truncated_table_or_slice(self):
        with self.assertRaisesRegex(ValueError, "architecture table"):
            MachoFat(self.fat_fixture()[:28])
        with self.assertRaisesRegex(ValueError, "slice range"):
            MachoFat(self.fat_fixture(second_slice_size=8))

    def test_pe_dispatch_does_not_depend_on_dos_header_length_field(self):
        with patch.object(cli, "PE") as parser, redirect_stdout(StringIO()):
            cli.create_il2cpp_parser(b"MZ\x00\x00")
        parser.assert_called_once_with(b"MZ\x00\x00")

    @unittest.skipUnless(sys.platform == "win32", "uses the local Windows Python executable")
    def test_real_pe_header_is_parsed(self):
        with redirect_stdout(StringIO()):
            self.assertIsInstance(cli.create_il2cpp_parser(Path(sys.executable).read_bytes()), PE)


class HeaderTests(unittest.TestCase):
    @staticmethod
    def make_header():
        names = [
            "Demo", "Child", "Parent", "System", "String", "Func`1", "Func`2",
            "Value", "Enum", "value__", "Item", "result", "State", "Func_1",
        ]

        def definition(name_index, *, namespace_index=0, parent_index=-1, field_start=0,
                       field_count=0, is_value_type=False, is_enum=False):
            return SimpleNamespace(
                name_index=name_index, namespace_index=namespace_index, parent_index=parent_index,
                field_start=field_start, field_count=field_count, is_value_type=is_value_type, is_enum=is_enum,
            )

        parent = definition(2)
        value_type = definition(7, is_value_type=True)
        enum_type = definition(8, field_count=2, is_value_type=True, is_enum=True)
        definitions = [
            definition(1, parent_index=0, field_start=2, field_count=2), parent,
            definition(4, namespace_index=3), definition(5), definition(6),
            value_type, enum_type, definition(13),
        ]
        field_types = [
            SimpleNamespace(type=Il2CppTypeEnum.IL2CPP_TYPE_CLASS, definition=parent, attrs=0),
            SimpleNamespace(type=Il2CppTypeEnum.IL2CPP_TYPE_VALUETYPE, definition=value_type, attrs=0),
            SimpleNamespace(type=Il2CppTypeEnum.IL2CPP_TYPE_VALUETYPE, definition=enum_type, attrs=0),
            SimpleNamespace(type=Il2CppTypeEnum.IL2CPP_TYPE_U1, attrs=0),
            SimpleNamespace(type=Il2CppTypeEnum.IL2CPP_TYPE_VALUETYPE, definition=enum_type,
                            attrs=FieldAttributes.FIELD_ATTRIBUTE_LITERAL),
        ]
        metadata = SimpleNamespace(
            type_defs=definitions, get_string_from_index=names.__getitem__,
            field_defs=[
                SimpleNamespace(name_index=9, type_index=3),
                SimpleNamespace(name_index=10, type_index=4),
                SimpleNamespace(name_index=11, type_index=1),
                SimpleNamespace(name_index=12, type_index=2),
            ],
            get_field_default_value_from_index=lambda _: SimpleNamespace(type_index=3, data_index=0),
        )
        executor = SimpleNamespace(
            metadata=metadata, il2cpp=SimpleNamespace(types=field_types, get_field_offset_from_index=lambda *args: 0),
            _get_type_definition_from_type=lambda field_type: field_type.definition,
            try_get_default_value=lambda *_: (True, 255),
        )
        with TemporaryDirectory() as directory:
            path = Path(directory) / "il2cpp.h"
            StructGenerator(executor)._write_header(path)
            return path.read_text(encoding="utf-8")

    def test_header_keeps_unique_types_and_builtin_string(self):
        header = self.make_header()
        self.assertEqual(header.count("typedef struct System_String_o {"), 1)
        self.assertIn("struct Demo_Func_1_o {", header)
        self.assertIn("struct Demo_Func_2_o {", header)
        self.assertIn("struct Demo_Func_1_o_7 {", header)
        self.assertLess(header.index("struct Demo_Parent_o {"), header.index("struct Demo_Child_o {"))
        self.assertLess(header.index("struct Demo_Value_o {"), header.index("struct Demo_Child_o {"))

    def test_generated_header_compiles_as_c11(self):
        compiler = shutil.which("gcc") or shutil.which("clang")
        if compiler is None:
            self.skipTest("GCC or Clang is required")
        header = self.make_header()
        program = header + '\n_Static_assert(sizeof(Demo_Enum) == 1 && Demo_Enum_Item == 255, "enum");\n'
        result = subprocess.run(
            [compiler, "-x", "c", "-std=c11", "-pedantic-errors", "-fsyntax-only", "-"],
            input=program, text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
