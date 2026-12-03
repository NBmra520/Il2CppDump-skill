"""Blob constant values, matching official Il2CppDumper BlobValue / char handling."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from ..il2cpp.structures import Il2CppType
    from ..il2cpp.enums import Il2CppTypeEnum


class Il2CppChar(str):
    """A 16-bit character distinct from System.String in dump formatting."""

    def __new__(cls, value):
        if isinstance(value, int):
            ch = chr(value)
            code = value
        else:
            ch = value
            code = ord(ch)
        obj = str.__new__(cls, ch)
        obj.code = code
        return obj


@dataclass
class BlobValue:
    Value: Any = None
    il2CppTypeEnum: Any = None
    EnumType: Any = None


class Il2CppSingle:
    """System.Single constant."""
    def __init__(self, value: float):
        self.value = value


class Il2CppDouble:
    """System.Double constant."""
    def __init__(self, value: float):
        self.value = value
