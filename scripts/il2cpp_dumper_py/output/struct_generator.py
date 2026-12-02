"""
Struct generator for IL2CPP headers and scripts.

Generates:
- il2cpp.h: C header file with struct definitions
- script.json: Method/type information for IDA/Ghidra
- stringliteral.json: String literal addresses
"""

from typing import List, Dict, Set, TextIO, TYPE_CHECKING
from pathlib import Path
from graphlib import CycleError, TopologicalSorter
import json

if TYPE_CHECKING:
    from ..executor.il2cpp_executor import Il2CppExecutor

from ..il2cpp.structures import (
    Il2CppTypeDefinition,
    Il2CppMethodDefinition,
)
from ..il2cpp.enums import FieldAttributes, Il2CppTypeEnum, MethodAttributes
from .script_json import ScriptJson, ScriptMethod, ScriptString, ScriptMetadata, ScriptMetadataMethod


C_RESERVED_NAMES = frozenset((
    "auto break case char const continue default do double else enum extern float for goto "
    "if inline int long register restrict return short signed sizeof static struct switch "
    "typedef union unsigned void volatile while _Alignas _Alignof _Atomic _Bool _Complex "
    "_Generic _Imaginary _Noreturn _Static_assert _Thread_local bool true false "
    "INT8_MIN INT16_MIN INT32_MIN INT64_MIN UINT8_MAX UINT16_MAX UINT32_MAX UINT64_MAX"
).split())


# C type mappings for header generation
C_TYPE_MAP = {
    Il2CppTypeEnum.IL2CPP_TYPE_VOID: "void",
    Il2CppTypeEnum.IL2CPP_TYPE_BOOLEAN: "bool",
    Il2CppTypeEnum.IL2CPP_TYPE_CHAR: "uint16_t",
    Il2CppTypeEnum.IL2CPP_TYPE_I1: "int8_t",
    Il2CppTypeEnum.IL2CPP_TYPE_U1: "uint8_t",
    Il2CppTypeEnum.IL2CPP_TYPE_I2: "int16_t",
    Il2CppTypeEnum.IL2CPP_TYPE_U2: "uint16_t",
    Il2CppTypeEnum.IL2CPP_TYPE_I4: "int32_t",
    Il2CppTypeEnum.IL2CPP_TYPE_U4: "uint32_t",
    Il2CppTypeEnum.IL2CPP_TYPE_I8: "int64_t",
    Il2CppTypeEnum.IL2CPP_TYPE_U8: "uint64_t",
    Il2CppTypeEnum.IL2CPP_TYPE_R4: "float",
    Il2CppTypeEnum.IL2CPP_TYPE_R8: "double",
    Il2CppTypeEnum.IL2CPP_TYPE_STRING: "System_String_o*",
    Il2CppTypeEnum.IL2CPP_TYPE_OBJECT: "Il2CppObject*",
    Il2CppTypeEnum.IL2CPP_TYPE_I: "intptr_t",
    Il2CppTypeEnum.IL2CPP_TYPE_U: "uintptr_t",
}


