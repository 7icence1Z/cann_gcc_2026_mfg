import io, os, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8")
ROOT=r"D:\cann_gcc_2026_mfg"
OUTD=os.path.join(ROOT,"build","research","2dtile","_suite")
src=os.path.join(OUTD,"_tu_v576-qgrid-csr_B.cpp")
tu=io.open(src,encoding="utf-8").read()
i0=tu.index("bool RadiusQGridCsr")
i1=tu.index("#endif  // RADIUS_HAVE_VEC", i0)
head, body, tail = tu[:i0], tu[i0:i1], tu[i1:]
print("body bytes", len(body))
marks=[
 ("    if (wEnd > (188u * 1024u)) { return false; }",
  '    if (wEnd > (188u * 1024u)) { return false; }\n    fprintf(stderr, "M1 gates-ok nx=%d NC=%d wEnd=%u bs?\\n", (int)nx, (int)NC, (unsigned)wEnd); fflush(stderr);'),
 ("        if (e < ntab) { ix.SetValue(e, e * stb); }",
  '        if (e < ntab) { ix.SetValue(e, e * stb); }\n        fprintf(stderr, "M2 ix-table-ok ntab=%u\\n", (unsigned)ntab); fflush(stderr);'),
 ("    Duplicate(cellF, 0.0f, (uint32_t)NC);",
  '    fprintf(stderr, "M3 y-loaded\\n"); fflush(stderr);\n    Duplicate(cellF, 0.0f, (uint32_t)NC);\n    fprintf(stderr, "M4 cell-cleared\\n"); fflush(stderr);'),
 ("    // ---------------- 写端决策",
  '    fprintf(stderr, "M5 table-built\\n"); fflush(stderr);\n    // ---------------- 写端决策'),
 ("        LocalTensor<int32_t> cpl = p0.ReinterpretCast<int32_t>();",
  '        LocalTensor<int32_t> cpl = p0.ReinterpretCast<int32_t>();\n        fprintf(stderr, "M6 blk nbase=%lld valid=%lld c0=%d\\n", (long long)nbase, (long long)valid, (int)(cpl.GetValue(0u) - QG_MAGICI)); fflush(stderr);'),
 ("                const int32_t st = (int32_t)(nw >> 16);",
  '                const int32_t st = (int32_t)(nw >> 16);\n                if (st < 0 || st + gl > (int32_t)nq) { fprintf(stderr, "BAD st=%d gl=%d nq=%lld d=%d\\n", st, gl, (long long)nq, d); fflush(stderr); }'),
 ("    if (sk.burst) {",
  '    fprintf(stderr, "M7 filled burst=%d\\n", (int)sk.burst); fflush(stderr);\n    if (sk.burst) {'),
 ("        DataCopyPad(gw1[sbase], v1, cp);",
  '        DataCopyPad(gw1[sbase], v1, cp);\n        fprintf(stderr, "M8 flushed\\n"); fflush(stderr);'),
]
for a,b in marks:
    n=body.count(a)
    if n!=1:
        print("ANCHOR",n,repr(a[:70])); sys.exit(3)
    body=body.replace(a,b)
tu=head+body+tail
dst=os.path.join(ROOT,"build","qgrid_csr","_dbg_tu.cpp")
io.open(dst,"w",encoding="utf-8",newline="\n").write(tu)
exe=os.path.join(ROOT,"build","qgrid_csr","_dbg.exe")
p=subprocess.run([r"C:\mingw64\bin\g++.exe","-O2","-std=c++17","-w","-o",exe,dst],capture_output=True,text=True,encoding="utf-8",errors="replace")
print("compile rc",p.returncode); print((p.stdout or "")+(p.stderr or ""))
