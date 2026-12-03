"""Port of Il2CppDumper v6.7.46 Utils/DummyAssemblyGenerator.cs (Mono.Cecil based).

Builds an in-memory Cecil-like model (see model.py) with the same construction
order and import side effects as the official generator, so that writer.py can
emit byte-identical assemblies.
"""

from __future__ import annotations

import sys
import time
import uuid
from typing import Dict, List

from ...il2cpp.enums import Il2CppTypeEnum
from ...il2cpp.structures import Il2CppArrayType, Il2CppGenericClass, Il2CppGenericInst
from ...utils.blob_value import BlobValue, Il2CppChar, Il2CppDouble, Il2CppSingle
from ..custom_attribute import CustomAttributeDataReader
from .il2cpp_dummy_dll import IL2CPP_DUMMY_DLL
from .model import (
    ArrayT, AssemblyNameRef, ByRefT, CAArg, CustomAttribute, EventDef, FieldDef, GenInstT,
    GenericParam, MethodDef, ModuleDef, ParamDef, Prim, PropertyDef, PtrT, TypeDef, TypeRef,
    import_method, import_type, try_process_primitive,
    ET_BOOLEAN, ET_CHAR, ET_I, ET_I1, ET_I2, ET_I4, ET_I8, ET_NONE, ET_OBJECT, ET_R4, ET_R8,
    ET_STRING, ET_TYPEDBYREF, ET_U, ET_U1, ET_U2, ET_U4, ET_U8, ET_VOID,
)

T = Il2CppTypeEnum

# Il2CppTypeEnum -> System type name in the Il2CppDummyDll TypeSystem
_TYPESYSTEM_NAMES = {
    int(T.IL2CPP_TYPE_OBJECT): "Object",
    int(T.IL2CPP_TYPE_VOID): "Void",
    int(T.IL2CPP_TYPE_BOOLEAN): "Boolean",
    int(T.IL2CPP_TYPE_CHAR): "Char",
    int(T.IL2CPP_TYPE_I1): "SByte",
    int(T.IL2CPP_TYPE_U1): "Byte",
    int(T.IL2CPP_TYPE_I2): "Int16",
    int(T.IL2CPP_TYPE_U2): "UInt16",
    int(T.IL2CPP_TYPE_I4): "Int32",
    int(T.IL2CPP_TYPE_U4): "UInt32",
    int(T.IL2CPP_TYPE_I): "IntPtr",
    int(T.IL2CPP_TYPE_U): "UIntPtr",
    int(T.IL2CPP_TYPE_I8): "Int64",
    int(T.IL2CPP_TYPE_U8): "UInt64",
    int(T.IL2CPP_TYPE_R4): "Single",
    int(T.IL2CPP_TYPE_R8): "Double",
    int(T.IL2CPP_TYPE_STRING): "String",
    int(T.IL2CPP_TYPE_TYPEDBYREF): "TypedReference",
}

_PRIM_CODES = frozenset({ET_BOOLEAN, ET_CHAR, ET_I1, ET_U1, ET_I2, ET_U2, ET_I4, ET_U4,
                         ET_I8, ET_U8, ET_R4, ET_R8})

# Mono.Cecil's DefaultReflectionImporter resolves typeof(System.Type) against the
# runtime the official dumper runs on (.NET 6 => System.Private.CoreLib 6.0.0.0).
SYSTEM_TYPE_ASSEMBLY = AssemblyNameRef("System.Private.CoreLib", (6, 0, 0, 0), "",
                                       bytes.fromhex("7cec85d7bea7798e"), 0)


class _FakeType:
    """`new Il2CppType { type = ... }` used by GetBlobValueTypeReference."""
    __slots__ = ("type", "byref", "datapoint")

    def __init__(self, type_enum):
        self.type = type_enum
        self.byref = 0
        self.datapoint = 0

    @property
    def type_ptr(self):
        return 0

    array = type_ptr
    generic_class = type_ptr


def box_blob_value(type_enum, value):
    """Convert a decoded blob value into the boxed CLR value the C# code holds."""
    if value is None:
        return None
    code = int(type_enum) if type_enum is not None else ET_NONE
    if code in _PRIM_CODES:
        if isinstance(value, Il2CppChar):
            return Prim(code, value.code)
        if isinstance(value, (Il2CppSingle, Il2CppDouble)):
            return Prim(code, value.value)
        if isinstance(value, bool):
            return Prim(code, bool(value))
        return Prim(code, value)
    return value


