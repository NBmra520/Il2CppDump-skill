# Changelog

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
