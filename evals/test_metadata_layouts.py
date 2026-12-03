"""Synthetic metadata layouts for versions AndnixSH added past Perfare v6.7.46."""
import struct
import unittest
from dataclasses import fields, is_dataclass
from typing import get_args, get_origin, get_type_hints

from il2cpp_dumper_py.il2cpp.metadata import Metadata, NotSupportedError, is_supported_metadata_version
from il2cpp_dumper_py.il2cpp.structures import (
    Il2CppCodeGenModule,
    Il2CppCodeRegistration,
    Il2CppGlobalMetadataHeader,
    Il2CppMetadataRegistration,
    Il2CppStringLiteral,
    Il2CppTypeDefinition,
)
from il2cpp_dumper_py.il2cpp.unity_version import unity_version_range
from il2cpp_dumper_py.io.binary_stream import BinaryStream
from il2cpp_dumper_py.io.version_aware import should_read_field
from il2cpp_dumper_py.output.header_constants import HeaderV29, HeaderV35Plus
from il2cpp_dumper_py.output.struct_generator import version_header_for
from il2cpp_dumper_py.search.section_helper import (
    code_registration_modules_backtrack,
    metadata_registration_field_offsets_backtrack,
)

MAGIC = 0xFAB11BAF


def pack_struct(cls, metadata_version, **overrides) -> bytes:
    """Pack a version-aware dataclass the same way BinaryStream.read_class reads it."""
    hints = get_type_hints(cls)
    blob = bytearray()
    for field_info in fields(cls):
        if not should_read_field(field_info, metadata_version):
            continue
        field_type = hints.get(field_info.name, field_info.type)
        origin = get_origin(field_type)
        if origin is not None:
            args = [arg for arg in get_args(field_type) if arg is not type(None)]
            field_type = args[0] if args else field_type
        meta = field_info.metadata or {}
        if is_dataclass(field_type):
            nested = overrides.get(field_info.name) or {}
            blob += pack_struct(field_type, metadata_version, **nested)
            continue
        if field_type is bytes:
            blob += overrides.get(field_info.name, b"\x00" * meta.get("array_length", 0))
            continue
        size = meta.get("binary_size", 4)
        unsigned = meta.get("unsigned", False)
        value = overrides.get(field_info.name, 0)
        fmt = {
            1: "B" if unsigned else "b",
            2: "H" if unsigned else "h",
            4: "I" if unsigned else "i",
            8: "Q" if unsigned else "q",
        }[size]
        blob += struct.pack("<" + fmt, value)
    return bytes(blob)


def build_classic(version, tables) -> bytes:
    # sanity is stored as an unsigned magic but the dataclass field is a signed int.
    sanity = struct.unpack("<i", struct.pack("<I", MAGIC))[0]
    header_len = len(pack_struct(Il2CppGlobalMetadataHeader, version, sanity=sanity, version=version))
    values = {"sanity": sanity, "version": version}
    body = bytearray()
    cursor = header_len
    for offset_name, size_name, blob in tables:
        values[offset_name] = cursor
        values[size_name] = len(blob)
        body += blob
        cursor += len(blob)
    header = pack_struct(Il2CppGlobalMetadataHeader, version, **values)
    if len(header) != header_len:
        raise AssertionError(f"header size changed from {header_len} to {len(header)}")
    return header + bytes(body)


def _idx_size(count: int) -> int:
    if count < 255:
        return 1
    if count < 65535:
        return 2
    return 4


def _pack_index(value: int, size: int) -> bytes:
    if size == 4:
        return struct.pack("<i", value)
    if size == 2:
        return struct.pack("<H", 0xFFFF if value < 0 else value)
    return struct.pack("<B", 0xFF if value < 0 else value)


