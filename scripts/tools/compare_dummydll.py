#!/usr/bin/env python3
# Usage: python tools/compare_dummydll.py OFFICIAL/DummyDll OURS/DummyDll   (needs: pip install dnfile)
"""dnfile-based check: every table row + heaps equal except Module.Mvid; diff bytes confined to TimeDateStamp + MVID."""
import os, sys, warnings
import dnfile
a, b = sys.argv[1:3]
bad = 0; total_types = 0
def dump(path):
    pe = dnfile.dnPE(path)
    w = pe.get_warnings() + (pe.net.get_warnings() if hasattr(pe.net, "get_warnings") else [])
    md = pe.net.mdtables
    tables = {}
    for t in md.tables_list:
        rows = []
        for r in t.rows:
            d = {}
            for k, v in r.struct.__dict__.items():
                if k.startswith("_") or k == "Mvid_GuidIndex": continue
                d[k] = v
            rows.append(tuple(sorted((k, str(v)) for k, v in d.items())))
        tables[t.name] = rows
    ntypes = len(md.TypeDef.rows) if md.TypeDef else 0
    names = sorted(f"{r.TypeNamespace}.{r.TypeName}" for r in md.TypeDef.rows) if md.TypeDef else []
    guid = pe.net.metadata.streams[b"#GUID"].get(1)
    goff = pe.get_offset_from_rva(guid.rva)
    blob = bytes(pe.net.metadata.streams[b"#Blob"].__data__) if hasattr(pe.net.metadata.streams[b"#Blob"], "__data__") else None
    pe.close()
    return tables, ntypes, names, goff, w
for n in sorted(os.listdir(a)):
    ta, na, nma, ga, wa = dump(os.path.join(a, n)); tb, nb, nmb, gb, wb = dump(os.path.join(b, n))
    total_types += na
    x = open(os.path.join(a, n), "rb").read(); y = open(os.path.join(b, n), "rb").read()
    pos = [i for i in range(min(len(x), len(y))) if x[i] != y[i]]
    allowed = set(range(0x88, 0x8C)) | set(range(ga, ga + 16))
    ok = ta == tb and na == nb and nma == nmb and ga == gb and len(x) == len(y) and all(p in allowed for p in pos) and sorted(wb) == sorted(wa)
    if not ok:
        bad += 1
        print("MISMATCH", n, ta == tb, na, nb, ga, gb, len(x), len(y), [p for p in pos if p not in allowed][:5], wb[:2])
print(f"files={len(os.listdir(a))} semantic_mismatch={bad} total_typedefs={total_types}")
sys.exit(1 if bad else 0)
