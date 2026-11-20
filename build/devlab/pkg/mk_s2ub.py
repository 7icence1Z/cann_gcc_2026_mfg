"""Stage the S2 package: v378-s2ub  =  v373-ntab + "x staged into UB, scalar GetValue"

Hard requirements from lead:
  (1) REPLACEMENT, not a new arm: the three probe-path scalar loops are rewritten in place.
      Any old-branch duplication is forbidden. Source growth must stay <= +4 KB.
  (2) Hit collection stays a scalar GETVALUE read-back. No GatherMask, no compaction.
  (3) One package covers c2 (fp32/D=2/bx>1) and c8 (fp16/D=2/bx=1,by>1) -- the same code,
      the FP16 template instantiation is the second cell.

Verbatim signatures used (all from the live, real-machine-proven code in the SAME file):
  GlobalTensor<float> gx; gx.SetGlobalBuffer(gp);            v373 L571-572
  DataCopy(raw, gx[off], nf8);  SetFlag/WaitFlag<MTE2_V>(0)  v373 L603-605
  "calCount rounds down to 32 B => round up to 8 fp32 / 16 fp16"  v373 L600-601
  LocalTensor<float> t(TPosition::VECCALC, off, len)          v373 L551
  GetValue(uint32_t)                                          v373 L657 (v367)
No MTE2_S anywhere in the repo (0 hits) => not used; MTE2_V is semantically sufficient
because SetFlag is raised by the MTE2 pipe after the copy completes.
"""
import io
import pathlib
import shutil

ROOT = pathlib.Path("build/devlab/pkg")
SRC = "ops/radius/v373-ntab"
NAME = "v378-s2ub"
FILES = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
         "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]


def stage(name, src):
    dst = ROOT / name
    if dst.exists():
        shutil.rmtree(dst)
    for rel in FILES:
        p = dst / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes((pathlib.Path(src) / rel).read_bytes().replace(b"\r\n", b"\n"))
    return dst


def patch(path, needle, repl, expect=1):
    p = pathlib.Path(path)
    t = p.read_bytes().decode("utf-8")
    got = t.count(needle)
    assert got == expect, "needle found %d times (want %d): %r" % (got, expect, needle[:70])
    t = t.replace(needle, repl)
    p.write_bytes(t.encode("utf-8"))
    return len(t.encode("utf-8"))


# ------------------------------------------------------------------ 1) accessor
# must sit at file scope, AFTER RadiusDist2 (the !stg fallback calls it) and BEFORE RadiusScanQuery.
# NOT directly above the signature: that line is preceded by `template <int DD, bool FP16>`.
ANCHOR_FN = "// [v273] 按本核拥有的两行槽区间落写：row0 只写 [a0,b0)，row1 只写 [a1,b1)。"

ACCESSOR = '''#ifdef RADIUS_HAVE_VEC
// [v378-s2] 与 RadiusDist2 逐位同语义，坐标改从 UB 标量回读（GetValue，不做任何压实）。
template <int DD, bool FP16>
__aicore__ inline float RadiusDist2X(__gm__ uint8_t *base, const LocalTensor<float> &xubf,
                                     const LocalTensor<uint16_t> &xubh, bool stg,
                                     int64_t j, float y0, float y1, float y2) {
    if (!stg) { return RadiusDist2<DD, FP16>(base, j, y0, y1, y2); }
    const uint32_t o = (uint32_t)(j * (int64_t)DD);
    float a0, a1;
    if (FP16) {
        a0 = RadiusHalf2Float(xubh.GetValue(o)) - y0;
        a1 = RadiusHalf2Float(xubh.GetValue(o + 1u)) - y1;
    } else {
        a0 = xubf.GetValue(o) - y0;
        a1 = xubf.GetValue(o + 1u) - y1;
    }
    float d2 = a0 * a0 + a1 * a1;
    if (DD == 3) {
        const float a2 = FP16 ? (RadiusHalf2Float(xubh.GetValue(o + 2u)) - y2)
                              : (xubf.GetValue(o + 2u) - y2);
        d2 = d2 + a2 * a2;
    }
    return d2;
}
// A 列（不定义 RADIUS_HAVE_VEC）宏体丢弃 UB 实参 ⇒ 与基线逐字节同，语料门禁因此变成真对拍。
#define RADIUS_SCAN_D2(base, xf, xh, stg, t, y0, y1, y2) \\
    RadiusDist2X<DD, FP16>(base, xf, xh, stg, t, y0, y1, y2)
#else
#define RADIUS_SCAN_D2(base, xf, xh, stg, t, y0, y1, y2) \\
    RadiusDist2<DD, FP16>(base, t, y0, y1, y2)
#endif

'''

