# IL2CPP Dumper Python Implementation Notes

The skill bundles a Python port of Perfare/Il2CppDumper. The bundled port derives from springmusk026/Il2CppDumper-Python. AndnixSH/Il2CppDumper is a related GUI fork. The bundled license is in [scripts/LICENSE](../scripts/LICENSE).

## Supported inputs

The CLI has parsers for ELF32/64, PE32/PE32+, Mach-O 32/64, Fat Mach-O with a 32-bit architecture table, NSO, and WebAssembly. For Fat Mach-O, the CLI prefers the first recognized 64-bit slice, then falls back to a recognized 32-bit slice. Compressed NSO inputs require the optional `lz4` dependency.

The metadata reader accepts version numbers 16 through 31. Format and version acceptance does not guarantee a successful dump for every build. The bundled regression suite uses synthetic samples for the targeted behavior.

## Output limits

- `il2cpp.h` follows the official v6.7.46 layout (`Type_Fields`, `Type_c`, `Type_o`, and `struct Child_Fields : Parent_Fields` for class inheritance). Field offsets are not emitted, so verify sizes, alignment, and packing against the original binary before relying on the declarations for ABI layout. Unresolved generic parameters use `Il2CppObject*`.
- Custom-attribute output has limited support for pre-v29 metadata. DummyDll generation is a pure-Python port of the Mono.Cecil-based generator; output matches official v6.7.46 byte for byte except the per-run random MVID and PE timestamp (see scripts/README.md). IDA and Ghidra helper scripts are included under `scripts/tools/`.
- The CLI stages the requested outputs before replacing same-named files. Each replacement is a separate filesystem operation.