def section_names(version: int):
    names = [
        "string_literals", "string_literal_data", "strings", "events", "properties",
    ]
    if version >= 111:
        names.append("method_signatures")
    names.append("methods")
    names.extend([
        "parameter_default_values", "field_default_values",
        "field_and_parameter_default_value_data", "field_marshaled_sizes",
        "parameters", "fields", "generic_parameters", "generic_parameter_constraints",
        "generic_containers", "nested_types", "interfaces", "vtable_methods",
        "interface_offsets", "type_definitions",
    ])
    if version >= 104:
        names.append("type_inline_arrays")
    names.extend([
        "images", "assemblies", "field_refs", "referenced_assemblies",
        "attribute_data", "attribute_data_ranges",
        "unresolved_indirect_call_parameter_types",
        "unresolved_indirect_call_parameter_ranges",
        "windows_runtime_type_names", "windows_runtime_strings",
        "exported_type_definitions",
    ])
    if version >= 108:
        names.extend([
            "method_specs_on_generic_type", "generic_method_specs_on_type", "method_specs",
            "generic_method_functions_definitions",
            "generic_method_functions_definitions_with_adjustor",
            "invoker_indices", "rgctx_ranges", "rgctx_values",
            "static_constructor_type_indices",
        ])
    if version >= 110:
        names.extend(["generated_method_type_infos", "generated_method_tokens"])
    return names


def build_v38(version: int, payloads: dict, counts: dict) -> bytes:
    names = section_names(version)
    header_size = 8 + 12 * len(names)
    body = bytearray()
    cursor = header_size
    sections = []
    for name in names:
        blob = payloads.get(name, b"")
        sections.append((cursor, len(blob), counts.get(name, 0)))
        body += blob
        cursor += len(blob)
    header = bytearray(struct.pack("<Ii", MAGIC, version))
    for offset, size, count in sections:
        header += struct.pack("<iii", offset, size, count)
    return bytes(header) + bytes(body)


class SupportedRangeTests(unittest.TestCase):
    def test_documented_range(self):
        for version in (16, 31, 32, 35, 38, 39, 104, 111):
            self.assertTrue(is_supported_metadata_version(version), version)
        for version in (15, 40, 103, 112, 200):
            self.assertFalse(is_supported_metadata_version(version), version)

    def test_rejected_versions_raise(self):
        for version in (15, 40, 112):
            data = struct.pack("<Ii", MAGIC, version)
            with self.assertRaises(NotSupportedError):
                Metadata(data)

    def test_unity_version_map_matches_andnixsh_bounds(self):
        self.assertEqual(unity_version_range(31), "2022.3.33 - 2023.x / 6000.0 - 6000.2")
        self.assertEqual(unity_version_range(35), "6000.3.0a2 - 6000.3.0a4")
        self.assertEqual(unity_version_range(38), "6000.3.0a5 - 6000.3.0a6")
        self.assertEqual(unity_version_range(39), "6000.3.0b1+")
        self.assertEqual(unity_version_range(104), "6000.5.0a1 - 6000.5.0a4")
        self.assertEqual(unity_version_range(106), "6000.5.0f1 - 6000.5.4f1")
        self.assertEqual(unity_version_range(108), "6000.6.0f1+")
        self.assertEqual(unity_version_range(111), "6000.7.0a6+")


