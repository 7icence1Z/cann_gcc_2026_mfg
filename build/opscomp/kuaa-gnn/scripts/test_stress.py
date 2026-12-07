"""Stress test for the NPU radius operator: extreme inputs, edge cases, memory.

Runs in the NPU venv. Each check is self-contained (compares NPU radius output
against a Python brute-force reference with the same semantics). Fails loudly
on any mismatch or device error.

Checks:
  1. Very large N (128K, 256K) - scale and memory
  2. Tiny r (few neighbors) and huge r (all neighbors) - boundary sweep
  3. All-identical points (every pair within r)
  4. K=1 (exact one-neighbor truncation) and K >= N
  5. Non-contiguous input (transposed / sliced)
  6. Extreme shape: N=1 (single x), M=1 (single query), F=1 / F=16
  7. x != y with very different sizes (N=8, M=4096)
  8. Continuous repeated calls (memory leak / stream leak detection)
  9. Batch with all queries in one batch vs many batches
  10. r exactly 0 (should return empty; kernel guards r>0 -> [2,0])
"""

import argparse
import os
import time
from pathlib import Path

import torch
import torch_npu  # noqa: F401

from ops_gnn import radius


def _device():
    count = torch.npu.device_count()
    dev = int(os.environ.get("OPS_GNN_NPU_DEVICE", "0"))
    torch.npu.set_device(min(dev, count - 1))
    return f"npu:{min(dev, count - 1)}"


def _ref_edges(x, y, r, bx, by, k, ignore):
    """Brute-force reference: (q, i) pairs, scan-order first-k per query."""
    n, m = x.shape[0], y.shape[0]
    bx0 = torch.zeros(n, dtype=torch.long) if bx is None else bx.cpu()
    by0 = torch.zeros(m, dtype=torch.long) if by is None else by.cpu()
    r2 = float(r) * float(r)
    rows = []
    for q in range(m):
        kept = 0
        for i in range(n):
            if bx0[i].item() != by0[q].item():
                continue
            if ignore and i == q:
                continue
            diff = x[i].double() - y[q].double()
            if (diff * diff).sum().item() <= r2:
                rows.append((q, i))
                kept += 1
                if kept >= k:
                    break
    return rows


def _pairs(e):
    e = e.cpu()
    return set(zip(e[0].tolist(), e[1].tolist()))


