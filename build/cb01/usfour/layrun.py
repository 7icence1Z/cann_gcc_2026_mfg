# -*- coding: utf-8 -*-
"""Run the lay2-instrumented build over (a) lay.py's 4 base cases, or (b) every case of
_suite_vec + _suite_cells, at a chosen blockDim, and dump the raw LAY counters.

Usage:
  python -B layrun.py <tag> <kernel> <bn> base          # lay.py CASES: d2f32 d3f32 d2f16 d3f16
  python -B layrun.py <tag> <kernel> <bn> all           # 29 + 8 suite cases (denominator from the gates)
  python -B layrun.py <tag> <kernel> <bn> <name> [...]   # suite case names
"""
import ast
import hashlib
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
AB = os.path.join(ROOT, "build", "research", "2dtile", "ab2dt.py")
OUTD = os.path.join(HERE, "lay1483")
SUITES = ["_suite_vec.py", "_suite_cells.py"]
KEYS = ["ubBase", "ubEnd", "wEnd", "wslotMin", "Lmax", "perQF",
        "rowOK", "rowAll", "hoistGate", "hoistGateSeg", "lchainSeg", "gmsk",
        "alMax", "blk", "nqMax", "capMax", "frm", "frm1", "nf1", "nf2", "nf3", "nf4"]
TOTKEYS = ["rowOK", "rowAll", "hoistGate", "hoistGateSeg", "lchainSeg", "gmsk",
           "blk", "frm", "frm1", "nf1", "nf2", "nf3", "nf4"]


def cases_of(fn):
    txt = io.open(os.path.join(ROOT, "build", fn), encoding="utf-8").read()
    i = txt.index("CASES = [")
    j = txt.index("[", i)
    depth = 0
    for k in range(j, len(txt)):
        if txt[k] == "[":
            depth += 1
        elif txt[k] == "]":
            depth -= 1
            if depth == 0:
                break
    return ast.literal_eval(txt[j:k + 1])


def main():
    tag, kernel, bn = sys.argv[1], sys.argv[2], int(sys.argv[3])
    rest = sys.argv[4:] or ["base"]
    os.makedirs(OUTD, exist_ok=True)
    spec = importlib.util.spec_from_file_location("ab2dt", AB)
    ab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ab)
    ab.CASE = os.path.join(OUTD, "_case_%d.txt" % os.getpid())

    sys.path.insert(0, HERE)
    import lay
    import lay2

    src = io.open(kernel, encoding="utf-8", newline="").read()
    inst, done = lay2.instrument(src)
    with io.open(ab.SHIM, encoding="utf-8") as f:
        shim = f.read()
    with io.open(ab.DRV, encoding="utf-8") as f:
        drv = f.read()
    drv = "\n".join(l for l in drv.split("\n") if "shim_fp16.h" not in l)
    tu0 = os.path.join(OUTD, "_inst_%s_b%d.cpp" % (tag, bn))
    io.open(tu0, "w", encoding="utf-8", newline="\n").write(inst)
    if hasattr(ab.SIM, "extract_core_from_text"):
        core = ab.SIM.extract_core_from_text(inst)
    else:
        # ⚠️ radius_hostsim has only extract_core(path) — pass the *instrumented* file, never
        # the original kernel, or every counter silently reads 0 (burned once already).
        core = ab.SIM.extract_core(tu0)
    parts = ["// layrun %s" % tag, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             "using namespace AscendC;", "#define RADIUS_HAVE_VEC 1", lay2.GLOBALS, core,
             drv, lay2.PRINTER]
    tu = os.path.join(OUTD, "_tu_%s_b%d.cpp" % (tag, bn))
    io.open(tu, "w", encoding="utf-8", newline="\n").write("\n".join(parts))
    exe = os.path.join(OUTD, "_%s_b%d.exe" % (tag, bn))
    p = subprocess.run([ab.GXX, "-O2", "-std=c++17", "-w", "-o", exe, tu],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        sys.stderr.write((p.stdout or "") + (p.stderr or "")[-4000:])
        raise SystemExit("compile failed")
    print("anchors: " + " ".join("%s=%s" % (k, "Y" if v else "-") for k, v in done.items()))

    JUDGE = [
        # name              n      m    d   k   r   dtype ign same half
        ("judge-c1", 448, 75, 3, 32, 6.0, "f32", False, False, 400),
        ("judge-c7", 448, 75, 3, 32, 6.0, "f16", False, False, 400),
        ("judge-c2", 448, 20, 2, 32, 6.0, "f32", False, False, 400),
        ("judge-c8", 448, 20, 2, 32, 6.0, "f16", False, False, 400),
        ("judge-c6", 4096, 200, 2, 32, 6.0, "f32", False, False, 400),
        ("judge-c3", 16384, 1500, 2, 64, 6.0, "f16", False, False, 400),
    ]
    todo = []
    if rest[0] == "judge":
        for t in JUDGE:
            if len(rest) == 1 or t[0] in rest:
                todo.append(("judge",) + t)
    elif rest[0] == "base":
        for key in ("d2f32", "d3f32", "d2f16", "d3f16", "big1", "small"):
            todo.append(("base",) + tuple(lay.CASES[key]))
    else:
        want = set(rest) if rest[0] != "all" else None
        for fn in SUITES:
            for t in cases_of(fn):
                if want is None or t[0] in want:
                    todo.append((fn[7:-3],) + tuple(t))
    lines = []
    tot = {k: 0 for k in TOTKEYS}
    for t in todo:
        suite, name, n, m, d, k, r, dt, ign, same, half = t
        seed = (zlib.crc32(name.encode("utf-8")) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        out = os.path.join(OUTD, "%s.b%d.%s.txt" % (tag, bn, name))
        raw, err = ab.run(exe, c, out, bn)
        got = {}
        for l in (err or "").split("\n"):
            if l.startswith("LAY "):
                for kv in l[4:].split():
                    a, _, b = kv.partition("=")
                    if a in KEYS:
                        got[a] = b
        for kk in tot:
            tot[kk] += int(got.get(kk, "0") or 0)
        lines.append("%-6s %-22s n=%-6d m=%-6d d=%d k=%-4d %-4s ign=%d same=%d cm=%-3s bytes=%-10d %s" % (
            suite, name, n, m, d, k, dt, ign, same, half,
            len(raw), " ".join("%s=%s" % (kk, got.get(kk, "-")) for kk in KEYS)))
    fn_out = os.path.join(HERE, "lay1483_%s_b%d.txt" % (tag, bn))
    with io.open(fn_out, "w", encoding="utf-8", newline="\n") as f:
        f.write("kernel md5=%s  %d B  tag=%s  bn=%d\nanchors: %s\n" % (
            hashlib.md5(open(kernel, "rb").read()).hexdigest().upper(),
            os.path.getsize(kernel), tag, bn,
            " ".join("%s=%s" % (k, "Y" if v else "-") for k, v in done.items())))
        f.write("\n".join(lines) + "\n")
        f.write("\nTOTAL cases=%d  %s\n" % (len(lines), " ".join("%s=%d" % kv for kv in tot.items())))
    print("wrote %s  cases=%d  TOTAL %s" % (fn_out, len(lines),
                                            " ".join("%s=%d" % kv for kv in tot.items())))


main()
