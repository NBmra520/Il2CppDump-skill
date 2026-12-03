# IL2CPP Dumper Python Implementation Notes

The skill bundles a Python port of Perfare/Il2CppDumper. The bundled port derives from springmusk026/Il2CppDumper-Python. AndnixSH/Il2CppDumper is a related GUI fork. The bundled license is in [scripts/LICENSE](../scripts/LICENSE).

## Supported inputs

The CLI has parsers for ELF32/64, PE32/PE32+, Mach-O 32/64, Fat Mach-O with a 32-bit architecture table, NSO, and WebAssembly. For Fat Mach-O, the CLI prefers the first recognized 64-bit slice, then falls back to a recognized 32-bit slice. Compressed NSO inputs require the optional `lz4` dependency.

The metadata reader accepts version numbers 16–39 and 104–111, which is the range AndnixSH/Il2CppDumper documents (Unity 5.3 through 6000.7). Versions 16–31 keep the Perfare v6.7.46 field layouts. Versions 32–37 use that same header with the v32+ string-literal and type-definition changes. Versions 38–39 and 104–111 use the sectioned header and variable-width indexes. Format and version acceptance does not guarantee a successful dump for every build. The bundled regression suite uses synthetic samples for the targeted behavior, including the newer layouts. No copyrighted game binary is included.

`Il2CppAssemblyDefinition` at v38+ is 68 bytes: `moduleToken` sits between `token` and `referencedAssemblyStart`. AndnixSH `MetadataClass.cs` (commit `526f7c13`) declares `moduleToken` after `Il2CppAssemblyNameDefinition`, which is 72 bytes and shifts every assembly after the first. Checked against an arm64 Unity 6000.3 metadata v39 `libil2cpp.so`: with the 68-byte order, the 112 DummyDll file names match AndnixSH. AndnixSH still produces those names because it names each assembly from the image file name rather than `aname`. Versions 16–37 are unchanged (no `moduleToken`; `unusedCustomAttributeIndex` exists only for 32–37).

From metadata v35, an enum's `parentIndex` is the underlying primitive, not `System.Enum`. DummyDll forces `System.Enum` as the base type for those versions, which is what Mono.Cecil (and AndnixSH) require in order to emit enum arguments. Versions through 34 keep the metadata parent.

## Output limits

- `il2cpp.h` follows the official v6.7.46 layout for metadata versions through 31 (`Type_Fields`, `Type_c`, `Type_o`, and `struct Child_Fields : Parent_Fields` for class inheritance). Metadata v35 and newer use the AndnixSH `HeaderV35Plus` runtime structs (`vtable[32]`, `cctor_finished_or_no_cctor`). Field offsets are not emitted, so verify sizes, alignment, and packing against the original binary before relying on the declarations for ABI layout. Unresolved generic parameters use `Il2CppObject*`. Versions 32 and 34 have no `il2cpp.h` template in AndnixSH, so the header file is skipped for those two versions.
- Custom-attribute output has limited support for pre-v29 metadata. DummyDll generation is a pure-Python port of the Mono.Cecil-based generator; output matches official v6.7.46 byte for byte except the per-run random MVID and PE timestamp (see scripts/README.md). IDA and Ghidra helper scripts are included under `scripts/tools/`.
- The CLI stages the requested outputs before replacing same-named files. Each replacement is a separate filesystem operation.
