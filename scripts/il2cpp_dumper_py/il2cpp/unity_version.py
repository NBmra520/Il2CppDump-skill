"""Map an IL2CPP metadata version to the Unity versions that produce it.

Ported from AndnixSH/Il2CppDumper Il2CppDumper.Core/Il2Cpp/UnityVersionMap.cs
at commit 526f7c13cbc33fc7f738e3935a8c4d8085912a8e.
"""


def unity_version_range(metadata_version: float) -> str:
    """Return the Unity version range for a metadata version.

    The order matches AndnixSH: more specific sub-versions are checked first.
    """
    if metadata_version >= 111:
        return "6000.7.0a6+"
    if metadata_version >= 108:
        return "6000.6.0f1+"
    if metadata_version >= 107:
        return "6000.5.5f1+"
    if metadata_version >= 106:
        return "6000.5.0f1 - 6000.5.4f1"
    if metadata_version >= 105:
        return "6000.5.0a5 - 6000.5.0b*"
    if metadata_version >= 104:
        return "6000.5.0a1 - 6000.5.0a4"
    if metadata_version >= 39:
        return "6000.3.0b1+"
    if metadata_version >= 38:
        return "6000.3.0a5 - 6000.3.0a6"
    if metadata_version >= 35:
        return "6000.3.0a2 - 6000.3.0a4"
    if metadata_version >= 33:
        return "6000.3 alpha"
    if metadata_version >= 31:
        return "2022.3.33 - 2023.x / 6000.0 - 6000.2"
    if metadata_version >= 29.1:
        return "2021.3.0 - 2022.3.32"
    if metadata_version >= 29:
        return "2021.2.0 - 2021.2.x"
    if metadata_version >= 27.2:
        return "2021.1.0 - 2021.1.x"
    if metadata_version >= 27.1:
        return "2020.2.4 - 2020.3.x"
    if metadata_version >= 27:
        return "2020.2.0 - 2020.2.3"
    if metadata_version >= 24.5:
        return "2020.1.11 - 2020.1.x"
    if metadata_version >= 24.4:
        return "2020.1.0 - 2020.1.10"
    if metadata_version >= 24.3:
        return "2019.4.21 - 2019.4.x"
    if metadata_version >= 24.2:
        return "2019.3.7 - 2019.4.20"
    if metadata_version >= 24.15:
        return "2019.4.15 - 2019.4.20"
    if metadata_version >= 24.1:
        return "2018.4.x - 2019.3.6"
    if metadata_version >= 24:
        return "2017.1 - 2018.3"
    if metadata_version >= 23:
        return "5.6.x"
    if metadata_version >= 22:
        return "5.5.x"
    if metadata_version >= 21:
        return "5.3.5 - 5.4.x"
    if metadata_version >= 20:
        return "5.3.3 - 5.3.4"
    if metadata_version >= 19:
        return "5.3.2"
    if metadata_version >= 16:
        return "5.3.0 - 5.3.1"
    return "unknown"


def is_unity6_variable_metadata(metadata_version: float) -> bool:
    """True for Unity 6000.3+ variable-width metadata (v35 and above)."""
    return metadata_version >= 35