class ClassicLayoutTests(unittest.TestCase):
    def test_versions_16_to_31_keep_previous_struct_sizes(self):
        expected = {
            16: (192, 20, 60, 108, 56, 8, 112, 128, 88),
            24: (272, 32, 68, 104, 56, 8, 112, 128, 88),
            24.2: (264, 40, 68, 92, 32, 8, 112, 128, 88),
            27: (256, 40, 64, 88, 32, 8, 120, 128, 144),
            29: (256, 40, 64, 88, 32, 8, 120, 128, 136),
            29.1: (256, 40, 64, 88, 32, 8, 136, 128, 136),
            31: (256, 40, 64, 88, 36, 8, 136, 128, 136),
        }
        from il2cpp_dumper_py.il2cpp.structures import (
            Il2CppAssemblyDefinition,
            Il2CppImageDefinition,
            Il2CppMethodDefinition,
        )
        order = (
            Il2CppGlobalMetadataHeader,
            Il2CppImageDefinition,
            Il2CppAssemblyDefinition,
            Il2CppTypeDefinition,
            Il2CppMethodDefinition,
            Il2CppStringLiteral,
            Il2CppCodeRegistration,
            Il2CppMetadataRegistration,
            Il2CppCodeGenModule,
        )
        for version, sizes in expected.items():
            stream = BinaryStream(b"\x00" * 8)
            stream.version = version
            actual = tuple(stream.size_of(cls) for cls in order)
            self.assertEqual(actual, sizes, version)

    def test_v31_string_literal_still_has_length(self):
        literal = struct.pack("<Ii", 3, 0)
        data = build_classic(31, [
            ("string_literal_offset", "string_literal_size", literal),
            ("string_literal_data_offset", "string_literal_data_size", b"abc"),
        ])
        metadata = Metadata(data)
        self.assertEqual(metadata.version, 31)
        self.assertEqual(metadata.string_literals[0].length, 3)
        self.assertEqual(metadata.get_string_literal_from_index(0), "abc")
        self.assertEqual(metadata.size_of(Il2CppTypeDefinition), 88)

    def test_v32_string_literal_is_null_terminated_and_drops_length(self):
        literal = struct.pack("<i", 0)
        data = build_classic(32, [
            ("string_literal_offset", "string_literal_size", literal),
            ("string_literal_data_offset", "string_literal_data_size", b"abc\x00def"),
        ])
        metadata = Metadata(data)
        self.assertEqual(len(metadata.string_literals), 1)
        self.assertEqual(metadata.string_literals[0].data_index, 0)
        self.assertEqual(metadata.get_string_literal_from_index(0), "abc")
        stream = BinaryStream(b"\x00")
        stream.version = 32
        self.assertEqual(stream.size_of(Il2CppStringLiteral), 4)
        self.assertEqual(stream.size_of(Il2CppTypeDefinition), 84)
        self.assertEqual(stream.size_of(Il2CppCodeRegistration), 16 * 8)

    def test_v35_enum_element_type_and_string_length_come_from_neighbors(self):
        strings = b"Enum\x00\x00value__\x00"
        type_def = pack_struct(
            Il2CppTypeDefinition, 35,
            name_index=0, namespace_index=5, field_start=0, field_count=1, bitfield=0x3,
        )
        from il2cpp_dumper_py.il2cpp.structures import Il2CppFieldDefinition
        field_def = pack_struct(Il2CppFieldDefinition, 35, name_index=6, type_index=42, token=1)
        literals = struct.pack("<ii", 0, 2)
        data = build_classic(35, [
            ("string_literal_offset", "string_literal_size", literals),
            ("string_literal_data_offset", "string_literal_data_size", b"hi"),
            ("string_offset", "string_size", strings),
            ("type_definitions_offset", "type_definitions_size", type_def),
            ("fields_offset", "fields_size", field_def),
        ])
        metadata = Metadata(data)
        self.assertEqual(metadata.get_string_literal_from_index(0), "hi")
        self.assertEqual(metadata.get_string_literal_from_index(1), "")
        self.assertTrue(metadata.type_defs[0].is_enum)
        self.assertEqual(metadata.type_defs[0].element_type_index, 42)
        self.assertEqual(unity_version_range(metadata.version), "6000.3.0a2 - 6000.3.0a4")


