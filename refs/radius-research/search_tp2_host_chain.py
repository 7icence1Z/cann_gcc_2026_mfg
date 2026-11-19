"""Bounded local search using the real v273 host and kernel, with a CANN API stub."""

import argparse
from collections import Counter
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import subprocess

import numpy as np

import test_v210_statement as entry

ref = entry.ref
PACKAGE = entry.ROOT / "ops/radius/v273-v202-lineowner"

HOST_SETUP = r"""
    const int64_t mode = bn;
    const auto dtype = c.fp16 ? ge::DT_FLOAT16 : ge::DT_FLOAT;
    const int64_t width = c.M * c.K;  // Independently specified by the caller.
    gert::RuntimeAttrs attrs{c.r, c.K, c.ign != 0};
    gert::InferShapeContext shape{{{c.M,c.D}}, {{2,width}}, &attrs};
    assert(ge::InferShape(&shape) == ge::GRAPH_SUCCESS);
    assert((shape.out.dims == std::vector<int64_t>{2,width}));
    gert::TilingContext ctx{{{{{c.N,c.D}}}, {{{c.M,c.D}}}, {{{c.bx+1}}}, {{{c.by+1}}}},
                            {shape.out}, {{dtype}, {dtype}}, &attrs, &td};
    // Controlled fault injections. The reference and allocation stay unchanged.
    if (c.id == META_FIRST) { attrs.hasK = false; }
    if (c.id == META_FIRST+1) { ctx.inputs[1].shape.dims[0] -= 1; }
    if (c.id == META_FIRST+2) { ctx.inputs[2].shape.dims[0] -= 1; }
    if (c.id == META_FIRST+3) { ctx.out.shape.dims[1] += 4; }
    if (optiling::TilingFunc(&ctx) != ge::GRAPH_SUCCESS) {
        if (bn == 0) { printf("REJECT %lld\n", (long long)c.id); }
        return;
    }
    assert(ctx.ws == 0 && ctx.key == static_cast<uint32_t>(dtype));
    if (bn == 0) { printf("TILING %lld %u %u %u %u %u %u %u %u\n",
                           (long long)c.id, td.n,td.m,td.d,td.k,td.bx,td.by,td.isFp16,ctx.blocks); }
    if (c.id >= META_FIRST) { return; } // Never launch an intentionally invalid descriptor.
    if (bn == 0) { bn = ctx.blocks; }
"""

OUTPUT_CHECK = r"""
        const auto *output = context->GetOutputShape(0);
        if (!output) { return ge::GRAPH_FAILED; }
        const auto &out = output->GetStorageShape();
        if (out.GetDimNum() != 2 || out.GetDim(0) != 2 || out.GetDim(1) != m * k) {
            return ge::GRAPH_FAILED;
        }
"""


def sources(fix=False, check_output=False, package=PACKAGE):
    paths = ("op_kernel/radius_tiling.h", "op_host/radius.cpp", "op_kernel/radius.cpp")
    tiling, host, kernel = [
        "\n".join(line for line in (package / path).read_text(encoding="utf-8").splitlines()
                  if not line.startswith(("#include", "#pragma once")))
        for path in paths
    ]
    if fix:
        old = "args_.seg = (td.bx > 1u);"
        assert kernel.count(old) == 1
        kernel = kernel.replace(old, "args_.seg = (td.bx > 1u || td.by > 1u);")
    if check_output:
        anchor = "        RadiusTilingData *tiling"
        assert host.count(anchor) == 1
        host = host.replace(anchor, OUTPUT_CHECK + anchor)
    return tiling, host.split("\nnamespace ops {", 1)[0], kernel


