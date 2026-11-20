"""Stage s2u = wvu (4-point unrolled v313 probe loops) + S2 (x staged in UB, scalar GetValue).

Why: s2ub (UB staging on the *serial* loops) measured 1.01-1.05x on the E family == no gain.
  The 45 cyc/lane is a dependent load->compare->branch chain, not GM latency, so swapping the
  medium alone cashes nothing. wvu (unroll) alone was 1.39x. The only place S2 can pay is on top
  of the ILP that the unroll provides -> one package, one replacement, c2 + c8 together.

Built FROM the already-staged wvu package so the two patches compose without duplication.
"""
import io
import pathlib
import re
import shutil

ROOT = pathlib.Path("build/devlab/pkg")
SRC = "build/devlab/pkg/wvu"
NAME = "s2u"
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
    t = pathlib.Path(path).read_bytes().decode("utf-8")
    got = t.count(needle)
    assert got == expect, "needle found %d times (want %d): %r" % (got, expect, needle[:70])
    pathlib.Path(path).write_bytes(t.replace(needle, repl).encode("utf-8"))


ANCHOR_FN = "// [v273] 按本核拥有的两行槽区间落写：row0 只写 [a0,b0)，row1 只写 [a1,b1)。"

ACCESSOR = '''#ifdef RADIUS_HAVE_VEC
// [S2] 与 RadiusDist2 逐位同语义，坐标改从 UB 标量回读（GetValue，不压实）。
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
// A 列（不定义 RADIUS_HAVE_VEC）宏体丢弃 UB 实参 ⇒ 与基线逐字节同，语料门禁因此是真对拍。
#define RADIUS_SCAN_D2(base, xf, xh, st, j, y0, y1, y2) \\
    RadiusDist2X<DD, FP16>(base, xf, xh, st, j, y0, y1, y2)
#else
#define RADIUS_SCAN_D2(base, xf, xh, st, j, y0, y1, y2) \\
    RadiusDist2<DD, FP16>(base, j, y0, y1, y2)
#endif

'''

ANCHOR_COUNT = """            int64_t c = 0;
            {
                int64_t t = xb;"""

STAGING = """            // [S2] 整数组一次进 UB（装不下则 stg=false 回落 GM）；三段扫描改 UB 标量回读。
            const int64_t npt = n * (int64_t)DD;
            const bool    stg = (npt * 4 <= 100 * 1024);
#ifdef RADIUS_HAVE_VEC
            LocalTensor<float>    xubf(TPosition::VECCALC, 0u, (uint32_t)(stg ? npt : 8));
            LocalTensor<uint16_t> xubh(TPosition::VECCALC, 0u, (uint32_t)(stg ? npt : 8));
            if (stg) {
                // calCount 向下取整到 32 B ⇒ 补到 8 个 fp32 / 16 个 fp16
                const int64_t gr = FP16 ? 16 : 8;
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
            int64_t c = 0;
            {
                int64_t t = xb;"""

REG = re.compile(r"RadiusDist2<DD, FP16>\(xbase, ([^,]+), y0, y1, y2\)")
R_START = "            // 1) 数本批命中数 c（只数不写）"
R_END = "        wvu_tail_done:;"


def main():
    dst = stage(NAME, SRC)
    k = dst / "op_kernel/radius.cpp"
    before = k.stat().st_size
    patch(k, ANCHOR_FN, ACCESSOR + ANCHOR_FN)
    patch(k, ANCHOR_COUNT, STAGING)

    t = k.read_bytes().decode("utf-8")
    i0 = t.index(R_START)
    i1 = t.index(R_END) + len(R_END)
    region = t[i0:i1]
    n_sub = len(REG.findall(region))
    region2 = REG.sub(lambda m: "RADIUS_SCAN_D2(xbase, xubf, xubh, stg, %s, y0, y1, y2)" % m.group(1), region)
    t = t[:i0] + region2 + t[i1:]
    k.write_bytes(t.encode("utf-8"))
    after = k.stat().st_size

    left = len(REG.findall(t[i0:i0 + len(region2)]))
    assert left == 0, left
    assert "\r" not in t
    print("staged %s" % dst)
    print("radius.cpp  %d -> %d  (+%d B = +%.2f KB)" % (before, after, after - before, (after - before) / 1024.0))
    print("  calls rewritten in v313 region: %d  (expect 15 = 3 loops x (4 unrolled + 1 residual))" % n_sub)
    print("  macro uses outside region: %d" % REG.findall(t).__len__())


if __name__ == "__main__":
    main()