class SectionedMetadataTests(unittest.TestCase):
    def _widths(self, version, counts):
        type_def = _idx_size(counts.get("type_definitions", 0))
        generic = _idx_size(counts.get("generic_containers", 0))
        type_index = 4
        parameter = _idx_size(counts.get("parameters", 0)) if version >= 39 else 4
        method = _idx_size(counts.get("methods", 0)) if version >= 105 else 4
        field = _idx_size(counts.get("fields", 0)) if version >= 106 else 4
        return {
            "type_def": type_def,
            "generic": generic,
            "type": type_index,
            "parameter": parameter,
            "method": method,
            "field": field,
        }

    def _type_blob(self, version, widths, **kw):
        blob = struct.pack("<II", kw.get("name", 0), kw.get("namespace", 0))
        blob += _pack_index(kw.get("byval", 0), widths["type"])
        blob += _pack_index(kw.get("declaring", -1), widths["type"])
        blob += _pack_index(kw.get("parent", -1), widths["type"])
        blob += _pack_index(kw.get("generic", -1), widths["generic"])
        blob += struct.pack("<I", kw.get("flags", 0))
        for key, width_name in (
            ("field_start", "field"),
            ("method_start", "method"),
        ):
            blob += _pack_index(kw.get(key, 0), widths[width_name] if width_name != "method" or version >= 105 else 4)
        # event, property, nested, interfaces stay 4 bytes until v104, and this helper
        # only builds fixtures with zero of those, so the width stays 4 below v104.
        event_w = _idx_size(0) if version >= 104 else 4
        blob += _pack_index(kw.get("event_start", 0), event_w)
        blob += _pack_index(kw.get("property_start", 0), event_w)
        blob += _pack_index(kw.get("nested_start", 0), event_w)
        blob += _pack_index(0, event_w)
        blob += struct.pack("<i", 0)
        blob += _pack_index(0, event_w)
        blob += struct.pack(
            "<HHHHHHHHI",
            kw.get("method_count", 0), kw.get("property_count", 0),
            kw.get("field_count", 0), 0, 0, 0, 0, 0, kw.get("bitfield", 0),
        )
        if version < 110:
            blob += struct.pack("<I", kw.get("token", 0))
        return blob

    def _method_blob(self, version, widths, **kw):
        if version >= 111:
            blob = struct.pack("<I", kw["name"])
            blob += _pack_index(kw.get("declaring", 0), widths["type_def"])
            blob += _pack_index(kw.get("parameter_start", 0), widths["parameter"])
            blob += _pack_index(kw.get("generic", -1), widths["generic"])
            blob += struct.pack("<HHHi", kw.get("flags", 0), 0, 0, kw.get("signature", 0))
            return blob
        blob = struct.pack("<I", kw["name"])
        blob += _pack_index(kw.get("declaring", 0), widths["type_def"])
        blob += _pack_index(kw.get("return_type", 0), widths["type"])
        blob += struct.pack("<i", 0)
        blob += _pack_index(kw.get("parameter_start", 0), widths["parameter"])
        blob += _pack_index(kw.get("generic", -1), widths["generic"])
        if version < 110:
            blob += struct.pack("<I", kw.get("token", 0))
        blob += struct.pack("<HHHH", 0, 0, 0, kw.get("parameter_count", 0))
        return blob

    def _image_blob(self, version, widths, name_index, type_count, method_start=0):
        blob = struct.pack("<Ii", name_index, 0)
        blob += _pack_index(0, widths["type_def"])
        blob += struct.pack("<I", type_count)
        blob += _pack_index(0, widths["type_def"])
        blob += struct.pack("<I", 0)
        blob += _pack_index(-1, widths["method"])
        blob += struct.pack("<IiI", 1, 0, 0)
        if version >= 108:
            blob += struct.pack("<iii", 0, 0, 0)
            blob += _pack_index(0, widths["type_def"])
            blob += struct.pack("<i", 0)
        if version >= 110:
            blob += struct.pack("<iii", 0, 0, 0)
            blob += _pack_index(method_start, widths["method"])
        return blob

    def test_v38_reads_section_header_and_variable_type_index(self):
        strings = b"Assembly\x00Klass\x00\x00DoIt\x00"
        counts = {"type_definitions": 1, "methods": 1, "images": 1, "assemblies": 1, "string_literals": 2}
        widths = self._widths(38, counts)
        type_blob = self._type_blob(38, widths, name=9, namespace=15, method_count=1, token=7)
        method_blob = self._method_blob(38, widths, name=16, token=0x06000001)
        image_blob = self._image_blob(38, widths, 0, 1)
        from il2cpp_dumper_py.il2cpp.structures import Il2CppAssemblyDefinition
        assembly_blob = pack_struct(Il2CppAssemblyDefinition, 38, image_index=3, token=9, module_token=11)
        self.assertEqual(len(assembly_blob), 68)
        payloads = {
            "strings": strings,
            "string_literals": struct.pack("<ii", 0, 2),
            "string_literal_data": b"hi",
            "type_definitions": type_blob,
            "methods": method_blob,
            "images": image_blob,
            "assemblies": assembly_blob,
        }
        metadata = Metadata(build_v38(38, payloads, counts))
        self.assertEqual(metadata.version, 38)
        self.assertEqual(metadata.get_string_from_index(0), "Assembly")
        self.assertEqual(metadata.type_defs[0].name_index, 9)
        self.assertEqual(metadata.get_string_from_index(metadata.type_defs[0].name_index), "Klass")
        self.assertEqual(metadata.method_defs[0].name_index, 16)
        self.assertEqual(metadata.get_string_from_index(16), "DoIt")
        self.assertEqual(metadata.method_defs[0].token, 0x06000001)
        self.assertEqual(metadata.image_defs[0].type_count, 1)
        self.assertEqual(metadata.assembly_defs[0].image_index, 3)
        self.assertEqual(metadata.assembly_defs[0].module_token, 11)
        self.assertEqual(metadata.get_string_literal_from_index(0), "hi")
        self.assertEqual(metadata.header.type_definitions_offset, metadata.header.v38_sections["type_definitions"].offset)
        self.assertEqual(metadata.size_of(Il2CppTypeDefinition), len(type_blob))

    def test_v104_keeps_images_after_the_inline_array_section(self):
        counts = {"images": 1, "type_definitions": 0}
        widths = self._widths(104, counts)
        image_blob = self._image_blob(104, widths, 0, 0)
        payloads = {"strings": b"Game\x00", "images": image_blob}
        metadata = Metadata(build_v38(104, payloads, counts))
        self.assertEqual(metadata.get_string_from_index(0), "Game")
        self.assertEqual(metadata.image_defs[0].name_index, 0)
        self.assertIn("type_inline_arrays", metadata.header.v38_sections)

    def test_v106_generic_container_is_compact(self):
        # owner int32, argc uint16, is_method byte, generic-parameter index byte.
        container = struct.pack("<IHBB", 5, 2, 1, 0)
        counts = {"generic_containers": 1}
        metadata = Metadata(build_v38(106, {"generic_containers": container}, counts))
        self.assertEqual(len(metadata.generic_containers), 1)
        parsed = metadata.generic_containers[0]
        self.assertEqual(parsed.owner_index, 5)
        self.assertEqual(parsed.type_argc, 2)
        self.assertEqual(parsed.is_method, 1)
        self.assertEqual(parsed.generic_parameter_start, 0)

    def test_v108_rgctx_and_method_spec_live_in_metadata(self):
        # method index width is 1 (zero methods). Spec element is 1 + 4.
        spec = struct.pack("<BI", 3, 9)
        rgctx = struct.pack("<BI", 2, 15)
        counts = {
            "method_specs_on_generic_type": 1,
            "rgctx_values": 1,
        }
        metadata = Metadata(build_v38(108, {
            "method_specs_on_generic_type": spec,
            "rgctx_values": rgctx,
        }, counts))
        self.assertEqual(metadata.method_specs_on_generic_type[0].method_definition_index, 3)
        self.assertEqual(metadata.method_specs_on_generic_type[0].class_index_index, 9)
        resolved = metadata.get_method_spec(0)
        self.assertEqual(resolved.class_index_index, 9)
        self.assertEqual(resolved.method_index_index, -1)
        self.assertEqual(metadata.rgctx_entries[0].type, 2)
        self.assertEqual(metadata.rgctx_entries[0].data.rgctx_data_dummy, 15)

    def test_v110_computes_tokens_that_are_no_longer_stored(self):
        counts = {"type_definitions": 1, "methods": 1, "images": 1}
        widths = self._widths(110, counts)
        type_blob = self._type_blob(110, widths, name=0, namespace=0, method_count=1)
        method_blob = self._method_blob(110, widths, name=0)
        image_blob = self._image_blob(110, widths, 0, 1, method_start=0)
        metadata = Metadata(build_v38(110, {
            "strings": b"T\x00M\x00",
            "type_definitions": type_blob,
            "methods": method_blob,
            "images": image_blob,
        }, counts))
        self.assertEqual(metadata.type_defs[0].token, 0x02000001)
        self.assertEqual(metadata.method_defs[0].token, 0x06000001)
        from il2cpp_dumper_py.il2cpp.structures import Il2CppMethodDefinition
        self.assertEqual(len(method_blob), metadata.size_of(Il2CppMethodDefinition))

    def test_v111_signature_blob_fills_return_and_parameter_types(self):
        counts = {"type_definitions": 1, "methods": 1, "parameters": 1, "images": 1}
        widths = self._widths(111, counts)
        signature = struct.pack("<iB i", 7, 1, 8)
        type_blob = self._type_blob(111, widths, name=0, method_count=1)
        method_blob = self._method_blob(111, widths, name=0, signature=0, parameter_start=0)
        parameter_blob = struct.pack("<I", 0)
        image_blob = self._image_blob(111, widths, 0, 1)
        metadata = Metadata(build_v38(111, {
            "strings": b"T\x00",
            "method_signatures": signature,
            "methods": method_blob,
            "parameters": parameter_blob,
            "type_definitions": type_blob,
            "images": image_blob,
        }, counts))
        self.assertEqual(metadata.method_defs[0].return_type, 7)
        self.assertEqual(metadata.method_defs[0].parameter_count, 1)
        self.assertEqual(metadata.parameter_defs[0].type_index, 8)
        self.assertIn("method_signatures", metadata.header.v38_sections)


