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
            metadata_usage_dic={}, string_literals=[],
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
            patch("il2cpp_dumper_py.output.dummy.export") as self.dummy_export,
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
            method_pointers=[], generic_method_pointers=[], invoker_pointers=[],
            reverse_pinvoke_wrappers=[], unresolved_virtual_call_pointers=[], custom_attribute_generators=[],
            method_specs=[], is_32bit=False,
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
        self.dummy_export.assert_called_once()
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
        for name in ("types", "method_pointers", "generic_method_pointers", "invoker_pointers",
                     "reverse_pinvoke_wrappers", "unresolved_virtual_call_pointers", "method_specs"):
            setattr(parser, name, [])
        parser.is_32bit = False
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
        # Official v6.7.46 config.json default: GenerateDummyDll = true
        self.assertTrue(Config.load().generate_dummy_dll)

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
        with patch.object(StructGenerator, "write_script", side_effect=ValueError("header failure")):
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
    """Official v6.7.46 header layout: Type_Fields / Type_c / Type_o, not typedef structs."""

    @staticmethod
    def make_header():
        # Child is declared before Parent so parent-before-child order comes from
        # the generator, not from metadata order. Func`1 and Func_1 both sanitize
        # to Demo_Func_1; official dedup appends _1 rather than the type index.
        names = [
            "Demo.dll", "Demo", "System", "Child", "Parent", "String", "Func`1", "Func`2",
            "Value", "Enum", "value__", "Item", "label", "payload", "code", "tag", "Func_1",
        ]

        def definition(name_index, *, namespace_index=1, parent_index=0, field_start=0,
                       field_count=0, is_value_type=False, is_enum=False, element_type_index=-1):
            return SimpleNamespace(
                name_index=name_index, namespace_index=namespace_index, parent_index=parent_index,
                field_start=field_start, field_count=field_count, is_value_type=is_value_type,
                is_enum=is_enum, element_type_index=element_type_index, declaring_type_index=-1,
                generic_container_index=-1, method_start=0, method_count=0, vtable_start=0,
                vtable_count=0, byval_type_index=0, token=0,
            )

        parent = definition(4, field_start=0, field_count=1)
        system_string = definition(5, namespace_index=2, field_start=1, field_count=1)
        func_1 = definition(6, field_start=2, field_count=1)
        func_2 = definition(7, field_start=3, field_count=1)
        value = definition(8, field_start=4, field_count=1, is_value_type=True)
        enum_type = definition(9, field_start=5, field_count=2, is_value_type=True, is_enum=True, element_type_index=4)
        child = definition(3, parent_index=1, field_start=7, field_count=3)
        func_collision = definition(16, field_start=10, field_count=1)
        definitions = [child, parent, system_string, func_1, func_2, value, enum_type, func_collision]

        def il2cpp_type(type_enum, attrs=0):
            return SimpleNamespace(type=type_enum, attrs=attrs, byref=0)

        object_type = il2cpp_type(Il2CppTypeEnum.IL2CPP_TYPE_OBJECT)
        parent_type = il2cpp_type(Il2CppTypeEnum.IL2CPP_TYPE_CLASS)
        value_type = il2cpp_type(Il2CppTypeEnum.IL2CPP_TYPE_VALUETYPE)
        enum_il_type = il2cpp_type(Il2CppTypeEnum.IL2CPP_TYPE_VALUETYPE)
        u1 = il2cpp_type(Il2CppTypeEnum.IL2CPP_TYPE_U1)
        string_type = il2cpp_type(Il2CppTypeEnum.IL2CPP_TYPE_STRING)
        literal_u1 = il2cpp_type(Il2CppTypeEnum.IL2CPP_TYPE_U1, FieldAttributes.FIELD_ATTRIBUTE_LITERAL)
        parent_type.definition = parent
        value_type.definition = value
        enum_il_type.definition = enum_type
        types = [object_type, parent_type, value_type, enum_il_type, u1, string_type, literal_u1]

        def get_type_def_name(type_def, add_namespace=True, generic_parameter=True):
            type_name = names[type_def.name_index]
            if type_def.generic_container_index >= 0:
                tick = type_name.find("`")
                if tick != -1:
                    type_name = type_name[:tick]
            if add_namespace:
                namespace = names[type_def.namespace_index]
                if namespace:
                    return f"{namespace}.{type_name}"
            return type_name

        metadata = SimpleNamespace(
            type_defs=definitions,
            image_defs=[SimpleNamespace(name_index=0, type_start=0, type_count=len(definitions))],
            field_defs=[
                SimpleNamespace(name_index=15, type_index=4),
                SimpleNamespace(name_index=15, type_index=4),
                SimpleNamespace(name_index=15, type_index=4),
                SimpleNamespace(name_index=15, type_index=4),
                SimpleNamespace(name_index=15, type_index=4),
                SimpleNamespace(name_index=10, type_index=4),
                SimpleNamespace(name_index=11, type_index=6),
                SimpleNamespace(name_index=12, type_index=5),
                SimpleNamespace(name_index=13, type_index=2),
                SimpleNamespace(name_index=14, type_index=3),
                SimpleNamespace(name_index=15, type_index=4),
            ],
            method_defs=[],
            metadata_usage_dic={},
            get_string_from_index=names.__getitem__,
        )
        il2cpp = SimpleNamespace(
            types=types, version=24, method_pointers=[], generic_method_pointers=[],
            invoker_pointers=[], reverse_pinvoke_wrappers=[], unresolved_virtual_call_pointers=[],
            method_definition_method_specs={},
        )
        executor = SimpleNamespace(
            metadata=metadata,
            il2cpp=il2cpp,
            custom_attribute_generators=[],
            get_type_def_name=get_type_def_name,
            get_type_definition_from_il2cpp_type=lambda il2cpp_type: il2cpp_type.definition,
            get_rgctx_definition=lambda *args, **kwargs: None,
        )
        with TemporaryDirectory() as directory:
            StructGenerator(executor).write_script(directory)
            return (Path(directory) / "il2cpp.h").read_text(encoding="utf-8")

    def test_header_keeps_unique_types_and_builtin_string(self):
        header = self.make_header()
        self.assertEqual(header.count("struct System_String_o {"), 1)
        self.assertIn("\tstruct System_String_o* label;\n", header)
        self.assertNotIn("typedef struct", header)
        self.assertIn("struct Demo_Func_1_o {", header)
        self.assertIn("struct Demo_Func_2_o {", header)
        self.assertIn("struct Demo_Func_1_1_o {", header)
        self.assertNotIn("Demo_Func_1_o_7", header)
        self.assertIn("struct Demo_Child_Fields : Demo_Parent_Fields {\n", header)
        self.assertLess(header.index("struct Demo_Parent_o {"), header.index("struct Demo_Child_o {"))
        self.assertLess(header.index("struct Demo_Value_o {"), header.index("struct Demo_Child_o {"))
        self.assertIn("struct Demo_Enum_Fields {\n\tuint8_t value__;\n};\n", header)
        self.assertNotIn("#define", header)
        self.assertNotIn("Demo_Enum_Item", header)

    def test_generated_header_compiles_as_cxx(self):
        # Official il2cpp.h is not ISO C: struct tags are used as type names and
        # class inheritance is a base-clause. IDA/Ghidra accept that dialect, and
        # it is valid C++.
        compiler = shutil.which("g++") or shutil.which("clang++")
        if compiler is None:
            self.skipTest("g++ or clang++ is required")
        header = self.make_header()
        program = (
            "#include <stdint.h>\n"
            + header
            + '\nstatic_assert(sizeof(Demo_Enum_o) == 1, "enum");\n'
        )
        result = subprocess.run(
            [compiler, "-x", "c++", "-std=c++17", "-pedantic-errors", "-fsyntax-only", "-"],
            input=program, text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
