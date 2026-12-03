# IL2CPP Dumper Skill

Extract type definitions, method addresses, and string literals from a Unity IL2CPP binary and its matching `global-metadata.dat`. The repository includes the [agent skill](SKILL.md) and a Python CLI you can run directly.

## Quick start

You need **Python 3.10 or later**, the IL2CPP binary, and the metadata file from the **same build**. Common binaries are `GameAssembly.dll` on Windows and `libil2cpp.so` on Android.

```sh
git clone https://github.com/NBmra520/Il2CppDump-skill.git
cd Il2CppDump-skill/scripts
python -m il2cpp_dumper_py "/path/to/GameAssembly.dll" "/path/to/global-metadata.dat" dump-output --non-interactive
```

Replace the two input paths with your own. The CLI creates `dump-output` if needed. With `--non-interactive`, it returns a nonzero exit code if automatic registration search fails or required information is missing.

To install the command, run `python -m pip install .` from `scripts/`. Then use `il2cpp-dumper --help` from any directory. For compressed NSO files, install with `python -m pip install ".[lz4]"`.

## Output files

| File | Contents |
| --- | --- |
| `dump.cs` | C#-style declarations for types and members, with offsets where available. |
| `il2cpp.h` | C declarations for inspecting IL2CPP types. Verify sizes, alignment, and packing before using them as an ABI reference. |
| `script.json` | Method addresses, names, and signatures for analysis tools. |
| `stringliteral.json` | String literal indexes and values. |

## Common options

- `--code-registration HEX --metadata-registration HEX` uses both supplied addresses and skips automatic search.
- `--dump-address HEX` sets the base address for a detected ELF memory dump.
- `--config PATH` loads a custom JSON configuration.
- `--debug` includes a traceback on failure.

See the [CLI guide](scripts/README.md) for the Python API and regression tests.

## Compatibility

The CLI includes parsers for ELF, PE, Mach-O, Fat Mach-O with a 32-bit architecture table, NSO, and WebAssembly. The metadata reader accepts versions 16–39 and 104–111. Versions 16–31 stay on the Perfare v6.7.46 layouts. Versions 32–39 and 104–111 follow AndnixSH/Il2CppDumper, including the Unity 6 sectioned metadata header from version 38. The v38+ assembly record is the 68-byte layout from a Unity 6000.3 sample (`moduleToken` before the referenced-assembly fields); AndnixSH's struct puts `moduleToken` last. Build-specific compatibility and output limits are described in the [implementation notes](references/implementation.md).

## License

MIT. See the [repository license](LICENSE) and the [bundled Python port license](scripts/LICENSE).