class AssemblyLayoutTests(unittest.TestCase):
    """v38+ assembly records are 68 bytes, with moduleToken before the refs.

    AndnixSH writes moduleToken after the assembly name (72 bytes). A Unity
    6000.3 v39 sample uses the 68-byte order below.
    """

    @staticmethod
    def _aname(name_index: int) -> bytes:
        return struct.pack("<IIIIIIIIII", name_index, 0, 0, 0, 0, 0, 1, 0, 0, 0) + b"\x00" * 8

    def test_v39_stride_is_68_and_second_assembly_keeps_its_name(self):
        # imageIndex, token, moduleToken, referencedAssemblyStart, referencedAssemblyCount, aname
        first = struct.pack("<iIIii", 0, 1, 0x11, 0, 1) + self._aname(0)
        second = struct.pack("<iIIii", 1, 2, 0x22, 5, 3) + self._aname(6)
        self.assertEqual(len(first), 68)
        self.assertEqual(len(second), 68)
        strings = b"First\x00Second\x00"
        metadata = Metadata(build_v38(39, {
            "strings": strings,
            "assemblies": first + second,
        }, {"assemblies": 2}))
        from il2cpp_dumper_py.il2cpp.structures import Il2CppAssemblyDefinition
        self.assertEqual(metadata.size_of(Il2CppAssemblyDefinition), 68)
        one, two = metadata.assembly_defs
        self.assertEqual(metadata.get_string_from_index(one.aname.name_index), "First")
        self.assertEqual(one.module_token, 0x11)
        self.assertEqual(one.referenced_assembly_start, 0)
        self.assertEqual(one.referenced_assembly_count, 1)
        self.assertEqual(metadata.get_string_from_index(two.aname.name_index), "Second")
        self.assertEqual(two.image_index, 1)
        self.assertEqual(two.token, 2)
        self.assertEqual(two.module_token, 0x22)
        self.assertEqual(two.referenced_assembly_start, 5)
        self.assertEqual(two.referenced_assembly_count, 3)
        self.assertEqual(two.aname.major, 1)

    def test_v31_and_v37_assembly_layouts_are_unchanged(self):
        from il2cpp_dumper_py.il2cpp.structures import Il2CppAssemblyDefinition
        stream = BinaryStream(b"\x00" * 8)
        stream.version = 31
        self.assertEqual(stream.size_of(Il2CppAssemblyDefinition), 64)
        stream.version = 37
        self.assertEqual(stream.size_of(Il2CppAssemblyDefinition), 68)
        # v37: image, token, unused, ref start, ref count, name. No moduleToken.
        blob = struct.pack("<iiiii", 4, 8, 0x55, 2, 7) + AssemblyLayoutTests._aname(0)
        self.assertEqual(len(blob), 68)
        data = build_classic(37, [
            ("string_offset", "string_size", b"Kept\x00"),
            ("assemblies_offset", "assemblies_size", blob),
        ])
        metadata = Metadata(data)
        assembly = metadata.assembly_defs[0]
        self.assertEqual(assembly.image_index, 4)
        self.assertEqual(assembly.token, 8)
        self.assertEqual(assembly.unused_custom_attribute_index, 0x55)
        self.assertEqual(assembly.module_token, 0)
        self.assertEqual(assembly.referenced_assembly_start, 2)
        self.assertEqual(assembly.referenced_assembly_count, 7)
        self.assertEqual(metadata.get_string_from_index(assembly.aname.name_index), "Kept")


