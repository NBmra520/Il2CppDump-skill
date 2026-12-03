"""Minimal Mono.Cecil-like object model used by the DummyDll exporter.

This mirrors the parts of Mono.Cecil 0.11.4 semantics that Il2CppDumper's
DummyAssemblyGenerator relies on (import rules, IsValueType capture timing,
generic parameter positions, constant/attribute providers), so that the
pure-Python writer can reproduce Cecil's output byte for byte.
"""

from __future__ import annotations

from typing import Any, List, Optional

# ECMA-335 element types (Mono.Cecil.Metadata.ElementType)
ET_NONE = 0x00
ET_VOID = 0x01
ET_BOOLEAN = 0x02
ET_CHAR = 0x03
ET_I1 = 0x04
ET_U1 = 0x05
ET_I2 = 0x06
ET_U2 = 0x07
ET_I4 = 0x08
ET_U4 = 0x09
ET_I8 = 0x0A
ET_U8 = 0x0B
ET_R4 = 0x0C
ET_R8 = 0x0D
ET_STRING = 0x0E
ET_PTR = 0x0F
ET_BYREF = 0x10
ET_VALUETYPE = 0x11
ET_CLASS = 0x12
ET_VAR = 0x13
ET_ARRAY = 0x14
ET_GENERICINST = 0x15
ET_TYPEDBYREF = 0x16
ET_I = 0x18
ET_U = 0x19
ET_FNPTR = 0x1B
ET_OBJECT = 0x1C
ET_SZARRAY = 0x1D
ET_MVAR = 0x1E
ET_CMOD_REQD = 0x1F
ET_CMOD_OPT = 0x20
ET_SENTINEL = 0x41
ET_PINNED = 0x45
ET_TYPE = 0x50
ET_BOXED = 0x51
ET_ENUM = 0x55

TYPESPEC_ETYPES = frozenset({
    ET_ARRAY, ET_BYREF, ET_CMOD_OPT, ET_CMOD_REQD, ET_FNPTR, ET_GENERICINST,
    ET_MVAR, ET_PINNED, ET_PTR, ET_SZARRAY, ET_SENTINEL, ET_VAR,
})

# Metadata token types
TT_MODULE = 0x00000000
TT_TYPEREF = 0x01000000
TT_TYPEDEF = 0x02000000
TT_FIELD = 0x04000000
TT_METHOD = 0x06000000
TT_PARAM = 0x08000000
TT_INTERFACEIMPL = 0x09000000
TT_MEMBERREF = 0x0A000000
TT_CUSTOMATTRIBUTE = 0x0C000000
TT_PERMISSION = 0x0E000000
TT_SIGNATURE = 0x11000000
TT_EVENT = 0x14000000
TT_PROPERTY = 0x17000000
TT_MODULEREF = 0x1A000000
TT_TYPESPEC = 0x1B000000
TT_ASSEMBLY = 0x20000000
TT_ASSEMBLYREF = 0x23000000
TT_FILE = 0x26000000
TT_EXPORTEDTYPE = 0x27000000
TT_MANIFESTRESOURCE = 0x28000000
TT_GENERICPARAM = 0x2A000000
TT_METHODSPEC = 0x2B000000
TT_GENERICPARAMCONSTRAINT = 0x2C000000

# Cecil MetadataSystem primitive table: name -> (etype, is_value_type)
PRIMITIVES = {
    "Void": (ET_VOID, False),
    "Boolean": (ET_BOOLEAN, True),
    "Char": (ET_CHAR, True),
    "SByte": (ET_I1, True),
    "Byte": (ET_U1, True),
    "Int16": (ET_I2, True),
    "UInt16": (ET_U2, True),
    "Int32": (ET_I4, True),
    "UInt32": (ET_U4, True),
    "Int64": (ET_I8, True),
    "UInt64": (ET_U8, True),
    "Single": (ET_R4, True),
    "Double": (ET_R8, True),
    "String": (ET_STRING, False),
    "TypedReference": (ET_TYPEDBYREF, False),
    "IntPtr": (ET_I, True),
    "UIntPtr": (ET_U, True),
    "Object": (ET_OBJECT, False),
}


class NoValue:
    """Sentinel for an unset Constant (Cecil Mixin.NoValue)."""
    __slots__ = ()

    def __repr__(self):
        return "NoValue"


NO_VALUE = NoValue()


