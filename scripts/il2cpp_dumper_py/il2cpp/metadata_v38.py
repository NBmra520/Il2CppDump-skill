"""Metadata v38+ loader.

Ported from AndnixSH/Il2CppDumper Il2CppDumper.Core/Il2Cpp/Metadata.cs
(ReadMetadataHeaderV38, SetupMetadataIndexSizes, and the per-record readers)
at commit 526f7c13cbc33fc7f738e3935a8c4d8085912a8e.

Versions below 38 keep the fixed-width reader in metadata.py.
"""

from .structures import (
    Il2CppAssemblyDefinition,
    Il2CppCustomAttributeDataRange,
    Il2CppEventDefinition,
    Il2CppFieldDefaultValue,
    Il2CppFieldDefinition,
    Il2CppFieldRef,
    Il2CppGeneratedMethodToken,
    Il2CppGeneratedMethodTypeInfo,
    Il2CppGenericContainer,
    Il2CppGenericMethodFunctionsDefinitions,
    Il2CppGenericMethodFunctionsDefinitionsWithAdjustor,
    Il2CppGenericMethodIndices,
    Il2CppGenericMethodSpecOnType,
    Il2CppGenericParameter,
    Il2CppGlobalMetadataHeader,
    Il2CppImageDefinition,
    Il2CppMethodDefinition,
    Il2CppMethodSpec,
    Il2CppMethodSpecOnGenericType,
    Il2CppParameterDefaultValue,
    Il2CppParameterDefinition,
    Il2CppPropertyDefinition,
    Il2CppRGCTXDefinition,
    Il2CppRGCTXDefinitionData,
    Il2CppSectionMetadata,
    Il2CppStringLiteral,
    Il2CppTokenRangePair,
    Il2CppTypeDefinition,
)


def _index_size(count: int) -> int:
    if count < 255:
        return 1
    if count < 65535:
        return 2
    return 4


def _section_item_size(section: Il2CppSectionMetadata, fallback: int) -> int:
    if section is not None and section.count > 0:
        return section.section_size // section.count
    return fallback


def read_metadata_index(stream, size: int) -> int:
    """Read a variable-width metadata index. 0xFF / 0xFFFF mean -1."""
    if size == 4:
        return stream.read_int32()
    if size == 2:
        value = stream.read_uint16()
        return -1 if value == 0xFFFF else value
    value = stream.read_byte()
    return -1 if value == 0xFF else value


def read_metadata_index_array(stream, section: Il2CppSectionMetadata, index_size: int):
    """Read a flat index table, preferring the on-disk element width."""
    if section is None or section.count <= 0:
        return []
    if section.section_size > 0:
        element_size = section.section_size // section.count
        if element_size in (1, 2, 4):
            index_size = element_size
    stream.position = section.offset
    return [read_metadata_index(stream, index_size) for _ in range(section.count)]


def _read_section(stream) -> Il2CppSectionMetadata:
    return Il2CppSectionMetadata(
        offset=stream.read_int32(),
        section_size=stream.read_int32(),
        count=stream.read_int32(),
    )


def _read_header(stream) -> Il2CppGlobalMetadataHeader:
    """Read the v38 section directory. The legacy offset fields are filled in."""
    stream.position = 0
    header = Il2CppGlobalMetadataHeader()
    header.sanity = stream.read_uint32()
    header.version = stream.read_int32()
    sections = {
        "string_literals": _read_section(stream),
        "string_literal_data": _read_section(stream),
        "strings": _read_section(stream),
        "events": _read_section(stream),
        "properties": _read_section(stream),
    }
    if stream.version >= 111:
        sections["method_signatures"] = _read_section(stream)
    sections["methods"] = _read_section(stream)
    for name in (
        "parameter_default_values",
        "field_default_values",
        "field_and_parameter_default_value_data",
        "field_marshaled_sizes",
        "parameters",
        "fields",
        "generic_parameters",
        "generic_parameter_constraints",
        "generic_containers",
        "nested_types",
        "interfaces",
        "vtable_methods",
        "interface_offsets",
        "type_definitions",
    ):
        sections[name] = _read_section(stream)
    if stream.version >= 104:
        sections["type_inline_arrays"] = _read_section(stream)
    for name in (
        "images",
        "assemblies",
        "field_refs",
        "referenced_assemblies",
        "attribute_data",
        "attribute_data_ranges",
        "unresolved_indirect_call_parameter_types",
        "unresolved_indirect_call_parameter_ranges",
        "windows_runtime_type_names",
        "windows_runtime_strings",
        "exported_type_definitions",
    ):
        sections[name] = _read_section(stream)
    if stream.version >= 108:
        for name in (
            "method_specs_on_generic_type",
            "generic_method_specs_on_type",
            "method_specs",
            "generic_method_functions_definitions",
            "generic_method_functions_definitions_with_adjustor",
            "invoker_indices",
            "rgctx_ranges",
            "rgctx_values",
            "static_constructor_type_indices",
        ):
            sections[name] = _read_section(stream)
    if stream.version >= 110:
        sections["generated_method_type_infos"] = _read_section(stream)
        sections["generated_method_tokens"] = _read_section(stream)
    header.v38_sections = sections
    _mirror_legacy_offsets(header, sections)
    return header


