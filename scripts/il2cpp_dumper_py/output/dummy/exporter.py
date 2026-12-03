"""Port of Il2CppDumper v6.7.46 Utils/DummyAssemblyExporter.cs."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Callable, Optional

from .generator import DummyAssemblyGenerator
from .writer import write_module

# Optional hook: (file_name) -> (mvid_bytes_le or None, timestamp or None).
# Cecil uses Guid.NewGuid() and the current UTC time for every written module,
# so official output differs run to run in exactly these two fields.  The hook
# lets a verification harness reproduce a given official build byte for byte.
IdentityOverride = Callable[[str], tuple]


def export(executor, output_dir, add_token: bool,
           identity_override: Optional[IdentityOverride] = None) -> Path:
    out = Path(output_dir) / "DummyDll"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    dummy = DummyAssemblyGenerator(executor, add_token)
    for file_name, item in dummy.assemblies:
        if isinstance(item, (bytes, bytearray)):
            data = bytes(item)
        else:
            if identity_override is not None:
                mvid, timestamp = identity_override(file_name)
                if mvid is not None:
                    item.mvid = mvid
                if timestamp is not None:
                    item.timestamp = timestamp
            data = write_module(item)
        with open(out / file_name, "wb") as fh:
            fh.write(data)
    return out
