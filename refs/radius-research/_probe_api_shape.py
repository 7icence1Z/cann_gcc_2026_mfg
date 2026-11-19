# -*- coding: utf-8 -*-
"""Inspect the local harness API shape (parse_out / case keys) before writing the real check."""
from search_tp2_host_chain import entry, fixtures, ref, run

cases = list(fixtures())[:3]
out, meta, rejected = run(cases, len(cases), package=entry.ROOT / "ops/radius/v273-v202-lineowner")
print("type(out) =", type(out))
if isinstance(out, dict):
    print("keys[:4] =", list(out.keys())[:4])
    k0 = list(out.keys())[0]
    v = out[k0]
    print("type(v) =", type(v), "len =", len(v) if hasattr(v, "__len__") else "-")
    print("v[:6] =", v[:6] if hasattr(v, "__getitem__") else v)
else:
    print("len =", len(out), "first =", out[:2])
print("meta[0] =", meta[0] if meta else None)
print("rejected =", rejected)
print("case0 keys =", sorted(cases[0].keys()))
print("case0 name/id/M/K/bx/by =", cases[0].get("name"), cases[0].get("id"),
      cases[0].get("M"), cases[0].get("K"), cases[0].get("bx"), cases[0].get("by"))