_LEGACY_OFFSETS = {
    "string_literals": ("string_literal_offset", "string_literal_size"),
    "string_literal_data": ("string_literal_data_offset", "string_literal_data_size"),
    "strings": ("string_offset", "string_size"),
    "events": ("events_offset", "events_size"),
    "properties": ("properties_offset", "properties_size"),
    "methods": ("methods_offset", "methods_size"),
    "parameter_default_values": ("parameter_default_values_offset", "parameter_default_values_size"),
    "field_default_values": ("field_default_values_offset", "field_default_values_size"),
    "field_and_parameter_default_value_data": (
        "field_and_parameter_default_value_data_offset",
        "field_and_parameter_default_value_data_size",
    ),
    "field_marshaled_sizes": ("field_marshaled_sizes_offset", "field_marshaled_sizes_size"),
    "parameters": ("parameters_offset", "parameters_size"),
    "fields": ("fields_offset", "fields_size"),
    "generic_parameters": ("generic_parameters_offset", "generic_parameters_size"),
    "generic_parameter_constraints": (
        "generic_parameter_constraints_offset",
        "generic_parameter_constraints_size",
    ),
    "generic_containers": ("generic_containers_offset", "generic_containers_size"),
    "nested_types": ("nested_types_offset", "nested_types_size"),
    "interfaces": ("interfaces_offset", "interfaces_size"),
    "vtable_methods": ("vtable_methods_offset", "vtable_methods_size"),
    "interface_offsets": ("interface_offsets_offset", "interface_offsets_size"),
    "type_definitions": ("type_definitions_offset", "type_definitions_size"),
    "images": ("images_offset", "images_size"),
    "assemblies": ("assemblies_offset", "assemblies_size"),
    "field_refs": ("field_refs_offset", "field_refs_size"),
    "referenced_assemblies": ("referenced_assemblies_offset", "referenced_assemblies_size"),
    "attribute_data": ("attribute_data_offset", "attribute_data_size"),
    "attribute_data_ranges": ("attribute_data_range_offset", "attribute_data_range_size"),
    "unresolved_indirect_call_parameter_types": (
        "unresolved_virtual_call_parameter_types_offset",
        "unresolved_virtual_call_parameter_types_size",
    ),
    "unresolved_indirect_call_parameter_ranges": (
        "unresolved_virtual_call_parameter_ranges_offset",
        "unresolved_virtual_call_parameter_ranges_size",
    ),
    "windows_runtime_type_names": (
        "windows_runtime_type_names_offset",
        "windows_runtime_type_names_size",
    ),
    "windows_runtime_strings": ("windows_runtime_strings_offset", "windows_runtime_strings_size"),
    "exported_type_definitions": (
        "exported_type_definitions_offset",
        "exported_type_definitions_size",
    ),
}


def _mirror_legacy_offsets(header, sections) -> None:
    """Copy section offset/size into the pre-v38 header fields callers already use."""
    for name, (offset_name, size_name) in _LEGACY_OFFSETS.items():
        section = sections.get(name)
        if section is None:
            continue
        setattr(header, offset_name, section.offset)
        setattr(header, size_name, section.section_size)


