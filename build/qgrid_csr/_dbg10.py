# c4like 形状的"每核查询数 + 本臂闸状态"实测（shim，bn=40 模拟 40 核）
import importlib.util, io, os, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8")
ROOT = r"D:\cann_gcc_2026_mfg"
OUTD = os.path.join(ROOT, "build", "research", "2dtile", "_suite")
AB = os.path.join(ROOT, "build", "research", "2dtile", "ab2dt.py")
spec = importlib.util.spec_from_file_location("ab2dt", AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(ROOT, "build", "qgrid_csr", "_dbg_case.txt")
tu = io.open(os.path.join(OUTD, "_tu_v576-qgrid-csr_B.cpp"), encoding="utf-8").read()
i0 = tu.index("bool RadiusQGridCsr"); i1 = tu.index("#endif  // RADIUS_HAVE_VEC", i0)
head, body, tail = tu[:i0], tu[i0:i1], tu[i1:]
marks = [
    ("    if (wEnd > (188u * 1024u)) { return false; }",
     '    fprintf(stderr, "ARM qs0=%lld qs1=%lld nx=%d s=%.4f nq=%lld kk=%lld n=%lld NC=%d\\n",'
     '(long long)qs0,(long long)qs1,(int)nx,(double)s,(long long)nq,(long long)kk,(long long)n,(int)NC); fflush(stderr);'),
    ("    const float r2 = a.r2;",
     '    const float r2 = a.r2;\n    fprintf(stderr, "  bs=%d nslot=%lld sbase=%lld\\n",(int)bs,(long long)nslot,(long long)sbase); fflush(stderr);'),
    ("    if (sk.burst) {",
     '    { long long f=0, ret=0; for (int64_t q=0;q<nq;++q) { f+=(long long)qct.GetValue((uint32_t)q); if (qct.GetValue((uint32_t)q)==(uint32_t)kk) ++ret; }'
     ' fprintf(stderr,"  hits=%lld retired=%lld/%lld\\n",f,ret,(long long)nq); fflush(stderr); }\n    if (sk.burst) {'),
]
for a, b in marks:
    assert body.count(a) == 1, (a[:40], body.count(a))
    body = body.replace(a, b)
dst = os.path.join(ROOT, "build", "qgrid_csr", "_dbg_tu.cpp")
io.open(dst, "w", encoding="utf-8", newline="\n").write(head + body + tail)
exe = os.path.join(ROOT, "build", "qgrid_csr", "_dbg.exe")
p = subprocess.run([r"C:\mingw64\bin\g++.exe", "-O2", "-std=c++17", "-w", "-o", exe, dst],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
assert p.returncode == 0, (p.stdout, p.stderr)

# c4like = 4096 64 16384 2 1 1 r=0.0977 fp32（真 fixture 的 meta）：shim 的 cloud 是 0.5 步长格点，
# 等价几何用 half=400 (span 400) + r=6.0（nx=64, s=6.25），m=4096 ⇒ bn=40 每核 102/103 条。
for nm, n, m, d, k, rr, bn in [("c4like-geom", 16384, 4096, 2, 64, 6.0, 40)]:
    _n, c = ab.case_of(nm, n, m, d, k, rr, ign=False, dtype="f32", seed=11, same=False, half=400)
    r_, e = ab.run(exe, c, os.path.join(ROOT, "build", "qgrid_csr", "_x.txt"), bn)
    lines = [l for l in (e or "").split("\n") if l.startswith("ARM") or l.startswith("  bs") or l.startswith("  hits")]
    print("%s  bn=%d  行数=%d" % (nm, bn, len(lines)))
    for l in lines[:9]:
        print("   " + l.strip())
    if len(lines) > 9:
        print("   ...")
        for l in lines[-6:]:
            print("   " + l.strip())
