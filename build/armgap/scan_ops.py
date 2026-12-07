# -*- coding: utf-8 -*-
# armgap: read-only op census over v2474. No writes outside build/armgap.
import re, sys, io, hashlib

P = r"ops/radius/v2474-t4tab/op_kernel/radius.cpp"
src = io.open(P, "r", encoding="utf-8", newline="").read()
lines = src.split("\n")
print("BYTES", len(src.encode("utf-8")), "LF", src.count("\n"), "CR", src.count("\r"),
      "LINES", len(lines) - (1 if src.endswith("\n") else 0),
      "MD5", hashlib.md5(src.encode("utf-8")).hexdigest())

pats = {
    "PIPE_ALL": r"PipeBarrier\s*<\s*PIPE_ALL\s*>",
    "PIPE_V": r"PipeBarrier\s*<\s*PIPE_V\s*>",
    "SETFLAG": r"SetFlag\s*<",
    "WAITFLAG": r"WaitFlag\s*<",
    "GETVAL": r"\.GetValue\s*\(",
    "SETVAL": r"\.SetValue\s*\(",
    "SYNC": r"syncAll\s*\(|SyncAll\s*\(",
    "DCPAD": r"DataCopyPad\s*\(",
    "DCOPY": r"DataCopy\s*\(",
    "GMASK": r"GatherMask\s*\(",
    "GATHER": r"\bGather\s*\(",
    "SORTPOOL": r"RadiusSortPoolG\s*<",
    "SORTGP": r"RadiusSortGP\s*<",
    "MRGSORT": r"MrgSort\s*<",
    "SORT32": r"Sort32\s*\(",
    "CAST": r"\bCast\s*\(",
    "DUP": r"Duplicate\s*\(",
    "ADDS": r"\bAdds\s*\(",
    "MULS": r"\bMuls\s*\(",
    "LINEAR": r"for\s*\(",
}

def census(lo, hi, label):
    print("\n== %s  L%d-L%d ==" % (label, lo, hi))
    for k, p in pats.items():
        rx = re.compile(p)
        hits = [i + 1 for i in range(lo - 1, min(hi, len(lines))) if rx.search(lines[i])]
        print("%-9s %4d  %s" % (k, len(hits), ",".join(map(str, hits[:40])) + ("..." if len(hits) > 40 else "")))

census(1264, 1671, "RadiusTile4Scan")
census(4208, 5660, "RadiusGlobalCSR(all)")
census(4938, 5400, "GlobalCSR stage5 cell+query loop")
census(5400, 5568, "GlobalCSR stage5b writeback")

# syncAll call sites in GlobalCSR
print("\n== syncAll call sites 4208-5660 ==")
for i in range(4207, 5660):
    if re.search(r"syncAll\s*\(", lines[i]):
        print(i + 1, lines[i].strip())