def _setup_index_sizes(stream) -> None:
    header = stream.header
    sections = header.v38_sections
    stream.type_definition_index_size = _index_size(sections["type_definitions"].count)
    stream.generic_container_index_size = _index_size(sections["generic_containers"].count)
    interface_offsets = sections["interface_offsets"]
    if interface_offsets.count == 0:
        pair_size = 8
    else:
        pair_size = interface_offsets.section_size // interface_offsets.count
    stream.type_index_size = {8: 4, 6: 2, 5: 1}.get(pair_size, 4)
    stream.parameter_index_size = 4
    stream.event_index_size = 4
    stream.interfaces_index_size = 4
    stream.nested_type_index_size = 4
    stream.property_index_size = 4
    stream.method_index_size = 4
    stream.generic_parameter_index_size = 4
    stream.field_index_size = 4
    stream.default_value_data_index_size = 4
    stream.generic_inst_index_size = 4
    stream.generic_method_index_size = 4
    stream.method_pointer_table_index_size = 4
    stream.invoker_table_index_size = 4
    stream.adjustor_thunk_index_size = 4
    stream.generic_container_size_v106 = 0
    if stream.version >= 39:
        stream.parameter_index_size = _index_size(sections["parameters"].count)
    if stream.version >= 104:
        stream.event_index_size = _index_size(sections["events"].count)
        stream.interfaces_index_size = _index_size(sections["interface_offsets"].count)
        stream.nested_type_index_size = _index_size(sections["nested_types"].count)
        stream.property_index_size = _index_size(sections["properties"].count)
    if stream.version >= 105:
        stream.method_index_size = _index_size(sections["methods"].count)
    if stream.version >= 106:
        stream.generic_parameter_index_size = _index_size(sections["generic_parameters"].count)
        stream.field_index_size = _index_size(sections["fields"].count)
        stream.default_value_data_index_size = _index_size(
            sections["field_and_parameter_default_value_data"].count
        )
        stream.generic_container_size_v106 = _section_item_size(
            sections["generic_containers"], 7 + stream.generic_parameter_index_size
        )
    if stream.version >= 108:
        method_spec_count = (
            sections["method_specs_on_generic_type"].count
            + sections["generic_method_specs_on_type"].count
            + sections["method_specs"].count
        )
        stream.generic_method_index_size = _index_size(method_spec_count)
        stream.invoker_table_index_size = _section_item_size(
            sections["invoker_indices"], _index_size(sections["invoker_indices"].count)
        )
        stream.adjustor_thunk_index_size = _index_size(
            sections["generic_method_functions_definitions_with_adjustor"].count
        )
        generic_method_spec_size = _section_item_size(sections["generic_method_specs_on_type"], 0)
        method_spec_on_generic_size = _section_item_size(sections["method_specs_on_generic_type"], 0)
        generic_inst_size = (
            generic_method_spec_size if generic_method_spec_size > 0 else method_spec_on_generic_size
        ) - stream.method_index_size
        stream.generic_inst_index_size = generic_inst_size if generic_inst_size in (1, 2, 4) else 4
        with_adjustor_size = _section_item_size(
            sections["generic_method_functions_definitions_with_adjustor"], 0
        )
        functions_size = _section_item_size(sections["generic_method_functions_definitions"], 0)
        if with_adjustor_size > 0:
            pointer_size = with_adjustor_size - (
                stream.generic_method_index_size
                + stream.invoker_table_index_size
                + stream.adjustor_thunk_index_size
            )
        else:
            pointer_size = functions_size - (
                stream.generic_method_index_size + stream.invoker_table_index_size
            )
        stream.method_pointer_table_index_size = pointer_size if pointer_size in (1, 2, 4) else 4


def _read_class_array(stream, cls, section: Il2CppSectionMetadata):
    if section is None or section.count <= 0:
        return []
    stream.position = section.offset
    return stream.read_class_array_fast(cls, count=section.count)


def _read_image(stream) -> Il2CppImageDefinition:
    image = Il2CppImageDefinition()
    image.name_index = stream.read_uint32()
    image.assembly_index = stream.read_int32()
    image.type_start = read_metadata_index(stream, stream.type_definition_index_size)
    image.type_count = stream.read_uint32()
    image.exported_type_start = read_metadata_index(stream, stream.type_definition_index_size)
    image.exported_type_count = stream.read_uint32()
    image.entry_point_index = read_metadata_index(stream, stream.method_index_size)
    image.token = stream.read_uint32()
    image.custom_attribute_start = stream.read_int32()
    image.custom_attribute_count = stream.read_uint32()
    if stream.version >= 108:
        image.invoker_indices_start = stream.read_int32()
        image.rgctx_ranges_start = stream.read_int32()
        image.rgctx_ranges_count = stream.read_int32()
        image.static_constructor_start = read_metadata_index(stream, stream.type_definition_index_size)
        image.static_constructor_count = stream.read_int32()
    if stream.version >= 110:
        image.field_start = stream.read_int32()
        image.property_start = stream.read_int32()
        image.event_start = stream.read_int32()
        image.method_start = read_metadata_index(stream, stream.method_index_size)
    return image


