"""
Struct / script / header generator.

Port of official Il2CppDumper Outputs/StructGenerator.cs (v6.7.46 / 8a521b9).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, TYPE_CHECKING

from ..il2cpp.enums import (
    FieldAttributes,
    Il2CppMetadataUsage,
    Il2CppRGCTXDataType,
    Il2CppTypeEnum,
    MethodAttributes,
)
from ..il2cpp.structures import (
    Il2CppArrayType,
    Il2CppGenericClass,
    Il2CppGenericContext,
    Il2CppGenericInst,
    Il2CppMethodDefinition,
    Il2CppType,
    Il2CppTypeDefinition,
)
from ..formats.pe import PE
from .header_constants import (
    GenericHeader,
    HeaderV22,
    HeaderV240,
    HeaderV241,
    HeaderV242,
    HeaderV27,
    HeaderV29,
    HeaderV35Plus,
)
def version_header_for(version: float):
    """Il2CppClass / MethodInfo prelude for one metadata version.

    v35 and newer use AndnixSH HeaderV35Plus. v33 keeps HeaderV29, matching
    AndnixSH StructGenerator. Versions 32 and 34 have no template there.
    """
    if version >= 35:
        return HeaderV35Plus
    if version == 22:
        return HeaderV22
    if version in (23, 24):
        return HeaderV240
    if version == 24.1:
        return HeaderV241
    if version in (24.2, 24.3, 24.4, 24.5):
        return HeaderV242
    if version in (27, 27.1, 27.2):
        return HeaderV27
    if version in (29, 29.1, 31, 33):
        return HeaderV29
    return None


from .script_json import (
    ScriptJson,
    ScriptMetadata,
    ScriptMetadataMethod,
    ScriptMethod,
    ScriptString,
    save_string_literal_json,
)

if TYPE_CHECKING:
    from ..executor.il2cpp_executor import Il2CppExecutor


KEYWORDS = {
    "klass", "monitor", "register", "_cs", "auto", "friend", "template", "flat",
    "default", "_ds", "interrupt", "unsigned", "signed", "asm", "if", "case",
    "break", "continue", "do", "new", "_", "short", "union", "class", "namespace",
}
SPECIAL_KEYWORDS = {"inline", "near", "far"}

_TYPE_SIG = {
    Il2CppTypeEnum.IL2CPP_TYPE_VOID: "v",
    Il2CppTypeEnum.IL2CPP_TYPE_BOOLEAN: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_CHAR: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_I1: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_U1: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_I2: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_U2: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_I4: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_U4: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_I8: "j",
    Il2CppTypeEnum.IL2CPP_TYPE_U8: "j",
    Il2CppTypeEnum.IL2CPP_TYPE_R4: "f",
    Il2CppTypeEnum.IL2CPP_TYPE_R8: "d",
    Il2CppTypeEnum.IL2CPP_TYPE_STRING: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_PTR: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_VALUETYPE: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_CLASS: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_VAR: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_ARRAY: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_GENERICINST: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_TYPEDBYREF: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_I: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_U: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_OBJECT: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_SZARRAY: "i",
    Il2CppTypeEnum.IL2CPP_TYPE_MVAR: "i",
}


@dataclass
class StructFieldInfo:
    FieldTypeName: str = ""
    FieldName: str = ""
    IsValueType: bool = False
    IsCustomType: bool = False


@dataclass
class StructVTableMethodInfo:
    MethodName: str = ""


@dataclass
class StructRGCTXInfo:
    Type: int = 0
    TypeName: str = ""
    ClassName: str = ""
    MethodName: str = ""


@dataclass
class StructInfo:
    TypeName: str = ""
    IsValueType: bool = False
    Parent: Optional[str] = None
    Fields: List[StructFieldInfo] = field(default_factory=list)
    StaticFields: List[StructFieldInfo] = field(default_factory=list)
    VTableMethod: List[Optional[StructVTableMethodInfo]] = field(default_factory=list)
    RGCTXs: List[StructRGCTXInfo] = field(default_factory=list)


class StructGenerator:
    def __init__(self, executor: "Il2CppExecutor"):
        self.executor = executor
        self.metadata = executor.metadata
        self.il2cpp = executor.il2cpp
        self._type_def_image_names: Dict[int, str] = {}
        self._struct_name_hash: Set[str] = set()
        self._struct_info_list: List[StructInfo] = []
        self._struct_info_with_name: Dict[str, StructInfo] = {}
        self._struct_cache: Set[int] = set()
        self._struct_name_dic: Dict[int, str] = {}
        self._generic_class_struct_name: Dict[int, str] = {}
        self._name_generic_class: Dict[str, Il2CppType] = {}
        self._generic_class_list: List[int] = []
        self._array_class_header: List[str] = []
        self._method_info_header: List[str] = []
        self._method_info_cache: Set[int] = set()

    def write_script(self, output_dir: str) -> None:
        json = ScriptJson()
        metadata = self.metadata
        il2cpp = self.il2cpp
        executor = self.executor

        for image_def in metadata.image_defs:
            image_name = metadata.get_string_from_index(image_def.name_index)
            type_end = image_def.type_start + image_def.type_count
            for type_index in range(image_def.type_start, type_end):
                type_def = metadata.type_defs[type_index]
                self._type_def_image_names[id(type_def)] = image_name
                self._create_struct_name_dic(type_def)

        for il2cpp_type in il2cpp.types:
            if il2cpp_type.type != Il2CppTypeEnum.IL2CPP_TYPE_GENERICINST:
                continue
            generic_class = il2cpp.map_vatr_class(Il2CppGenericClass, il2cpp_type.generic_class)
            type_def = executor.get_generic_class_type_definition(generic_class)
            if type_def is None:
                continue
            type_base_name = self._struct_name_dic[id(type_def)]
            type_to_replace_name = fix_name(executor.get_type_def_name(type_def, True, True))
            type_replace_name = fix_name(executor.get_type_name(il2cpp_type, True, False))
            type_struct_name = type_base_name.replace(type_to_replace_name, type_replace_name)
            self._name_generic_class[type_struct_name] = il2cpp_type
            self._generic_class_struct_name[il2cpp_type.generic_class] = type_struct_name

        for image_def in metadata.image_defs:
            image_name = metadata.get_string_from_index(image_def.name_index)
            type_end = image_def.type_start + image_def.type_count
            for type_index in range(image_def.type_start, type_end):
                type_def = metadata.type_defs[type_index]
                self._add_struct(type_def)
                type_name = executor.get_type_def_name(type_def, True, True)
                for local_index in range(type_def.method_count):
                    i = metadata.method_definition_index(type_def, local_index, type_index)
                    method_def = metadata.method_defs[i]
                    method_name = metadata.get_string_from_index(method_def.name_index)
                    method_pointer = il2cpp.get_method_pointer(image_name, method_def)
                    if method_pointer > 0:
                        method_type_signature: List[int] = []
                        script_method = ScriptMethod()
                        json.ScriptMethod.append(script_method)
                        script_method.Address = il2cpp.get_rva(method_pointer)
                        method_full_name = type_name + "$$" + method_name
                        script_method.Name = method_full_name

                        method_return_type = il2cpp.types[method_def.return_type]
                        return_type = self._parse_type(method_return_type)
                        if method_return_type.byref == 1:
                            return_type += "*"
                        method_type_signature.append(
                            Il2CppTypeEnum.IL2CPP_TYPE_PTR if method_return_type.byref == 1 else method_return_type.type
                        )
                        signature = f"{return_type} {fix_name(method_full_name)} ("
                        parameter_strs: List[str] = []
                        if (method_def.flags & MethodAttributes.METHOD_ATTRIBUTE_STATIC) == 0:
                            this_type = self._parse_type(il2cpp.types[type_def.byval_type_index])
                            method_type_signature.append(il2cpp.types[type_def.byval_type_index].type)
                            parameter_strs.append(f"{this_type} __this")
                        elif il2cpp.version <= 24:
                            method_type_signature.append(Il2CppTypeEnum.IL2CPP_TYPE_PTR)
                            parameter_strs.append("Il2CppObject* __this")
                        for j in range(method_def.parameter_count):
                            parameter_def = metadata.parameter_defs[method_def.parameter_start + j]
                            parameter_name = metadata.get_string_from_index(parameter_def.name_index)
                            parameter_type = il2cpp.types[parameter_def.type_index]
                            parameter_c_type = self._parse_type(parameter_type)
                            if parameter_type.byref == 1:
                                parameter_c_type += "*"
                            method_type_signature.append(
                                Il2CppTypeEnum.IL2CPP_TYPE_PTR if parameter_type.byref == 1 else parameter_type.type
                            )
                            parameter_strs.append(f"{parameter_c_type} {fix_name(parameter_name)}")
                        method_type_signature.append(Il2CppTypeEnum.IL2CPP_TYPE_PTR)
                        parameter_strs.append("const MethodInfo* method")
                        signature += ", ".join(parameter_strs)
                        signature += ");"
                        script_method.Signature = signature
                        script_method.TypeSignature = get_method_type_signature(method_type_signature)

                    if i in il2cpp.method_definition_method_specs:
                        for method_spec in il2cpp.method_definition_method_specs[i]:
                            generic_method_pointer = il2cpp.method_spec_generic_method_pointers.get(id(method_spec), 0)
                            if generic_method_pointer > 0:
                                method_type_signature = []
                                script_method = ScriptMethod()
                                json.ScriptMethod.append(script_method)
                                script_method.Address = il2cpp.get_rva(generic_method_pointer)
                                method_info_name = f"MethodInfo_{script_method.Address:X}"
                                struct_type_name = self._struct_name_dic[id(type_def)]
                                rgctxs = self._generate_rgctx(image_name, method_def)
                                if generic_method_pointer not in self._method_info_cache:
                                    self._method_info_cache.add(generic_method_pointer)
                                    self._generate_method_info(method_info_name, struct_type_name, rgctxs)
                                method_spec_type_name, method_spec_method_name = executor.get_method_spec_name(method_spec, True)
                                method_full_name = method_spec_type_name + "$$" + method_spec_method_name
                                script_method.Name = method_full_name

                                generic_context = executor.get_method_spec_generic_context(method_spec)
                                method_return_type = il2cpp.types[method_def.return_type]
                                return_type = self._parse_type(method_return_type, generic_context)
                                if method_return_type.byref == 1:
                                    return_type += "*"
                                method_type_signature.append(
                                    Il2CppTypeEnum.IL2CPP_TYPE_PTR if method_return_type.byref == 1 else method_return_type.type
                                )
                                signature = f"{return_type} {fix_name(method_full_name)} ("
                                parameter_strs = []
                                if (method_def.flags & MethodAttributes.METHOD_ATTRIBUTE_STATIC) == 0:
                                    if method_spec.class_index_index != -1:
                                        type_base_name = self._struct_name_dic[id(type_def)]
                                        type_to_replace_name = fix_name(type_name)
                                        type_replace_name = fix_name(method_spec_type_name)
                                        type_struct_name = type_base_name.replace(type_to_replace_name, type_replace_name)
                                        il2cpp_type = self._name_generic_class.get(type_struct_name)
                                        if il2cpp_type is not None:
                                            this_type = self._parse_type(il2cpp_type)
                                            method_type_signature.append(il2cpp_type.type)
                                        else:
                                            this_type = self._parse_type(il2cpp.types[type_def.byval_type_index])
                                            method_type_signature.append(il2cpp.types[type_def.byval_type_index].type)
                                    else:
                                        this_type = self._parse_type(il2cpp.types[type_def.byval_type_index])
                                        method_type_signature.append(il2cpp.types[type_def.byval_type_index].type)
                                    parameter_strs.append(f"{this_type} __this")
                                elif il2cpp.version <= 24:
                                    method_type_signature.append(Il2CppTypeEnum.IL2CPP_TYPE_PTR)
                                    parameter_strs.append("Il2CppObject* __this")
                                for j in range(method_def.parameter_count):
                                    parameter_def = metadata.parameter_defs[method_def.parameter_start + j]
                                    parameter_name = metadata.get_string_from_index(parameter_def.name_index)
                                    parameter_type = il2cpp.types[parameter_def.type_index]
                                    parameter_c_type = self._parse_type(parameter_type, generic_context)
                                    if parameter_type.byref == 1:
                                        parameter_c_type += "*"
                                    method_type_signature.append(
                                        Il2CppTypeEnum.IL2CPP_TYPE_PTR if parameter_type.byref == 1 else parameter_type.type
                                    )
                                    parameter_strs.append(f"{parameter_c_type} {fix_name(parameter_name)}")
                                method_type_signature.append(Il2CppTypeEnum.IL2CPP_TYPE_PTR)
                                parameter_strs.append(f"const {method_info_name}* method")
                                signature += ", ".join(parameter_strs)
                                signature += ");"
                                script_method.Signature = signature
                                script_method.TypeSignature = get_method_type_signature(method_type_signature)

        if il2cpp.version >= 24.2:
            ordered_pointers: List[int] = []
            for ptrs in il2cpp.code_gen_module_method_pointers.values():
                ordered_pointers.extend(ptrs)
        else:
            ordered_pointers = list(il2cpp.method_pointers)
        ordered_pointers.extend(il2cpp.generic_method_pointers)
        ordered_pointers.extend(il2cpp.invoker_pointers)
        if il2cpp.version < 29:
            ordered_pointers.extend(executor.custom_attribute_generators)
        if il2cpp.version >= 22:
            if il2cpp.reverse_pinvoke_wrappers:
                ordered_pointers.extend(il2cpp.reverse_pinvoke_wrappers)
            if il2cpp.unresolved_virtual_call_pointers:
                ordered_pointers.extend(il2cpp.unresolved_virtual_call_pointers)
        # Distinct + sort like official LINQ Distinct().OrderBy(x => x), then Remove(0)
        seen = set()
        unique = []
        for ptr in ordered_pointers:
            if ptr not in seen:
                seen.add(ptr)
                unique.append(ptr)
        unique.sort()
        if 0 in unique:
            unique.remove(0)
        json.Addresses = [il2cpp.get_rva(ptr) for ptr in unique]

        if il2cpp.version >= 27:
            self._scan_metadata_usages_v27(json)
        elif 16 < il2cpp.version < 27:
            usage_dic = metadata.metadata_usage_dic
            for dest, index in usage_dic.get(Il2CppMetadataUsage.kIl2CppMetadataUsageTypeInfo, {}).items():
                self._add_metadata_usage_type_info(json, index, il2cpp.metadata_usages[dest])
            for dest, index in usage_dic.get(Il2CppMetadataUsage.kIl2CppMetadataUsageIl2CppType, {}).items():
                self._add_metadata_usage_il2cpp_type(json, index, il2cpp.metadata_usages[dest])
            for dest, index in usage_dic.get(Il2CppMetadataUsage.kIl2CppMetadataUsageMethodDef, {}).items():
                self._add_metadata_usage_method_def(json, index, il2cpp.metadata_usages[dest])
            for dest, index in usage_dic.get(Il2CppMetadataUsage.kIl2CppMetadataUsageFieldInfo, {}).items():
                self._add_metadata_usage_field_info(json, index, il2cpp.metadata_usages[dest])
            for dest, index in usage_dic.get(Il2CppMetadataUsage.kIl2CppMetadataUsageStringLiteral, {}).items():
                self._add_metadata_usage_string_literal(json, index, il2cpp.metadata_usages[dest])
            for dest, index in usage_dic.get(Il2CppMetadataUsage.kIl2CppMetadataUsageMethodRef, {}).items():
                self._add_metadata_usage_method_ref(json, index, il2cpp.metadata_usages[dest])

        output_path = Path(output_dir)
        save_string_literal_json(json, str(output_path / "stringliteral.json"))
        json.save(str(output_path / "script.json"))

        for pointer in self._generic_class_list:
            self._add_generic_class_struct(pointer)
        header_struct: List[str] = []
        for info in self._struct_info_list:
            self._struct_info_with_name[info.TypeName + "_o"] = info
        for info in self._struct_info_list:
            header_struct.append(self._recursion_struct_info(info))

        version = il2cpp.version
        version_header = version_header_for(version)
        if version_header is None:
            print(f"WARNING: This il2cpp version [{version}] does not support generating .h files")
            return

        header = GenericHeader + version_header + "".join(header_struct) + "".join(self._array_class_header) + "".join(self._method_info_header)
        (output_path / "il2cpp.h").write_text(header, encoding="utf-8", newline="\n")

    def _scan_metadata_usages_v27(self, json: ScriptJson) -> None:
        il2cpp = self.il2cpp
        metadata = self.metadata
        section_helper = self.executor.get_section_helper()
        uint_max = 0xFFFFFFFF
        for sec in section_helper.data_sections:
            il2cpp.position = sec.offset
            end = min(sec.offset_end, il2cpp.length) - il2cpp.pointer_size
            while il2cpp.position < end:
                addr = il2cpp.position
                metadata_value = il2cpp.read_uint_ptr()
                position = il2cpp.position
                if metadata_value < uint_max:
                    encoded_token = metadata_value & 0xFFFFFFFF
                    usage = metadata.get_encoded_index_type(encoded_token)
                    if 0 < usage <= 6:
                        decoded_index = metadata.get_decoded_method_index(encoded_token)
                        if metadata_value == ((usage << 29) | (decoded_index << 1)) + 1:
                            va = il2cpp.map_rtva(addr)
                            if va > 0:
                                if usage == Il2CppMetadataUsage.kIl2CppMetadataUsageTypeInfo:
                                    if decoded_index < len(il2cpp.types):
                                        self._add_metadata_usage_type_info(json, decoded_index, va)
                                elif usage == Il2CppMetadataUsage.kIl2CppMetadataUsageIl2CppType:
                                    if decoded_index < len(il2cpp.types):
                                        self._add_metadata_usage_il2cpp_type(json, decoded_index, va)
                                elif usage == Il2CppMetadataUsage.kIl2CppMetadataUsageMethodDef:
                                    if decoded_index < len(metadata.method_defs):
                                        self._add_metadata_usage_method_def(json, decoded_index, va)
                                elif usage == Il2CppMetadataUsage.kIl2CppMetadataUsageFieldInfo:
                                    if decoded_index < len(metadata.field_refs):
                                        self._add_metadata_usage_field_info(json, decoded_index, va)
                                elif usage == Il2CppMetadataUsage.kIl2CppMetadataUsageStringLiteral:
                                    if decoded_index < len(metadata.string_literals):
                                        self._add_metadata_usage_string_literal(json, decoded_index, va)
                                elif usage == Il2CppMetadataUsage.kIl2CppMetadataUsageMethodRef:
                                    if decoded_index < len(il2cpp.method_specs):
                                        self._add_metadata_usage_method_ref(json, decoded_index, va)
                                if il2cpp.position != position:
                                    il2cpp.position = position

    def _add_metadata_usage_type_info(self, json: ScriptJson, index: int, address: int) -> None:
        typ = self.il2cpp.types[index]
        type_name = self.executor.get_type_name(typ, True, False)
        script_metadata = ScriptMetadata()
        json.ScriptMetadata.append(script_metadata)
        script_metadata.Address = self.il2cpp.get_rva(address)
        script_metadata.Name = type_name + "_TypeInfo"
        signature = self._get_il2cpp_struct_name(typ)
        if signature.endswith("_array"):
            script_metadata.Signature = "Il2CppClass*"
        else:
            script_metadata.Signature = fix_name(signature) + "_c*"

    def _add_metadata_usage_il2cpp_type(self, json: ScriptJson, index: int, address: int) -> None:
        typ = self.il2cpp.types[index]
        type_name = self.executor.get_type_name(typ, True, False)
        script_metadata = ScriptMetadata()
        json.ScriptMetadata.append(script_metadata)
        script_metadata.Address = self.il2cpp.get_rva(address)
        script_metadata.Name = type_name + "_var"
        script_metadata.Signature = "Il2CppType*"

    def _add_metadata_usage_method_def(self, json: ScriptJson, index: int, address: int) -> None:
        method_def = self.metadata.method_defs[index]
        type_def = self.metadata.type_defs[method_def.declaring_type]
        type_name = self.executor.get_type_def_name(type_def, True, True)
        method_name = type_name + "." + self.metadata.get_string_from_index(method_def.name_index) + "()"
        script = ScriptMetadataMethod()
        json.ScriptMetadataMethod.append(script)
        script.Address = self.il2cpp.get_rva(address)
        script.Name = "Method$" + method_name
        image_name = self._type_def_image_names[id(type_def)]
        method_pointer = self.il2cpp.get_method_pointer(image_name, method_def)
        if method_pointer > 0:
            script.MethodAddress = self.il2cpp.get_rva(method_pointer)

    def _add_metadata_usage_field_info(self, json: ScriptJson, index: int, address: int) -> None:
        field_ref = self.metadata.field_refs[index]
        typ = self.il2cpp.types[field_ref.type_index]
        type_def = self._get_type_definition(typ)
        field_def = self.metadata.field_defs[type_def.field_start + field_ref.field_index]
        field_name = self.executor.get_type_name(typ, True, False) + "." + self.metadata.get_string_from_index(field_def.name_index)
        script_metadata = ScriptMetadata()
        json.ScriptMetadata.append(script_metadata)
        script_metadata.Address = self.il2cpp.get_rva(address)
        script_metadata.Name = "Field$" + field_name

    def _add_metadata_usage_string_literal(self, json: ScriptJson, index: int, address: int) -> None:
        script_string = ScriptString()
        json.ScriptString.append(script_string)
        script_string.Address = self.il2cpp.get_rva(address)
        script_string.Value = self.metadata.get_string_literal_from_index(index)

    def _add_metadata_usage_method_ref(self, json: ScriptJson, index: int, address: int) -> None:
        method_spec = self.il2cpp.method_specs[index]
        script = ScriptMetadataMethod()
        json.ScriptMetadataMethod.append(script)
        script.Address = self.il2cpp.get_rva(address)
        method_spec_type_name, method_spec_method_name = self.executor.get_method_spec_name(method_spec, True)
        script.Name = "Method$" + method_spec_type_name + "." + method_spec_method_name + "()"
        if id(method_spec) in self.il2cpp.method_spec_generic_method_pointers:
            generic_method_pointer = self.il2cpp.method_spec_generic_method_pointers[id(method_spec)]
            if generic_method_pointer > 0:
                script.MethodAddress = self.il2cpp.get_rva(generic_method_pointer)

    def _parse_type(self, il2cpp_type: Il2CppType, context: Optional[Il2CppGenericContext] = None) -> str:
        typ = il2cpp_type.type
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_VOID:
            return "void"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_BOOLEAN:
            return "bool"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_CHAR:
            return "uint16_t"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_I1:
            return "int8_t"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_U1:
            return "uint8_t"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_I2:
            return "int16_t"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_U2:
            return "uint16_t"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_I4:
            return "int32_t"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_U4:
            return "uint32_t"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_I8:
            return "int64_t"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_U8:
            return "uint64_t"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_R4:
            return "float"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_R8:
            return "double"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_STRING:
            return "System_String_o*"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_PTR:
            ori = self.il2cpp.get_il2cpp_type(il2cpp_type.type_ptr)
            return self._parse_type(ori) + "*"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_VALUETYPE:
            type_def = self.executor.get_type_definition_from_il2cpp_type(il2cpp_type)
            if type_def.is_enum:
                return self._parse_type(self.il2cpp.types[type_def.element_type_index])
            return self._struct_name_dic[id(type_def)] + "_o"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_CLASS:
            type_def = self.executor.get_type_definition_from_il2cpp_type(il2cpp_type)
            return self._struct_name_dic[id(type_def)] + "_o*"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_VAR:
            if context is not None:
                generic_parameter = self.executor.get_generic_parameter_from_il2cpp_type(il2cpp_type)
                generic_inst = self.il2cpp.map_vatr_class(Il2CppGenericInst, context.class_inst)
                pointers = self.il2cpp.map_vatr_array(generic_inst.type_argv, generic_inst.type_argc)
                pointer = pointers[generic_parameter.num]
                resolved = self.il2cpp.get_il2cpp_type(pointer)
                return self._parse_type(resolved)
            return "Il2CppObject*"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_ARRAY:
            array_type = self.il2cpp.map_vatr_class(Il2CppArrayType, il2cpp_type.array)
            element_type = self.il2cpp.get_il2cpp_type(array_type.etype)
            element_struct_name = self._get_il2cpp_struct_name(element_type, context)
            type_struct_name = element_struct_name + "_array"
            if type_struct_name not in self._struct_name_hash:
                self._struct_name_hash.add(type_struct_name)
                self._parse_array_class_struct(element_type, context)
            return type_struct_name + "*"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_GENERICINST:
            generic_class = self.il2cpp.map_vatr_class(Il2CppGenericClass, il2cpp_type.generic_class)
            type_def = self.executor.get_generic_class_type_definition(generic_class)
            type_struct_name = self._generic_class_struct_name[il2cpp_type.generic_class]
            if type_struct_name not in self._struct_name_hash:
                self._struct_name_hash.add(type_struct_name)
                self._generic_class_list.append(il2cpp_type.generic_class)
            if type_def.is_value_type:
                if type_def.is_enum:
                    return self._parse_type(self.il2cpp.types[type_def.element_type_index])
                return type_struct_name + "_o"
            return type_struct_name + "_o*"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_TYPEDBYREF:
            return "Il2CppObject*"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_I:
            return "intptr_t"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_U:
            return "uintptr_t"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_OBJECT:
            return "Il2CppObject*"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_SZARRAY:
            element_type = self.il2cpp.get_il2cpp_type(il2cpp_type.type_ptr)
            element_struct_name = self._get_il2cpp_struct_name(element_type, context)
            type_struct_name = element_struct_name + "_array"
            if type_struct_name not in self._struct_name_hash:
                self._struct_name_hash.add(type_struct_name)
                self._parse_array_class_struct(element_type, context)
            return type_struct_name + "*"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_MVAR:
            if context is not None:
                if context.method_inst == 0 and context.class_inst != 0:
                    return self._parse_type(_type_as(il2cpp_type, Il2CppTypeEnum.IL2CPP_TYPE_VAR), context) if False else self._parse_type_var(il2cpp_type, context)
                generic_parameter = self.executor.get_generic_parameter_from_il2cpp_type(il2cpp_type)
                generic_inst = self.il2cpp.map_vatr_class(Il2CppGenericInst, context.method_inst)
                pointers = self.il2cpp.map_vatr_array(generic_inst.type_argv, generic_inst.type_argc)
                pointer = pointers[generic_parameter.num]
                resolved = self.il2cpp.get_il2cpp_type(pointer)
                return self._parse_type(resolved)
            return "Il2CppObject*"
        raise NotImplementedError(f"Unsupported type: {typ}")

    def _parse_type_var(self, il2cpp_type: Il2CppType, context: Il2CppGenericContext) -> str:
        generic_parameter = self.executor.get_generic_parameter_from_il2cpp_type(il2cpp_type)
        generic_inst = self.il2cpp.map_vatr_class(Il2CppGenericInst, context.class_inst)
        pointers = self.il2cpp.map_vatr_array(generic_inst.type_argv, generic_inst.type_argc)
        pointer = pointers[generic_parameter.num]
        resolved = self.il2cpp.get_il2cpp_type(pointer)
        return self._parse_type(resolved)

    def _add_struct(self, type_def: Il2CppTypeDefinition) -> None:
        struct_info = StructInfo()
        self._struct_info_list.append(struct_info)
        struct_info.TypeName = self._struct_name_dic[id(type_def)]
        struct_info.IsValueType = type_def.is_value_type
        self._add_parents(type_def, struct_info)
        self._add_fields(type_def, struct_info, None)
        self._add_vtable_method(struct_info, type_def)
        self._add_rgctx(struct_info, type_def)

    def _add_generic_class_struct(self, pointer: int) -> None:
        generic_class = self.il2cpp.map_vatr_class(Il2CppGenericClass, pointer)
        type_def = self.executor.get_generic_class_type_definition(generic_class)
        struct_info = StructInfo()
        self._struct_info_list.append(struct_info)
        struct_info.TypeName = self._generic_class_struct_name[pointer]
        struct_info.IsValueType = type_def.is_value_type
        self._add_parents(type_def, struct_info)
        self._add_fields(type_def, struct_info, generic_class.context)
        self._add_vtable_method(struct_info, type_def)

    def _add_parents(self, type_def: Il2CppTypeDefinition, struct_info: StructInfo) -> None:
        if not type_def.is_value_type and not type_def.is_enum:
            if type_def.parent_index >= 0:
                parent = self.il2cpp.types[type_def.parent_index]
                if parent.type != Il2CppTypeEnum.IL2CPP_TYPE_OBJECT:
                    struct_info.Parent = self._get_il2cpp_struct_name(parent)

    def _add_fields(self, type_def: Il2CppTypeDefinition, struct_info: StructInfo, context: Optional[Il2CppGenericContext]) -> None:
        if type_def.field_count > 0:
            field_end = type_def.field_start + type_def.field_count
            cache: Set[str] = set()
            for i in range(type_def.field_start, field_end):
                field_def = self.metadata.field_defs[i]
                field_type = self.il2cpp.types[field_def.type_index]
                if (field_type.attrs & FieldAttributes.FIELD_ATTRIBUTE_LITERAL) != 0:
                    continue
                struct_field = StructFieldInfo(FieldTypeName=self._parse_type(field_type, context))
                field_name = fix_name(self.metadata.get_string_from_index(field_def.name_index))
                if field_name in cache:
                    field_name = f"_{i - type_def.field_start}_{field_name}"
                else:
                    cache.add(field_name)
                struct_field.FieldName = field_name
                struct_field.IsValueType = self._is_value_type(field_type, context)
                struct_field.IsCustomType = self._is_custom_type(field_type, context)
                if (field_type.attrs & FieldAttributes.FIELD_ATTRIBUTE_STATIC) != 0:
                    struct_info.StaticFields.append(struct_field)
                else:
                    struct_info.Fields.append(struct_field)

    def _add_vtable_method(self, struct_info: StructInfo, type_def: Il2CppTypeDefinition) -> None:
        dic = {}
        for i in range(type_def.vtable_count):
            vtable_index = type_def.vtable_start + i
            encoded_method_index = self.metadata.vtable_methods[vtable_index]
            usage = self.metadata.get_encoded_index_type(encoded_method_index)
            index = self.metadata.get_decoded_method_index(encoded_method_index)
            if usage == 6:  # kIl2CppMetadataUsageMethodRef
                method_spec = self.il2cpp.method_specs[index]
                method_def = self.metadata.method_defs[method_spec.method_definition_index]
            else:
                method_def = self.metadata.method_defs[index]
            if method_def.slot != 0xFFFF:
                dic[method_def.slot] = method_def
        if dic:
            last_key = max(dic)
            struct_info.VTableMethod = [None] * (last_key + 1)
            for key, method_def in dic.items():
                method_info = StructVTableMethodInfo()
                struct_info.VTableMethod[key] = method_info
                method_info.MethodName = fix_name(self.metadata.get_string_from_index(method_def.name_index))

    def _add_rgctx(self, struct_info: StructInfo, type_def: Il2CppTypeDefinition) -> None:
        image_name = self._type_def_image_names[id(type_def)]
        collection = self.executor.get_rgctx_definition(image_name, type_def)
        if collection:
            for definition_data in collection:
                info = StructRGCTXInfo()
                struct_info.RGCTXs.append(info)
                info.Type = definition_data.type
                if self.il2cpp.version >= 27.2:
                    from ..il2cpp.structures import Il2CppRGCTXDefinitionData
                    rgctx_def_data = self.il2cpp.map_vatr_class(Il2CppRGCTXDefinitionData, definition_data._data)
                else:
                    rgctx_def_data = definition_data.data
                if definition_data.type == Il2CppRGCTXDataType.IL2CPP_RGCTX_DATA_TYPE:
                    il2cpp_type = self.il2cpp.types[rgctx_def_data.type_index]
                    info.TypeName = fix_name(self.executor.get_type_name(il2cpp_type, True, False))
                elif definition_data.type == Il2CppRGCTXDataType.IL2CPP_RGCTX_DATA_CLASS:
                    il2cpp_type = self.il2cpp.types[rgctx_def_data.type_index]
                    info.ClassName = fix_name(self.executor.get_type_name(il2cpp_type, True, False))
                elif definition_data.type == Il2CppRGCTXDataType.IL2CPP_RGCTX_DATA_METHOD:
                    method_spec = self.il2cpp.method_specs[rgctx_def_data.method_index]
                    type_name, method_name = self.executor.get_method_spec_name(method_spec, True)
                    info.MethodName = fix_name(type_name + "." + method_name)

    def _generate_rgctx(self, image_name: str, method_def: Il2CppMethodDefinition) -> List[StructRGCTXInfo]:
        rgctxs: List[StructRGCTXInfo] = []
        collection = self.executor.get_rgctx_definition(image_name, method_def)
        if collection:
            for definition_data in collection:
                info = StructRGCTXInfo()
                rgctxs.append(info)
                info.Type = definition_data.type
                if self.il2cpp.version >= 27.2:
                    from ..il2cpp.structures import Il2CppRGCTXDefinitionData
                    rgctx_def_data = self.il2cpp.map_vatr_class(Il2CppRGCTXDefinitionData, definition_data._data)
                else:
                    rgctx_def_data = definition_data.data
                if definition_data.type == Il2CppRGCTXDataType.IL2CPP_RGCTX_DATA_TYPE:
                    il2cpp_type = self.il2cpp.types[rgctx_def_data.type_index]
                    info.TypeName = fix_name(self.executor.get_type_name(il2cpp_type, True, False))
                elif definition_data.type == Il2CppRGCTXDataType.IL2CPP_RGCTX_DATA_CLASS:
                    il2cpp_type = self.il2cpp.types[rgctx_def_data.type_index]
                    info.ClassName = fix_name(self.executor.get_type_name(il2cpp_type, True, False))
                elif definition_data.type == Il2CppRGCTXDataType.IL2CPP_RGCTX_DATA_METHOD:
                    method_spec = self.il2cpp.method_specs[rgctx_def_data.method_index]
                    type_name, method_name = self.executor.get_method_spec_name(method_spec, True)
                    info.MethodName = fix_name(type_name + "." + method_name)
        return rgctxs

    def _parse_array_class_struct(self, il2cpp_type: Il2CppType, context: Optional[Il2CppGenericContext]) -> None:
        struct_name = self._get_il2cpp_struct_name(il2cpp_type, context)
        self._array_class_header.append(
            f"struct {struct_name}_array {{\n"
            f"\tIl2CppObject obj;\n"
            f"\tIl2CppArrayBounds *bounds;\n"
            f"\til2cpp_array_size_t max_length;\n"
            f"\t{self._parse_type(il2cpp_type, context)} m_Items[65535];\n"
            f"}};\n"
        )

    def _get_type_definition(self, il2cpp_type: Il2CppType) -> Il2CppTypeDefinition:
        typ = il2cpp_type.type
        if typ in (
            Il2CppTypeEnum.IL2CPP_TYPE_VOID,
            Il2CppTypeEnum.IL2CPP_TYPE_BOOLEAN,
            Il2CppTypeEnum.IL2CPP_TYPE_CHAR,
            Il2CppTypeEnum.IL2CPP_TYPE_I1,
            Il2CppTypeEnum.IL2CPP_TYPE_U1,
            Il2CppTypeEnum.IL2CPP_TYPE_I2,
            Il2CppTypeEnum.IL2CPP_TYPE_U2,
            Il2CppTypeEnum.IL2CPP_TYPE_I4,
            Il2CppTypeEnum.IL2CPP_TYPE_U4,
            Il2CppTypeEnum.IL2CPP_TYPE_I8,
            Il2CppTypeEnum.IL2CPP_TYPE_U8,
            Il2CppTypeEnum.IL2CPP_TYPE_R4,
            Il2CppTypeEnum.IL2CPP_TYPE_R8,
            Il2CppTypeEnum.IL2CPP_TYPE_STRING,
            Il2CppTypeEnum.IL2CPP_TYPE_TYPEDBYREF,
            Il2CppTypeEnum.IL2CPP_TYPE_I,
            Il2CppTypeEnum.IL2CPP_TYPE_U,
            Il2CppTypeEnum.IL2CPP_TYPE_VALUETYPE,
            Il2CppTypeEnum.IL2CPP_TYPE_CLASS,
            Il2CppTypeEnum.IL2CPP_TYPE_OBJECT,
        ):
            return self.executor.get_type_definition_from_il2cpp_type(il2cpp_type)
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_GENERICINST:
            generic_class = self.il2cpp.map_vatr_class(Il2CppGenericClass, il2cpp_type.generic_class)
            return self.executor.get_generic_class_type_definition(generic_class)
        raise NotImplementedError(f"Unsupported type: {typ}")

    def _create_struct_name_dic(self, type_def: Il2CppTypeDefinition) -> None:
        type_name = self.executor.get_type_def_name(type_def, True, True)
        unique_name = self._get_unique_name(fix_name(type_name))
        self._struct_name_dic[id(type_def)] = unique_name

    def _get_unique_name(self, name: str) -> str:
        fix = name
        i = 1
        while fix in self._struct_name_hash:
            fix = f"{name}_{i}"
            i += 1
        self._struct_name_hash.add(fix)
        return fix

    def _recursion_struct_info(self, info: StructInfo) -> str:
        if id(info) in self._struct_cache:
            return ""
        self._struct_cache.add(id(info))

        sb: List[str] = []
        pre: List[str] = []

        if info.Parent is not None:
            parent_struct_name = info.Parent + "_o"
            pre.append(self._recursion_struct_info(self._struct_info_with_name[parent_struct_name]))
            sb.append(f"struct {info.TypeName}_Fields : {info.Parent}_Fields {{\n")
        else:
            if isinstance(self.il2cpp, PE) and not info.IsValueType:
                if self.il2cpp.is_32bit:
                    sb.append(f"struct __declspec(align(4)) {info.TypeName}_Fields {{\n")
                else:
                    sb.append(f"struct __declspec(align(8)) {info.TypeName}_Fields {{\n")
            else:
                sb.append(f"struct {info.TypeName}_Fields {{\n")
        for fld in info.Fields:
            if fld.IsValueType:
                field_info = self._struct_info_with_name[fld.FieldTypeName]
                pre.append(self._recursion_struct_info(field_info))
            if fld.IsCustomType:
                sb.append(f"\tstruct {fld.FieldTypeName} {fld.FieldName};\n")
            else:
                sb.append(f"\t{fld.FieldTypeName} {fld.FieldName};\n")
        sb.append("};\n")

        if info.RGCTXs:
            sb.append(f"struct {info.TypeName}_RGCTXs {{\n")
            for i, rgctx in enumerate(info.RGCTXs):
                if rgctx.Type == Il2CppRGCTXDataType.IL2CPP_RGCTX_DATA_TYPE:
                    sb.append(f"\tIl2CppType* _{i}_{rgctx.TypeName};\n")
                elif rgctx.Type == Il2CppRGCTXDataType.IL2CPP_RGCTX_DATA_CLASS:
                    sb.append(f"\tIl2CppClass* _{i}_{rgctx.ClassName};\n")
                elif rgctx.Type == Il2CppRGCTXDataType.IL2CPP_RGCTX_DATA_METHOD:
                    sb.append(f"\tMethodInfo* _{i}_{rgctx.MethodName};\n")
            sb.append("};\n")

        if info.VTableMethod:
            sb.append(f"struct {info.TypeName}_VTable {{\n")
            for i, method in enumerate(info.VTableMethod):
                sb.append(f"\tVirtualInvokeData _{i}_")
                if method is not None:
                    sb.append(method.MethodName)
                else:
                    sb.append("unknown")
                sb.append(";\n")
            sb.append("};\n")

        sb.append(f"struct {info.TypeName}_c {{\n")
        sb.append("\tIl2CppClass_1 _1;\n")
        if info.StaticFields:
            sb.append(f"\tstruct {info.TypeName}_StaticFields* static_fields;\n")
        else:
            sb.append("\tvoid* static_fields;\n")
        if info.RGCTXs:
            sb.append(f"\t{info.TypeName}_RGCTXs* rgctx_data;\n")
        else:
            sb.append("\tIl2CppRGCTXData* rgctx_data;\n")
        sb.append("\tIl2CppClass_2 _2;\n")
        if info.VTableMethod:
            sb.append(f"\t{info.TypeName}_VTable vtable;\n")
        else:
            sb.append("\tVirtualInvokeData vtable[32];\n")
        sb.append("};\n")

        sb.append(f"struct {info.TypeName}_o {{\n")
        if not info.IsValueType:
            sb.append(f"\t{info.TypeName}_c *klass;\n")
            sb.append("\tvoid *monitor;\n")
        sb.append(f"\t{info.TypeName}_Fields fields;\n")
        sb.append("};\n")

        if info.StaticFields:
            sb.append(f"struct {info.TypeName}_StaticFields {{\n")
            for fld in info.StaticFields:
                if fld.IsValueType:
                    field_info = self._struct_info_with_name[fld.FieldTypeName]
                    pre.append(self._recursion_struct_info(field_info))
                if fld.IsCustomType:
                    sb.append(f"\tstruct {fld.FieldTypeName} {fld.FieldName};\n")
                else:
                    sb.append(f"\t{fld.FieldTypeName} {fld.FieldName};\n")
            sb.append("};\n")

        return "".join(pre) + "".join(sb)

    def _get_il2cpp_struct_name(self, il2cpp_type: Il2CppType, context: Optional[Il2CppGenericContext] = None) -> str:
        typ = il2cpp_type.type
        if typ in (
            Il2CppTypeEnum.IL2CPP_TYPE_VOID,
            Il2CppTypeEnum.IL2CPP_TYPE_BOOLEAN,
            Il2CppTypeEnum.IL2CPP_TYPE_CHAR,
            Il2CppTypeEnum.IL2CPP_TYPE_I1,
            Il2CppTypeEnum.IL2CPP_TYPE_U1,
            Il2CppTypeEnum.IL2CPP_TYPE_I2,
            Il2CppTypeEnum.IL2CPP_TYPE_U2,
            Il2CppTypeEnum.IL2CPP_TYPE_I4,
            Il2CppTypeEnum.IL2CPP_TYPE_U4,
            Il2CppTypeEnum.IL2CPP_TYPE_I8,
            Il2CppTypeEnum.IL2CPP_TYPE_U8,
            Il2CppTypeEnum.IL2CPP_TYPE_R4,
            Il2CppTypeEnum.IL2CPP_TYPE_R8,
            Il2CppTypeEnum.IL2CPP_TYPE_STRING,
            Il2CppTypeEnum.IL2CPP_TYPE_TYPEDBYREF,
            Il2CppTypeEnum.IL2CPP_TYPE_I,
            Il2CppTypeEnum.IL2CPP_TYPE_U,
            Il2CppTypeEnum.IL2CPP_TYPE_VALUETYPE,
            Il2CppTypeEnum.IL2CPP_TYPE_CLASS,
            Il2CppTypeEnum.IL2CPP_TYPE_OBJECT,
        ):
            type_def = self.executor.get_type_definition_from_il2cpp_type(il2cpp_type)
            return self._struct_name_dic[id(type_def)]
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_PTR:
            ori = self.il2cpp.get_il2cpp_type(il2cpp_type.type_ptr)
            return self._get_il2cpp_struct_name(ori)
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_ARRAY:
            array_type = self.il2cpp.map_vatr_class(Il2CppArrayType, il2cpp_type.array)
            element_type = self.il2cpp.get_il2cpp_type(array_type.etype)
            element_struct_name = self._get_il2cpp_struct_name(element_type, context)
            type_struct_name = element_struct_name + "_array"
            if type_struct_name not in self._struct_name_hash:
                self._struct_name_hash.add(type_struct_name)
                self._parse_array_class_struct(element_type, context)
            return type_struct_name
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_SZARRAY:
            element_type = self.il2cpp.get_il2cpp_type(il2cpp_type.type_ptr)
            element_struct_name = self._get_il2cpp_struct_name(element_type, context)
            type_struct_name = element_struct_name + "_array"
            if type_struct_name not in self._struct_name_hash:
                self._struct_name_hash.add(type_struct_name)
                self._parse_array_class_struct(element_type, context)
            return type_struct_name
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_GENERICINST:
            type_struct_name = self._generic_class_struct_name[il2cpp_type.generic_class]
            if type_struct_name not in self._struct_name_hash:
                self._struct_name_hash.add(type_struct_name)
                self._generic_class_list.append(il2cpp_type.generic_class)
            return type_struct_name
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_VAR:
            if context is not None:
                generic_parameter = self.executor.get_generic_parameter_from_il2cpp_type(il2cpp_type)
                generic_inst = self.il2cpp.map_vatr_class(Il2CppGenericInst, context.class_inst)
                pointers = self.il2cpp.map_vatr_array(generic_inst.type_argv, generic_inst.type_argc)
                pointer = pointers[generic_parameter.num]
                resolved = self.il2cpp.get_il2cpp_type(pointer)
                return self._get_il2cpp_struct_name(resolved)
            return "System_Object"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_MVAR:
            if context is not None:
                generic_parameter = self.executor.get_generic_parameter_from_il2cpp_type(il2cpp_type)
                generic_inst = self.il2cpp.map_vatr_class(Il2CppGenericInst, context.method_inst)
                pointers = self.il2cpp.map_vatr_array(generic_inst.type_argv, generic_inst.type_argc)
                pointer = pointers[generic_parameter.num]
                resolved = self.il2cpp.get_il2cpp_type(pointer)
                return self._get_il2cpp_struct_name(resolved)
            return "System_Object"
        raise NotImplementedError(f"Unsupported type: {typ}")

    def _is_value_type(self, il2cpp_type: Il2CppType, context: Optional[Il2CppGenericContext]) -> bool:
        typ = il2cpp_type.type
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_VALUETYPE:
            type_def = self.executor.get_type_definition_from_il2cpp_type(il2cpp_type)
            return not type_def.is_enum
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_GENERICINST:
            generic_class = self.il2cpp.map_vatr_class(Il2CppGenericClass, il2cpp_type.generic_class)
            type_def = self.executor.get_generic_class_type_definition(generic_class)
            return type_def.is_value_type and not type_def.is_enum
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_VAR:
            if context is not None:
                generic_parameter = self.executor.get_generic_parameter_from_il2cpp_type(il2cpp_type)
                generic_inst = self.il2cpp.map_vatr_class(Il2CppGenericInst, context.class_inst)
                pointers = self.il2cpp.map_vatr_array(generic_inst.type_argv, generic_inst.type_argc)
                pointer = pointers[generic_parameter.num]
                resolved = self.il2cpp.get_il2cpp_type(pointer)
                return self._is_value_type(resolved, None)
            return False
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_MVAR:
            if context is not None:
                generic_parameter = self.executor.get_generic_parameter_from_il2cpp_type(il2cpp_type)
                generic_inst = self.il2cpp.map_vatr_class(Il2CppGenericInst, context.method_inst)
                pointers = self.il2cpp.map_vatr_array(generic_inst.type_argv, generic_inst.type_argc)
                pointer = pointers[generic_parameter.num]
                resolved = self.il2cpp.get_il2cpp_type(pointer)
                return self._is_value_type(resolved, None)
            return False
        return False

    def _is_custom_type(self, il2cpp_type: Il2CppType, context: Optional[Il2CppGenericContext]) -> bool:
        typ = il2cpp_type.type
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_PTR:
            ori = self.il2cpp.get_il2cpp_type(il2cpp_type.type_ptr)
            return self._is_custom_type(ori, context)
        if typ in (
            Il2CppTypeEnum.IL2CPP_TYPE_STRING,
            Il2CppTypeEnum.IL2CPP_TYPE_CLASS,
            Il2CppTypeEnum.IL2CPP_TYPE_ARRAY,
            Il2CppTypeEnum.IL2CPP_TYPE_SZARRAY,
        ):
            return True
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_VALUETYPE:
            type_def = self.executor.get_type_definition_from_il2cpp_type(il2cpp_type)
            if type_def.is_enum:
                return self._is_custom_type(self.il2cpp.types[type_def.element_type_index], context)
            return True
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_GENERICINST:
            generic_class = self.il2cpp.map_vatr_class(Il2CppGenericClass, il2cpp_type.generic_class)
            type_def = self.executor.get_generic_class_type_definition(generic_class)
            if type_def.is_enum:
                return self._is_custom_type(self.il2cpp.types[type_def.element_type_index], context)
            return True
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_VAR:
            if context is not None:
                generic_parameter = self.executor.get_generic_parameter_from_il2cpp_type(il2cpp_type)
                generic_inst = self.il2cpp.map_vatr_class(Il2CppGenericInst, context.class_inst)
                pointers = self.il2cpp.map_vatr_array(generic_inst.type_argv, generic_inst.type_argc)
                pointer = pointers[generic_parameter.num]
                resolved = self.il2cpp.get_il2cpp_type(pointer)
                return self._is_custom_type(resolved, None)
            return False
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_MVAR:
            if context is not None:
                generic_parameter = self.executor.get_generic_parameter_from_il2cpp_type(il2cpp_type)
                generic_inst = self.il2cpp.map_vatr_class(Il2CppGenericInst, context.method_inst)
                pointers = self.il2cpp.map_vatr_array(generic_inst.type_argv, generic_inst.type_argc)
                pointer = pointers[generic_parameter.num]
                resolved = self.il2cpp.get_il2cpp_type(pointer)
                return self._is_custom_type(resolved, None)
            return False
        return False

    def _generate_method_info(self, method_info_name: str, struct_type_name: str, rgctxs: List[StructRGCTXInfo]) -> None:
        h = self._method_info_header
        if rgctxs:
            h.append(f"struct {method_info_name}_RGCTXs {{\n")
            for i, rgctx in enumerate(rgctxs):
                if rgctx.Type == Il2CppRGCTXDataType.IL2CPP_RGCTX_DATA_TYPE:
                    h.append(f"\tIl2CppType* _{i}_{rgctx.TypeName};\n")
                elif rgctx.Type == Il2CppRGCTXDataType.IL2CPP_RGCTX_DATA_CLASS:
                    h.append(f"\tIl2CppClass* _{i}_{rgctx.ClassName};\n")
                elif rgctx.Type == Il2CppRGCTXDataType.IL2CPP_RGCTX_DATA_METHOD:
                    h.append(f"\tMethodInfo* _{i}_{rgctx.MethodName};\n")
            h.append("};\n")

        h.append(f"struct {method_info_name} {{\n")
        h.append("\tIl2CppMethodPointer methodPointer;\n")
        if self.il2cpp.version >= 29:
            h.append("\tIl2CppMethodPointer virtualMethodPointer;\n")
            h.append("\tInvokerMethod invoker_method;\n")
        else:
            h.append("\tvoid* invoker_method;\n")
        h.append("\tconst char* name;\n")
        if self.il2cpp.version <= 24:
            h.append(f"\t{struct_type_name}_c *declaring_type;\n")
        else:
            h.append(f"\t{struct_type_name}_c *klass;\n")
        h.append("\tconst Il2CppType *return_type;\n")
        if self.il2cpp.version >= 29:
            h.append("\tconst Il2CppType** parameters;\n")
        else:
            h.append("\tconst void* parameters;\n")
        if rgctxs:
            h.append(f"\tconst {method_info_name}_RGCTXs* rgctx_data;\n")
        else:
            h.append("\tconst Il2CppRGCTXData* rgctx_data;\n")
        h.append("\tunion\n")
        h.append("\t{\n")
        h.append("\t\tconst void* genericMethod;\n")
        if self.il2cpp.version >= 27:
            h.append("\t\tconst void* genericContainerHandle;\n")
        else:
            h.append("\t\tconst void* genericContainer;\n")
        h.append("\t};\n")
        if self.il2cpp.version <= 24:
            h.append("\tint32_t customAttributeIndex;\n")
        h.append("\tuint32_t token;\n")
        h.append("\tuint16_t flags;\n")
        h.append("\tuint16_t iflags;\n")
        h.append("\tuint16_t slot;\n")
        h.append("\tuint8_t parameters_count;\n")
        h.append("\tuint8_t bitflags;\n")
        h.append("};\n")


def fix_name(s: str) -> str:
    if s in KEYWORDS:
        s = "_" + s
    elif s in SPECIAL_KEYWORDS:
        s = "_" + s + "_"
    if re.match(r"^[0-9]", s):
        return "_" + s
    return re.sub(r"[^a-zA-Z0-9_]", "_", s)


def get_method_type_signature(types: List[int]) -> str:
    parts = []
    for typ in types:
        sig = _TYPE_SIG.get(typ if not isinstance(typ, int) else typ)
        if sig is None:
            sig = _TYPE_SIG.get(Il2CppTypeEnum(typ), None)
        if sig is None:
            raise NotImplementedError(f"Unsupported type signature: {typ}")
        parts.append(sig)
    return "".join(parts)
