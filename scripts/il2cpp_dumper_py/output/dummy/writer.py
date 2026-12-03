"""Pure-Python ECMA-335 assembly writer.

A port of the Mono.Cecil 0.11.4 write path (MetadataBuilder, SignatureWriter,
CodeWriter, ImageWriter, heap buffers) restricted to the features used by
Il2CppDumper's DummyAssemblyGenerator.  Row/heap ordering, deduplication,
string-heap suffix merging, tiny-body folding and PE layout follow Cecil
exactly so the output matches Cecil byte for byte (apart from the per-run
MVID and PE timestamp, which Cecil also randomises).
"""

from __future__ import annotations

import struct
from typing import Dict, List

from .model import (
    ArrayT, AssemblyNameRef, ByRefT, CAArg, GenInstT, GenericParam, MethodDef, MethodRef,
    ModuleDef, NO_VALUE, Prim, PtrT, TypeDef, TypeRef, TYPESPEC_ETYPES,
    ET_ARRAY, ET_BOOLEAN, ET_BOXED, ET_BYREF, ET_CHAR, ET_CLASS, ET_ENUM, ET_GENERICINST,
    ET_I, ET_I1, ET_I2, ET_I4, ET_I8, ET_MVAR, ET_NONE, ET_OBJECT, ET_PTR, ET_R4, ET_R8,
    ET_STRING, ET_SZARRAY, ET_TYPE, ET_U, ET_U1, ET_U2, ET_U4, ET_U8, ET_VALUETYPE, ET_VAR,
    TT_ASSEMBLY, TT_ASSEMBLYREF, TT_EVENT, TT_FIELD, TT_GENERICPARAM,
    TT_GENERICPARAMCONSTRAINT, TT_INTERFACEIMPL, TT_MEMBERREF, TT_METHOD, TT_METHODSPEC,
    TT_MODULE, TT_MODULEREF, TT_PARAM, TT_PROPERTY, TT_SIGNATURE, TT_TYPEDEF, TT_TYPEREF,
    TT_TYPESPEC, TT_FILE, TT_EXPORTEDTYPE, TT_MANIFESTRESOURCE, TT_PERMISSION,
)

# Table ids
T_MODULE = 0x00
T_TYPEREF = 0x01
T_TYPEDEF = 0x02
T_FIELD = 0x04
T_METHOD = 0x06
T_PARAM = 0x08
T_INTERFACEIMPL = 0x09
T_MEMBERREF = 0x0A
T_CONSTANT = 0x0B
T_CUSTOMATTRIBUTE = 0x0C
T_FIELDMARSHAL = 0x0D
T_DECLSECURITY = 0x0E
T_CLASSLAYOUT = 0x0F
T_FIELDLAYOUT = 0x10
T_STANDALONESIG = 0x11
T_EVENTMAP = 0x12
T_EVENT = 0x14
T_PROPERTYMAP = 0x15
T_PROPERTY = 0x17
T_METHODSEMANTICS = 0x18
T_METHODIMPL = 0x19
T_MODULEREF = 0x1A
T_TYPESPEC = 0x1B
T_IMPLMAP = 0x1C
T_FIELDRVA = 0x1D
T_ASSEMBLY = 0x20
T_ASSEMBLYREF = 0x23
T_FILE = 0x26
T_EXPORTEDTYPE = 0x27
T_MANIFESTRESOURCE = 0x28
T_NESTEDCLASS = 0x29
T_GENERICPARAM = 0x2A
T_METHODSPEC = 0x2B
T_GENERICPARAMCONSTRAINT = 0x2C
TABLE_COUNT = 58

# Coded index descriptors: (bits, tables, tag map token_type -> tag)
CI_TYPEDEFORREF = (2, (T_TYPEDEF, T_TYPEREF, T_TYPESPEC),
                   {TT_TYPEDEF: 0, TT_TYPEREF: 1, TT_TYPESPEC: 2})
CI_HASCONSTANT = (2, (T_FIELD, T_PARAM, T_PROPERTY),
                  {TT_FIELD: 0, TT_PARAM: 1, TT_PROPERTY: 2})
CI_HASCUSTOMATTRIBUTE = (5, (T_METHOD, T_FIELD, T_TYPEREF, T_TYPEDEF, T_PARAM, T_INTERFACEIMPL,
                             T_MEMBERREF, T_MODULE, T_DECLSECURITY, T_PROPERTY, T_EVENT,
                             T_STANDALONESIG, T_MODULEREF, T_TYPESPEC, T_ASSEMBLY, T_ASSEMBLYREF,
                             T_FILE, T_EXPORTEDTYPE, T_MANIFESTRESOURCE, T_GENERICPARAM,
                             T_GENERICPARAMCONSTRAINT, T_METHODSPEC),
                         {TT_METHOD: 0, TT_FIELD: 1, TT_TYPEREF: 2, TT_TYPEDEF: 3, TT_PARAM: 4,
                          TT_INTERFACEIMPL: 5, TT_MEMBERREF: 6, TT_MODULE: 7, TT_PERMISSION: 8,
                          TT_PROPERTY: 9, TT_EVENT: 10, TT_SIGNATURE: 11, TT_MODULEREF: 12,
                          TT_TYPESPEC: 13, TT_ASSEMBLY: 14, TT_ASSEMBLYREF: 15, TT_FILE: 16,
                          TT_EXPORTEDTYPE: 17, TT_MANIFESTRESOURCE: 18, TT_GENERICPARAM: 19,
                          TT_GENERICPARAMCONSTRAINT: 20, TT_METHODSPEC: 21})
CI_HASFIELDMARSHAL = (1, (T_FIELD, T_PARAM), {TT_FIELD: 0, TT_PARAM: 1})
CI_HASDECLSECURITY = (2, (T_TYPEDEF, T_METHOD, T_ASSEMBLY),
                      {TT_TYPEDEF: 0, TT_METHOD: 1, TT_ASSEMBLY: 2})
CI_MEMBERREFPARENT = (3, (T_TYPEDEF, T_TYPEREF, T_MODULEREF, T_METHOD, T_TYPESPEC),
                      {TT_TYPEDEF: 0, TT_TYPEREF: 1, TT_MODULEREF: 2, TT_METHOD: 3,
                       TT_TYPESPEC: 4})