def _read_type(stream) -> Il2CppTypeDefinition:
    type_def = Il2CppTypeDefinition()
    type_def.name_index = stream.read_uint32()
    type_def.namespace_index = stream.read_uint32()
    type_def.byval_type_index = read_metadata_index(stream, stream.type_index_size)
    type_def.declaring_type_index = read_metadata_index(stream, stream.type_index_size)
    type_def.parent_index = read_metadata_index(stream, stream.type_index_size)
    type_def.generic_container_index = read_metadata_index(stream, stream.generic_container_index_size)
    type_def.flags = stream.read_uint32()
    type_def.field_start = read_metadata_index(stream, stream.field_index_size)
    type_def.method_start = read_metadata_index(stream, stream.method_index_size)
    type_def.event_start = read_metadata_index(stream, stream.event_index_size)
    type_def.property_start = read_metadata_index(stream, stream.property_index_size)
    type_def.nested_types_start = read_metadata_index(stream, stream.nested_type_index_size)
    type_def.interfaces_start = read_metadata_index(stream, stream.interfaces_index_size)
    type_def.vtable_start = stream.read_int32()
    type_def.interface_offsets_start = read_metadata_index(stream, stream.interfaces_index_size)
    type_def.method_count = stream.read_uint16()
    type_def.property_count = stream.read_uint16()
    type_def.field_count = stream.read_uint16()
    type_def.event_count = stream.read_uint16()
    type_def.nested_type_count = stream.read_uint16()
    type_def.vtable_count = stream.read_uint16()
    type_def.interfaces_count = stream.read_uint16()
    type_def.interface_offsets_count = stream.read_uint16()
    type_def.bitfield = stream.read_uint32()
    if stream.version < 110:
        type_def.token = stream.read_uint32()
    return type_def


def _read_method(stream) -> Il2CppMethodDefinition:
    method = Il2CppMethodDefinition()
    if stream.version >= 111:
        method.name_index = stream.read_uint32()
        method.declaring_type = read_metadata_index(stream, stream.type_definition_index_size)
        method.parameter_start = read_metadata_index(stream, stream.parameter_index_size)
        method.generic_container_index = read_metadata_index(stream, stream.generic_container_index_size)
        method.flags = stream.read_uint16()
        method.iflags = stream.read_uint16()
        method.slot = stream.read_uint16()
        method.signature_offset = stream.read_int32()
        return method
    method.name_index = stream.read_uint32()
    method.declaring_type = read_metadata_index(stream, stream.type_definition_index_size)
    method.return_type = read_metadata_index(stream, stream.type_index_size)
    method.return_parameter_token = stream.read_int32()
    method.parameter_start = read_metadata_index(stream, stream.parameter_index_size)
    method.generic_container_index = read_metadata_index(stream, stream.generic_container_index_size)
    if stream.version < 110:
        method.token = stream.read_uint32()
    method.flags = stream.read_uint16()
    method.iflags = stream.read_uint16()
    method.slot = stream.read_uint16()
    method.parameter_count = stream.read_uint16()
    return method


def _read_parameter(stream) -> Il2CppParameterDefinition:
    parameter = Il2CppParameterDefinition()
    if stream.version >= 111:
        parameter.name_index = stream.read_uint32()
        return parameter
    parameter.name_index = stream.read_uint32()
    parameter.token = stream.read_uint32()
    parameter.type_index = read_metadata_index(stream, stream.type_index_size)
    return parameter


def _read_field(stream) -> Il2CppFieldDefinition:
    field_def = Il2CppFieldDefinition()
    field_def.name_index = stream.read_uint32()
    field_def.type_index = read_metadata_index(stream, stream.type_index_size)
    if stream.version < 110:
        field_def.token = stream.read_uint32()
    return field_def


def _read_field_default(stream) -> Il2CppFieldDefaultValue:
    value = Il2CppFieldDefaultValue()
    value.field_index = read_metadata_index(stream, stream.field_index_size)
    value.type_index = read_metadata_index(stream, stream.type_index_size)
    value.data_index = read_metadata_index(stream, stream.default_value_data_index_size)
    return value


