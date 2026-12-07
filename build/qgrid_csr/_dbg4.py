import io, os, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8")
ROOT=r"D:\cann_gcc_2026_mfg"
OUTD=os.path.join(ROOT,"build","research","2dtile","_suite")
tu=io.open(os.path.join(OUTD,"_tu_v576-qgrid-csr_B.cpp"),encoding="utf-8").read()
i0=tu.index("bool RadiusQGridCsr"); i1=tu.index("#endif  // RADIUS_HAVE_VEC", i0)
head, body, tail = tu[:i0], tu[i0:i1], tu[i1:]
marks=[
 ("    if (wEnd > (188u * 1024u)) { return false; }",
  '    if (wEnd > (188u * 1024u)) { return false; }\n    fprintf(stderr, "M1 nx=%d s=%g mn0=%g mn1=%g nq=%lld kk=%lld n=%lld\\n", (int)nx, (double)s, (double)mn0, (double)mn1, (long long)nq, (long long)kk, (long long)n); fflush(stderr);'),
 ("    // ---------------- 写端决策",
  '    { long long tot=0; for (int64_t q=0;q<nq;++q) tot += (long long)(((uint32_t)cellw.GetValue((uint32_t)qcl.GetValue((uint32_t)q)))>>8 & 0xFFu); fprintf(stderr,"M5 hist-sum=%lld nq=%lld\\n",tot,(long long)nq); fflush(stderr);' + '\n    }\n    // ---------------- 写端决策'),
 ("    const float r2 = a.r2;",
  '    const float r2 = a.r2;\n    fprintf(stderr, "M5b bs=%d nslot=%lld sbase=%lld\\n", (int)bs, (long long)nslot, (long long)sbase); fflush(stderr);'),
 ("                const int32_t st = (int32_t)(nw >> 16);",
  '                const int32_t st = (int32_t)(nw >> 16);\n                if (st < 0 || st + gl > (int32_t)nq) { fprintf(stderr, "BAD st=%d gl=%d nq=%lld d=%d c=%d\\n", st, gl, (long long)nq, d, c); fflush(stderr); }'),
 ("    if (sk.burst) {",
  '    { long long f=0; for (int64_t q=0;q<nq;++q) f += (long long)qct.GetValue((uint32_t)q); fprintf(stderr,"M7 hits=%lld burst=%d\\n",f,(int)sk.burst); fflush(stderr); }\n    if (sk.burst) {'),
 ("        DataCopyPad(gw0[sbase], v0, cp);",
  '        fprintf(stderr, "M8 pad v0[0]=%lld v1[%lld]=%lld\\n", (long long)v0.GetValue(0u), (long long)(nslot-1), (long long)v1.GetValue((uint32_t)(nslot-1))); fflush(stderr);\n        DataCopyPad(gw0[sbase], v0, cp);'),
 ("    return true;\n}", '    fprintf(stderr, "M9 return true\\n"); fflush(stderr);\n    return true;\n}'),
]
for a,b in marks:
    n=body.count(a)
    if n!=1: print("ANCHOR",n,repr(a[:60])); sys.exit(3)
    body=body.replace(a,b)
dst=os.path.join(ROOT,"build","qgrid_csr","_dbg_tu.cpp")
io.open(dst,"w",encoding="utf-8",newline="\n").write(head+body+tail)
exe=os.path.join(ROOT,"build","qgrid_csr","_dbg.exe")
p=subprocess.run([r"C:\mingw64\bin\g++.exe","-O2","-std=c++17","-w","-o",exe,dst],capture_output=True,text=True,encoding="utf-8",errors="replace")
print("compile rc",p.returncode); print((p.stdout or "")+(p.stderr or ""))
