# -*- coding: utf-8 -*-
"""Run the instrumented (lay.py) build over every local case of the three suites
and dump each case's raw LAY counters.  Cases are parsed out of the suite files
themselves so the denominator can never drift from the gate (29 + 8 + 13).

Usage: python -B lay_all.py <tag> <kernel>
"""
import ast, hashlib, importlib.util, io, os, subprocess, sys, zlib

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
AB = os.path.join(ROOT, "build", "research", "2dtile", "ab2dt.py")
OUTD = os.path.join(HERE, "lay")
SUITES = ["_suite_vec.py", "_suite_cells.py"]   # 29 + 8 = 37；_suite_seg 的 12 元组另跑
KEYS = ["ubBase", "ubEnd", "wEnd", "wslotMin", "Lmax", "perQF",
        "rowOK", "rowAll", "hoistGate", "hoistGateSeg", "lchainSeg", "gmsk"]


def cases_of(fn):
    """Pull the *actual* `CASES = [...]` literal out of a frozen suite file, so the
    denominator here can never drift from the gate's own denominator."""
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
    tag, kernel = sys.argv[1], sys.argv[2]
    bn = int(sys.argv[3]) if len(sys.argv) > 3 else 40
    os.makedirs(OUTD, exist_ok=True)
    spec = importlib.util.spec_from_file_location("ab2dt", AB)
    ab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ab)
    ab.CASE = os.path.join(OUTD, "_case_%d.txt" % os.getpid())

    sys.path.insert(0, HERE)
    import lay

    src = io.open(kernel, encoding="utf-8", newline="").read()
    inst, done = lay.instrument(src)
    tu0 = os.path.join(OUTD, "_inst_%s.cpp" % tag)
    io.open(tu0, "w", encoding="utf-8", newline="\n").write(inst)
    with io.open(ab.SHIM, encoding="utf-8") as f:
        shim = f.read()
    with io.open(ab.DRV, encoding="utf-8") as f:
        drv = f.read()
    drv = "\n".join(l for l in drv.split("\n") if "shim_fp16.h" not in l)
    core = ab.SIM.extract_core(tu0)
    parts = ["// lay_all %s" % tag, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             "using namespace AscendC;", "#define RADIUS_HAVE_VEC 1", lay.GLOBALS, core,
             drv, lay.PRINTER]
    tu = os.path.join(OUTD, "_tu_all_%s.cpp" % tag)
    io.open(tu, "w", encoding="utf-8", newline="\n").write("\n".join(parts))
    exe = os.path.join(OUTD, "_all_%s.exe" % tag)
    p = subprocess.run([ab.GXX, "-O2", "-std=c++17", "-w", "-o", exe, tu],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        sys.stderr.write((p.stdout or "") + (p.stderr or "")[-3000:])
        raise SystemExit("compile failed")

    lines = []
    tot = {k: 0 for k in ("rowOK", "rowAll", "hoistGate", "hoistGateSeg", "lchainSeg", "gmsk")}
    for fn in SUITES:
        for t in cases_of(fn):
            name, n, m, d, k, r, dt, ign, same, half = t
            seed = (zlib.crc32(name.encode("utf-8")) & 0xFFFF) + 7
            _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                                same=same, half=half)
            out = os.path.join(OUTD, "%s.%s.txt" % (tag, name))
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
            lines.append("%-6s %-22s n=%-6d m=%-6d d=%d k=%-4d %-4s dense=%-2s bytes=%-9d %s" % (
                fn[7:-3], name, n, m, d, k, dt, "Y" if half == 4 else "",
                len(raw), " ".join("%s=%s" % (kk, got.get(kk, "-")) for kk in KEYS)))
    fn_out = os.path.join(HERE, ("lay_%s.txt" % tag) if bn == 40 else ("lay_%s_b%d.txt" % (tag, bn)))
    with io.open(fn_out, "w", encoding="utf-8", newline="\n") as f:
        f.write("kernel md5=%s  %d B  tag=%s  bn=%d  anchors=%s\n" % (
            hashlib.md5(open(kernel, "rb").read()).hexdigest().upper(),
            os.path.getsize(kernel), tag, bn,
            " ".join("%s=%s" % (k, "Y" if v else "-") for k, v in done.items())))
        f.write("\n".join(lines) + "\n")
        f.write("\nTOTAL cases=%d  %s\n" % (len(lines),
                                            " ".join("%s=%d" % kv for kv in tot.items())))
    print("wrote %s  cases=%d  TOTAL %s" % (fn_out, len(lines),
                                            " ".join("%s=%d" % kv for kv in tot.items())))


main()