def _read_parameter_default(stream) -> Il2CppParameterDefaultValue:
    value = Il2CppParameterDefaultValue()
    value.parameter_index = read_metadata_index(stream, stream.parameter_index_size)
    value.type_index = read_metadata_index(stream, stream.type_index_size)
    value.data_index = read_metadata_index(stream, stream.default_value_data_index_size)
    return value


def _read_property(stream) -> Il2CppPropertyDefinition:
    prop = Il2CppPropertyDefinition()
    prop.name_index = stream.read_uint32()
    prop.get = read_metadata_index(stream, stream.method_index_size)
    prop.set = read_metadata_index(stream, stream.method_index_size)
    prop.attrs = stream.read_uint32()
    if stream.version < 110:
        prop.token = stream.read_uint32()
    return prop


def _read_event(stream) -> Il2CppEventDefinition:
    event = Il2CppEventDefinition()
    event.name_index = stream.read_uint32()
    event.type_index = read_metadata_index(stream, stream.type_index_size)
    event.add = read_metadata_index(stream, stream.method_index_size)
    event.remove = read_metadata_index(stream, stream.method_index_size)
    event.raise_ = read_metadata_index(stream, stream.method_index_size)
    if stream.version < 110:
        event.token = stream.read_uint32()
    return event


def _read_generic_container(stream) -> Il2CppGenericContainer:
    container = Il2CppGenericContainer()
    container.owner_index = stream.read_int32()
    if stream.version >= 106:
        container.type_argc = stream.read_uint16()
        container.is_method = stream.read_byte()
        compact = 7 + stream.generic_parameter_index_size
        if stream.generic_container_size_v106 > compact:
            stream.position += stream.generic_container_size_v106 - compact
    else:
        container.type_argc = stream.read_int32()
        container.is_method = stream.read_int32()
    container.generic_parameter_start = read_metadata_index(
        stream, stream.generic_parameter_index_size
    )
    return container


def _read_generic_parameter(stream) -> Il2CppGenericParameter:
    parameter = Il2CppGenericParameter()
    parameter.owner_index = read_metadata_index(stream, stream.generic_container_index_size)
    parameter.name_index = stream.read_uint32()
    parameter.constraints_start = stream.read_int16()
    parameter.constraints_count = stream.read_int16()
    parameter.num = stream.read_uint16()
    parameter.flags = stream.read_uint16()
    return parameter


def _read_field_ref(stream) -> Il2CppFieldRef:
    ref = Il2CppFieldRef()
    ref.type_index = read_metadata_index(stream, stream.type_index_size)
    ref.field_index = read_metadata_index(stream, stream.field_index_size)
    return ref


def _read_string_literal(stream) -> Il2CppStringLiteral:
    literal = Il2CppStringLiteral()
    literal.data_index = stream.read_int32()
    return literal


def _read_counted(stream, section: Il2CppSectionMetadata, reader):
    if section is None or section.count <= 0:
        return []
    stream.position = section.offset
    return [reader(stream) for _ in range(section.count)]


def _read_method_spec_on_generic_type(stream) -> Il2CppMethodSpecOnGenericType:
    spec = Il2CppMethodSpecOnGenericType()
    spec.method_definition_index = read_metadata_index(stream, stream.method_index_size)
    spec.class_index_index = read_metadata_index(stream, stream.generic_inst_index_size)
    return spec


def _read_generic_method_spec_on_type(stream) -> Il2CppGenericMethodSpecOnType:
    spec = Il2CppGenericMethodSpecOnType()
    spec.method_definition_index = read_metadata_index(stream, stream.method_index_size)
    spec.method_index_index = read_metadata_index(stream, stream.generic_inst_index_size)
    return spec


def _read_method_spec(stream) -> Il2CppMethodSpec:
    spec = Il2CppMethodSpec()
    spec.method_definition_index = read_metadata_index(stream, stream.method_index_size)
    spec.class_index_index = read_metadata_index(stream, stream.generic_inst_index_size)
    spec.method_index_index = read_metadata_index(stream, stream.generic_inst_index_size)
    return spec


def _read_generic_method_functions(stream) -> Il2CppGenericMethodFunctionsDefinitions:
    item = Il2CppGenericMethodFunctionsDefinitions()
    item.generic_method_index = read_metadata_index(stream, stream.generic_method_index_size)
    indices = Il2CppGenericMethodIndices()
    indices.method_index = read_metadata_index(stream, stream.method_pointer_table_index_size)
    indices.invoker_index = read_metadata_index(stream, stream.invoker_table_index_size)
    item.indices = indices
    return item


