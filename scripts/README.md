# IL2CPP Dumper for Python

Requires Python 3.10 or newer. Run these commands from this directory. Metadata versions 16–39 and 104–111 are accepted; 16–31 stay on the Perfare v6.7.46 layouts.

## Run from source

```text
python -m il2cpp_dumper_py GameAssembly.dll global-metadata.dat output --non-interactive
```

Run `python -m il2cpp_dumper_py --help` for all options.

| Option | Behavior |
|---|---|
| `--non-interactive` | Disables all prompts. Missing addresses and parser errors return a nonzero exit code. |
| `--code-registration HEX` and `--metadata-registration HEX` | Use both addresses for initialization and bypass automatic registration search. |
| `--dump-address HEX` | Set the base address for a detected ELF memory dump. Pass `0` to continue without rebasing. |
| `--config PATH` | Load settings from a UTF-8 JSON file. The explicit path must exist. |
| `--debug` | Include the traceback if the operation fails. |
| `--no-key` | Skip the final pause while retaining address prompts. |

The CLI creates the output directory when needed. It generates `dump.cs` and, with the default `generateStruct` setting, `script.json`, `stringliteral.json`, and `il2cpp.h`. With the default `GenerateDummyDll` setting it also writes `DummyDll/` (one .NET assembly per IL2CPP image plus `Il2CppDummyDll.dll`; `DummyDllAddToken` controls the `TokenAttribute`s).

## DummyDll

`il2cpp_dumper_py/output/dummy/` is a pure-Python port of Il2CppDumper v6.7.46 `DummyAssemblyGenerator` together with the Mono.Cecil 0.11.4 write path it uses (`model.py` import semantics, `writer.py` metadata/PE writer, `generator.py`, `exporter.py`). It needs no .NET runtime and no third-party packages.

Like the official tool, each assembly gets a random MVID and the current time as its PE TimeDateStamp, so two runs (official or Python) differ only in those 20 bytes per file. `export(executor, out, add_token, identity_override=fn)` accepts `fn(file_name) -> (mvid_bytes_le, timestamp)` to pin them for byte-for-byte comparisons.

Verification helpers (need `python -m pip install ".[verify]"`, i.e. `dnfile`):

```text
python tools/compare_dummydll.py OFFICIAL/DummyDll OUT/DummyDll
python tools/verify_dummydll_identity.py GameAssembly.dll global-metadata.dat OFFICIAL/DummyDll OUT2
```

The first checks names, every metadata table row, and that differing bytes are confined to TimeDateStamp + MVID. The second regenerates with the official MVIDs/timestamps injected and compares SHA-256. See the [implementation notes](../references/implementation.md) for compatibility limits.

## Optional installation

```text
python -m pip install .
il2cpp-dumper --help
```

Use `python -m pip install ".[lz4]"` for compressed NSO inputs.

## Python API

```python
from il2cpp_dumper_py import Config
from il2cpp_dumper_py.cli import dump, init

config = Config()
metadata, binary = init("GameAssembly.dll", "global-metadata.dat", config, non_interactive=True)
dump(metadata, binary, "output", config)
```

## Regression tests

```text
python -B -m unittest discover -s ../evals -v
```

The suite can use GCC or Clang for a C11 syntax check of a generated header. The MIT license is included in `LICENSE`.