class EnumBaseTypeTests(unittest.TestCase):
    def _generate(self, version, enum_parent):
        from types import SimpleNamespace
        from il2cpp_dumper_py.il2cpp.enums import Il2CppTypeEnum
        from il2cpp_dumper_py.output.dummy.generator import DummyAssemblyGenerator

        names = ["Game.dll", "Game", "System", "Enum", "AttributeTargets"]

        def typedef(name_index, namespace_index, is_enum, parent_index):
            return SimpleNamespace(
                name_index=name_index, namespace_index=namespace_index, flags=0x00000101,
                declaring_type_index=-1, generic_container_index=-1, parent_index=parent_index,
                is_enum=is_enum, interfaces_count=0, nested_type_count=0, field_count=0,
                method_count=0, property_count=0, event_count=0, field_start=0,
                method_start=0, property_start=0, event_start=0,
                custom_attribute_index=-1, token=0,
            )

        # type 0's runtime parent is types[0] (the enum's parent). System.Enum
        # itself extends the object type at types[1].
        system_enum = typedef(3, 2, False, 1)
        attribute_targets = typedef(4, 2, True, 0)
        image = SimpleNamespace(name_index=0, assembly_index=0, type_start=0, type_count=2)
        aname = SimpleNamespace(name_index=1, major=1, minor=0, build=0, revision=0)
        metadata = SimpleNamespace(
            type_defs=[system_enum, attribute_targets],
            image_defs=[image],
            assembly_defs=[SimpleNamespace(aname=aname)],
            get_string_from_index=names.__getitem__,
            get_custom_attribute_index=lambda *args: -1,
            version=version,
        )
        object_type = SimpleNamespace(type=int(Il2CppTypeEnum.IL2CPP_TYPE_OBJECT), byref=0)
        enum_parent.definition = system_enum
        il2cpp = SimpleNamespace(version=version, types=[enum_parent, object_type])
        executor = SimpleNamespace(
            metadata=metadata,
            il2cpp=il2cpp,
            get_type_definition_from_il2cpp_type=lambda il2cpp_type: il2cpp_type.definition,
        )
        generator = DummyAssemblyGenerator(executor, add_token=False)
        return (
            generator.type_definition_dic[id(attribute_targets)],
            generator.type_definition_dic[id(system_enum)],
        )

    def test_v39_enum_extends_system_enum_not_the_primitive_parent(self):
        from types import SimpleNamespace
        from il2cpp_dumper_py.il2cpp.enums import Il2CppTypeEnum
        parent = SimpleNamespace(type=int(Il2CppTypeEnum.IL2CPP_TYPE_I4), byref=0)
        enum_td, system_enum_td = self._generate(39, parent)
        self.assertTrue(enum_td.is_enum)
        self.assertEqual(enum_td.base_type.namespace, "System")
        self.assertEqual(enum_td.base_type.name, "Enum")
        self.assertIsNot(enum_td.base_type, system_enum_td)
        self.assertEqual(system_enum_td.base_type.name, "Object")

    def test_v31_enum_still_uses_its_metadata_parent(self):
        from types import SimpleNamespace
        from il2cpp_dumper_py.il2cpp.enums import Il2CppTypeEnum
        parent = SimpleNamespace(type=int(Il2CppTypeEnum.IL2CPP_TYPE_CLASS), byref=0)
        enum_td, system_enum_td = self._generate(31, parent)
        self.assertIs(enum_td.base_type, system_enum_td)