class Prim:
    """A boxed CLR primitive value; `code` is the ECMA element type of its runtime type."""
    __slots__ = ("code", "value")

    def __init__(self, code: int, value: Any):
        self.code = code
        self.value = value

    def __repr__(self):
        return f"Prim({self.code:#x}, {self.value!r})"


class AssemblyNameRef:
    __slots__ = ("name", "version", "culture", "public_key_token", "hash_algorithm",
                 "attributes", "public_key", "token")

    def __init__(self, name: str, version, culture: Optional[str] = None,
                 public_key_token: bytes = b"", hash_algorithm: int = 0):
        self.name = name
        self.version = tuple(version)
        self.culture = culture
        self.public_key_token = public_key_token or b""
        self.hash_algorithm = hash_algorithm
        self.attributes = 0
        self.public_key = b""
        self.token = TT_ASSEMBLYREF

    @property
    def full_name(self) -> str:
        pk = self.public_key_token.hex() if self.public_key_token else "null"
        culture = self.culture if self.culture else "neutral"
        return (f"{self.name}, Version={'.'.join(str(v) for v in self.version)}, "
                f"Culture={culture}, PublicKeyToken={pk}")

    def same_as(self, other: "AssemblyNameRef") -> bool:
        # Mono.Cecil Mixin.Equals(AssemblyNameReference, AssemblyNameReference)
        return (self is other) or (
            self.name == other.name and self.version == other.version
            and self.culture == other.culture
            and self.public_key_token == other.public_key_token)


class ModuleDef:
    """ModuleDefinition (with its AssemblyDefinition)."""
    __slots__ = ("name", "assembly_name", "types", "assembly_refs", "mvid", "timestamp",
                 "is_scope_module")

    def __init__(self, name: str, assembly_name: AssemblyNameRef):
        self.name = name
        self.assembly_name = assembly_name
        self.types: List["TypeDef"] = []
        self.assembly_refs: List[AssemblyNameRef] = []
        self.mvid = b"\x00" * 16
        self.timestamp = 0

    def import_assembly_ref(self, name: AssemblyNameRef) -> AssemblyNameRef:
        # DefaultMetadataImporter.ImportReference(AssemblyNameReference)
        for ref in self.assembly_refs:
            if name.same_as(ref):
                return ref
        ref = AssemblyNameRef(name.name, name.version, name.culture,
                              bytes(name.public_key_token), name.hash_algorithm)
        self.assembly_refs.append(ref)
        return ref

    def import_reflection_assembly_ref(self, name: AssemblyNameRef) -> AssemblyNameRef:
        # DefaultReflectionImporter.ImportReference(SR.AssemblyName): match on FullName
        fn = name.full_name
        for ref in self.assembly_refs:
            if ref.full_name == fn:
                return ref
        ref = AssemblyNameRef(name.name, name.version, name.culture,
                              bytes(name.public_key_token), name.hash_algorithm)
        self.assembly_refs.append(ref)
        return ref


class TypeRef:
    """TypeReference."""
    __slots__ = ("name", "namespace", "module", "scope", "declaring_type", "etype",
                 "value_type", "generic_param_count", "target")
    is_definition = False

    def __init__(self, namespace: str, name: str, module, scope, value_type: bool):
        self.namespace = namespace or ""
        self.name = name
        self.module = module
        self.scope = scope
        self.declaring_type = None
        self.etype = ET_NONE
        self.value_type = value_type
        self.generic_param_count = 0
        self.target = None  # resolution target (TypeDef) if known

    @property
    def is_value_type(self) -> bool:
        return self.value_type

    def get_module(self):
        return self.module

    def get_scope(self):
        if self.declaring_type is not None:
            return self.declaring_type.get_scope()
        return self.scope

    @property
    def full_name(self) -> str:
        if self.declaring_type is not None:
            return self.declaring_type.full_name + "/" + self.name
        if self.namespace:
            return self.namespace + "." + self.name
        return self.name

    def resolve(self):
        return self.target

    def element_type(self):
        return self


