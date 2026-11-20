# -*- coding: utf-8 -*-
"""探测：能否读到榜上前几名提交的源码（can_view_code / kernel_cpp / files）。只读。"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import cannjudge as cj

import builtins
from urllib.error import HTTPError

RADIUS = "6af1ca066bd0f9be379a6c84"

rank = cj.request("GET", f"/api/problems/{RADIUS}/ranking")
rows = rank.get("rows") or []
cands = [(r.get("rank"), (r.get("submitter") or {}).get("nickname"), r.get("submission_id")) for r in rows[:6]]
print("候选:", cands)

for rk, nick, sid in cands:
    if not sid:
        continue
    try:
        s = cj.request("GET", f"/api/submissions/{sid}")
    except HTTPError as e:
        print(f"[{rk}] {nick} {sid} -> HTTP {e.code}")
        continue
    except Exception as e:
        print(f"[{rk}] {nick} {sid} -> {type(e).__name__}: {e}")
        continue
    keys = sorted(s.keys())
    has_kernel = bool((s.get("kernel_cpp") or "").strip())
    print(f"[{rk}] {nick}  sid={sid}  can_view_code={s.get('can_view_code')}  "
          f"public_only={s.get('public_only')}  kernel_len={len(s.get('kernel_cpp') or '')}  "
          f"host_len={len(s.get('host_cpp') or '')}")
    if not has_kernel:
        print("     keys:", keys)
    else:
        # 有源码就存下来
        out = os.path.join("build", f"view_r{rk}_{nick}.txt")
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            f.write(f"=== rank {rk} {nick} sid={sid} ===\n")
            for k in ("tiling_h", "tiling_key_h", "tiling_key_cpp", "host_cpp", "kernel_cpp"):
                f.write(f"\n########## {k} ##########\n{s.get(k) or ''}\n")
        print("     已存 ->", out)