def check(name, x, y, r, k=32, bx=None, by=None, ignore=False):
    """Run NPU radius and compare against reference; return (ok, detail)."""
    try:
        e = radius(x.to("npu"), y.to("npu"), r,
                   None if bx is None else bx.to("npu"),
                   None if by is None else by.to("npu"),
                   k, ignore_same_index=ignore).cpu()
    except Exception as exc:
        return False, f"NPU call raised: {exc!r}"
    ref = _ref_edges(x, y, r, bx, by, k, ignore)
    got = _pairs(e)
    refs = set(ref)
    # full set for count check
    full = _ref_edges(x, y, r, bx, by, 10 ** 9, ignore)
    full_by_q = {}
    for q, i in full:
        full_by_q.setdefault(q, []).append(i)
    ok = True
    for q in range(y.shape[0]):
        gotq = {i for (qq, i) in got if qq == q}
        want = min(len(full_by_q.get(q, [])), k)
        if len(gotq) != want:
            ok = False
        elif len(full_by_q.get(q, [])) <= k:
            if gotq != set(full_by_q.get(q, [])):
                ok = False
        else:
            if not gotq.issubset(set(full_by_q.get(q, []))):
                ok = False
    return ok, f"E={e.shape[1]} refE={len(ref)}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="skip very large N")
    args = ap.parse_args()

    torch.manual_seed(0)
    dev = _device()
    print("=" * 70)
    print("STRESS: radius stress test on 950PR")
    print(f"  device={dev} | torch={torch.__version__} | "
          f"torch_npu={torch_npu.__version__}")
    print("=" * 70)

    n_pass = 0
    n_total = 0

    def run(name, x, y, r, **kw):
        nonlocal n_pass, n_total
        n_total += 1
        ok, detail = check(name, x, y, r, **kw)
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        if not ok:
            # print first diff for debugging
            e = radius(x.to("npu"), y.to("npu"), r,
                       None if kw.get('bx') is None else kw['bx'].to("npu"),
                       None if kw.get('by') is None else kw['by'].to("npu"),
                       kw.get('k', 32), ignore_same_index=kw.get('ignore', False)).cpu()
            ref = _ref_edges(x, y, r, kw.get('bx'), kw.get('by'),
                             kw.get('k', 32), kw.get('ignore', False))
            print(f"  got[:10]={list(zip(e[0].tolist(), e[1].tolist()))[:10]}")
            print(f"  ref[:10]={ref[:10]}")
        n_pass += ok

    # ---- 1. large N (statistical check; full O(N^2) reference is infeasible) ----
    if not args.quick:
        for n in (128 * 1024, 256 * 1024):
            n_total += 1
            x = torch.rand(n, 3)
            try:
                e = radius(x.to("npu"), x.to("npu"), 0.05,
                           max_num_neighbors=32).cpu()
                nq = e.shape[1]
                ok = True
                # indices valid
                ok &= bool((e[0] >= 0).all() and (e[0] < n).all())
                ok &= bool((e[1] >= 0).all() and (e[1] < n).all())
                # per-query count <= K
                qc = e[0].bincount(minlength=n)
                ok &= bool((qc <= 32).all())
                # sample-verify distance < r for 200 random edges
                torch.manual_seed(0)
                pick = torch.randperm(nq)[:200]
                xq = x[e[0][pick]].double()
                yq = x[e[1][pick]].double()
                d2 = ((xq - yq) ** 2).sum(dim=1)
                ok &= bool((d2 < 0.05 * 0.05).all())
                print(f"[{'PASS' if ok else 'FAIL'}] large_N_{n//1024}K: "
                      f"E={nq}, index/count/distance sampled checks")
                n_pass += ok
            except Exception as exc:
                print(f"[FAIL] large_N_{n // 1024}K: raised {exc!r}")

    # ---- 2. r sweep ----
    x = torch.rand(512, 3)
    for r in (1e-6, 0.01, 0.1, 0.5, 1.0, 5.0):
        run(f"r_sweep_{r}", x, x, r, k=16)

    # ---- 3. all-identical points ----
    x = torch.zeros(128, 3)
    run("all_identical", x, x, 0.5, k=32)

    # ---- 4. K extremes ----
    x = torch.rand(256, 3)
    run("K1", x, x, 0.3, k=1)
    run("K_large", x, x, 0.3, k=1000)

    # ---- 5. non-contiguous input ----
    base = torch.rand(512, 6)
    x_nc = base[:, 0:3]  # non-contiguous slice
    run("noncontig_x", x_nc, base[:, 3:6], 0.3, k=32)

    # ---- 6. extreme shapes ----
    run("N1", torch.rand(1, 3), torch.rand(64, 3), 0.3, k=32)
    run("M1", torch.rand(64, 3), torch.rand(1, 3), 0.3, k=32)
    run("F1", torch.rand(64, 1), torch.rand(64, 1), 0.3, k=32)
    run("F16", torch.rand(64, 16), torch.rand(64, 16), 0.5, k=32)

    # ---- 7. x vs y size skew ----
    run("x8_y4096", torch.rand(8, 3), torch.rand(4096, 3), 0.3, k=32)

    # ---- 8. repeated calls (memory / stream leak) ----
    x = torch.rand(16384, 3)
    t0 = time.perf_counter()
    for _ in range(200):
        radius(x.to("npu"), x.to("npu"), 0.3, max_num_neighbors=32)
    torch.npu.synchronize()
    dt = time.perf_counter() - t0
    # memory check: allocator cached vs reserved should be stable across runs
    m0 = torch.npu.memory_allocated() + torch.npu.memory_reserved()
    for _ in range(50):
        radius(x.to("npu"), x.to("npu"), 0.3, max_num_neighbors=32)
    torch.npu.synchronize()
    m1 = torch.npu.memory_allocated() + torch.npu.memory_reserved()
    leak = m1 > m0 + (1 << 26)  # >64MB growth = suspicious
    print(f"[{'PASS' if not leak else 'FAIL'}] repeated_200: "
          f"{dt:.2f}s total, mem_delta={(m1-m0)//(1<<20)}MB")
    n_total += 1
    n_pass += 0 if leak else 1

    # ---- 9. batch extremes ----
    x = torch.rand(96, 3)
    y = torch.rand(96, 3)
    bx = torch.repeat_interleave(torch.arange(32), 3)
    by = bx.clone()
    run("batch_32", x, y, 0.2, k=32, bx=bx, by=by)
    # all in one batch
    bx0 = torch.zeros(96, dtype=torch.long)
    run("batch_all_one", x, y, 0.2, k=32, bx=bx0, by=bx0)

    # ---- 10. r=0 / r<0 (invalid per task doc r>0; host guards -> empty) ----
    x = torch.rand(64, 3)
    n_total += 1
    try:
        e0 = radius(x.to("npu"), x.to("npu"), 0.0, max_num_neighbors=32)
        en = radius(x.to("npu"), x.to("npu"), -1.0, max_num_neighbors=32)
        ok = (e0.shape == (2, 0) and en.shape == (2, 0))
        print(f"[{'PASS' if ok else 'FAIL'}] r_invalid(0,-1): "
              f"host returns [2,0] (r>0 required per task doc)")
        n_pass += ok
    except Exception as exc:
        print(f"[FAIL] r_invalid: raised {exc!r}")

    print("-" * 70)
    print(f"STRESS_RESULT: {n_pass}/{n_total} checks passed")
    import sys
    sys.exit(0 if n_pass == n_total else 1)


if __name__ == "__main__":
    main()