CI_HASSEMANTICS = (1, (T_EVENT, T_PROPERTY), {TT_EVENT: 0, TT_PROPERTY: 1})
CI_METHODDEFORREF = (1, (T_METHOD, T_MEMBERREF), {TT_METHOD: 0, TT_MEMBERREF: 1})
CI_MEMBERFORWARDED = (1, (T_FIELD, T_METHOD), {TT_FIELD: 0, TT_METHOD: 1})
CI_IMPLEMENTATION = (2, (T_FILE, T_ASSEMBLYREF, T_EXPORTEDTYPE),
                     {TT_FILE: 0, TT_ASSEMBLYREF: 1, TT_EXPORTEDTYPE: 2})
CI_CUSTOMATTRIBUTETYPE = (3, (T_METHOD, T_MEMBERREF), {TT_METHOD: 2, TT_MEMBERREF: 3})
CI_RESOLUTIONSCOPE = (2, (T_MODULE, T_MODULEREF, T_ASSEMBLYREF, T_TYPEREF),
                      {TT_MODULE: 0, TT_MODULEREF: 1, TT_ASSEMBLYREF: 2, TT_TYPEREF: 3})
CI_TYPEORMETHODDEF = (1, (T_TYPEDEF, T_METHOD), {TT_TYPEDEF: 0, TT_METHOD: 1})


def compress(token: int, ci) -> int:
    rid = token & 0x00FFFFFF
    if rid == 0:
        return 0
    bits, _tables, tags = ci
    tag = tags.get(token & 0xFF000000)
    if tag is None:
        raise ValueError("bad token for coded index")
    return (rid << bits) | tag


def write_compressed_uint32(buf: bytearray, value: int) -> None:
    value &= 0xFFFFFFFF
    if value < 0x80:
        buf.append(value)
    elif value < 0x4000:
        buf.append(0x80 | (value >> 8))
        buf.append(value & 0xFF)
    else:
        buf.append(((value >> 24) | 0xC0) & 0xFF)
        buf.append((value >> 16) & 0xFF)
        buf.append((value >> 8) & 0xFF)
        buf.append(value & 0xFF)


def write_compressed_int32(buf: bytearray, value: int) -> None:
    if value >= 0:
        write_compressed_uint32(buf, (value << 1) & 0xFFFFFFFF)
        return
    if value > -0x40:
        value = 0x40 + value
    elif value >= -0x2000:
        value = 0x2000 + value
    elif value >= -0x20000000:
        value = 0x20000000 + value
    write_compressed_uint32(buf, ((value << 1) | 1) & 0xFFFFFFFF)


def dotnet_utf8(s: str) -> bytes:
    """Encoding.UTF8.GetBytes (lone surrogates become U+FFFD)."""
    try:
        return s.encode("utf-8")
    except UnicodeEncodeError:
        return s.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace").encode("utf-8")


def dotnet_utf16(s: str) -> bytes:
    """Encoding.Unicode.GetBytes."""
    try:
        return s.encode("utf-16-le")
    except UnicodeEncodeError:
        return s.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace").encode("utf-16-le")


