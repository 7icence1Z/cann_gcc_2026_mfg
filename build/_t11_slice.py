import io, pathlib
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
t = io.open(str(ROOT/"ops/radius/v2071-c6-c3-base/op_kernel/radius.cpp"), encoding="utf-8", newline="").read()
for s in ["template <int DD>\nstruct RadiusCsrUB {",
          "// ============== [v2032] 格首排池",
          "template <int DD>\n__aicore__ inline void RadiusCsrPrefixVec",
          "template <int DD, bool FP16, class SyncFn>",
          "// ======== [CORE-BEGIN] ========",
          "// ======== [CORE-END] ========"]:
    print("%-60s count=%d" % (repr(s)[:58], t.count(s)))
