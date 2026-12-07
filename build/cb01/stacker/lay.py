# -*- coding: utf-8 -*-
"""Layout / gate instrumentation for merged kernels.

Injects, at anchors whose text is asserted to occur exactly once:
  - max(ubEnd), max(wEnd), min(wslot), max(Lmax)   -> the UB table + L_eff reading
  - counters for the merged packages' mechanism gates (rowOK / hoist gate / lchain
    segGate branch / gmask mask build)
and runs the given cells shapes with the judge topology (bn=40).

Usage: python -B lay.py <tag> <kernel> [case ...]
"""
import hashlib, importlib.util, io, os, subprocess, sys, zlib

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
AB = os.path.join(ROOT, "build", "research", "2dtile", "ab2dt.py")
OUTD = os.path.join(HERE, "lay")

CASES = {
    "d2f32": ("lay-d2-f32", 20000, 6000, 2,   64, 6.0, "f32", False, False, 400),
    "d3f32": ("lay-d3-f32", 20000, 6000, 3,   32, 6.0, "f32", False, False, 400),
    "d2f16": ("lay-d2-f16", 61440, 5100, 2,   32, 6.0, "f16", False, False, 400),
    "d3f16": ("lay-d3-f16", 61440, 5100, 3,   64, 6.0, "f16", False, False, 400),
    "big1":  ("lay-big-f32", 20000, 25757, 2, 64, 6.0, "f32", False, False, 400),
    "small": ("lay-small",   16384,  6144, 2,   8, 6.0, "f32", False, False, 400),
}

GLOBALS = ("static unsigned LAY_UB=0, LAY_UBB=0, LAY_W=0, LAY_WS=0xFFFFFFFFu, LAY_LMAX=0, LAY_PQF=0;\n"
           "static long long ROWOK=0, ROWALL=0, HGATE=0, HSEG=0, LSEG=0, GMSK=0;")

PRINTER = r'''
#include <cstdio>
static struct LRep { ~LRep() {
  fprintf(stderr, "LAY ubBase=%u ubEnd=%u wEnd=%u wslotMin=%u Lmax=%u perQF=%u rowOK=%lld rowAll=%lld "
                  "hoistGate=%lld hoistGateSeg=%lld lchainSeg=%lld gmsk=%lld\n",
          LAY_UBB, LAY_UB, LAY_W, LAY_WS, LAY_LMAX, LAY_PQF, ROWOK, ROWALL, HGATE, HSEG, LSEG, GMSK); } } g_lrep;
'''


def ins_after_prefix(lines, prefix, code, tag):
    hit = [i for i, l in enumerate(lines) if l.strip().startswith(prefix)]
    if len(hit) != 1:
        return False
    lines[hit[0] + 1:hit[0] + 1] = code
    return True