def _read_generic_method_functions_with_adjustor(stream):
    item = Il2CppGenericMethodFunctionsDefinitionsWithAdjustor()
    item.generic_method_index = read_metadata_index(stream, stream.generic_method_index_size)
    item.method_index = read_metadata_index(stream, stream.method_pointer_table_index_size)
    item.invoker_index = read_metadata_index(stream, stream.invoker_table_index_size)
    item.adjustor_thunk_index = read_metadata_index(stream, stream.adjustor_thunk_index_size)
    return item


def _read_rgctx(stream, section: Il2CppSectionMetadata):
    result = []
    if section is None or section.count <= 0:
        return result
    element_size = section.section_size // section.count if section.count else 5
    stream.position = section.offset
    for _ in range(section.count):
        start = stream.position
        rgctx_type = stream.read_byte()
        data = stream.read_uint32()
        item = Il2CppRGCTXDefinition()
        item.type_post29 = rgctx_type
        item._data = data
        item.data = Il2CppRGCTXDefinitionData(rgctx_data_dummy=data)
        stream.position = start + element_size
        result.append(item)
    return result


def apply_method_signatures(stream) -> None:
    """Copy v111 signature-blob types onto the method and parameter records."""
    section = stream.header.v38_sections.get("method_signatures")
    if section is None or section.section_size <= 0:
        return
    blob_start = section.offset
    blob_end = blob_start + section.section_size
    for method in stream.method_defs:
        if method.signature_offset < 0 or blob_start + method.signature_offset >= blob_end:
            method.return_type = -1
            continue
        stream.position = blob_start + method.signature_offset
        method.return_type = read_metadata_index(stream, stream.type_index_size)
        method.parameter_count = stream.read_byte()
        for i in range(method.parameter_count):
            type_index = read_metadata_index(stream, stream.type_index_size)
            parameter_index = method.parameter_start + i
            if 0 <= parameter_index < len(stream.parameter_defs):
                stream.parameter_defs[parameter_index].type_index = type_index


def restore_enum_element_types(stream) -> None:
    """v35+ dropped elementTypeIndex. Enums use the value__ field type."""
    for type_def in stream.type_defs:
        if not type_def.is_enum or type_def.field_start < 0:
            continue
        field_end = min(type_def.field_start + type_def.field_count, len(stream.field_defs))
        for index in range(type_def.field_start, field_end):
            field_def = stream.field_defs[index]
            if stream.get_string_from_index(field_def.name_index) == "value__":
                type_def.element_type_index = field_def.type_index
                break


def compute_v110_tokens(stream) -> None:
    """Fill tokens that v110 stopped storing on each definition."""
    for image in stream.image_defs:
        type_end = image.type_start + image.type_count
        for type_index in range(image.type_start, type_end):
            if type_index < 0 or type_index >= len(stream.type_defs):
                continue
            type_def = stream.type_defs[type_index]
            type_def.token = stream.get_entity_token(
                type_def.token, type_index, image.type_start, 0x02000000
            )
            for i in range(type_def.field_count):
                index = type_def.field_start + i
                if 0 <= index < len(stream.field_defs):
                    field_def = stream.field_defs[index]
                    field_def.token = stream.get_entity_token(
                        field_def.token, index, image.field_start, 0x04000000
                    )
            for i in range(type_def.property_count):
                index = type_def.property_start + i
                if 0 <= index < len(stream.property_defs):
                    prop = stream.property_defs[index]
                    prop.token = stream.get_entity_token(
                        prop.token, index, image.property_start, 0x17000000
                    )
            for i in range(type_def.event_count):
                index = type_def.event_start + i
                if 0 <= index < len(stream.event_defs):
                    event = stream.event_defs[index]
                    event.token = stream.get_entity_token(
                        event.token, index, image.event_start, 0x14000000
                    )
            for i in range(type_def.method_count):
                index = stream.method_definition_index(type_def, i, type_index)
                if 0 <= index < len(stream.method_defs):
                    stream.method_defs[index].token = stream.get_method_token(
                        image, type_def, type_index, index
                    )


