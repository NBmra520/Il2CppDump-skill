---
name: il2cppdumper
description: "Generate dump.cs, il2cpp.h, and JSON outputs from a Unity IL2CPP binary and its matching global-metadata.dat. Use when the user requests an IL2CPP dump or those outputs from the binary and metadata."
---

# IL2CPP Dumper

Run the bundled Python CLI from this skill's `scripts/` directory with Python 3.10 or newer.

```text
python -m il2cpp_dumper_py "<binary>" "<global-metadata.dat>" "<output-dir>" --non-interactive
```

Use the matching binary and metadata from the same build. If either input is missing, identify what is needed. Use the requested output directory or a dedicated directory for the dump.

For explicit registration addresses, supply both `--code-registration <hex>` and `--metadata-registration <hex>`. This bypasses automatic search. If an ELF memory dump requires rebasing, use `--dump-address <hex>` when its base address is known.

Check the exit code and list the files produced for this run. The default outputs are `dump.cs`, `script.json`, `stringliteral.json`, and `il2cpp.h`.

See [implementation notes](references/implementation.md) for format and version limits, and [CLI and installation details](scripts/README.md) for configuration and regression tests.