def instrument(src):
    lines = src.split("\n")
    done = {}
    done["layout"] = ins_after_prefix(lines, "const bool wOK = (wEnd <= (188u * 1024u));", [
        "    { if (ubEnd > LAY_UB) { LAY_UB = ubEnd; } if (wEnd > LAY_W) { LAY_W = wEnd; } }"], "layout")
    wsl = [i for i, l in enumerate(lines) if l.strip().startswith("? ((nslotMx < 1) ? 1 : nslotMx)")]
    if len(wsl) == 1:
        lines.insert(wsl[0] + 1, "    { if ((unsigned)wslot < LAY_WS) { LAY_WS = (unsigned)wslot; } }")
        done["wslot"] = True
    lmax = [i for i, l in enumerate(lines) if l.strip().startswith("int Lmax = 1;")]
    if len(lmax) == 1:
        lines.insert(lmax[0] + 1, "    { if ((unsigned)Lmax > LAY_LMAX) { LAY_LMAX = (unsigned)Lmax; } }")
        done["Lmax"] = True
    done["spine"] = ins_after_prefix(lines, "const uint32_t ubEnd = ubBase", [
        "    { if ((unsigned)ubBase > LAY_UBB) { LAY_UBB = (unsigned)ubBase; }",
        "      if (ubEnd > LAY_UB) { LAY_UB = ubEnd; }",
        "      if ((unsigned)Lmax > LAY_LMAX) { LAY_LMAX = (unsigned)Lmax; }",
        "      LAY_PQF = perQF; }"], "spine")
    done["wend"] = ins_after_prefix(lines, "const uint32_t wEnd = oW1 +", [
        "    { if (wEnd > LAY_W) { LAY_W = wEnd; } }"], "wend")
    done["rowOK"] = ins_after_prefix(
        lines, "&& (a.k > 0) && (a.k <= 256)",
        ["            { ROWALL += 1; if (rowOK) { ROWOK += 1; } }"], "rowOK")
    done["hoist"] = ins_after_prefix(
        lines, "if (!segGate || rowOK) {",
        ["                { HGATE += 1; if (segGate) { HSEG += 1; } }"], "hoist")
    done["lchain"] = ins_after_prefix(
        lines, "if (segGate) {",
        ["            { LSEG += 1; }"], "lchain")
    done["gmask"] = ins_after_prefix(
        lines, "LocalTensor<int32_t> pmsk(", ["    { GMSK += 1; }"], "gmask")
    return "\n".join(lines), done


def main():
    tag, kernel = sys.argv[1], sys.argv[2]
    want = sys.argv[3:] or ["d2f32", "d3f32", "d2f16", "d3f16"]
    os.makedirs(OUTD, exist_ok=True)
    spec = importlib.util.spec_from_file_location("ab2dt", AB)
    ab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ab)
    ab.CASE = os.path.join(OUTD, "_case_%d.txt" % os.getpid())

    src = io.open(kernel, encoding="utf-8", newline="").read()
    inst, done = instrument(src)
    print("anchors: " + " ".join("%s=%s" % (k, "Y" if v else "-") for k, v in done.items()))

    with io.open(ab.SHIM, encoding="utf-8") as f:
        shim = f.read()
    with io.open(ab.DRV, encoding="utf-8") as f:
        drv = f.read()
    drv = "\n".join(l for l in drv.split("\n") if "shim_fp16.h" not in l)
    core = ab.SIM.extract_core_from_text(inst) if hasattr(ab.SIM, "extract_core_from_text") \
        else ab.SIM.extract_core(kernel)
    if not hasattr(ab.SIM, "extract_core_from_text"):
        tu0 = os.path.join(OUTD, "_inst_%s.cpp" % tag)
        io.open(tu0, "w", encoding="utf-8", newline="\n").write(inst)
        core = ab.SIM.extract_core(tu0)
    parts = ["// lay.py %s" % tag, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             "using namespace AscendC;", "#define RADIUS_HAVE_VEC 1", GLOBALS, core, drv, PRINTER]
    tu = os.path.join(OUTD, "_tu_%s.cpp" % tag)
    io.open(tu, "w", encoding="utf-8", newline="\n").write("\n".join(parts))
    exe = os.path.join(OUTD, "_%s.exe" % tag)
    p = subprocess.run([ab.GXX, "-O2", "-std=c++17", "-w", "-o", exe, tu],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        sys.stderr.write((p.stdout or "") + (p.stderr or "")[-3000:])
        raise SystemExit("compile failed: %s" % tag)
    print("  compile OK  kernel md5=%s  %d B" %
          (hashlib.md5(open(kernel, "rb").read()).hexdigest().upper(), os.path.getsize(kernel)))
    for key in want:
        name, n, m, d, k, r, dt, ign, same, half = CASES[key]
        seed = (zlib.crc32(name.encode("utf-8")) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
        out = os.path.join(OUTD, "%s.%s.txt" % (tag, key))
        raw, err = ab.run(exe, c, out, 40)
        lay = [l for l in (err or "").split("\n") if l.startswith("LAY ")]
        print("  %-7s bytes=%-9d %s" % (key, len(raw), lay[0] if lay else "NO LAY LINE"))


if __name__ == '__main__':
    main()
