# Changelog

## 0.3.0

- Accepted metadata versions 32–39 and 104–111, matching the range documented by AndnixSH/Il2CppDumper (`526f7c13`, `Il2CppDumper.Core/Il2Cpp/Metadata.cs` and `MetadataClass.cs`). Versions 16–31 keep the Perfare v6.7.46 layouts.
- v32–34: string literals drop the length field and are read up to a null. v35+: the next literal's data index is the length, and enum `elementTypeIndex` is restored from the `value__` field.
- v38+: sectioned metadata header and variable-width indexes (1, 2, or 4 bytes, with `0xFF` / `0xFFFF` meaning -1). v39 narrows parameter indexes, v104 adds `typeInlineArrays` and more narrow indexes, v105 narrows method indexes, and v106 compacts generic containers. v38+ `Il2CppAssemblyDefinition` is 68 bytes, with `moduleToken` before `referencedAssemblyStart`. AndnixSH's `MetadataClass.cs` puts `moduleToken` after the assembly name (72 bytes); a Unity 6000.3 v39 sample does not, and that shift mis-names every assembly after the first. AndnixSH still prints the image file name, so the bad `aname` values stay hidden.
- v106.1: `Il2CppMetadataRegistration` gains `alwaysInitMetadataUsages`. v108 moves method specs, generic-method pointers, invoker indexes, and RGCTX into metadata and drops them from `CodeGenModule`. v110 computes metadata tokens and can split generated methods. v111 stores method signatures in a blob.
- v35+ `il2cpp.h` uses AndnixSH `HeaderV35Plus`. Registration search keeps the existing 16–31 offsets and follows the v35 / v108 struct sizes after that.
- Unity version ranges from AndnixSH `UnityVersionMap.cs` are printed next to the metadata version.
- DummyDll treats v35+ enums as extending `System.Enum`. In that metadata, `parentIndex` is the underlying primitive (for example `System.Int32`), and the writer otherwise cannot resolve enum attribute arguments such as `System.AttributeTargets`. Versions through 34 still use the metadata parent.

## 0.2.0

- Matched official Perfare Il2CppDumper v6.7.46 text outputs (`dump.cs`, `il2cpp.h`, `script.json`, `stringliteral.json`) on an arm64 metadata v31 `libil2cpp.so` sample. Defaults now match that build: `DumpProperty`, `DumpAttribute`, and `GenerateDummyDll` are on. Includes the compressed-int fix, `Il2CppArrayType` and RGCTX struct fixes, v29+ custom attributes, and `StructGenerator` rewritten from the official generator.
- JSON follows System.Text.Json field order. `stringliteral.json` entries are `{value, address}`.
- Header names follow the official `Type_Fields` / `Type_c` / `Type_o` layout. Colliding C names take an `_1` suffix instead of the previous type-index suffix. Regression tests cover that layout and compile it as C++17. The official header is not ISO C: struct tags are used as type names, and class inheritance is a base-clause.
- Added pure-Python DummyDll export (port of v6.7.46 DummyAssemblyGenerator + Mono.Cecil 0.11.4 writer) under `il2cpp_dumper_py/output/dummy/`; byte-identical to official except per-run MVID and PE timestamp.
- Added `tools/compare_dummydll.py`, `tools/verify_dummydll_identity.py`, and the optional `verify` extra (`dnfile`).
- Documented the IDA and Ghidra helper scripts already on main under `scripts/tools/`.

## 0.1.1

- Applied explicit registration addresses and added a non-interactive mode.
- Fixed PE detection and Fat Mach-O architecture table parsing.
- Ordered C header definitions by dependency and assigned distinct C names to colliding types.
- Made failed output generation visible to the CLI and staged output files before replacement.
- Fixed package installation and added executable regression tests.
## 2026-12-02
- Initial skill creation
- Integrated springmusk026/Il2CppDumper-Python (MIT) as the core dumper
- Based on Perfare/AndnixSH Il2CppDumper concepts

## 2026-12-02 (fixes)
- Fixed il2cpp.h forward declarations to use `typedef struct X_o X_o;` form
- Fixed base class naming to use full namespaced identifiers (consistent with type definitions)
- Fixed output directory detection to accept non-existent paths
- Added CLI flags: `--code-registration`, `--metadata-registration`, `--no-key`
- Updated SKILL.md to accurately reflect implemented features and limitations
- Documented that DummyDll, IDA scripts, and attribute dumping are not implemented