def run(cases, metadata_start, fix=False, check_output=False, *, package=PACKAGE,
        host_setup=HOST_SETUP, host_stub=entry.STUB, launch_check=""):
    arrays, table = ref.cpp_arrays(cases, point_counts_from_coords=True)
    stub = host_stub.replace("bool exclude, present = true;", "bool exclude, present = true, hasK = true;")
    stub = stub.replace("return present ? &k : nullptr;", "return present && hasK ? &k : nullptr;")
    driver = ref.DRIVER_HEAD
    start, end = driver.index("    // 逐字段"), driver.index("    std::vector<int64_t> buf", driver.index("    // 逐字段"))
    driver = driver[:start] + host_setup.replace("META_FIRST", str(metadata_start)) + driver[end:]
    driver = driver.replace("g_bn = bn;", "blockCount = bn;").replace("g_bid = bid;", "blockId = bid;")
    launch = "radius<float>(xp, yp, (GM_ADDR)c.px, (GM_ADDR)c.py, (GM_ADDR)o, nullptr, (GM_ADDR)&td);"
    assert driver.count(launch) == 1
    driver = driver.replace(launch, launch + launch_check)
    driver = driver.replace('(long long)c.id, (long long)bn,\n', '(long long)c.id, (long long)mode,\n')
    driver = driver.replace("{1, 3, 7, 40}", "{0, 1, 3, 40}")
    driver = driver.replace("__ARRAYS__", arrays).replace("__CASE_TABLE__", table)
    with TemporaryDirectory(prefix="radius-host-search-") as temp:
        cpp = Path(temp) / "search.cpp"
        cpp.write_text("\n".join((stub, *sources(fix, check_output, package), driver)), encoding="utf-8")
        exe = Path(temp) / "search.exe"
        subprocess.run(["g++", "-O2", "-std=c++17", "-ffp-contract=off", str(cpp), "-o", str(exe)],
                       check=True)
        output = subprocess.check_output([str(exe)], text=True)
    meta = [tuple(map(int, line.split()[1:])) for line in output.splitlines() if line.startswith("TILING ")]
    rejected = [int(line.split()[1]) for line in output.splitlines() if line.startswith("REJECT ")]
    return ref.parse_out(output), meta, rejected


def fixtures():
    rng = np.random.default_rng(1119)
    for bx, by in ((1, 1), (1, 2), (2, 1), (2, 2), (2, 3), (3, 2)):
        for d in (2, 3):
            for fp16 in (0, 1):
                for k, r in ((0, 1), (1, 0), (3, 1), (5, 3), (32, 1)):
                    px = [0, *range(1, bx), 9]
                    py = [0, *range(1, by), 6]
                    x = (rng.integers(-4, 5, (9, d)) / 4).tolist()
                    y = (rng.integers(-4, 5, (6, d)) / 4).tolist()
                    # Plant exact matches so the batch gate has observable consequences.
                    x[-6:] = y
                    yield ref.case(f"{bx}x{by}_d{d}_half{fp16}_k{k}", d, k, r, k == 5,
                                   px, py, x, y, fp16=fp16)
    yield ref.case("one_x_two_y", 2, 1, 1, False, [0, 1], [0, 1, 2],
                   [(0, 0)], [(0, 0)] * 2)
    yield ref.case("empty_middle_batch", 2, 3, 1, False, [0, 2, 2, 4], [0, 1, 2, 3],
                   [(0, 0)] * 4, [(0, 0)] * 3)


