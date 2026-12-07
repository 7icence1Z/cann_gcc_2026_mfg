# -*- coding: utf-8 -*-
"""Diff v2090 vs parent v2072 (op_kernel/radius.cpp), write unified diff to _diff.txt."""
import difflib
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
A = ROOT / "ops/radius/v2072-t11-combo/op_kernel/radius.cpp"
B = ROOT / "ops/radius/v2090-f3-s24-scalar/op_kernel/radius.cpp"
a = A.read_text(encoding="utf-8").split("\n")
b = B.read_text(encoding="utf-8").split("\n")
out = list(difflib.unified_diff(a, b, fromfile=str(A), tofile=str(B), lineterm="", n=6))
dst = ROOT / "build/v2090_gate/_diff.txt"
dst.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
print("diff lines:", len(out))
print("old lines:", len(a), "new lines:", len(b))
# also byte sizes / CRLF
for p in (A, B):
    raw = p.read_bytes()
    print(p.name, len(raw), "CRLF:", raw.count(b"\r\n"))