class TypeDef:
    """TypeDefinition."""
    __slots__ = ("name", "namespace", "attributes", "module", "declaring_type", "base_type",
                 "fields", "methods", "properties", "events", "nested_types", "interfaces",
                 "custom_attributes", "generic_parameters", "token", "fields_start",
                 "methods_start")
    is_definition = True
    etype = ET_NONE

    def __init__(self, namespace: str, name: str, attributes: int):
        self.namespace = namespace or ""
        self.name = name
        self.attributes = attributes & 0xFFFFFFFF
        self.module = None
        self.declaring_type = None
        self.base_type = None
        self.fields: List[FieldDef] = []
        self.methods: List[MethodDef] = []
        self.properties: List[PropertyDef] = []
        self.events: List[EventDef] = []
        self.nested_types: List[TypeDef] = []
        self.interfaces: List[Any] = []  # type references
        self.custom_attributes: List[CustomAttribute] = []
        self.generic_parameters: List[GenericParam] = []
        self.token = TT_TYPEDEF
        self.fields_start = 0
        self.methods_start = 0

    @property
    def is_value_type(self) -> bool:
        bt = self.base_type
        if bt is None:
            return False
        return (_is_type_of(bt, "System", "Enum")
                or (_is_type_of(bt, "System", "ValueType")
                    and not (self.name == "Enum" and self.namespace == "System")))

    @property
    def is_enum(self) -> bool:
        return self.base_type is not None and _is_type_of(self.base_type, "System", "Enum")

    def get_module(self):
        if self.module is not None:
            return self.module
        if self.declaring_type is not None:
            return self.declaring_type.get_module()
        return None

    def get_scope(self):
        if self.declaring_type is not None:
            return self.declaring_type.get_scope()
        return self.module

    @property
    def full_name(self) -> str:
        if self.declaring_type is not None:
            return self.declaring_type.full_name + "/" + self.name
        if self.namespace:
            return self.namespace + "." + self.name
        return self.name

    @property
    def generic_param_count(self) -> int:
        return len(self.generic_parameters)

    def resolve(self):
        return self

    def element_type(self):
        return self

    def add_nested(self, nested: "TypeDef") -> None:
        nested.declaring_type = self
        self.nested_types.append(nested)

    def enum_underlying_type(self):
        for f in self.fields:
            if not (f.attributes & 0x10):
                return f.field_type
        raise ValueError("enum has no instance field")


def _is_type_of(t, ns: str, name: str) -> bool:
    return t.name == name and t.namespace == ns


class GenericParam:
    """GenericParameter."""
    __slots__ = ("name", "owner", "attributes", "constraints", "etype", "token")
    is_definition = False
    namespace = ""
    value_type = False
    is_value_type = False

    def __init__(self, name: str, owner):
        self.name = name
        self.owner = owner
        self.attributes = 0
        self.constraints: List[Any] = []
        self.etype = ET_MVAR if isinstance(owner, MethodDef) else ET_VAR
        self.token = TT_GENERICPARAM

    @property
    def position(self) -> int:
        try:
            gps = self.owner.generic_parameters
            for i, gp in enumerate(gps):
                if gp is self:
                    return i
        except AttributeError:
            pass
        return -1

    def get_module(self):
        return self.owner.get_module()

    def get_scope(self):
        if isinstance(self.owner, MethodDef):
            return self.owner.declaring_type.get_scope()
        return self.owner.get_scope()

    @property
    def declaring_type(self):
        return self.owner if not isinstance(self.owner, MethodDef) else None

    @property
    def full_name(self) -> str:
        return self.name

    def element_type(self):
        return self

    def resolve(self):
        return None


class TypeSpec:
    """Base for TypeSpecification-derived types."""
    __slots__ = ("element",)
    is_definition = False
    value_type = False
    is_value_type = False

    @property
    def name(self):
        return self.element.name

    @property
    def namespace(self):
        return self.element.namespace

    def get_module(self):
        return self.element.get_module()

    def get_scope(self):
        return self.element.get_scope()

    @property
    def declaring_type(self):
        return self.element.declaring_type

    def element_type(self):
        return self.element.element_type()

    def resolve(self):
        return None


class ArrayT(TypeSpec):
    __slots__ = ("rank",)
    etype = ET_ARRAY

    def __init__(self, element, rank: int = 1):
        self.element = element
        self.rank = rank

    @property
    def is_vector(self) -> bool:
        return self.rank == 1

    @property
    def name(self):
        return self.element.name + ("[]" if self.rank == 1 else "[" + "," * (self.rank - 1) + "]")

    @property
    def full_name(self) -> str:
        return self.element.full_name + ("[]" if self.rank == 1 else "[" + "," * (self.rank - 1) + "]")


