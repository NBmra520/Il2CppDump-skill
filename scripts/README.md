# IL2CPP Dumper for Python

Requires Python 3.10 or newer. Run these commands from this directory.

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

The CLI creates the output directory when needed. It generates `dump.cs` and, with the default `generateStruct` setting, `script.json`, `stringliteral.json`, and `il2cpp.h`. See the [implementation notes](../references/implementation.md) for compatibility limits.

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