class _DummyDll:
    """The parts of Il2CppDummyDll the generator uses (types + TypeSystem)."""

    def __init__(self):
        self.module = ModuleDef("Il2CppDummyDll.dll",
                                AssemblyNameRef("Il2CppDummyDll", (1, 0, 0, 0), "", b"", 0x8004))
        corlib = AssemblyNameRef("mscorlib", (4, 0, 0, 0), "",
                                 bytes.fromhex("b77a5c561934e089"), 0)
        self.module.assembly_refs.append(corlib)
        self.corlib = corlib
        self.type_system: Dict[str, TypeRef] = {}
        for name in ("Object", "Void", "Boolean", "Char", "SByte", "Byte", "Int16", "UInt16",
                     "Int32", "UInt32", "IntPtr", "UIntPtr", "Int64", "UInt64", "Single",
                     "Double", "String", "TypedReference"):
            ref = TypeRef("System", name, self.module, corlib, False)
            try_process_primitive(ref)
            self.type_system[name] = ref
        attribute = TypeRef("System", "Attribute", self.module, corlib, False)
        self.ctors = {}
        for name in ("AddressAttribute", "FieldOffsetAttribute", "AttributeAttribute",
                     "MetadataOffsetAttribute", "TokenAttribute"):
            td = TypeDef("Il2CppDummyDll", name, 0x00100001)
            td.module = self.module
            td.base_type = attribute
            ctor = MethodDef(".ctor", 0x1886, self.type_system["Void"])
            ctor.declaring_type = td
            td.methods.append(ctor)
            self.module.types.append(td)
            self.ctors[name] = ctor