class ByRefT(TypeSpec):
    __slots__ = ()
    etype = ET_BYREF

    def __init__(self, element):
        self.element = element

    @property
    def name(self):
        return self.element.name + "&"

    @property
    def full_name(self) -> str:
        return self.element.full_name + "&"


class PtrT(TypeSpec):
    __slots__ = ()
    etype = ET_PTR

    def __init__(self, element):
        self.element = element

    @property
    def name(self):
        return self.element.name + "*"

    @property
    def full_name(self) -> str:
        return self.element.full_name + "*"


class GenInstT(TypeSpec):
    __slots__ = ("args", "value_type")
    etype = ET_GENERICINST

    def __init__(self, element, value_type: bool):
        self.element = element
        self.args: List[Any] = []
        self.value_type = value_type  # captured at construction like Cecil

    @property
    def is_value_type(self) -> bool:
        return self.value_type

    @property
    def full_name(self) -> str:
        return self.element.full_name + "<" + ",".join(a.full_name for a in self.args) + ">"


class FieldDef:
    __slots__ = ("name", "attributes", "field_type", "constant", "custom_attributes",
                 "declaring_type", "token")

    def __init__(self, name: str, attributes: int, field_type):
        self.name = name
        self.attributes = attributes & 0xFFFF
        self.field_type = field_type
        self.constant = NO_VALUE
        self.custom_attributes: List[CustomAttribute] = []
        self.declaring_type = None
        self.token = TT_FIELD

    def get_module(self):
        return self.declaring_type.get_module()

    @property
    def is_literal(self):
        return bool(self.attributes & 0x40)

    @property
    def is_static(self):
        return bool(self.attributes & 0x10)


class ParamDef:
    __slots__ = ("name", "attributes", "parameter_type", "constant", "custom_attributes",
                 "token")

    def __init__(self, name: str, attributes: int, parameter_type):
        self.name = name
        self.attributes = attributes & 0xFFFF
        self.parameter_type = parameter_type
        self.constant = NO_VALUE
        self.custom_attributes: List[CustomAttribute] = []
        self.token = TT_PARAM


class MethodDef:
    __slots__ = ("name", "attributes", "impl_attributes", "return_type", "parameters",
                 "generic_parameters", "custom_attributes", "declaring_type", "has_this",
                 "body", "token")
    is_definition = True
    explicit_this = False
    calling_convention = 0

    def __init__(self, name: str, attributes: int, return_type):
        self.name = name
        self.attributes = attributes & 0xFFFF
        self.impl_attributes = 0
        self.return_type = return_type
        self.parameters: List[ParamDef] = []
        self.generic_parameters: List[GenericParam] = []
        self.custom_attributes: List[CustomAttribute] = []
        self.declaring_type = None
        self.has_this = not (self.attributes & 0x10)
        self.body = None  # None or (kind, type)
        self.token = TT_METHOD

    def get_module(self):
        return self.declaring_type.get_module()

    @property
    def has_body(self) -> bool:
        a = self.attributes
        i = self.impl_attributes
        return ((a & 0x0400) == 0 and (a & 0x2000) == 0 and (i & 0x1000) == 0
                and (i & 0x0001) == 0 and (i & 0x0004) == 0 and (i & 0x0003) == 0)

    @property
    def is_abstract(self) -> bool:
        return bool(self.attributes & 0x0400)

    @property
    def param_types(self):
        return [p.parameter_type for p in self.parameters]


class MethodRef:
    """Imported MethodReference."""
    __slots__ = ("name", "declaring_type", "return_type", "param_types", "has_this",
                 "explicit_this", "calling_convention", "generic_param_count", "token")
    is_definition = False

    def __init__(self, name, declaring_type, has_this, explicit_this, calling_convention):
        self.name = name
        self.declaring_type = declaring_type
        self.has_this = has_this
        self.explicit_this = explicit_this
        self.calling_convention = calling_convention
        self.return_type = None
        self.param_types: List[Any] = []
        self.generic_param_count = 0
        self.token = TT_MEMBERREF