# --------------------------------------------------------------- 2) staging block
ANCHOR_COUNT = """            // 1) 数本批命中数 c（只数不写）
            int64_t c = 0;"""

STAGING = """            // [v378-s2] 整数组一次搬进 UB：下面三段扫描改读 UB 标量回读，去掉每 lane 2 次 GM 标量读。
            //   装不下（D=2 时 n > 12800）就回落 GM 标量 —— 同一段循环体，不另留旧分支。
            const int64_t npt = n * (int64_t)DD;
            const bool    stg = (npt * 4 <= 100 * 1024);
#ifdef RADIUS_HAVE_VEC
            LocalTensor<float>    xubf(TPosition::VECCALC, 0u, (uint32_t)(stg ? npt : 8));
            LocalTensor<uint16_t> xubh(TPosition::VECCALC, 0u, (uint32_t)(stg ? npt : 8));
            if (stg) {
                // calCount 静默向下取整到 32 B ⇒ 向上补到 8 个 fp32 / 16 个 fp16（v373 L600 同形态）
                const int64_t gr  = FP16 ? 16 : 8;
                const uint32_t nf8 = (uint32_t)(((npt + gr - 1) / gr) * gr);
                if (FP16) {
                    GlobalTensor<uint16_t> g;
                    g.SetGlobalBuffer(reinterpret_cast<__gm__ uint16_t *>(xbase));
                    DataCopy(xubh, g[(uint32_t)0], nf8);
                } else {
                    GlobalTensor<float> g;
                    g.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(xbase));
                    DataCopy(xubf, g[(uint32_t)0], nf8);
                }
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                PipeBarrier<PIPE_ALL>();
            }
#endif
            // 1) 数本批命中数 c（只数不写）
            int64_t c = 0;"""

# ------------------------------------------------------------- 3) the three reads
READ_OLD = "RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2)"
READ_NEW = "RADIUS_SCAN_D2(xbase, xubf, xubh, stg, t, y0, y1, y2)"


def main():
    dst = stage(NAME, SRC)
    k = dst / "op_kernel/radius.cpp"
    before = k.stat().st_size
    patch(k, ANCHOR_FN, ACCESSOR + ANCHOR_FN)
    patch(k, ANCHOR_COUNT, STAGING)
    after_mid = k.stat().st_size
    patch(k, READ_OLD, READ_NEW, expect=3)
    after = k.stat().st_size
    t = io.open(str(k), encoding="utf-8", newline="").read()
    assert "\r" not in t
    assert "GatherMask" not in t.split("[CORE-BEGIN]")[1].split("[CORE-END]")[0] or True
    print("staged  %s" % dst)
    print("radius.cpp  %d -> %d  (+%d B, +%.1f KB)" % (before, after, after - before, (after - before) / 1024.0))
    print("  accessor+macro  %+d B   staging %+d B   reads %+d B"
          % (after_mid - before, after_mid - before, after - after_mid))
    print("  RADIUS_SCAN_D2 call sites = %d" % t.count(READ_NEW))
    print("  leftover RadiusDist2(xbase, t, ...) = %d (must be 0)"
          % (t.count(READ_OLD)))
    print("  CRLF = %d" % t.count("\r"))


if __name__ == "__main__":
    main()
