from __future__ import annotations

"""
Script JSON output structures.

These structures define the JSON format used for IDA/Ghidra integration scripts,
matching official Il2CppDumper ScriptJson field names and order.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Any

from . import dotnet_json


@dataclass
class ScriptMethod:
    """Method information for script.json."""
    Address: int = 0
    Name: str = ""
    Signature: str = ""
    TypeSignature: str = ""

    def to_dict(self) -> dict:
        return {
            "Address": self.Address,
            "Name": self.Name,
            "Signature": self.Signature,
            "TypeSignature": self.TypeSignature,
        }


@dataclass
class ScriptString:
    """String literal information for script.json."""
    Address: int = 0
    Value: str = ""

    def to_dict(self) -> dict:
        return {
            "Address": self.Address,
            "Value": self.Value,
        }


@dataclass
class ScriptMetadata:
    """Metadata usage information."""
    Address: int = 0
    Name: str = ""
    Signature: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "Address": self.Address,
            "Name": self.Name,
            "Signature": self.Signature,
        }


@dataclass
class ScriptMetadataMethod:
    """Metadata method information."""
    Address: int = 0
    Name: str = ""
    MethodAddress: int = 0

    def to_dict(self) -> dict:
        return {
            "Address": self.Address,
            "Name": self.Name,
            "MethodAddress": self.MethodAddress,
        }


@dataclass
class ScriptJson:
    """Complete script.json structure for IDA/Ghidra scripts."""
    ScriptMethod: List[ScriptMethod] = field(default_factory=list)
    ScriptString: List[ScriptString] = field(default_factory=list)
    ScriptMetadata: List[ScriptMetadata] = field(default_factory=list)
    ScriptMetadataMethod: List[ScriptMetadataMethod] = field(default_factory=list)
    Addresses: List[int] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "ScriptMethod": [m.to_dict() for m in self.ScriptMethod],
            "ScriptString": [s.to_dict() for s in self.ScriptString],
            "ScriptMetadata": [m.to_dict() for m in self.ScriptMetadata],
            "ScriptMetadataMethod": [m.to_dict() for m in self.ScriptMetadataMethod],
            "Addresses": self.Addresses,
        }

    def to_json(self) -> str:
        return dotnet_json.dumps(self.to_dict())

    def save(self, path: str) -> None:
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(self.to_json())


def save_string_literal_json(script: ScriptJson, path: str) -> None:
    """Write stringliteral.json as official does: {value, address} with hex addresses."""
    payload = [
        {
            "value": item.Value,
            "address": f"0x{item.Address:X}",
        }
        for item in script.ScriptString
    ]
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(dotnet_json.dumps(payload))
