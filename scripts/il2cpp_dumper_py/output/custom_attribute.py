"""Custom attribute blob reader, ported from official CustomAttributeDataReader.cs."""

from __future__ import annotations

from typing import TYPE_CHECKING, List, Optional, Tuple

from ..io.binary_stream import BinaryStream
from ..il2cpp.enums import Il2CppTypeEnum
from ..il2cpp.structures import Il2CppType, Il2CppTypeDefinition
from ..utils.blob_value import BlobValue

if TYPE_CHECKING:
    from ..executor.il2cpp_executor import Il2CppExecutor


class CustomAttributeDataReader(BinaryStream):
    def __init__(self, executor: "Il2CppExecutor", buff: bytes):
        super().__init__(buff)
        self.executor = executor
        self.metadata = executor.metadata
        self.Count = self.read_compressed_uint32()
        self.ctor_buffer = self.position
        self.data_buffer = self.position + self.Count * 4

    def get_string_custom_attribute_data(self) -> str:
        self.position = self.ctor_buffer
        ctor_index = self.read_int32()
        method_def = self.metadata.method_defs[ctor_index]
        type_def = self.metadata.type_defs[method_def.declaring_type]
        self.ctor_buffer = self.position

        self.position = self.data_buffer
        argument_count = self.read_compressed_uint32()
        field_count = self.read_compressed_uint32()
        property_count = self.read_compressed_uint32()

        arg_list: List[str] = []
        for _ in range(argument_count):
            arg_list.append(f"{self._attribute_data_to_string(self._read_attribute_data_value())}")
        for _ in range(field_count):
            string = self._attribute_data_to_string(self._read_attribute_data_value())
            declaring, field_index = self._read_named_argument_class_and_index(type_def)
            field_def = self.metadata.field_defs[declaring.field_start + field_index]
            arg_list.append(f"{self.metadata.get_string_from_index(field_def.name_index)} = {string}")
        for _ in range(property_count):
            string = self._attribute_data_to_string(self._read_attribute_data_value())
            declaring, property_index = self._read_named_argument_class_and_index(type_def)
            property_def = self.metadata.property_defs[declaring.property_start + property_index]
            arg_list.append(f"{self.metadata.get_string_from_index(property_def.name_index)} = {string}")
        self.data_buffer = self.position

        type_name = self.metadata.get_string_from_index(type_def.name_index).replace("Attribute", "")
        if arg_list:
            return f"[{type_name}({', '.join(arg_list)})]"
        return f"[{type_name}]"

    def visit_custom_attribute_data(self):
        """Official VisitCustomAttributeData (used by the DummyDll generator).

        Returns (ctor_index, arguments, fields, properties); each list holds
        (index, BlobValue) pairs, where field/property indices are absolute.
        """
        self.position = self.ctor_buffer
        ctor_index = self.read_int32()
        method_def = self.metadata.method_defs[ctor_index]
        type_def = self.metadata.type_defs[method_def.declaring_type]
        self.ctor_buffer = self.position

        self.position = self.data_buffer
        argument_count = self.read_compressed_uint32()
        field_count = self.read_compressed_uint32()
        property_count = self.read_compressed_uint32()

        arguments = []
        for i in range(argument_count):
            arguments.append((i, self._read_attribute_data_value()))
        fields = []
        for _ in range(field_count):
            value = self._read_attribute_data_value()
            declaring, field_index = self._read_named_argument_class_and_index(type_def)
            fields.append((declaring.field_start + field_index, value))
        properties = []
        for _ in range(property_count):
            value = self._read_attribute_data_value()
            declaring, property_index = self._read_named_argument_class_and_index(type_def)
            properties.append((declaring.property_start + property_index, value))
        self.data_buffer = self.position
        return ctor_index, arguments, fields, properties

    def _attribute_data_to_string(self, blob_value: Optional[BlobValue]) -> str:
        if blob_value is None or blob_value.Value is None:
            return "null"
        typ = blob_value.il2CppTypeEnum
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_STRING:
            return f'"{blob_value.Value}"'
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_SZARRAY:
            items = [self._attribute_data_to_string(item) for item in blob_value.Value]
            return f"new[] {{ {', '.join(items)} }}"
        if typ == Il2CppTypeEnum.IL2CPP_TYPE_IL2CPP_TYPE_INDEX:
            il2cpp_type = blob_value.Value
            return f"typeof({self.executor.get_type_name(il2cpp_type, False, False)})"
        return csharp_to_string(blob_value.Value)

    def _read_attribute_data_value(self) -> Optional[BlobValue]:
        type_enum, enum_type = self.executor.read_encoded_type_enum(self)
        ok, blob_value = self.executor.get_constant_value_from_blob(type_enum, self)
        if not ok or blob_value is None:
            return BlobValue(il2CppTypeEnum=type_enum, EnumType=enum_type)
        if enum_type is not None:
            blob_value.EnumType = enum_type
        return blob_value

    def _read_named_argument_class_and_index(
        self, type_def: Il2CppTypeDefinition
    ) -> Tuple[Il2CppTypeDefinition, int]:
        member_index = self.read_compressed_int32()
        if member_index >= 0:
            return type_def, member_index
        member_index = -(member_index + 1)
        type_index = self.read_compressed_uint32()
        declaring_class = self.metadata.type_defs[type_index]
        return declaring_class, member_index



