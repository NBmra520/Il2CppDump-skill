#!/usr/bin/env python3
# Usage: python tools/verify_dummydll_identity.py BINARY METADATA OFFICIAL/DummyDll OUTDIR   (needs: pip install dnfile)
"""Regenerate DummyDll with the MVID/timestamp taken from an official build and compare sha256."""
import hashlib, os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import dnfile
from il2cpp_dumper_py import Config
from il2cpp_dumper_py.cli import init
from il2cpp_dumper_py.executor.il2cpp_executor import Il2CppExecutor
from il2cpp_dumper_py.output.dummy import export

so, meta, official, out = sys.argv[1:5]

def identity(path):
    data = open(path, "rb").read()
    ts = struct.unpack_from("<I", data, 0x88)[0]
    pe = dnfile.dnPE(path, fast_load=False)
    md = pe.net.struct  # metadata root
    guid = pe.net.metadata.streams[b"#GUID"]
    mvid = guid.get(1)
    pe.close()
    return bytes(mvid.raw_data), ts

def override(name):
    return identity(os.path.join(official, name))

config = Config()
metadata, il2cpp = init(so, meta, config, non_interactive=True)
executor = Il2CppExecutor(metadata, il2cpp)
os.makedirs(out, exist_ok=True)
export(executor, out, config.dummy_dll_add_token, identity_override=override)
names = sorted(os.listdir(official)); ours = sorted(os.listdir(os.path.join(out, "DummyDll")))
print("names equal:", names == ours, len(names), len(ours))
bad = 0
for n in names:
    h1 = hashlib.sha256(open(os.path.join(official, n), "rb").read()).hexdigest()
    h2 = hashlib.sha256(open(os.path.join(out, "DummyDll", n), "rb").read()).hexdigest()
    if h1 != h2:
        bad += 1; print("DIFF", n)
print("sha256 identical: %d/%d" % (len(names) - bad, len(names)))
sys.exit(1 if bad or names != ours else 0)
