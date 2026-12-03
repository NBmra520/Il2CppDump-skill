"""
String utility functions.
"""


def escape_string(s: str) -> str:
    """
    Escape a string for C# output.

    Matches official Il2CppDumper StringExtensions.ToEscapedString().
    """
    result = []
    for char in s:
        if char == "'":
            result.append("\\'")
        elif char == '"':
            result.append('\\"')
        elif char == '\\':
            result.append('\\\\')
        elif char == '\0':
            result.append('\\0')
        elif char == '\a':
            result.append('\\a')
        elif char == '\b':
            result.append('\\b')
        elif char == '\f':
            result.append('\\f')
        elif char == '\n':
            result.append('\\n')
        elif char == '\r':
            result.append('\\r')
        elif char == '\t':
            result.append('\\t')
        elif char == '\v':
            result.append('\\v')
        elif char == '\u0085':
            result.append('\\u0085')
        elif char == '\u2028':
            result.append('\\u2028')
        elif char == '\u2029':
            result.append('\\u2029')
        else:
            result.append(char)
    return ''.join(result)



def to_camel_case(snake_str: str) -> str:
    """Convert snake_case to camelCase."""
    components = snake_str.split('_')
    return components[0] + ''.join(x.title() for x in components[1:])


def to_pascal_case(snake_str: str) -> str:
    """Convert snake_case to PascalCase."""
    components = snake_str.split('_')
    return ''.join(x.title() for x in components)


def to_snake_case(camel_str: str) -> str:
    """Convert camelCase or PascalCase to snake_case."""
    result = []
    for i, char in enumerate(camel_str):
        if char.isupper() and i > 0:
            result.append('_')
        result.append(char.lower())
    return ''.join(result)
