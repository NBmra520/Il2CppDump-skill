"""JSON serialization matching System.Text.Json (WriteIndented, IncludeFields, JavaScriptEncoder.Default)."""

from __future__ import annotations

from typing import Any


# Characters escaped as \\uXXXX by JavaScriptEncoder.Default (in addition to controls / non-ASCII).
_UNSAFE_ASCII = frozenset('"&\'+<>\\`')
_SHORT_ESCAPES = {
    0x08: '\\b',
    0x09: '\\t',
    0x0A: '\\n',
    0x0C: '\\f',
    0x0D: '\\r',
    0x5C: '\\\\',
}


def encode_dotnet_string(value: str) -> str:
    out = ['"']
    for ch in value:
        code = ord(ch)
        short = _SHORT_ESCAPES.get(code)
        if short is not None:
            out.append(short)
        elif code > 0xFFFF:
            payload = code - 0x10000
            high = 0xD800 + (payload >> 10)
            low = 0xDC00 + (payload & 0x3FF)
            out.append(f'\\u{high:04X}')
            out.append(f'\\u{low:04X}')
        elif code < 0x20 or code > 0x7E or ch in _UNSAFE_ASCII:
            out.append(f'\\u{code:04X}')
        else:
            out.append(ch)
    out.append('"')
    return ''.join(out)


def dumps(obj: Any, *, indent: int = 2) -> str:
    parts: list[str] = []
    _write(parts, obj, indent, 0)
    return ''.join(parts)


def _write(parts: list[str], obj: Any, indent: int, level: int) -> None:
    if obj is None:
        parts.append('null')
    elif isinstance(obj, bool):
        parts.append('true' if obj else 'false')
    elif isinstance(obj, int):
        parts.append(str(obj))
    elif isinstance(obj, float):
        parts.append(repr(obj))
    elif isinstance(obj, str):
        parts.append(encode_dotnet_string(obj))
    elif isinstance(obj, list):
        if not obj:
            parts.append('[]')
            return
        parts.append('[\n')
        pad = ' ' * (indent * (level + 1))
        for i, item in enumerate(obj):
            if i:
                parts.append(',\n')
            parts.append(pad)
            _write(parts, item, indent, level + 1)
        parts.append('\n')
        parts.append(' ' * (indent * level))
        parts.append(']')
    elif isinstance(obj, dict):
        if not obj:
            parts.append('{}')
            return
        parts.append('{\n')
        pad = ' ' * (indent * (level + 1))
        first = True
        for key, value in obj.items():
            if not first:
                parts.append(',\n')
            first = False
            parts.append(pad)
            parts.append(encode_dotnet_string(str(key)))
            parts.append(': ')
            _write(parts, value, indent, level + 1)
        parts.append('\n')
        parts.append(' ' * (indent * level))
        parts.append('}')
    else:
        raise TypeError(f'Unsupported JSON type: {type(obj)!r}')