class StructGenerator:
    """
    Generates struct headers and script files for IL2CPP binaries.

    Output files:
    - il2cpp.h: C header with type definitions
    - script.json: Method addresses and signatures
    - stringliteral.json: String literal addresses
    """

    def __init__(self, executor: 'Il2CppExecutor'):
        """
        Initialize the struct generator.

        Args:
            executor: The IL2CPP executor for type resolution
        """
        self.executor = executor
        self.metadata = executor.metadata
        self.il2cpp = executor.il2cpp

        self._type_name_map: Dict[int, str] = {}

    def write_script(self, output_dir: str) -> None:
        """
        Write all script and header files.

        Args:
            output_dir: Output directory path
        """
        output_path = Path(output_dir)

        # Generate script.json
        self._write_script_json(output_path / "script.json")

        # Generate stringliteral.json
        self._write_string_literal_json(output_path / "stringliteral.json")

        # Generate il2cpp.h
        self._write_header(output_path / "il2cpp.h")

    def _write_script_json(self, path: Path) -> None:
        """Generate script.json with method information."""
        script = ScriptJson()
        addresses_set: Set[int] = set()

        # Process each image
        for image_def in self.metadata.image_defs:
            image_name = self.metadata.get_string_from_index(image_def.name_index)
            type_end = image_def.type_start + image_def.type_count

            for type_def_index in range(image_def.type_start, type_end):
                type_def = self.metadata.type_defs[type_def_index]
                type_name = self.executor.get_type_def_name(type_def, True, False)

                # Process methods
                method_end = type_def.method_start + type_def.method_count
                for method_index in range(type_def.method_start, method_end):
                    method_def = self.metadata.method_defs[method_index]

                    # Skip abstract methods
                    if (method_def.flags & MethodAttributes.METHOD_ATTRIBUTE_ABSTRACT) != 0:
                        continue

                    method_pointer = self.il2cpp.get_method_pointer(image_name, method_def)
                    if method_pointer == 0:
                        continue

                    rva = self.il2cpp.get_rva(method_pointer)
                    addresses_set.add(rva)

                    method_name = self.metadata.get_string_from_index(method_def.name_index)
                    signature = self._get_method_signature(method_def, type_def)

                    script.ScriptMethod.append(ScriptMethod(
                        Address=rva,
                        Name=method_name,
                        Signature=signature,
                        TypeSignature=type_name
                    ))

                    # Process generic method instances
                    if method_index in self.il2cpp.method_definition_method_specs:
                        for method_spec in self.il2cpp.method_definition_method_specs[method_index]:
                            spec_ptr = self.il2cpp.method_spec_generic_method_pointers.get(id(method_spec), 0)
                            if spec_ptr == 0:
                                continue

                            spec_rva = self.il2cpp.get_rva(spec_ptr)
                            if spec_rva in addresses_set:
                                continue

                            addresses_set.add(spec_rva)
                            spec_type_name, spec_method_name = self.executor.get_method_spec_name(method_spec, True)

                            script.ScriptMethod.append(ScriptMethod(
                                Address=spec_rva,
                                Name=spec_method_name,
                                Signature=signature,
                                TypeSignature=spec_type_name
                            ))

        # Add metadata usages
        if self.il2cpp.version < 27:
            self._add_metadata_usages(script, addresses_set)

        script.Addresses = sorted(addresses_set)

        # Write to file
        with open(path, 'w', encoding='utf-8') as f:
            f.write(script.to_json())

    def _add_metadata_usages(self, script: ScriptJson, addresses_set: Set[int]) -> None:
        """Add metadata usage information to script."""
        from ..il2cpp.enums import Il2CppMetadataUsage

        if not hasattr(self.metadata, 'metadata_usage_dic'):
            return

        for usage_type, usage_dict in self.metadata.metadata_usage_dic.items():
            for dest_index, source_index in usage_dict.items():
                if dest_index >= len(self.il2cpp.metadata_usages):
                    continue

                address = self.il2cpp.metadata_usages[dest_index]
                if address == 0:
                    continue

                rva = self.il2cpp.get_rva(address)

                try:
                    if usage_type == Il2CppMetadataUsage.kIl2CppMetadataUsageTypeInfo:
                        type_def = self.metadata.type_defs[source_index]
                        name = self.executor.get_type_def_name(type_def, True, True)
                        script.ScriptMetadata.append(ScriptMetadata(Address=rva, Name=f"{name}_TypeInfo"))

                    elif usage_type == Il2CppMetadataUsage.kIl2CppMetadataUsageIl2CppType:
                        il2cpp_type = self.il2cpp.types[source_index]
                        name = self.executor.get_type_name(il2cpp_type, True, False)
                        script.ScriptMetadata.append(ScriptMetadata(Address=rva, Name=f"{name}_Type"))

                    elif usage_type == Il2CppMetadataUsage.kIl2CppMetadataUsageMethodDef:
                        method_def = self.metadata.method_defs[source_index]
                        type_def = self.metadata.type_defs[method_def.declaring_type]
                        type_name = self.executor.get_type_def_name(type_def, True, True)
                        method_name = self.metadata.get_string_from_index(method_def.name_index)
                        script.ScriptMetadataMethod.append(ScriptMetadataMethod(
                            Address=rva,
                            Name=f"{type_name}.{method_name}",
                            MethodAddress=0
                        ))

                    elif usage_type == Il2CppMetadataUsage.kIl2CppMetadataUsageStringLiteral:
                        string_literal = self.metadata.get_string_literal_from_index(source_index)
                        script.ScriptString.append(ScriptString(Address=rva, Value=string_literal))

                except (IndexError, ValueError) as exc:
                    raise ValueError(f"Invalid metadata usage {usage_type}, source index {source_index}: {exc}") from exc

    def _write_string_literal_json(self, path: Path) -> None:
        """Generate stringliteral.json."""
        string_literals = []

        for i in range(len(self.metadata.string_literals)):
            try:
                value = self.metadata.get_string_literal_from_index(i)
                string_literals.append({
                    "index": i,
                    "value": value
                })
            except (IndexError, ValueError) as exc:
                raise ValueError(f"Failed to read string literal {i}: {exc}") from exc

        with open(path, 'w', encoding='utf-8') as f:
            json.dump(string_literals, f, indent=2, ensure_ascii=False)

    def _write_header(self, path: Path) -> None:
        """Generate il2cpp.h, defining by-value dependencies before their users."""
        # Reserve the final C identifiers, including names from the standard headers.
        used_names = set(C_TYPE_MAP.values()) | {
            "Il2CppObject", "Il2CppArray", "System_String_o", "IL2CPP_H", "bool", "true", "false",
        }
        type_defs = self.metadata.type_defs
        self._type_name_map.clear()
        generated = {}
        has_builtin_string = False
        for index, type_def in enumerate(type_defs):
            namespace = self.metadata.get_string_from_index(type_def.namespace_index)
            name = self.metadata.get_string_from_index(type_def.name_index)
            if namespace == "System" and name == "String" and not has_builtin_string:
                self._type_name_map[id(type_def)] = "System_String_o"
                has_builtin_string = True
                continue
            full_name = f"{namespace}_{name}" if namespace else name
            candidate = self._sanitize_name(full_name)
            if not type_def.is_enum:
                candidate += "_o"
            c_name = self._unique_name(candidate, used_names, index)
            self._type_name_map[id(type_def)] = c_name
            generated[c_name] = (index, type_def)

        layouts = {}
        dependencies = {}
        for c_name, (index, type_def) in generated.items():
            if type_def.is_enum:
                dependencies[c_name] = ()
                continue
            layouts[c_name] = self._get_struct_layout(type_def, index)
            dependencies[c_name] = tuple(
                field_type for field_type, _, _ in layouts[c_name] if field_type in generated
            )
        try:
            ordered_names = tuple(TopologicalSorter(dependencies).static_order())
        except CycleError as exc:
            raise ValueError(f"Circular by-value types: {' -> '.join(exc.args[1])}") from exc

        with path.open('w', encoding='utf-8') as f:
            f.write("// Generated by IL2CPP Dumper (Python Port)\n\n")
            f.write("#ifndef IL2CPP_H\n#define IL2CPP_H\n\n")
            f.write("#include <stdint.h>\n#include <stdbool.h>\n\n")
            self._write_base_types(f)
            f.write("// Forward declarations\n")
            for c_name, (_, type_def) in generated.items():
                if not type_def.is_enum:
                    f.write(f"typedef struct {c_name} {c_name};\n")

            f.write("\n// Type definitions\n")
            for c_name in ordered_names:
                index, type_def = generated[c_name]
                if type_def.is_enum:
                    self._write_enum_definition(f, type_def, c_name, used_names)
                    continue
                f.write(f"// TypeDefIndex: {index}\nstruct {c_name} {{\n")
                for field_type, field_name, offset in layouts[c_name]:
                    comment = f" // 0x{offset:X}" if offset is not None else ""
                    f.write(f"    {field_type} {field_name};{comment}\n")
                f.write("};\n\n")
            f.write("#endif // IL2CPP_H\n")

    def _write_base_types(self, f: TextIO) -> None:
        """Write base IL2CPP types."""
        f.write("// Base IL2CPP types\n")
        f.write("typedef struct Il2CppObject {\n")
        f.write("    void* klass;\n")
        f.write("    void* monitor;\n")
        f.write("} Il2CppObject;\n\n")

        f.write("typedef struct System_String_o {\n")
        f.write("    Il2CppObject _base;\n")
        f.write("    int32_t length;\n")
        f.write("    uint16_t chars[1];\n")
        f.write("} System_String_o;\n\n")

        f.write("typedef struct Il2CppArray {\n")
        f.write("    Il2CppObject _base;\n")
        f.write("    void* bounds;\n")
        f.write("    uintptr_t max_length;\n")
        f.write("} Il2CppArray;\n\n")

    def _get_struct_layout(
        self, type_def: Il2CppTypeDefinition, type_def_index: int
    ) -> list[tuple[str, str, int | None]]:
        fields = []
        used_names = set()
        if type_def.parent_index >= 0 and not type_def.is_value_type:
            parent_type = self.il2cpp.types[type_def.parent_index]
            parent_def = self.executor._get_type_definition_from_type(parent_type)
            parent_name = self._type_name_map.get(id(parent_def), "")
            if parent_name in ("", "System_Object_o", "System_ValueType_o", "object_o", "ValueType_o"):
                parent_name = "Il2CppObject"
            fields.append((parent_name, "_base", None))
            used_names.add("_base")

        for i in range(type_def.field_start, type_def.field_start + type_def.field_count):
            field_def = self.metadata.field_defs[i]
            field_type = self.il2cpp.types[field_def.type_index]
            if field_type.attrs & FieldAttributes.FIELD_ATTRIBUTE_STATIC:
                continue

            field_name = self.metadata.get_string_from_index(field_def.name_index)
            field_name = self._unique_name(self._sanitize_name(field_name), used_names, i)
            offset = self.il2cpp.get_field_offset_from_index(
                type_def_index, i - type_def.field_start, i, type_def.is_value_type, False
            )
            fields.append((self._get_c_type_name(field_type), field_name, offset))
        return fields or [("uint8_t", "_placeholder", None)]

    def _write_enum_definition(self, f: TextIO, type_def: Il2CppTypeDefinition, c_name: str, used_names: Set[str]) -> None:
        underlying = "int32_t"
        constants = []
        for i in range(type_def.field_start, type_def.field_start + type_def.field_count):
            field_def = self.metadata.field_defs[i]
            field_type = self.il2cpp.types[field_def.type_index]
            field_name = self.metadata.get_string_from_index(field_def.name_index)
            if field_name == "value__":
                underlying = self._get_c_type_name(field_type)
            if field_type.attrs & FieldAttributes.FIELD_ATTRIBUTE_LITERAL:
                default = self.metadata.get_field_default_value_from_index(i)
                if default and default.data_index != -1:
                    success, value = self.executor.try_get_default_value(default.type_index, default.data_index)
                    if success and isinstance(value, int):
                        name = self._unique_name(f"{c_name}_{self._sanitize_name(field_name)}", used_names, i)
                        constants.append((name, value))

        f.write(f"typedef {underlying} {c_name};\n")
        for name, value in constants:
            # Hexadecimal unsigned literals cover the entire 64-bit enum range.
            literal = hex(value & 0xFFFFFFFFFFFFFFFF)
            f.write(f"#define {name} (({c_name}){literal}ULL)\n")
        f.write("\n")

    @staticmethod
    def _unique_name(name: str, used_names: Set[str], index: int) -> str:
        if name in used_names:
            name = f"{name}_{index}"
        while name in used_names:
            name += "_"
        used_names.add(name)
        return name

    @staticmethod
    def _sanitize_name(name: str) -> str:
        result = "".join(char if char.isascii() and char.isalnum() else "_" for char in name)
        if not result.strip("_") or result[0].isdigit() or result.startswith("__"):
            result = f"il2cpp_{result}"
        if result in C_RESERVED_NAMES:
            result += "_"
        return result

    def _get_c_type_name(self, il2cpp_type) -> str:
        """Get C type name for an IL2CPP type."""
        type_enum = Il2CppTypeEnum(il2cpp_type.type)

        if type_enum in C_TYPE_MAP:
            return C_TYPE_MAP[type_enum]

        if type_enum == Il2CppTypeEnum.IL2CPP_TYPE_SZARRAY:
            return "Il2CppArray*"

        if type_enum == Il2CppTypeEnum.IL2CPP_TYPE_PTR:
            return "void*"

        if type_enum in (Il2CppTypeEnum.IL2CPP_TYPE_CLASS, Il2CppTypeEnum.IL2CPP_TYPE_VALUETYPE):
            type_def = self.executor._get_type_definition_from_type(il2cpp_type)
            c_name = self._type_name_map.get(id(type_def))
            if c_name:
                return c_name if type_def.is_value_type or type_def.is_enum else f"{c_name}*"
            return "void*"
        if type_enum == Il2CppTypeEnum.IL2CPP_TYPE_GENERICINST:
            return "void*"  # Generic instances are complex

        return "void*"

    def _get_method_signature(self, method_def: Il2CppMethodDefinition, type_def: Il2CppTypeDefinition) -> str:
        """Get method signature string."""
        return_type = self.il2cpp.types[method_def.return_type]
        return_type_name = self.executor.get_type_name(return_type, False, False)

        method_name = self.metadata.get_string_from_index(method_def.name_index)

        # Build parameter list
        params = []
        for j in range(method_def.parameter_count):
            param_def = self.metadata.parameter_defs[method_def.parameter_start + j]
            param_type = self.il2cpp.types[param_def.type_index]
            param_type_name = self.executor.get_type_name(param_type, False, False)
            param_name = self.metadata.get_string_from_index(param_def.name_index)
            params.append(f"{param_type_name} {param_name}")

        return f"{return_type_name} {method_name}({', '.join(params)})"