def variable_struct_size(stream, cls):
    """Byte size of a v38+ metadata record, or None when the fixed layout applies."""
    if stream.version < 38:
        return None
    version = stream.version
    type_index = stream.type_index_size
    type_def_index = stream.type_definition_index_size
    generic_container = stream.generic_container_index_size
    parameter = stream.parameter_index_size
    event = stream.event_index_size
    interfaces = stream.interfaces_index_size
    nested = stream.nested_type_index_size
    prop = stream.property_index_size
    method = stream.method_index_size
    generic_parameter = stream.generic_parameter_index_size
    field = stream.field_index_size
    default_data = stream.default_value_data_index_size
    if cls is Il2CppImageDefinition:
        size = 4 + 4 + type_def_index + 4 + type_def_index + 4 + method + 4 + 4 + 4
        if version >= 108:
            size += 4 + 4 + 4 + type_def_index + 4
        if version >= 110:
            size += 4 + 4 + 4 + method
        return size
    if cls is Il2CppTypeDefinition:
        return (
            4 + 4 + type_index + type_index + type_index + generic_container + 4
            + field + method + event + prop + nested + interfaces + 4 + interfaces
            + 16 + 4 + (4 if version < 110 else 0)
        )
    if cls is Il2CppMethodDefinition:
        if version >= 111:
            return 4 + type_def_index + parameter + generic_container + 6 + 4
        return (
            4 + type_def_index + type_index + 4 + parameter + generic_container
            + (4 if version < 110 else 0) + 8
        )
    if cls is Il2CppParameterDefinition:
        return 4 if version >= 111 else 4 + 4 + type_index
    if cls is Il2CppRGCTXDefinition and version >= 108:
        section = stream.header.v38_sections.get("rgctx_values")
        if section is not None and section.count > 0:
            return section.section_size // section.count
        return 5
    if cls is Il2CppFieldDefinition:
        return 4 + type_index + (4 if version < 110 else 0)
    if cls is Il2CppFieldDefaultValue:
        return field + type_index + default_data
    if cls is Il2CppParameterDefaultValue:
        return parameter + type_index + default_data
    if cls is Il2CppPropertyDefinition:
        return 4 + method + method + 4 + (4 if version < 110 else 0)
    if cls is Il2CppEventDefinition:
        return 4 + type_index + method + method + method + (4 if version < 110 else 0)
    if cls is Il2CppGenericContainer:
        if version >= 106:
            return stream.generic_container_size_v106
        return 12 + generic_parameter
    if cls is Il2CppGenericParameter:
        return generic_container + 4 + 2 + 2 + 2 + 2
    if cls is Il2CppFieldRef:
        return type_index + field
    if cls is Il2CppStringLiteral:
        return 8 if version <= 31 else 4
    if cls in (Il2CppMethodSpecOnGenericType, Il2CppGenericMethodSpecOnType):
        return method + stream.generic_inst_index_size
    if cls is Il2CppMethodSpec:
        return method + stream.generic_inst_index_size + stream.generic_inst_index_size
    if cls is Il2CppGenericMethodFunctionsDefinitions:
        return (
            stream.generic_method_index_size
            + stream.method_pointer_table_index_size
            + stream.invoker_table_index_size
        )
    if cls is Il2CppGenericMethodFunctionsDefinitionsWithAdjustor:
        return (
            stream.generic_method_index_size
            + stream.method_pointer_table_index_size
            + stream.invoker_table_index_size
            + stream.adjustor_thunk_index_size
        )
    if cls is Il2CppGeneratedMethodTypeInfo:
        return 12
    if cls is Il2CppGeneratedMethodToken:
        return 4
    return None