def csharp_to_string(value) -> str:
    """Approximate C# object.ToString() / interpolation used in official dump output."""
    from ..utils.blob_value import Il2CppSingle, Il2CppDouble, Il2CppChar
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, Il2CppSingle):
        return format_csharp_real(value.value, bits=32)
    if isinstance(value, Il2CppDouble):
        return format_csharp_real(value.value, bits=64)
    if isinstance(value, float):
        return format_csharp_real(value, bits=64)
    if isinstance(value, Il2CppChar):
        return str(value)
    return str(value)


def format_csharp_real(value: float, bits: int = 64) -> str:
    """Format a float/double like .NET 6 InvariantCulture default ToString()."""
    import math
    import struct
    import re

    if math.isnan(value):
        return "NaN"
    if value == math.inf:
        return "Infinity"
    if value == -math.inf:
        return "-Infinity"

    if bits == 32:
        packed = struct.pack("f", value)
        value = struct.unpack("f", packed)[0]
        if value == 0:
            return "-0" if math.copysign(1.0, value) < 0 else "0"
        text = None
        for digits in range(1, 10):
            cand = format(value, f".{digits}g")
            try:
                if struct.pack("f", float(cand)) == packed:
                    text = cand
                    break
            except (OverflowError, ValueError):
                continue
        if text is None:
            text = format(value, ".9g")
        sci_cutoff = 7
    else:
        if value == 0:
            return "-0" if math.copysign(1.0, value) < 0 else "0"
        text = repr(value)
        if text.endswith(".0"):
            text = text[:-2]
        sci_cutoff = 15

    text = text.replace("e", "E")
    # Split into scientific or fixed
    m = re.fullmatch(r"(-?)(\d+)(?:\.(\d+))?(?:E([+-]?)(\d+))?", text)
    if not m:
        return text
    sign, intp, frac, esign, exp = m.groups()
    if exp is None:
        # Fixed-form string already. Compute exponent for possible restyle.
        if frac:
            digits = intp + frac
            exp_val = len(intp) - 1
            # 0.00xxx case
            if intp == "0":
                # exponent is - (leading zeros in frac) - 1? handle via float
                exp_val = int(f"{intp}.{frac}".replace(".", "e", 0) or 0) if False else _decimal_exp(sign, intp, frac)
        else:
            exp_val = len(intp.lstrip("0") or "0") - 1 if intp != "0" else 0
            if intp == "0":
                exp_val = 0
        # If already fixed and in range, keep as-is (after possible restyle)
        # Reconstruct significant + exponent from the number
        exp_val = _decimal_exp(sign, intp, frac or "")
        if -4 <= exp_val < sci_cutoff:
            return _fixed_from_parts(sign, intp, frac or "")
        return _scientific_from_parts(sign, intp, frac or "", exp_val)

    exp_val = int(exp)
    if esign == "-":
        exp_val = -exp_val
    if -4 <= exp_val < sci_cutoff:
        return _fixed_from_scientific(sign, intp, frac or "", exp_val)
    return _scientific_from_parts(sign, intp, frac or "", exp_val)


def _decimal_exp(sign: str, intp: str, frac: str) -> int:
    digits = (intp + frac).lstrip("0")
    if not digits:
        return 0
    # position of first significant digit relative to decimal point of intp.frac
    # value = int(intp.frac) * 10^-len(frac)
    # exponent = floor(log10(|x|))
    if intp.lstrip("0"):
        return len(intp.lstrip("0")) + (len(intp) - len(intp.lstrip("0"))) - 1 - (len(intp) - len(intp.lstrip("-") if False else intp))
    # 0.00ddd
    leading = len(frac) - len(frac.lstrip("0"))
    return -leading - 1


def _fixed_from_parts(sign: str, intp: str, frac: str) -> str:
    if not frac:
        return f"{sign}{intp}"
    return f"{sign}{intp}.{frac}"


def _fixed_from_scientific(sign: str, intp: str, frac: str, exp_val: int) -> str:
    digits = intp + frac
    # Place decimal after (1 + exp_val) digits from the start of significant digits
    # intp may already have multiple digits (e.g. 1.23E+6 or 12.3E+5)
    # Normalize: significand is 0.digits * 10^(len(intp)+exp)
    # Easier: value string by placing point at exp_val+1 among all digits, padding zeros
    if not digits:
        return "0"
    # digits represent intp.frac * 10^exp = (int(digits)/10^len(frac)) * 10^exp
    scale = exp_val - len(intp) + 1
    # total point position from left of digits is len(intp)+exp? 
    # number = int(digits) * 10^(exp - len(frac))
    # For fixed: if exponent >= 0, integer digits = exp+1 of the leading-normalized form
    norm = digits.lstrip("0") or "0"
    # leading digit is the highest; decimal is after 1st, times 10^exp_val
    point = 1 + exp_val
    if point <= 0:
        return f"{sign}0.{'0' * (-point)}{norm}"
    if point >= len(norm):
        return f"{sign}{norm}{'0' * (point - len(norm))}"
    return f"{sign}{norm[:point]}.{norm[point:]}"


def _scientific_from_parts(sign: str, intp: str, frac: str, exp_val: int) -> str:
    digits = (intp + frac).lstrip("0") or "0"
    lead = digits[0]
    rest = digits[1:].rstrip("0")
    mant = lead if not rest else f"{lead}.{rest}"
    return f"{sign}{mant}E{exp_val:+03d}" if abs(exp_val) < 100 else f"{sign}{mant}E{exp_val:+d}"


# keep alias
def format_csharp_float(value: float) -> str:
    return format_csharp_real(value, bits=64)