def verify_batch_gate():
    package = entry.ROOT / "ops/radius/v301-pair-batch-gate"
    for name in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
        assert (PACKAGE / name).read_bytes() == (package / name).read_bytes(), name
    rng = np.random.default_rng(1119301)
    cases = list(fixtures())
    for i in range(256):
        d, k, n, m = (int(rng.choice(v)) for v in ((2, 3), (1, 3, 8, 17), (4, 11, 29), (2, 9, 33)))
        bx, by = 1 + i % 4, 1 + i // 4 % 4
        px = [0, *sorted(rng.integers(0, n + 1, bx - 1).tolist()), n]
        py = [0, *sorted(rng.integers(0, m + 1, by - 1).tolist()), m]
        x = rng.integers(-12, 13, (n, d)) / 4
        y = x[rng.integers(0, n, m)]
        cases.append(ref.case(f"batch_gate_{i}", d, k, float(rng.choice((0.0, 1.0, 4.0))),
                              i % 2 != 0, px, py, x.tolist(), y.tolist(), fp16=(i // 2) % 2))

    before, old_meta, rejected = run(cases, len(cases))
    after, new_meta, rejected_after = run(cases, len(cases), package=package)
    assert not rejected and not rejected_after and old_meta == new_meta
    assert len(before) == 4 * len(cases) and before.keys() == after.keys()
    expected = [ref.oracle(c).tolist() for c in cases]
    changed = 0
    for (i, bn), got in after.items():
        assert not got["CAN"] and not got["UNW"] and got["out"] == expected[i], (i, bn)
        if before[i, bn] != got:
            assert len(cases[i]["px"]) == 2 and len(cases[i]["py"]) > 2, (i, bn)
            changed += 1
    assert changed > 0
    print(f"{len(after)} executions match reference; {changed} repaired, all others identical to v273")


def check_query_bounds():
    cases, expected = [], []
    for d in (2, 3):
        for fp16 in (0, 1):
            for left, right in ((0, 6), (2, 6), (0, 4), (2, 4)):
                for k in (1, 3, 8):
                    points = [(0,) * d] * 6
                    view = ref.case("query_view", d, k, 1, False, [0, 3, 6], [left, 3, right],
                                    points, points[:right], fp16=fp16)
                    cases.append(dict(view, y=points))
                    # The coordinate count remains six. The reference only searches the view span.
                    ref_out = ref.oracle(view).reshape(2, -1)
                    full = np.full((2, 6 * k), -1, dtype=np.int64)
                    full[:, :right * k] = ref_out
                    expected.append(full.reshape(-1).tolist())
    before, _, _ = run(cases, len(cases))
    with TemporaryDirectory(prefix="radius-query-view-") as tmp:
        package = Path(tmp)
        for name in ("op_host/radius.cpp", "op_kernel/radius_tiling.h"):
            target = package / name
            target.parent.mkdir(parents=True, exist_ok=True)
            copyfile(PACKAGE / name, target)
        kernel_path = "op_kernel/radius.cpp"
        source = (PACKAGE / kernel_path).read_text(encoding="utf-8")
        anchor = "if (b < a.bx) {"
        assert source.count(anchor) == 1
        guarded = "if (b < a.bx && b < a.by && i >= yb && i < a.py[b + 1]) {"
        (package / kernel_path).write_text(source.replace(anchor, guarded), encoding="utf-8", newline="\n")
        after, _, _ = run(cases, len(cases), package=package)

    assert before.keys() == after.keys() and len(after) == 4 * len(cases)
    errors = Counter()
    for (i, bn), got in after.items():
        assert got["out"] == expected[i] and not got["CAN"] and not got["UNW"], (i, bn)
        if before[i, bn] != got:
            py = cases[i]["py"]
            errors[py[0] > 0, py[-1] < 6] += 1
    assert errors == {(True, False): 48, (False, True): 48, (True, True): 48}
    print(f"{len(after)} query span configurations checked; v273 mismatches by prefix/suffix: {dict(errors)}")


def main():
    cases = list(fixtures())
    n = len(cases)
    fixture = ref.case("metadata", 2, 3, 1, False, [0, 6, 12], [0, 2, 4],
                       [(0, 0)] * 12, [(0, 0)] * 4)
    results, meta, rejected = run(cases + [fixture] * 4, n)
    assert not rejected
    assert results.keys() == {(i, bn) for i in range(n) for bn in (0, 1, 3, 40)}
    for i, c in enumerate(cases):
        assert meta[i] == (i, len(c["x"]), len(c["y"]), c["D"], c["K"],
                           len(c["px"])-1, len(c["py"])-1, c["fp16"], len(c["y"]))
    assert meta[-4:] == [(n, 12, 4, 2, 32, 2, 2, 0, 4),
                         (n+1, 12, 3, 2, 3, 2, 2, 0, 3),
                         (n+2, 12, 4, 2, 3, 1, 2, 0, 4),
                         (n+3, 12, 4, 2, 3, 2, 2, 0, 4)]
    expected = [ref.oracle(c).tolist() for c in cases]
    errors = Counter()
    for (i, bn), result in results.items():
        assert not result["CAN"] and not result["UNW"]
        assert result == results[i, 1], (i, bn)
        if result["out"] != expected[i]:
            c = cases[i]
            errors[len(c["px"])-1, len(c["py"])-1] += 1
            if c["name"] == "one_x_two_y":
                assert result["out"] == [0, 1, 0, 0]
    assert set(errors) == {(1, 2)}
    assert results[n-2, 1]["out"] != expected[n-2]
    repaired, checked, rejected = run(cases + [fixture] * 4, n, fix=True, check_output=True)
    assert repaired.keys() == results.keys()
    assert rejected == [n, n+1, n+3] and checked[-1] == meta[n+2]
    assert all(r["out"] == expected[i] and not r["CAN"] and not r["UNW"]
               for (i, _), r in repaired.items())

    print(f"{n} synthetic inputs / {len(results)} executions per variant; "
          f"mismatches in {sum(errors.values()) // 4} inputs: {dict(errors)}")
    print("First small witness: out", results[n-2, 1]["out"], "!= reference", expected[n-2])
    print("CPU-only temporary Bx/By gate fix: 0 mismatches; no submission source changed.")
    print("Metadata fault injection (N M D K Bx By fp16 blocks):")
    for name, (_, *values) in zip(("missing K", "storage M shortened", "storage ptr_x shortened",
                                   "external output widened"), meta[-4:]):
        print(f"  {name}: {' '.join(map(str, values))}")
    print("Invalid descriptors were inspected at host tiling only, never executed.")
    print("Independent output check detects 3/4 faults. A wrong ptr length still agrees with [2,M*K].")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--batch-gate", action="store_true", help="Verify the actual v301 candidate")
    mode.add_argument("--query-bounds", action="store_true", help="Check a temporary guard for partial query spans")
    args = parser.parse_args()
    if args.batch_gate:
        verify_batch_gate()
    elif args.query_bounds:
        check_query_bounds()
    else:
        main()