def load_metadata_v38(stream) -> None:
    """Parse a metadata v38+ file into the Metadata object."""
    stream.header = _read_header(stream)
    _setup_index_sizes(stream)
    sections = stream.header.v38_sections
    stream.image_defs = _read_counted(stream, sections["images"], _read_image)
    # read_class keeps Il2CppAssemblyNameDefinition in place. The fast reader
    # would pull moduleToken (which follows the name) ahead of that nested struct.
    assemblies = sections["assemblies"]
    if assemblies.count:
        stream.position = assemblies.offset
        stream.assembly_defs = [
            stream.read_class(Il2CppAssemblyDefinition) for _ in range(assemblies.count)
        ]
    else:
        stream.assembly_defs = []
    stream.type_defs = _read_counted(stream, sections["type_definitions"], _read_type)
    stream.method_defs = _read_counted(stream, sections["methods"], _read_method)
    stream.parameter_defs = _read_counted(stream, sections["parameters"], _read_parameter)
    stream.field_defs = _read_counted(stream, sections["fields"], _read_field)
    if stream.version >= 111:
        apply_method_signatures(stream)

    field_defaults = _read_counted(stream, sections["field_default_values"], _read_field_default)
    parameter_defaults = _read_counted(
        stream, sections["parameter_default_values"], _read_parameter_default
    )
    stream._field_default_values_dic = stream._index_dict(field_defaults, lambda item: item.field_index)
    stream._param_default_values_dic = stream._index_dict(
        parameter_defaults, lambda item: item.parameter_index
    )
    stream.property_defs = _read_counted(stream, sections["properties"], _read_property)
    stream.interface_indices = read_metadata_index_array(
        stream, sections["interfaces"], stream.type_index_size
    )
    stream.nested_type_indices = read_metadata_index_array(
        stream, sections["nested_types"], stream.type_definition_index_size
    )
    stream.event_defs = _read_counted(stream, sections["events"], _read_event)
    stream.generic_containers = _read_counted(
        stream, sections["generic_containers"], _read_generic_container
    )
    stream.generic_parameters = _read_counted(
        stream, sections["generic_parameters"], _read_generic_parameter
    )
    stream.constraint_indices = read_metadata_index_array(
        stream, sections["generic_parameter_constraints"], stream.type_index_size
    )
    vtable = sections["vtable_methods"]
    stream.vtable_methods = stream.read_uint32_array(vtable.offset, vtable.count) if vtable.count else []
    stream.string_literals = _read_counted(stream, sections["string_literals"], _read_string_literal)
    stream.field_refs = _read_counted(stream, sections["field_refs"], _read_field_ref)
    stream.attribute_data_ranges = _read_class_array(
        stream, Il2CppCustomAttributeDataRange, sections["attribute_data_ranges"]
    )
    stream.attribute_type_ranges = []
    stream.attribute_types = []
    stream.rgctx_entries = []
    stream.rgctx_ranges = []
    stream.method_specs_on_generic_type = []
    stream.generic_method_specs_on_type = []
    stream.method_specs = []
    stream.generic_method_functions_definitions = []
    stream.generic_method_functions_definitions_with_adjustor = []
    stream.invoker_indices = []
    stream.generated_method_type_infos = []
    stream.generated_method_tokens = []
    stream.generated_methods_start = 0
    stream._generated_method_type_info = {}
    stream._build_attribute_lookup()
    if stream.version >= 108:
        stream.method_specs_on_generic_type = _read_counted(
            stream, sections["method_specs_on_generic_type"], _read_method_spec_on_generic_type
        )
        stream.generic_method_specs_on_type = _read_counted(
            stream, sections["generic_method_specs_on_type"], _read_generic_method_spec_on_type
        )
        stream.method_specs = _read_counted(stream, sections["method_specs"], _read_method_spec)
        stream.generic_method_functions_definitions = _read_counted(
            stream,
            sections["generic_method_functions_definitions"],
            _read_generic_method_functions,
        )
        stream.generic_method_functions_definitions_with_adjustor = _read_counted(
            stream,
            sections["generic_method_functions_definitions_with_adjustor"],
            _read_generic_method_functions_with_adjustor,
        )
        stream.invoker_indices = read_metadata_index_array(
            stream, sections["invoker_indices"], stream.invoker_table_index_size
        )
        stream.rgctx_ranges = _read_class_array(
            stream, Il2CppTokenRangePair, sections["rgctx_ranges"]
        )
        stream.rgctx_entries = _read_rgctx(stream, sections["rgctx_values"])
    if stream.version >= 110:
        stream.generated_method_type_infos = _read_class_array(
            stream, Il2CppGeneratedMethodTypeInfo, sections["generated_method_type_infos"]
        )
        stream.generated_method_tokens = _read_class_array(
            stream, Il2CppGeneratedMethodToken, sections["generated_method_tokens"]
        )
        stream.generated_methods_start = len(stream.method_defs) - len(stream.generated_method_tokens)
        stream._generated_method_type_info = {
            item.type_index: item for item in stream.generated_method_type_infos
        }
        compute_v110_tokens(stream)
    stream._build_lookups()
    restore_enum_element_types(stream)
    stream.metadata_usages_count = stream._calculate_metadata_usages_count()