def _utf16_units(s: str) -> str:
    """Represent s as a string of UTF-16 code units (for ordinal comparisons)."""
    if s.isascii() or max(s) <= "\uffff":
        return s
    b = s.encode("utf-16-le", "surrogatepass")
    return "".join(chr(u) for u in struct.unpack("<%dH" % (len(b) // 2), b))


_SUFFIX_SENTINEL = "\U00010000"


def _prim_bytes(value) -> bytes:
    """SignatureWriter.WritePrimitiveValue for a Prim."""
    if not isinstance(value, Prim):
        raise TypeError("primitive value expected: %r" % (value,))
    c = value.code
    v = value.value
    if c == ET_BOOLEAN:
        return b"\x01" if v else b"\x00"
    if c == ET_U1:
        return struct.pack("<B", v & 0xFF)
    if c == ET_I1:
        return struct.pack("<b", v)
    if c == ET_I2:
        return struct.pack("<h", v)
    if c == ET_U2:
        return struct.pack("<H", v & 0xFFFF)
    if c == ET_CHAR:
        return struct.pack("<H", v & 0xFFFF)
    if c == ET_I4:
        return struct.pack("<i", v)
    if c == ET_U4:
        return struct.pack("<I", v & 0xFFFFFFFF)
    if c == ET_R4:
        return struct.pack("<f", v)
    if c == ET_I8:
        return struct.pack("<q", v)
    if c == ET_U8:
        return struct.pack("<Q", v & 0xFFFFFFFFFFFFFFFF)
    if c == ET_R8:
        return struct.pack("<d", v)
    raise TypeError("unsupported primitive %#x" % c)


def _constant_etype_of_value(value) -> int:
    """MetadataBuilder.GetConstantType(Type) using the boxed value's CLR type."""
    if isinstance(value, str):
        return ET_STRING
    if isinstance(value, Prim) and value.code in (ET_BOOLEAN, ET_U1, ET_I1, ET_CHAR, ET_I2,
                                                    ET_U2, ET_I4, ET_U4, ET_I8, ET_U8,
                                                    ET_R4, ET_R8):
        return value.code
    raise TypeError("unsupported constant type: %r" % (value,))


def _is_type_of(t, ns, name):
    return t.name == name and t.namespace == ns


class CodeBuffer:
    """Mono.Cecil ByteBuffer semantics: `length` is the high-water mark, Align only
    advances the position, so bytes of folded tiny bodies can survive."""
    __slots__ = ("buf", "position", "length")

    def __init__(self):
        self.buf = bytearray()
        self.position = 0
        self.length = 0

    def write(self, data: bytes) -> None:
        end = self.position + len(data)
        if end > len(self.buf):
            self.buf.extend(b"\x00" * (end - len(self.buf)))
        self.buf[self.position:end] = data
        self.position = end
        if end > self.length:
            self.length = end

    def align(self, a: int) -> None:
        a -= 1
        end = (self.position + a) & ~a
        if end > len(self.buf):
            self.buf.extend(b"\x00" * (end - len(self.buf)))
        self.position = end
        if end > self.length:
            self.length = end

    def getvalue(self) -> bytes:
        return bytes(self.buf[:self.length])


class MetadataBuilder:
    def __init__(self, module: ModuleDef):
        self.module = module
        self.strings: Dict[str, int] = {}
        self.blob = bytearray(b"\x00")
        self.blob_map: Dict[bytes, int] = {}
        self.guid = bytearray()
        self.guid_map: Dict[bytes, int] = {}
        self.tables: List[list] = [None] * TABLE_COUNT
        self.type_ref_map: Dict[tuple, int] = {}
        self.type_spec_map: Dict[int, int] = {}
        self.member_ref_map: Dict[tuple, int] = {}
        self.generic_parameters: List[GenericParam] = []
        self.code = CodeBuffer()
        self.code_base = 0x2050  # text_rva + IAT(8) + CLIHeader(0x48), I386
        self.tiny_bodies: Dict[bytes, int] = {}
        self.standalone_sigs: Dict[int, int] = {}
        self.type_rid = 1
        self.field_rid = 1
        self.method_rid = 1
        self.param_rid = 1
        self.property_rid = 1
        self.event_rid = 1

    # ----------------------------------------------------------------- heaps
    def table(self, tid: int) -> list:
        t = self.tables[tid]
        if t is None:
            t = self.tables[tid] = []
        return t

    def add_row(self, tid: int, row) -> int:
        t = self.table(tid)
        t.append(row)
        return len(t)

    def string_index(self, s) -> int:
        if not s:
            return 0
        idx = self.strings.get(s)
        if idx is None:
            idx = len(self.strings) + 1
            self.strings[s] = idx
        return idx

    def blob_index(self, data) -> int:
        if not data:
            return 0
        data = bytes(data)
        idx = self.blob_map.get(data)
        if idx is not None:
            return idx
        idx = len(self.blob)
        write_compressed_uint32(self.blob, len(data))
        self.blob += data
        self.blob_map[data] = idx
        return idx

    def guid_index(self, g: bytes) -> int:
        idx = self.guid_map.get(g)
        if idx is not None:
            return idx
        idx = len(self.guid_map) + 1
        self.guid += g
        self.guid_map[g] = idx
        return idx

    # ---------------------------------------------------------------- tokens
    def lookup_token(self, provider) -> int:
        if isinstance(provider, (TypeDef, MethodDef)):
            return provider.token
        if isinstance(provider, MethodRef):
            return self.get_member_ref_token(provider)
        return self.get_type_token(provider)

    def get_type_token(self, t) -> int:
        if t is None:
            return 0
        if t.is_definition:
            return t.token
        if t.etype in TYPESPEC_ETYPES:
            return self.get_type_spec_token(t)
        return self.get_type_ref_token(t)

    def get_type_spec_token(self, t) -> int:
        sig = bytearray()
        self.write_type_signature(sig, t)
        row = self.blob_index(sig)
        tok = self.type_spec_map.get(row)
        if tok is not None:
            return tok
        tok = TT_TYPESPEC | self.add_row(T_TYPESPEC, row)
        self.type_spec_map[row] = tok
        return tok

    def get_type_ref_token(self, t) -> int:
        row = self.create_type_ref_row(t)
        tok = self.type_ref_map.get(row)
        if tok is None:
            tok = TT_TYPEREF | self.add_row(T_TYPEREF, row)
            self.type_ref_map[row] = tok
        return tok

    def create_type_ref_row(self, t):
        scope_token = self.get_scope_token(t)
        return (compress(scope_token, CI_RESOLUTIONSCOPE), self.string_index(t.name),
                self.string_index(t.namespace))

    def get_scope_token(self, t) -> int:
        if t.declaring_type is not None:
            return self.get_type_ref_token(t.declaring_type)
        scope = t.get_scope()
        if scope is None:
            return 0
        if isinstance(scope, ModuleDef):
            return TT_MODULE | 1
        return scope.token

    def get_member_ref_token(self, m: MethodRef) -> int:
        parent = compress(self.get_type_token(m.declaring_type), CI_MEMBERREFPARENT)
        name = self.string_index(m.name)
        sig = bytearray()
        self.write_method_signature(sig, m)
        row = (parent, name, self.blob_index(sig))
        tok = self.member_ref_map.get(row)
        if tok is None:
            tok = TT_MEMBERREF | self.add_row(T_MEMBERREF, row)
            self.member_ref_map[row] = tok
        return tok

    # ------------------------------------------------------------ signatures
    def type_def_or_ref_coded(self, t) -> int:
        return compress(self.lookup_token(t), CI_TYPEDEFORREF)

    def write_method_signature(self, sig: bytearray, m) -> None:
        cc = m.calling_convention
        if m.has_this:
            cc |= 0x20
        if m.explicit_this:
            cc |= 0x40
        if isinstance(m, MethodDef):
            arity = len(m.generic_parameters)
            params = m.param_types
        else:
            arity = m.generic_param_count
            params = m.param_types
        if arity > 0:
            cc |= 0x10
        sig.append(cc & 0xFF)
        if arity > 0:
            write_compressed_uint32(sig, arity)
        write_compressed_uint32(sig, len(params))
        self.write_type_signature(sig, m.return_type)
        for p in params:
            self.write_type_signature(sig, p)

    def write_type_signature(self, sig: bytearray, t) -> None:
        if t is None:
            raise ValueError("null type in signature")
        et = t.etype
        if et == ET_VAR or et == ET_MVAR:
            sig.append(et)
            pos = t.position
            if pos == -1:
                raise NotImplementedError("generic parameter without owner position")
            write_compressed_uint32(sig, pos)
        elif et == ET_GENERICINST:
            sig.append(ET_GENERICINST)
            sig.append(ET_VALUETYPE if t.is_value_type else ET_CLASS)
            write_compressed_uint32(sig, self.type_def_or_ref_coded(t.element))
            write_compressed_uint32(sig, len(t.args))
            for a in t.args:
                self.write_type_signature(sig, a)
        elif et == ET_PTR or et == ET_BYREF:
            sig.append(et)
            self.write_type_signature(sig, t.element)
        elif et == ET_ARRAY:
            if t.is_vector:
                sig.append(ET_SZARRAY)
                self.write_type_signature(sig, t.element)
            else:
                sig.append(ET_ARRAY)
                self.write_type_signature(sig, t.element)
                write_compressed_uint32(sig, t.rank)
                write_compressed_uint32(sig, 0)  # sizes
                write_compressed_uint32(sig, 0)  # lower bounds
        elif et == ET_NONE:
            sig.append(ET_VALUETYPE if t.is_value_type else ET_CLASS)
            write_compressed_uint32(sig, self.type_def_or_ref_coded(t))
        else:
            sig.append(et)

    def field_signature(self, field_type) -> bytearray:
        sig = bytearray(b"\x06")
        self.write_type_signature(sig, field_type)
        return sig

    def property_signature(self, prop) -> bytearray:
        sig = bytearray()
        cc = 0x08
        if prop.has_this:
            cc |= 0x20
        params = prop.sig_parameters()
        sig.append(cc)
        write_compressed_uint32(sig, len(params))
        self.write_type_signature(sig, prop.property_type)
        for p in params:
            self.write_type_signature(sig, p.parameter_type)
        return sig

    # -------------------------------------------------- custom attribute blob
    def custom_attribute_signature(self, ca) -> bytearray:
        sig = bytearray(b"\x01\x00")
        if ca.ctor_args:
            ctor = ca.constructor
            ptypes = ctor.param_types
            if len(ptypes) != len(ca.ctor_args):
                raise ValueError("custom attribute argument count mismatch")
            for ptype, arg in zip(ptypes, ca.ctor_args):
                self.ca_fixed_arg(sig, ptype, arg)
        count = len(ca.fields) + len(ca.properties)
        sig += struct.pack("<H", count)
        for name, arg in ca.fields:
            self.ca_named_arg(sig, 0x53, name, arg)
        for name, arg in ca.properties:
            self.ca_named_arg(sig, 0x54, name, arg)
        return sig

    def ca_fixed_arg(self, sig, t, arg) -> None:
        if t.etype == ET_ARRAY:
            self.ca_fixed_array_arg(sig, t, arg)
            return
        self.ca_element(sig, t, arg)

    def ca_fixed_array_arg(self, sig, t, arg) -> None:
        values = arg.value
        if not isinstance(values, list):
            sig += b"\xff\xff\xff\xff"
            return
        sig += struct.pack("<i", len(values))
        if not values:
            return
        et = t.element
        for v in values:
            self.ca_element(sig, et, v)

    def ca_element(self, sig, t, arg) -> None:
        if t.etype == ET_ARRAY:
            self.ca_fixed_array_arg(sig, t, arg)
            return
        if t.etype == ET_OBJECT:
            arg = arg.value
            if not isinstance(arg, CAArg):
                raise TypeError("boxed attribute argument expected")
            t = arg.type
            self.ca_field_or_prop_type(sig, t)
            self.ca_element(sig, t, arg)
            return
        self.ca_value(sig, t, arg.value)

    def ca_value(self, sig, t, value) -> None:
        et = t.etype
        if et == ET_STRING:
            if value is None:
                sig.append(0xFF)
            else:
                self.write_utf8_string(sig, value)
        elif et == ET_NONE:
            if _is_type_of(t, "System", "Type"):
                self.write_type_reference(sig, value)
            else:
                td = t.resolve()
                if td is None or not td.is_enum:
                    raise ValueError("cannot resolve enum type %s" % t.full_name)
                self.ca_value(sig, td.enum_underlying_type(), value)
        else:
            sig += _prim_bytes(value)

    def ca_field_or_prop_type(self, sig, t) -> None:
        if t.etype == ET_ARRAY:
            sig.append(ET_SZARRAY)
            self.ca_field_or_prop_type(sig, t.element)
            return
        et = t.etype
        if et == ET_OBJECT:
            sig.append(ET_BOXED)
        elif et == ET_NONE:
            if _is_type_of(t, "System", "Type"):
                sig.append(ET_TYPE)
            else:
                sig.append(ET_ENUM)
                self.write_type_reference(sig, t)
        else:
            sig.append(et)

    def ca_named_arg(self, sig, kind, name, arg) -> None:
        sig.append(kind)
        self.ca_field_or_prop_type(sig, arg.type)
        self.write_utf8_string(sig, name)
        self.ca_fixed_arg(sig, arg.type, arg)

    @staticmethod
    def write_utf8_string(sig, s) -> None:
        if s is None:
            sig.append(0xFF)
            return
        b = dotnet_utf8(s)
        write_compressed_uint32(sig, len(b))
        sig += b

    def write_type_reference(self, sig, t) -> None:
        self.write_utf8_string(sig, to_parseable(t, top_level=False) if t is not None else None)

    # ------------------------------------------------------------- constants
    def constant_type(self, ctype, constant) -> int:
        if constant is None:
            return ET_CLASS
        et = ctype.etype
        if et == ET_NONE:
            td = ctype.resolve()
            if td is None:
                raise ValueError("cannot resolve constant type %s" % ctype.full_name)
            if td.is_enum:
                return self.constant_type(td.enum_underlying_type(), constant)
            return ET_CLASS
        if et == ET_STRING:
            return ET_STRING
        if et == ET_OBJECT:
            return _constant_etype_of_value(constant)
        if et in (ET_ARRAY, ET_SZARRAY, ET_MVAR, ET_VAR):
            return ET_CLASS
        if et == ET_GENERICINST:
            el = ctype.element
            if _is_type_of(el, "System", "Nullable`1"):
                return self.constant_type(ctype.args[0], constant)
            return self.constant_type(el, constant)
        if et == ET_BYREF:
            return self.constant_type(ctype.element, constant)
        if et in (ET_BOOLEAN, ET_CHAR, ET_I, ET_I1, ET_I2, ET_I4, ET_I8, ET_U, ET_U1, ET_U2,
                  ET_U4, ET_U8, ET_R4, ET_R8):
            return _constant_etype_of_value(constant)
        return et

    def add_constant(self, owner_token: int, ctype, constant) -> None:
        et = self.constant_type(ctype, constant)
        if et in (ET_ARRAY, ET_SZARRAY, ET_CLASS, ET_OBJECT, ET_NONE, ET_VAR, ET_MVAR):
            sig = b"\x00\x00\x00\x00"
        elif et == ET_STRING:
            sig = dotnet_utf16(constant) if constant is not None else b"\xff"
        else:
            sig = _prim_bytes(constant)
        self.add_row(T_CONSTANT, (et, compress(owner_token, CI_HASCONSTANT),
                                  self.blob_index(sig)))

    def add_custom_attributes(self, owner_token: int, cas) -> None:
        parent = compress(owner_token, CI_HASCUSTOMATTRIBUTE)
        for ca in cas:
            ctor = compress(self.lookup_token(ca.constructor), CI_CUSTOMATTRIBUTETYPE)
            blob = self.blob_index(self.custom_attribute_signature(ca))
            self.add_row(T_CUSTOMATTRIBUTE, (parent, ctor, blob))

    # ----------------------------------------------------------------- build
    def build(self) -> None:
        module = self.module
        self.tables[T_MODULE] = [(self.string_index(module.name), self.guid_index(module.mvid))]
        an = module.assembly_name
        self.tables[T_ASSEMBLY] = [(an.hash_algorithm, an.version, an.attributes,
                                    self.blob_index(an.public_key), self.string_index(an.name),
                                    self.string_index(an.culture))]
        for ref in module.assembly_refs:
            key = ref.public_key if ref.public_key else ref.public_key_token
            rid = self.add_row(T_ASSEMBLYREF, (ref.version, ref.attributes, self.blob_index(key),
                                               self.string_index(ref.name),
                                               self.string_index(ref.culture), 0))
            ref.token = TT_ASSEMBLYREF | rid
        if module.types:
            for t in module.types:
                self.attach_type_token(t)
            for t in module.types:
                self.add_type(t)
            self.add_generic_parameters()

    def attach_type_token(self, t: TypeDef) -> None:
        t.token = TT_TYPEDEF | self.type_rid
        self.type_rid += 1
        t.fields_start = self.field_rid
        t.methods_start = self.method_rid
        for f in t.fields:
            f.token = TT_FIELD | self.field_rid
            self.field_rid += 1
        for m in t.methods:
            m.token = TT_METHOD | self.method_rid
            self.method_rid += 1
        for n in t.nested_types:
            self.attach_type_token(n)

    def add_type(self, t: TypeDef) -> None:
        name = self.string_index(t.name)
        ns = self.string_index(t.namespace)
        extends = compress(self.get_type_token(t.base_type), CI_TYPEDEFORREF)
        self.add_row(T_TYPEDEF, (t.attributes, name, ns, extends, t.fields_start,
                                 t.methods_start))
        if t.generic_parameters:
            self.generic_parameters.extend(t.generic_parameters)
        if t.interfaces:
            rid = t.token & 0xFFFFFF
            for iface in t.interfaces:
                self.add_row(T_INTERFACEIMPL,
                             (rid, compress(self.get_type_token(iface), CI_TYPEDEFORREF)))
        for f in t.fields:
            self.add_field(f)
        for m in t.methods:
            self.add_method(m)
        if t.properties:
            self.add_row(T_PROPERTYMAP, (t.token & 0xFFFFFF, self.property_rid))
            for p in t.properties:
                self.add_property(p)
        if t.events:
            self.add_row(T_EVENTMAP, (t.token & 0xFFFFFF, self.event_rid))
            for e in t.events:
                self.add_event(e)
        if t.custom_attributes:
            self.add_custom_attributes(t.token, t.custom_attributes)
        if t.nested_types:
            for n in t.nested_types:
                self.add_type(n)
                self.add_row(T_NESTEDCLASS, (n.token & 0xFFFFFF, t.token & 0xFFFFFF))

    def add_field(self, f) -> None:
        name = self.string_index(f.name)
        self.add_row(T_FIELD, (f.attributes, name, self.blob_index(self.field_signature(f.field_type))))
        if f.custom_attributes:
            self.add_custom_attributes(f.token, f.custom_attributes)
        if f.constant is not NO_VALUE:
            self.add_constant(f.token, f.field_type, f.constant)

    def add_method(self, m: MethodDef) -> None:
        rva = self.write_method_body(m) if m.has_body else 0
        name = self.string_index(m.name)
        sig = bytearray()
        self.write_method_signature(sig, m)
        self.add_row(T_METHOD, (rva, m.impl_attributes, m.attributes, name,
                                self.blob_index(sig), self.param_rid))
        for i, p in enumerate(m.parameters):
            if not (p.name or p.attributes or p.constant is not NO_VALUE or p.custom_attributes):
                continue
            self.add_row(T_PARAM, (p.attributes, i + 1, self.string_index(p.name)))
            p.token = TT_PARAM | self.param_rid
            self.param_rid += 1
            if p.custom_attributes:
                self.add_custom_attributes(p.token, p.custom_attributes)
            if p.constant is not NO_VALUE:
                self.add_constant(p.token, p.parameter_type, p.constant)
        if m.generic_parameters:
            self.generic_parameters.extend(m.generic_parameters)
        if m.custom_attributes:
            self.add_custom_attributes(m.token, m.custom_attributes)

    def add_property(self, p) -> None:
        name = self.string_index(p.name)
        self.add_row(T_PROPERTY, (p.attributes, name, self.blob_index(self.property_signature(p))))
        p.token = TT_PROPERTY | self.property_rid
        self.property_rid += 1
        if p.get_method is not None:
            self.add_semantic(0x0002, p.token, p.get_method)
        if p.set_method is not None:
            self.add_semantic(0x0001, p.token, p.set_method)
        if p.custom_attributes:
            self.add_custom_attributes(p.token, p.custom_attributes)

    def add_event(self, e) -> None:
        name = self.string_index(e.name)
        etype = compress(self.get_type_token(e.event_type), CI_TYPEDEFORREF)
        self.add_row(T_EVENT, (e.attributes, name, etype))
        e.token = TT_EVENT | self.event_rid
        self.event_rid += 1
        if e.add_method is not None:
            self.add_semantic(0x0008, e.token, e.add_method)
        if e.invoke_method is not None:
            self.add_semantic(0x0020, e.token, e.invoke_method)
        if e.remove_method is not None:
            self.add_semantic(0x0010, e.token, e.remove_method)
        if e.custom_attributes:
            self.add_custom_attributes(e.token, e.custom_attributes)

    def add_semantic(self, semantics: int, owner_token: int, method: MethodDef) -> None:
        self.add_row(T_METHODSEMANTICS, (semantics, method.token & 0xFFFFFF,
                                         compress(owner_token, CI_HASSEMANTICS)))

    def add_generic_parameters(self) -> None:
        gps = self.generic_parameters
        keyed = [(compress(gp.owner.token, CI_TYPEORMETHODDEF), gp.position, i, gp)
                 for i, gp in enumerate(gps)]
        keyed.sort(key=lambda x: (x[0], x[1]))
        for owner, pos, _i, gp in keyed:
            rid = self.add_row(T_GENERICPARAM, (pos & 0xFFFF, gp.attributes, owner,
                                                self.string_index(gp.name)))
            gp.token = TT_GENERICPARAM | rid
            for c in gp.constraints:
                self.add_row(T_GENERICPARAMCONSTRAINT,
                             (rid, compress(self.get_type_token(c), CI_TYPEDEFORREF)))

    # ------------------------------------------------------------------ code
    def write_method_body(self, m: MethodDef) -> int:
        """CodeWriter.WriteMethodBody for the three body shapes the generator emits."""
        body = m.body
        if body is None:
            return 0  # empty body (no instructions, no variables)
        kind = body[0]
        code = self.code
        if kind == "ret" or kind == "ldnull":
            # tiny header; body is written, then folded onto an identical earlier one
            start = code.position
            rva = self.code_base + start
            data = b"\x06\x2a" if kind == "ret" else b"\x0a\x14\x2a"
            code.write(data)
            existing = self.tiny_bodies.get(data)
            if existing is not None:
                code.position = start
                return existing
            self.tiny_bodies[data] = rva
            return rva
        rtype = body[1]
        code.align(4)
        rva = self.code_base + code.position
        local_sig = bytearray(b"\x07\x01")
        self.write_type_signature(local_sig, rtype)
        local_idx = self.blob_index(local_sig)
        tok = self.standalone_sigs.get(local_idx)
        if tok is None:
            tok = TT_SIGNATURE | self.add_row(T_STANDALONESIG, local_idx)
            self.standalone_sigs[local_idx] = tok
        # fat header: flags 0x3 (fat, no init locals), header size 3 dwords,
        # max stack 1, code size 10, local var sig token
        code.write(struct.pack("<BBhiI", 0x03, 0x30, 1, 10, tok))
        type_tok = self.lookup_token(rtype)
        # ldloca.s 0; initobj <type>; ldloc.0; ret
        code.write(b"\x12\x00\xfe\x15" + struct.pack("<I", type_tok) + b"\x06\x2a")
        return rva

    # --------------------------------------------------------- serialization
    def write_strings(self) -> tuple:
        entries = sorted(self.strings.items(),
                         key=lambda kv: _utf16_units(kv[0])[::-1] + _SUFFIX_SENTINEL)
        heap = bytearray(b"\x00")
        offsets = [0] * (len(entries) + 1)
        previous = ""
        for s, idx in entries:
            pos = len(heap)
            first = _utf16_units(s)[0]
            if previous.endswith(s) and not ("\udc00" <= first <= "\udfff"):
                offsets[idx] = pos - (len(dotnet_utf8(s)) + 1)
            else:
                offsets[idx] = pos
                heap += dotnet_utf8(s)
                heap.append(0)
            previous = s
        return heap, offsets

    def serialize_tables(self, string_offsets, string_large, guid_large, blob_large) -> bytes:
        tables = self.tables
        lengths = [len(t) if t else 0 for t in tables]
        # sorted tables (stable sort, Cecil MergeSort)
        def ssort(tid, key):
            t = tables[tid]
            if t:
                t.sort(key=key)
        ssort(T_CONSTANT, lambda r: r[1])
        ssort(T_CUSTOMATTRIBUTE, lambda r: r[0])
        ssort(T_METHODSEMANTICS, lambda r: r[2])
        ssort(T_NESTEDCLASS, lambda r: r[0])

        def rid_size(tid):
            return 4 if lengths[tid] > 0xFFFF else 2

        def ci_size(ci):
            bits, tids, _ = ci
            m = max(lengths[t] for t in tids)
            return 2 if m < (1 << (16 - bits)) else 4

        S = "I" if string_large else "H"
        G = "I" if guid_large else "H"
        B = "I" if blob_large else "H"

        def fmt(*parts):
            return "<" + "".join(parts)

        def sz(n):
            return "I" if n == 4 else "H"

        out = bytearray()
        valid = 0
        for i, t in enumerate(tables):
            if t:
                valid |= 1 << i
        heap_sizes = (0x01 if string_large else 0) | (0x02 if guid_large else 0) | (0x04 if blob_large else 0)
        out += struct.pack("<IBBBBQQ", 0, 2, 0, heap_sizes, 10, valid, 0xC416003301FA00)
        for t in tables:
            if t:
                out += struct.pack("<I", len(t))
        so = string_offsets
        r_field = sz(rid_size(T_FIELD))
        r_method = sz(rid_size(T_METHOD))
        r_param = sz(rid_size(T_PARAM))
        r_typedef = sz(rid_size(T_TYPEDEF))
        r_event = sz(rid_size(T_EVENT))
        r_property = sz(rid_size(T_PROPERTY))
        r_gp = sz(rid_size(T_GENERICPARAM))
        c_tdor = sz(ci_size(CI_TYPEDEFORREF))
        c_hasconst = sz(ci_size(CI_HASCONSTANT))
        c_hasca = sz(ci_size(CI_HASCUSTOMATTRIBUTE))
        c_mrp = sz(ci_size(CI_MEMBERREFPARENT))
        c_hassem = sz(ci_size(CI_HASSEMANTICS))
        c_catype = sz(ci_size(CI_CUSTOMATTRIBUTETYPE))
        c_rs = sz(ci_size(CI_RESOLUTIONSCOPE))
        c_tomd = sz(ci_size(CI_TYPEORMETHODDEF))
        pack = struct.pack
        for tid, t in enumerate(tables):
            if not t:
                continue
            if tid == T_MODULE:
                f = fmt("H", S, G, G, G)
                for name, mvid in t:
                    out += pack(f, 0, so[name], mvid, 0, 0)
            elif tid == T_TYPEREF:
                f = fmt(c_rs, S, S)
                for scope, name, ns in t:
                    out += pack(f, scope, so[name], so[ns])
            elif tid == T_TYPEDEF:
                f = fmt("I", S, S, c_tdor, r_field, r_method)
                for attrs, name, ns, ext, fl, ml in t:
                    out += pack(f, attrs, so[name], so[ns], ext, fl, ml)
            elif tid == T_FIELD:
                f = fmt("H", S, B)
                for attrs, name, sig in t:
                    out += pack(f, attrs, so[name], sig)
            elif tid == T_METHOD:
                f = fmt("I", "H", "H", S, B, r_param)
                for rva, impl, attrs, name, sig, pl in t:
                    out += pack(f, rva, impl, attrs, so[name], sig, pl)
            elif tid == T_PARAM:
                f = fmt("H", "H", S)
                for attrs, seq, name in t:
                    out += pack(f, attrs, seq, so[name])
            elif tid == T_INTERFACEIMPL:
                f = fmt(r_typedef, c_tdor)
                for cls, iface in t:
                    out += pack(f, cls, iface)
            elif tid == T_MEMBERREF:
                f = fmt(c_mrp, S, B)
                for parent, name, sig in t:
                    out += pack(f, parent, so[name], sig)
            elif tid == T_CONSTANT:
                f = fmt("H", c_hasconst, B)
                for et, parent, blob in t:
                    out += pack(f, et, parent, blob)
            elif tid == T_CUSTOMATTRIBUTE:
                f = fmt(c_hasca, c_catype, B)
                for parent, ctor, blob in t:
                    out += pack(f, parent, ctor, blob)
            elif tid == T_STANDALONESIG:
                f = fmt(B)
                for blob in t:
                    out += pack(f, blob)
            elif tid == T_EVENTMAP:
                f = fmt(r_typedef, r_event)
                for parent, el in t:
                    out += pack(f, parent, el)
            elif tid == T_EVENT:
                f = fmt("H", S, c_tdor)
                for attrs, name, et in t:
                    out += pack(f, attrs, so[name], et)
            elif tid == T_PROPERTYMAP:
                f = fmt(r_typedef, r_property)
                for parent, pl in t:
                    out += pack(f, parent, pl)
            elif tid == T_PROPERTY:
                f = fmt("H", S, B)
                for attrs, name, sig in t:
                    out += pack(f, attrs, so[name], sig)
            elif tid == T_METHODSEMANTICS:
                f = fmt("H", r_method, c_hassem)
                for sem, meth, assoc in t:
                    out += pack(f, sem, meth, assoc)
            elif tid == T_TYPESPEC:
                f = fmt(B)
                for blob in t:
                    out += pack(f, blob)
            elif tid == T_ASSEMBLY:
                f = fmt("I", "H", "H", "H", "H", "I", B, S, S)
                for hal, ver, attrs, pk, name, culture in t:
                    v = [x & 0xFFFF for x in ver]
                    out += pack(f, hal, v[0], v[1], v[2], v[3], attrs, pk, so[name], so[culture])
            elif tid == T_ASSEMBLYREF:
                f = fmt("H", "H", "H", "H", "I", B, S, S, B)
                for ver, attrs, key, name, culture, hsh in t:
                    v = [x & 0xFFFF for x in ver]
                    out += pack(f, v[0], v[1], v[2], v[3], attrs, key, so[name], so[culture], hsh)
            elif tid == T_NESTEDCLASS:
                f = fmt(r_typedef, r_typedef)
                for nested, enclosing in t:
                    out += pack(f, nested, enclosing)
            elif tid == T_GENERICPARAM:
                f = fmt("H", "H", c_tomd, S)
                for num, attrs, owner, name in t:
                    out += pack(f, num, attrs, owner, so[name])
            elif tid == T_GENERICPARAMCONSTRAINT:
                f = fmt(r_gp, c_tdor)
                for owner, c in t:
                    out += pack(f, owner, c)
            else:
                raise NotImplementedError("table %#x" % tid)
        return bytes(out)


def to_parseable(t, top_level: bool = True) -> str:
    """Mono.Cecil TypeParser.ToParseable."""
    out: List[str] = []
    _append_type(t, out, True, top_level)
    return "".join(out)


def _append_name_part(part: str, out: List[str]) -> None:
    for c in part:
        if c in "+,[]*&":
            out.append("\\")
        out.append(c)


def _append_type(t, out, fq_name, top_level) -> None:
    element = t.element_type()
    declaring = element.declaring_type
    if declaring is not None:
        _append_type(declaring, out, False, top_level)
        out.append("+")
    ns = t.namespace
    if ns:
        _append_name_part(ns, out)
        out.append(".")
    _append_name_part(element.name, out)
    if not fq_name:
        return
    if t.etype in TYPESPEC_ETYPES:
        if t.etype in (ET_VAR, ET_MVAR):
            raise TypeError("GenericParameter is not a TypeSpecification")  # Cecil InvalidCast
        _append_type_spec(t, out)
    if _requires_fq(t, top_level):
        out.append(", ")
        out.append(_scope_full_name(t))


def _scope_full_name(t) -> str:
    scope = t.get_scope()
    if isinstance(scope, AssemblyNameRef):
        return scope.full_name
    return scope.assembly_name.full_name


def _requires_fq(t, top_level) -> bool:
    scope = t.get_scope()
    if scope is t.get_module():
        return False
    if scope.name == "mscorlib" and top_level:
        return False
    return True


def _append_type_spec(t, out) -> None:
    el = t.element
    if el.etype in TYPESPEC_ETYPES:
        if el.etype in (ET_VAR, ET_MVAR):
            raise TypeError("GenericParameter is not a TypeSpecification")
        _append_type_spec(el, out)
    et = t.etype
    if et == ET_PTR:
        out.append("*")
    elif et == ET_BYREF:
        out.append("&")
    elif et == ET_ARRAY:
        if t.is_vector:
            out.append("[]")
        else:
            out.append("[" + "," * (t.rank - 1) + "]")
    elif et == ET_GENERICINST:
        out.append("[")
        for i, a in enumerate(t.args):
            if i > 0:
                out.append(",")
            req = a.get_scope() is not a.get_module()
            if req:
                out.append("[")
            _append_type(a, out, True, False)
            if req:
                out.append("]")
        out.append("]")


# ---------------------------------------------------------------------------
# PE image

_DOS_HEADER = bytes([
    0x4d, 0x5a, 0x90, 0x00, 0x03, 0x00, 0x00, 0x00, 0x04, 0x00, 0x00, 0x00, 0xff, 0xff,
    0x00, 0x00, 0xb8, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x40, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x80, 0x00, 0x00, 0x00, 0x0e, 0x1f, 0xba, 0x0e, 0x00, 0xb4,
    0x09, 0xcd, 0x21, 0xb8, 0x01, 0x4c, 0xcd, 0x21, 0x54, 0x68, 0x69, 0x73, 0x20, 0x70,
    0x72, 0x6f, 0x67, 0x72, 0x61, 0x6d, 0x20, 0x63, 0x61, 0x6e, 0x6e, 0x6f, 0x74, 0x20,
    0x62, 0x65, 0x20, 0x72, 0x75, 0x6e, 0x20, 0x69, 0x6e, 0x20, 0x44, 0x4f, 0x53, 0x20,
    0x6d, 0x6f, 0x64, 0x65, 0x2e, 0x0d, 0x0d, 0x0a, 0x24, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00,
])

RUNTIME_VERSION = "v4.0.30319"


def _align(v: int, a: int) -> int:
    a -= 1
    return (v + a) & ~a


def _zstr(s: str) -> bytes:
    n = (len(s) + 1 + 3) & ~3
    return s.encode("latin-1") + b"\x00" * (n - len(s))


def write_module(module: ModuleDef) -> bytes:
    """Build metadata for `module` and return the PE image bytes (Cecil ModuleWriter)."""
    mb = MetadataBuilder(module)
    mb.build()
    string_heap, string_offsets = mb.write_strings()
    blob = mb.blob
    guid = mb.guid
    table_heap = mb.serialize_tables(string_offsets, len(string_heap) > 0xFFFF,
                                     len(guid) > 0xFFFF, len(blob) > 0xFFFF)
    blob_empty = len(blob) <= 1

    text_rva = 0x2000
    # text map (I386, Dll, no resources/data/strong name/debug)
    seg = {}
    pos = text_rva
    seg["iat"] = (pos, 8); pos += 8
    seg["cli"] = (pos, 0x48); pos += 0x48
    code_bytes = mb.code.getvalue()
    code_len = _align(len(code_bytes), 4)
    seg["code"] = (pos, code_len); pos += code_len
    seg["resources"] = (pos, 0)
    seg["data"] = (pos, 0)
    seg["sn"] = (pos, 0)
    md_header_len = 20 + len(_zstr(RUNTIME_VERSION)) + 12 + 20 + 16 + (0 if blob_empty else 16)
    seg["mdheader"] = (pos, md_header_len); pos += md_header_len
    th_len = _align(len(table_heap), 4)
    seg["tables"] = (pos, th_len); pos += th_len
    sh_len = _align(len(string_heap), 4)
    seg["strings"] = (pos, sh_len); pos += sh_len
    seg["us"] = (pos, 0)
    gh_len = _align(len(guid), 4)
    seg["guid"] = (pos, gh_len); pos += gh_len
    bh_len = 0 if blob_empty else _align(len(blob), 4)
    seg["blob"] = (pos, bh_len); pos += bh_len
    seg["debug"] = (pos, 0)
    import_dir_rva = pos
    import_hnt_rva = (import_dir_rva + 48 + 15) & ~15
    import_dir_len = (import_hnt_rva - import_dir_rva) + 27
    startup_stub_rva = 2 + ((import_dir_rva + import_dir_len + 3) & ~3)
    text_len = startup_stub_rva - text_rva + 6

    header_size = 0x98 + 0xE0 + 2 * 0x28
    text_ptr = _align(header_size, 0x200)
    text_raw = _align(text_len, 0x200)
    reloc_va = text_rva + _align(text_len, 0x2000)
    reloc_ptr = text_ptr + text_raw
    reloc_raw = _align(12, 0x200)
    image = bytearray(reloc_ptr + reloc_raw)

    def put(off: int, data: bytes) -> None:
        image[off:off + len(data)] = data

    def rva_off(rva: int) -> int:
        return text_ptr + rva - text_rva

    # DOS + PE file header
    put(0, _DOS_HEADER)
    p = len(_DOS_HEADER)
    put(p, struct.pack("<IHHIIIHH", 0x00004550, 0x014C, 2, module.timestamp & 0xFFFFFFFF, 0, 0,
                       0xE0, 0x0002 | 0x0100 | 0x2000))
    p += 24
    # optional header (PE32)
    oh = bytearray()
    oh += struct.pack("<HH", 0x10B, 8)  # magic, linker version 8.0
    oh += struct.pack("<III", text_raw, reloc_raw, 0)
    oh += struct.pack("<III", startup_stub_rva, text_rva, 0)
    oh += struct.pack("<I", 0x00400000)
    oh += struct.pack("<II", 0x2000, 0x200)
    oh += struct.pack("<HHHHHH", 4, 0, 0, 0, 4, 0)
    oh += struct.pack("<I", 0)
    oh += struct.pack("<I", reloc_va + _align(12, 0x2000))
    oh += struct.pack("<I", text_ptr)
    oh += struct.pack("<I", 0)
    oh += struct.pack("<HH", 3, 0x8540)
    oh += struct.pack("<IIII", 0x100000, 0x1000, 0x100000, 0x1000)
    oh += struct.pack("<II", 0, 16)
    dirs = [(0, 0)] * 16
    dirs[1] = (import_dir_rva, import_dir_len)
    dirs[5] = (reloc_va, 12)
    dirs[12] = (text_rva, 8)
    dirs[14] = seg["cli"]
    for d in dirs:
        oh += struct.pack("<II", *d)
    put(p, oh)
    p += len(oh)
    # section headers
    put(p, b".text\x00\x00\x00" + struct.pack("<IIIIIIHHI", text_len, text_rva, text_raw,
                                               text_ptr, 0, 0, 0, 0, 0x60000020))
    p += 40
    put(p, b".reloc\x00\x00" + struct.pack("<IIIIIIHHI", 12, reloc_va, reloc_raw, reloc_ptr,
                                            0, 0, 0, 0, 0x42000040))
    # .text: IAT
    put(rva_off(text_rva), struct.pack("<II", import_hnt_rva, 0))
    # CLI header
    md_rva = seg["mdheader"][0]
    md_len = seg["debug"][0] - md_rva
    cli = struct.pack("<IHHIIII", 0x48, 2, 5, md_rva, md_len, 1, 0)
    cli += b"\x00" * 8 * 6
    put(rva_off(seg["cli"][0]), cli)
    # code
    put(rva_off(seg["code"][0]), code_bytes)
    # metadata header
    mh = bytearray()
    ver = _zstr(RUNTIME_VERSION)
    mh += struct.pack("<IHHII", 0x424A5342, 1, 1, 0, len(ver))
    mh += ver
    stream_count = 1 + 1 + 1 + (0 if blob_empty else 1)
    mh += struct.pack("<HH", 0, stream_count)
    offset = seg["tables"][0] - md_rva
    for key, name in (("tables", "#~"), ("strings", "#Strings"), ("us", "#US"),
                      ("guid", "#GUID"), ("blob", "#Blob")):
        length = seg[key][1]
        if length == 0:
            continue
        mh += struct.pack("<II", offset, length)
        mh += _zstr(name)
        offset += length
    put(rva_off(md_rva), mh)
    put(rva_off(seg["tables"][0]), table_heap)
    put(rva_off(seg["strings"][0]), bytes(string_heap))
    put(rva_off(seg["guid"][0]), bytes(guid))
    if not blob_empty:
        put(rva_off(seg["blob"][0]), bytes(blob))
    # import directory
    put(rva_off(import_dir_rva), struct.pack("<IIIII", import_dir_rva + 40, 0, 0,
                                             import_hnt_rva + 14, text_rva))
    put(rva_off(import_dir_rva + 40), struct.pack("<I", import_hnt_rva))
    put(rva_off(import_hnt_rva), b"\x00\x00" + b"_CorDllMain" + b"\x00" + b"mscoree.dll" + b"\x00\x00")
    # startup stub
    put(rva_off(startup_stub_rva), struct.pack("<HI", 0x25FF, 0x00400000 + text_rva))
    # .reloc
    reloc_rva = startup_stub_rva + 2
    page_rva = reloc_rva & ~0xFFF
    put(reloc_ptr, struct.pack("<III", page_rva, 0x000C, 0x3000 + reloc_rva - page_rva))
    return bytes(image)