class DummyAssemblyGenerator:
    def __init__(self, executor, add_token: bool):
        self.executor = executor
        self.metadata = executor.metadata
        self.il2cpp = executor.il2cpp
        metadata = self.metadata
        il2cpp = self.il2cpp

        self.dummy = _DummyDll()
        self.string_type = self.dummy.type_system["String"]
        # AndnixSH builds System.Enum against the dummy corlib. Cecil is not
        # given a TypeSystem.Enum, and v35+ metadata stores the underlying
        # primitive in parentIndex instead of System.Enum.
        self._system_enum = TypeRef("System", "Enum", self.dummy.module, self.dummy.corlib, True)
        self.type_system = self.dummy.type_system
        self._ctor_cache: Dict[tuple, object] = {}
        self._prim_cache: Dict[tuple, object] = {}

        # (file name, bytes or ModuleDef) in official write order
        self.assemblies: List[tuple] = [("Il2CppDummyDll.dll", IL2CPP_DUMMY_DLL)]
        self.modules: List[ModuleDef] = []

        self.type_definition_dic: Dict[int, TypeDef] = {}
        self.generic_parameter_dic: Dict[int, GenericParam] = {}
        self.field_definition_dic: Dict[int, FieldDef] = {}
        self.property_definition_dic: Dict[int, PropertyDef] = {}
        self.method_definition_dic: Dict[int, MethodDef] = {}
        parameter_definition_dic: Dict[int, ParamDef] = {}
        event_definition_dic: Dict[int, EventDef] = {}

        type_defs = metadata.type_defs
        tdd = self.type_definition_dic
        gs = metadata.get_string_from_index

        # create assemblies and all types
        for image_def in metadata.image_defs:
            image_name = gs(image_def.name_index)
            aname = metadata.assembly_defs[image_def.assembly_index].aname
            assembly_name = gs(aname.name_index)
            if aname.build >= 0:
                vers = (aname.major, aname.minor, aname.build, aname.revision)
                if min(vers) < 0:
                    # new Version(...) throws ArgumentOutOfRangeException
                    raise ValueError("Version component cannot be negative: %r" % (vers,))
            else:
                vers = (3, 7, 1, 6)  # __Generated
            module = ModuleDef(image_name, AssemblyNameRef(assembly_name, vers, None, b"", 0))
            module.timestamp = int(time.time()) & 0xFFFFFFFF
            module.mvid = uuid.uuid4().bytes_le
            self.assemblies.append((image_name, module))
            self.modules.append(module)
            type_end = image_def.type_start + image_def.type_count
            for index in range(image_def.type_start, type_end):
                type_def = type_defs[index]
                td = TypeDef(gs(type_def.namespace_index), gs(type_def.name_index), type_def.flags)
                tdd[id(type_def)] = td
                if type_def.declaring_type_index == -1:
                    td.module = module
                    module.types.append(td)

        # nested types
        for image_def in metadata.image_defs:
            for index in range(image_def.type_start, image_def.type_start + image_def.type_count):
                type_def = type_defs[index]
                td = tdd[id(type_def)]
                for i in range(type_def.nested_type_count):
                    nested_index = metadata.nested_type_indices[type_def.nested_types_start + i]
                    td.add_nested(tdd[id(type_defs[nested_index])])

        token_ctor = self.dummy.ctors["TokenAttribute"]
        address_ctor = self.dummy.ctors["AddressAttribute"]
        field_offset_ctor = self.dummy.ctors["FieldOffsetAttribute"]
        metadata_offset_ctor = self.dummy.ctors["MetadataOffsetAttribute"]
        self.attribute_ctor = self.dummy.ctors["AttributeAttribute"]
        string_type = self.string_type

        def token_attribute(module, token):
            ca = CustomAttribute(self._import_dummy_ctor(module, token_ctor))
            ca.fields.append(("Token", CAArg(string_type, "0x%X" % token)))
            return ca

        # generic parameters, parent, interfaces
        for image_def in metadata.image_defs:
            for index in range(image_def.type_start, image_def.type_start + image_def.type_count):
                type_def = type_defs[index]
                td = tdd[id(type_def)]
                if add_token:
                    td.custom_attributes.append(token_attribute(td.get_module(), type_def.token))
                if type_def.generic_container_index >= 0:
                    gc = metadata.generic_containers[type_def.generic_container_index]
                    for i in range(gc.type_argc):
                        param = metadata.generic_parameters[gc.generic_parameter_start + i]
                        td.generic_parameters.append(self.create_generic_parameter(param, td))
                # v35+ enum parentIndex is the underlying primitive (Int32, ...).
                # Cecil only treats a type as an enum when its base is System.Enum.
                # Versions through 34 still take the metadata parent, which is
                # System.Enum on the Perfare-compatible builds.
                if type_def.is_enum and il2cpp.version >= 35:
                    td.base_type = import_type(td.get_module(), self._system_enum)
                elif type_def.parent_index >= 0:
                    td.base_type = self.get_type_reference(td, il2cpp.types[type_def.parent_index])
                for i in range(type_def.interfaces_count):
                    itype = il2cpp.types[metadata.interface_indices[type_def.interfaces_start + i]]
                    td.interfaces.append(self.get_type_reference(td, itype))

        # fields, methods, properties, events
        for image_def in metadata.image_defs:
            image_name = gs(image_def.name_index)
            for index in range(image_def.type_start, image_def.type_start + image_def.type_count):
                type_def = type_defs[index]
                td = tdd[id(type_def)]
                module = td.get_module()

                field_end = type_def.field_start + type_def.field_count
                for i in range(type_def.field_start, field_end):
                    field_def = metadata.field_defs[i]
                    field_type = il2cpp.types[field_def.type_index]
                    field_name = gs(field_def.name_index)
                    fd = FieldDef(field_name, field_type.attrs, self.get_type_reference(td, field_type))
                    fd.declaring_type = td
                    td.fields.append(fd)
                    self.field_definition_dic[i] = fd
                    if add_token:
                        fd.custom_attributes.append(token_attribute(module, field_def.token))
                    default = metadata.get_field_default_value_from_index(i)
                    if default is not None and default.data_index != -1:
                        ok, value = self.try_get_default_value(default.type_index, default.data_index)
                        if ok:
                            fd.constant = value
                        else:
                            ca = CustomAttribute(self._import_dummy_ctor(module, metadata_offset_ctor))
                            ca.fields.append(("Offset", CAArg(string_type, "0x%X" % value)))
                            fd.custom_attributes.append(ca)
                    if not fd.is_literal:
                        offset = il2cpp.get_field_offset_from_index(
                            index, i - type_def.field_start, i, td.is_value_type, fd.is_static)
                        if offset >= 0:
                            ca = CustomAttribute(self._import_dummy_ctor(module, field_offset_ctor))
                            ca.fields.append(("Offset", CAArg(string_type, "0x%X" % offset)))
                            fd.custom_attributes.append(ca)

                is_delegate = (td.base_type is not None
                               and td.base_type.full_name == "System.MulticastDelegate")
                for local_index in range(type_def.method_count):
                    i = metadata.method_definition_index(type_def, local_index, index)
                    method_def = metadata.method_defs[i]
                    method_name = gs(method_def.name_index)
                    md = MethodDef(method_name, method_def.flags, self._import_prim(module, "Void"))
                    md.impl_attributes = method_def.iflags & 0xFFFF
                    md.declaring_type = td
                    td.methods.append(md)
                    if method_def.generic_container_index >= 0:
                        gc = metadata.generic_containers[method_def.generic_container_index]
                        for j in range(gc.type_argc):
                            param = metadata.generic_parameters[gc.generic_parameter_start + j]
                            md.generic_parameters.append(self.create_generic_parameter(param, md))
                    return_type = self.get_type_reference_with_byref(md, il2cpp.types[method_def.return_type])
                    md.return_type = return_type
                    if add_token:
                        md.custom_attributes.append(token_attribute(module, method_def.token))
                    if md.has_body and not is_delegate:
                        if return_type.full_name == "System.Void":
                            md.body = ("ret",)
                        elif return_type.is_value_type:
                            md.body = ("valuetype", return_type)
                        else:
                            md.body = ("ldnull",)
                    self.method_definition_dic[i] = md
                    for j in range(method_def.parameter_count):
                        pindex = method_def.parameter_start + j
                        parameter_def = metadata.parameter_defs[pindex]
                        pname = gs(parameter_def.name_index)
                        ptype = il2cpp.types[parameter_def.type_index]
                        pd = ParamDef(pname, ptype.attrs, self.get_type_reference_with_byref(md, ptype))
                        md.parameters.append(pd)
                        parameter_definition_dic[pindex] = pd
                        default = metadata.get_parameter_default_value_from_index(pindex)
                        if default is not None and default.data_index != -1:
                            ok, value = self.try_get_default_value(default.type_index, default.data_index)
                            if ok:
                                pd.constant = value
                            else:
                                ca = CustomAttribute(self._import_dummy_ctor(module, metadata_offset_ctor))
                                ca.fields.append(("Offset", CAArg(string_type, "0x%X" % value)))
                                pd.custom_attributes.append(ca)
                    if not md.is_abstract:
                        method_pointer = il2cpp.get_method_pointer(image_name, method_def)
                        if method_pointer > 0:
                            ca = CustomAttribute(self._import_dummy_ctor(module, address_ctor))
                            fixed = il2cpp.get_rva(method_pointer)
                            ca.fields.append(("RVA", CAArg(string_type, "0x%X" % fixed)))
                            ca.fields.append(("Offset", CAArg(string_type, "0x%X" % il2cpp.map_vatr(method_pointer))))
                            ca.fields.append(("VA", CAArg(string_type, "0x%X" % method_pointer)))
                            if method_def.slot != 0xFFFF:
                                ca.fields.append(("Slot", CAArg(string_type, str(method_def.slot))))
                            md.custom_attributes.append(ca)

                property_end = type_def.property_start + type_def.property_count
                for i in range(type_def.property_start, property_end):
                    property_def = metadata.property_defs[i]
                    property_name = gs(property_def.name_index)
                    property_type = None
                    get_method = set_method = None
                    if property_def.get >= 0:
                        get_method = self.method_definition_dic[
                            metadata.method_definition_index(type_def, property_def.get, index)
                        ]
                        property_type = get_method.return_type
                    if property_def.set >= 0:
                        set_method = self.method_definition_dic[
                            metadata.method_definition_index(type_def, property_def.set, index)
                        ]
                        if property_type is None:
                            property_type = set_method.parameters[0].parameter_type
                    pdef = PropertyDef(property_name, property_def.attrs, property_type)
                    pdef.get_method = get_method
                    pdef.set_method = set_method
                    pdef.declaring_type = td
                    td.properties.append(pdef)
                    self.property_definition_dic[i] = pdef
                    if add_token:
                        pdef.custom_attributes.append(token_attribute(module, property_def.token))

                event_end = type_def.event_start + type_def.event_count
                for i in range(type_def.event_start, event_end):
                    event_def = metadata.event_defs[i]
                    event_name = gs(event_def.name_index)
                    event_type = il2cpp.types[event_def.type_index]
                    edef = EventDef(event_name, event_type.attrs, self.get_type_reference(td, event_type))
                    edef.declaring_type = td
                    if event_def.add >= 0:
                        edef.add_method = self.method_definition_dic[
                            metadata.method_definition_index(type_def, event_def.add, index)
                        ]
                    if event_def.remove >= 0:
                        edef.remove_method = self.method_definition_dic[
                            metadata.method_definition_index(type_def, event_def.remove, index)
                        ]
                    if event_def.raise_ >= 0:
                        edef.invoke_method = self.method_definition_dic[
                            metadata.method_definition_index(type_def, event_def.raise_, index)
                        ]
                    td.events.append(edef)
                    event_definition_dic[i] = edef
                    if add_token:
                        edef.custom_attributes.append(token_attribute(module, event_def.token))

        # custom attributes
        if il2cpp.version > 20:
            cca = self.create_custom_attribute
            for image_def in metadata.image_defs:
                for index in range(image_def.type_start, image_def.type_start + image_def.type_count):
                    type_def = type_defs[index]
                    td = tdd[id(type_def)]
                    module = td.get_module()
                    cca(image_def, type_def.custom_attribute_index, type_def.token, module, td.custom_attributes)
                    for i in range(type_def.field_start, type_def.field_start + type_def.field_count):
                        field_def = metadata.field_defs[i]
                        cca(image_def, field_def.custom_attribute_index, field_def.token, module,
                            self.field_definition_dic[i].custom_attributes)
                    for local_index in range(type_def.method_count):
                        i = metadata.method_definition_index(type_def, local_index, index)
                        method_def = metadata.method_defs[i]
                        cca(image_def, method_def.custom_attribute_index, method_def.token, module,
                            self.method_definition_dic[i].custom_attributes)
                        for j in range(method_def.parameter_count):
                            pindex = method_def.parameter_start + j
                            parameter_def = metadata.parameter_defs[pindex]
                            cca(image_def, parameter_def.custom_attribute_index, parameter_def.token,
                                module, parameter_definition_dic[pindex].custom_attributes)
                    for i in range(type_def.property_start, type_def.property_start + type_def.property_count):
                        property_def = metadata.property_defs[i]
                        cca(image_def, property_def.custom_attribute_index, property_def.token, module,
                            self.property_definition_dic[i].custom_attributes)
                    for i in range(type_def.event_start, type_def.event_start + type_def.event_count):
                        event_def = metadata.event_defs[i]
                        cca(image_def, event_def.custom_attribute_index, event_def.token, module,
                            event_definition_dic[i].custom_attributes)

    # ------------------------------------------------------------------ helpers
    def _import_dummy_ctor(self, module: ModuleDef, ctor: MethodDef):
        # Imports of the static Il2CppDummyDll attribute constructors always yield
        # equivalent references; the first import performs the AssemblyRef side effects.
        key = (id(module), id(ctor))
        ref = self._ctor_cache.get(key)
        if ref is None:
            ref = import_method(module, ctor)
            self._ctor_cache[key] = ref
        return ref

    def _import_prim(self, module: ModuleDef, name: str):
        key = (id(module), name)
        ref = self._prim_cache.get(key)
        if ref is None:
            ref = import_type(module, self.type_system[name])
            self._prim_cache[key] = ref
        return ref

    def try_get_default_value(self, type_index: int, data_index: int):
        metadata = self.metadata
        pointer = metadata.get_default_value_from_index(data_index)
        default_value_type = self.il2cpp.types[type_index]
        metadata.position = pointer
        ok, blob = self.executor.get_constant_value_from_blob(default_value_type.type, metadata)
        if ok and blob is not None:
            return True, box_blob_value(blob.il2CppTypeEnum, blob.Value)
        return False, pointer

    def create_generic_parameter(self, param, provider) -> GenericParam:
        key = id(param)
        gp = self.generic_parameter_dic.get(key)
        if gp is None:
            gp = GenericParam(self.metadata.get_string_from_index(param.name_index), provider)
            gp.attributes = param.flags & 0xFFFF
            self.generic_parameter_dic[key] = gp
            for i in range(param.constraints_count):
                il2cpp_type = self.il2cpp.types[self.metadata.constraint_indices[param.constraints_start + i]]
                gp.constraints.append(self.get_type_reference(provider, il2cpp_type))
        return gp

    def get_type_reference_with_byref(self, member, il2cpp_type):
        ref = self.get_type_reference(member, il2cpp_type)
        if il2cpp_type.byref == 1:
            return ByRefT(ref)
        return ref

    def get_type_reference(self, member, il2cpp_type):
        module = member.get_module()
        t = int(il2cpp_type.type)
        name = _TYPESYSTEM_NAMES.get(t)
        if name is not None:
            return self._import_prim(module, name)
        executor = self.executor
        il2cpp = self.il2cpp
        if t == T.IL2CPP_TYPE_CLASS or t == T.IL2CPP_TYPE_VALUETYPE:
            type_def = executor.get_type_definition_from_il2cpp_type(il2cpp_type)
            return import_type(module, self.type_definition_dic[id(type_def)])
        if t == T.IL2CPP_TYPE_ARRAY:
            array_type = il2cpp.map_vatr_class(Il2CppArrayType, il2cpp_type.array)
            ori = il2cpp.get_il2cpp_type(array_type.etype)
            return ArrayT(self.get_type_reference(member, ori), array_type.rank)
        if t == T.IL2CPP_TYPE_GENERICINST:
            gc_addr = il2cpp_type.generic_class
            cache = executor._generic_class_cache
            generic_class = cache.get(gc_addr)
            if generic_class is None:
                generic_class = il2cpp.map_vatr_class(Il2CppGenericClass, gc_addr)
                cache[gc_addr] = generic_class
            type_def = executor.get_generic_class_type_definition(generic_class)
            element = import_type(module, self.type_definition_dic[id(type_def)])
            git = GenInstT(element, element.is_value_type)
            gi_addr = generic_class.context.class_inst
            icache = executor._generic_inst_cache
            generic_inst = icache.get(gi_addr)
            if generic_inst is None:
                generic_inst = il2cpp.map_vatr_class(Il2CppGenericInst, gi_addr)
                icache[gi_addr] = generic_inst
            pointers = il2cpp.map_vatr_array(generic_inst.type_argv, generic_inst.type_argc)
            for pointer in pointers:
                git.args.append(self.get_type_reference(member, il2cpp.get_il2cpp_type(pointer)))
            return git
        if t == T.IL2CPP_TYPE_SZARRAY:
            ori = il2cpp.get_il2cpp_type(il2cpp_type.type_ptr)
            return ArrayT(self.get_type_reference(member, ori))
        if t == T.IL2CPP_TYPE_VAR:
            param = executor.get_generic_parameter_from_il2cpp_type(il2cpp_type)
            if isinstance(member, MethodDef):
                return self.create_generic_parameter(param, member.declaring_type)
            if not isinstance(member, TypeDef):
                raise TypeError("InvalidCastException: member is not a TypeDefinition")
            return self.create_generic_parameter(param, member)
        if t == T.IL2CPP_TYPE_MVAR:
            if not isinstance(member, MethodDef):
                raise TypeError("InvalidCastException: member is not a MethodDefinition")
            param = executor.get_generic_parameter_from_il2cpp_type(il2cpp_type)
            return self.create_generic_parameter(param, member)
        if t == T.IL2CPP_TYPE_PTR:
            ori = il2cpp.get_il2cpp_type(il2cpp_type.type_ptr)
            return PtrT(self.get_type_reference(member, ori))
        raise NotImplementedError("NotSupportedException: type %r" % t)

    def _import_system_type(self, module: ModuleDef) -> TypeRef:
        # module.ImportReference(typeof(Type)) via DefaultReflectionImporter
        scope = module.import_reflection_assembly_ref(SYSTEM_TYPE_ASSEMBLY)
        ref = TypeRef("", "Type", module, scope, False)
        ref.namespace = "System"
        return ref

    def create_custom_attribute(self, image_def, custom_attribute_index, token, module, custom_attributes):
        metadata = self.metadata
        attribute_index = metadata.get_custom_attribute_index(image_def, custom_attribute_index, token)
        if attribute_index < 0:
            return
        try:
            if self.il2cpp.version < 29:
                attribute_type_range = metadata.attribute_type_ranges[attribute_index]
                for i in range(attribute_type_range.count):
                    attribute_type_index = metadata.attribute_types[attribute_type_range.start + i]
                    attribute_type = self.il2cpp.types[attribute_type_index]
                    type_def = self.executor.get_type_definition_from_il2cpp_type(attribute_type)
                    td = self.type_definition_dic[id(type_def)]
                    if not self._try_restore_custom_attribute(td, module, custom_attributes):
                        method_pointer = self.executor.custom_attribute_generators[attribute_index]
                        fixed = self.il2cpp.get_rva(method_pointer)
                        ca = CustomAttribute(self._import_dummy_ctor(module, self.attribute_ctor))
                        ca.fields.append(("Name", CAArg(self.string_type, td.name)))
                        ca.fields.append(("RVA", CAArg(self.string_type, "0x%X" % fixed)))
                        ca.fields.append(("Offset", CAArg(self.string_type, "0x%X" % self.il2cpp.map_vatr(method_pointer))))
                        custom_attributes.append(ca)
            else:
                start_range = metadata.attribute_data_ranges[attribute_index]
                end_range = metadata.attribute_data_ranges[attribute_index + 1]
                metadata.position = metadata.header.attribute_data_offset + start_range.start_offset
                buff = metadata.read_bytes(end_range.start_offset - start_range.start_offset)
                reader = CustomAttributeDataReader(self.executor, buff)
                for _ in range(reader.Count):
                    ctor_index, arguments, fields, properties = reader.visit_custom_attribute_data()
                    method_definition = self.method_definition_dic[ctor_index]
                    ca = CustomAttribute(import_method(module, method_definition))
                    for index, value in arguments:
                        parameter = method_definition.parameters[index]
                        ca.ctor_args.append(self.create_custom_attribute_argument(
                            parameter.parameter_type, value, method_definition))
                    for index, value in fields:
                        fd = self.field_definition_dic[index]
                        ca.fields.append((fd.name, self.create_custom_attribute_argument(fd.field_type, value, fd)))
                    for index, value in properties:
                        pd = self.property_definition_dic[index]
                        ca.properties.append((pd.name, self.create_custom_attribute_argument(pd.property_type, value, pd)))
                    custom_attributes.append(ca)
        except Exception:
            print(f"ERROR: Error while restoring attributeIndex {attribute_index}")

    def _try_restore_custom_attribute(self, attribute_type: TypeDef, module, custom_attributes) -> bool:
        if len(attribute_type.methods) == 1 and attribute_type.name != "CompilerGeneratedAttribute":
            m = attribute_type.methods[0]
            if m.name == ".ctor" and len(m.parameters) == 0:
                custom_attributes.append(CustomAttribute(import_method(module, m)))
                return True
        return False

    def create_custom_attribute_argument(self, type_reference, blob_value: BlobValue, member) -> CAArg:
        val = blob_value.Value
        type_enum = blob_value.il2CppTypeEnum
        if type_reference.full_name == "System.Object":
            if type_enum == T.IL2CPP_TYPE_IL2CPP_TYPE_INDEX:
                module = member.get_module()
                system_type = self._import_system_type(module)
                val = CAArg(system_type, self.get_type_reference(member, val))
            else:
                val = CAArg(self._get_blob_value_type_reference(blob_value, member),
                            box_blob_value(type_enum, val))
        elif val is None:
            return CAArg(type_reference, None)
        elif isinstance(type_reference, ArrayT):
            element_type = type_reference.element
            val = [self.create_custom_attribute_argument(element_type, item, member) for item in val]
        elif type_reference.full_name == "System.Type":
            val = self.get_type_reference(member, val)
        else:
            val = box_blob_value(type_enum, val)
        return CAArg(type_reference, val)

    def _get_blob_value_type_reference(self, blob_value: BlobValue, member):
        if blob_value.EnumType is not None:
            return self.get_type_reference(member, blob_value.EnumType)
        return self.get_type_reference(member, _FakeType(blob_value.il2CppTypeEnum))