class PropertyDef:
    __slots__ = ("name", "attributes", "property_type", "get_method", "set_method",
                 "custom_attributes", "declaring_type", "token")

    def __init__(self, name: str, attributes: int, property_type):
        self.name = name
        self.attributes = attributes & 0xFFFF
        self.property_type = property_type
        self.get_method: Optional[MethodDef] = None
        self.set_method: Optional[MethodDef] = None
        self.custom_attributes: List[CustomAttribute] = []
        self.declaring_type = None
        self.token = TT_PROPERTY

    def get_module(self):
        return self.declaring_type.get_module()

    @property
    def has_this(self) -> bool:
        if self.get_method is not None:
            return self.get_method.has_this
        if self.set_method is not None:
            return self.set_method.has_this
        return False

    def sig_parameters(self):
        if self.get_method is not None:
            return list(self.get_method.parameters)
        if self.set_method is not None:
            ps = self.set_method.parameters
            return list(ps[:len(ps) - 1]) if len(ps) > 1 else []
        return []


class EventDef:
    __slots__ = ("name", "attributes", "event_type", "add_method", "remove_method",
                 "invoke_method", "custom_attributes", "declaring_type", "token")

    def __init__(self, name: str, attributes: int, event_type):
        self.name = name
        self.attributes = attributes & 0xFFFF
        self.event_type = event_type
        self.add_method = None
        self.remove_method = None
        self.invoke_method = None
        self.custom_attributes: List[CustomAttribute] = []
        self.declaring_type = None
        self.token = TT_EVENT

    def get_module(self):
        return self.declaring_type.get_module()


class CAArg:
    """CustomAttributeArgument."""
    __slots__ = ("type", "value")

    def __init__(self, type_, value):
        self.type = type_
        self.value = value


class CustomAttribute:
    __slots__ = ("constructor", "ctor_args", "fields", "properties")

    def __init__(self, constructor):
        self.constructor = constructor
        self.ctor_args: List[CAArg] = []
        self.fields: List[tuple] = []      # (name, CAArg)
        self.properties: List[tuple] = []  # (name, CAArg)


# ---------------------------------------------------------------------------
# Import helpers (DefaultMetadataImporter)


def try_process_primitive(ref: TypeRef) -> None:
    if ref.namespace != "System":
        return
    if not isinstance(ref.scope, AssemblyNameRef):
        return
    data = PRIMITIVES.get(ref.name)
    if data is None:
        return
    ref.etype, ref.value_type = data


def import_type(module: ModuleDef, t):
    """ModuleDefinition.ImportReference(TypeReference)."""
    if t.get_module() is module:
        return t
    return _import_type(module, t)


def _import_scope(module: ModuleDef, t):
    scope = t.get_scope()
    if isinstance(scope, AssemblyNameRef):
        return module.import_assembly_ref(scope)
    if isinstance(scope, ModuleDef):
        if scope is module:
            return scope
        return module.import_assembly_ref(scope.assembly_name)
    raise NotImplementedError("unsupported scope")


def _import_type(module: ModuleDef, t):
    et = t.etype
    if et in TYPESPEC_ETYPES:
        return _import_type_spec(module, t)
    ref = TypeRef(t.namespace, t.name, module, _import_scope(module, t), t.is_value_type)
    try_process_primitive(ref)
    if t.declaring_type is not None:
        ref.declaring_type = _import_type(module, t.declaring_type)
    ref.generic_param_count = t.generic_param_count
    ref.target = t.resolve()
    return ref


def _import_type_spec(module: ModuleDef, t):
    et = t.etype
    if et == ET_ARRAY:
        return ArrayT(_import_type(module, t.element), t.rank)
    if et == ET_PTR:
        return PtrT(_import_type(module, t.element))
    if et == ET_BYREF:
        return ByRefT(_import_type(module, t.element))
    if et == ET_GENERICINST:
        element = _import_type(module, t.element)
        inst = GenInstT(element, element.is_value_type)
        for a in t.args:
            inst.args.append(_import_type(module, a))
        return inst
    # VAR / MVAR without an import generic context cannot be imported
    raise NotImplementedError("cannot import generic parameter without context")


def import_method(module: ModuleDef, m):
    """ModuleDefinition.ImportReference(MethodReference)."""
    if isinstance(m, MethodDef):
        if m.get_module() is module:
            return m
    declaring = _import_type(module, m.declaring_type)
    ref = MethodRef(m.name, declaring, m.has_this, m.explicit_this, m.calling_convention)
    if isinstance(m, MethodDef):
        ref.generic_param_count = len(m.generic_parameters)
        src_params = m.param_types
    else:
        ref.generic_param_count = m.generic_param_count
        src_params = m.param_types
    ref.return_type = _import_type(module, m.return_type)
    ref.param_types = [_import_type(module, p) for p in src_params]
    return ref