class RegistrationAndHeaderTests(unittest.TestCase):
    def test_registration_backtrack_preserves_16_to_31(self):
        self.assertEqual(code_registration_modules_backtrack(27), 13)
        self.assertEqual(code_registration_modules_backtrack(29), 14)
        self.assertEqual(code_registration_modules_backtrack(29.1), 16)
        self.assertEqual(code_registration_modules_backtrack(31), 16)
        self.assertEqual(code_registration_modules_backtrack(32), 15)
        self.assertEqual(code_registration_modules_backtrack(35), 16)
        self.assertEqual(code_registration_modules_backtrack(111), 16)
        self.assertEqual(metadata_registration_field_offsets_backtrack(31), 10)
        self.assertEqual(metadata_registration_field_offsets_backtrack(107), 10)
        self.assertEqual(metadata_registration_field_offsets_backtrack(108), 6)

    def test_metadata_registration_drops_specs_at_v108(self):
        stream = BinaryStream(b"\x00" * 8)
        stream.version = 106
        self.assertEqual(stream.size_of(Il2CppMetadataRegistration), 128)
        stream.version = 106.1
        self.assertEqual(stream.size_of(Il2CppMetadataRegistration), 144)
        stream.version = 108
        self.assertEqual(stream.size_of(Il2CppMetadataRegistration), 112)
        stream.version = 31
        self.assertEqual(stream.size_of(Il2CppCodeGenModule), 136)
        stream.version = 108
        self.assertEqual(stream.size_of(Il2CppCodeGenModule), 88)

    def test_header_template_switches_at_v35(self):
        self.assertIs(version_header_for(31), HeaderV29)
        self.assertIs(version_header_for(33), HeaderV29)
        self.assertIsNone(version_header_for(32))
        self.assertIsNone(version_header_for(34))
        self.assertIs(version_header_for(35), HeaderV35Plus)
        self.assertIs(version_header_for(111), HeaderV35Plus)
        self.assertIn("cctor_finished_or_no_cctor", HeaderV35Plus)
        self.assertIn("VirtualInvokeData vtable[32];", HeaderV35Plus)
        self.assertIn("vtable[255]", HeaderV29)


if __name__ == "__main__":
    unittest.main()
