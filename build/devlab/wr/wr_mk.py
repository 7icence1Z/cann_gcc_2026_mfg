"""WR — write-end diagnostic package builder (subagent `writeend`).

Takes the pristine baseline `ops/radius/v373-ntab` and produces a THROWAWAY
diagnostic twin that can skip write traffic at runtime:

    diag bit0 (1) = skip per-hit RadiusPut        (radius.cpp L1187)
    diag bit1 (2) = skip empty-slot (-1,-1) fills (radius.cpp L1204)

The flag rides in a NEW 4th attr `diag`, so one binary gives A/B on the SAME
shape, SAME launch path, SAME UB layout.  NEVER submit this package.

Usage:  python -B build/devlab/wr/wr_mk.py [outdir]
"""
import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
BASE = ROOT / "ops" / "radius" / "v373-ntab"
OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else (
    ROOT / "build" / "devlab" / "wr" / "_pkg")

FILES = [
    "CMakeLists.txt",
    "op_host/CMakeLists.txt",
    "op_host/radius.cpp",
    "op_kernel/CMakeLists.txt",
    "op_kernel/radius.cpp",
    "op_kernel/radius_tiling.h",
    "op_kernel/tiling_key_radius.h",
]

PATCHES = [
    # (file, old, new, label)
    ("op_kernel/radius_tiling.h",
     "    uint32_t qblk;\n};",
     "    uint32_t qblk;\n"
     "    // [WR] write-end diagnostic: bit0 = skip hit writes, bit1 = skip empty fills.\n"
     "    uint32_t diag;\n};",
     "tiling.h +diag"),
    ("op_kernel/radius.cpp",
     "};\n\n__aicore__ inline float RadiusBitsToFloat",
     "    int64_t diag = 0;   // [WR] 0 = normal; bit0/bit1 as above\n"
     "};\n\n__aicore__ inline float RadiusBitsToFloat",
     "args +diag"),
    ("op_kernel/radius.cpp",
     "        args_.qblk = static_cast<int64_t>(td.qblk);",
     "        args_.qblk = static_cast<int64_t>(td.qblk);\n"
     "        args_.diag = static_cast<int64_t>(td.diag);   // [WR]",
     "SetTiling diag"),
    ("op_kernel/radius.cpp",
     "                        RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);",
     "                        if ((a.diag & 1) == 0) {   // [WR] bit0\n"
     "                            RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);\n"
     "                        }",
     "hit-write gate"),
    ("op_kernel/radius.cpp",
     "            for (int64_t c = cs; c < kk; ++c) {\n"
     "                RadiusPut(a.o0, a.o1, i * kk + c, -1, -1, a0, b0, a1, b1);\n"
     "            }",
     "            if ((a.diag & 2) == 0) {   // [WR] bit1\n"
     "            for (int64_t c = cs; c < kk; ++c) {\n"
     "                RadiusPut(a.o0, a.o1, i * kk + c, -1, -1, a0, b0, a1, b1);\n"
     "            }\n"
     "            }",
     "empty-fill gate"),
    # ---- [bit5] 把标量空槽填充换成 UB->GM DataCopyPad（唯一未真机证过的原语）----
    ("op_kernel/radius.cpp",
     "            if ((a.diag & 2) == 0) {   // [WR] bit1\n"
     "            for (int64_t c = cs; c < kk; ++c) {\n"
     "                RadiusPut(a.o0, a.o1, i * kk + c, -1, -1, a0, b0, a1, b1);\n"
     "            }\n"
     "            }",
     "            if ((a.diag & 2) == 0) {   // [WR] bit1\n"
     "            if ((a.diag & 32) != 0 && (kk & 3) == 0) {   // [WR] bit5: UB->GM pad fill\n"
     "                Duplicate(sel.ReinterpretCast<uint32_t>(), (uint32_t)0xFFFFFFFFu, (int32_t)(2 * kk));\n"
     "                PipeBarrier<PIPE_ALL>();\n"
     "                LocalTensor<int64_t> neg64 = sel.ReinterpretCast<int64_t>();\n"
     "                const int64_t csu = (cs + 3) & ~(int64_t)3;\n"
     "                for (int64_t c = cs; c < csu && c < kk; ++c) {\n"
     "                    RadiusPut(a.o0, a.o1, i * kk + c, -1, -1, a0, b0, a1, b1);\n"
     "                }\n"
     "                if (csu < kk) {\n"
     "                    DataCopyExtParams cp;\n"
     "                    cp.blockCount = 1;\n"
     "                    cp.blockLen = (uint32_t)((kk - csu) * 8);\n"
     "                    cp.srcStride = 0;\n"
     "                    cp.dstStride = 0;\n"
     "                    cp.rsv = 0;\n"
     "                    GlobalTensor<int64_t> gg0; gg0.SetGlobalBuffer(a.o0 + i * kk + csu);\n"
     "                    GlobalTensor<int64_t> gg1; gg1.SetGlobalBuffer(a.o1 + i * kk + csu);\n"
     "                    DataCopyPad(gg0, neg64, cp);\n"
     "                    DataCopyPad(gg1, neg64, cp);\n"
     "                }\n"
     "            } else\n"
     "            for (int64_t c = cs; c < kk; ++c) {\n"
     "                RadiusPut(a.o0, a.o1, i * kk + c, -1, -1, a0, b0, a1, b1);\n"
     "            }\n"
     "            }",
     "pad-fill arm"),
    ("op_kernel/radius.cpp",
     "    }\n    return true;\n}\n\n#endif  // RADIUS_HAVE_VEC",
     "    }\n"
     "    if ((a.diag & 32) != 0) { PipeBarrier<PIPE_MTE3>(); }   // [WR] drain pad writes\n"
     "    return true;\n}\n\n#endif  // RADIUS_HAVE_VEC",
     "pad drain"),
    ("op_kernel/radius.cpp",
     "    const uint32_t ntab = (uint32_t)((n < NB) ? n : NB);",
     "    if ((a.diag & 4) != 0) { return true; }   // [WR] floor probe: skip the whole grid scan\n"
     "    const uint32_t ntab = (uint32_t)((n < NB) ? n : NB);",
     "floor gate"),
    ("op_kernel/radius.cpp",
     "    for (uint32_t e = 0; e < ntab; ++e) {\n"
     "        ix.SetValue(e, e * (uint32_t)(DD * 4));\n"
     "    }",
     "    if ((a.diag & 8) != 0) { Duplicate(ix, (uint32_t)0, ntab); }   // [WR] prologue probe\n"
     "    else for (uint32_t e = 0; e < ntab; ++e) {\n"
     "        ix.SetValue(e, e * (uint32_t)(DD * 4));\n"
     "    }",
     "prologue gate A"),
    ("op_kernel/radius.cpp",
     "    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)e); }",
     "    if ((a.diag & 8) != 0) { Duplicate(ixs, (int32_t)0, ntab); }   // [WR] prologue probe\n"
     "    else for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)e); }",
     "prologue gate B"),
    ("op_kernel/radius.cpp",
     "    if (m <= 0 || td_.k == 0u) {\n        return;\n    }",
     "    if (m <= 0 || td_.k == 0u) {\n        return;\n    }\n"
     "    if ((td_.diag & 16u) != 0u) { return; }   // [WR] launch-floor probe: bare kernel",
     "process floor gate"),
    ("op_host/radius.cpp",
     "        const bool *attr_ign = (attrs != nullptr) ? attrs->GetBool(2) : nullptr;",
     "        const bool *attr_ign = (attrs != nullptr) ? attrs->GetBool(2) : nullptr;\n"
     "        const int64_t *attr_diag = (attrs != nullptr) ? attrs->GetInt(3) : nullptr;   // [WR]",
     "host read diag"),
    ("op_host/radius.cpp",
     "        tiling->ignoreSame = ignore_same ? 1u : 0u;",
     "        tiling->ignoreSame = ignore_same ? 1u : 0u;\n"
     "        tiling->diag = (attr_diag != nullptr && *attr_diag > 0) ? static_cast<uint32_t>(*attr_diag) : 0u;   // [WR]",
     "host set diag"),
    ("op_host/radius.cpp",
     '            this->Attr("ignore_same_index").AttrType(OPTIONAL).Bool();',
     '            this->Attr("ignore_same_index").AttrType(OPTIONAL).Bool();\n'
     '            this->Attr("diag").AttrType(OPTIONAL).Int(0);   // [WR] diagnostic only',
     "opdef +diag attr"),
    # ---- [bit6] S2a 形态：扫描前每核一次大 pad 铺整块（命中写不变，尾段删掉）----
    ("op_kernel/radius.cpp",
     "            if ((a.diag & 2) == 0) {   // [WR] bit1\n"
     "            if ((a.diag & 32) != 0 && (kk & 3) == 0) {   // [WR] bit5: UB->GM pad fill",
     "            if ((a.diag & 2) == 0 && (a.diag & 64) == 0) {   // [WR] bit1 | bit6 自己铺过就不填\n"
     "            if ((a.diag & 32) != 0 && (kk & 3) == 0) {   // [WR] bit5: UB->GM pad fill",
     "bit6 tail gate"),
    ("op_kernel/radius.cpp",
     "    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {",
     "    // ---- [WR] bit6 = S2a：扫描前把本核整块输出铺成 (-1,-1)，2 次 pad，命中写照旧落到铺层上 ----\n"
     "    if ((a.diag & 64) != 0 && (b0 - a0) <= (int64_t)(NB / 2) && (b1 - a1) <= (int64_t)(NB / 2)\n"
     "        && (((b0 - a0) & 3) == 0) && (((b1 - a1) & 3) == 0)) {\n"
     "        const int64_t mxr = ((b0 - a0) > (b1 - a1)) ? (b0 - a0) : (b1 - a1);\n"
     "        Duplicate(sel.ReinterpretCast<uint32_t>(), (uint32_t)0xFFFFFFFFu, (int32_t)(2 * mxr));\n"
     "        PipeBarrier<PIPE_ALL>();\n"
     "        LocalTensor<int64_t> negp = sel.ReinterpretCast<int64_t>();\n"
     "        DataCopyExtParams pp;\n"
     "        pp.blockCount = 1;\n"
     "        pp.srcStride = 0;\n"
     "        pp.dstStride = 0;\n"
     "        pp.rsv = 0;\n"
     "        pp.blockLen = (uint32_t)((b0 - a0) * 8);\n"
     "        GlobalTensor<int64_t> gs0; gs0.SetGlobalBuffer(a.o0 + a0);\n"
     "        DataCopyPad(gs0, negp, pp);\n"
     "        pp.blockLen = (uint32_t)((b1 - a1) * 8);\n"
     "        GlobalTensor<int64_t> gs1; gs1.SetGlobalBuffer(a.o1 + a1);\n"
     "        DataCopyPad(gs1, negp, pp);\n"
     "        PipeBarrier<PIPE_ALL>();\n"
     "    }\n"
     "    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {",
     "bit6 prefill"),
    ("op_kernel/radius.cpp",
     "    if ((a.diag & 32) != 0) { PipeBarrier<PIPE_MTE3>(); }   // [WR] drain pad writes",
     "    if ((a.diag & (32 | 64)) != 0) { PipeBarrier<PIPE_MTE3>(); }   // [WR] drain pad writes",
     "bit6 drain"),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for rel in FILES:
        raw = (BASE / rel).read_bytes().replace(b"\r\n", b"\n")
        (OUT / rel).parent.mkdir(parents=True, exist_ok=True)
        (OUT / rel).write_bytes(raw)
    for rel, old, new, label in PATCHES:
        p = OUT / rel
        text = p.read_text(encoding="utf-8")
        n = text.count(old)
        if n != 1:
            print("PATCH FAIL %-18s count=%d  file=%s" % (label, n, rel))
            return 2
        p.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
        print("patched %-18s %s" % (label, rel))
    print()
    for rel in FILES:
        raw = (OUT / rel).read_bytes()
        assert b"\r\n" not in raw, rel
        print("  %-34s %7d B  %s" % (rel, len(raw), hashlib.md5(raw).hexdigest()))
    k = (OUT / "op_kernel/radius.cpp").read_bytes()
    print("\nKERNEL_MD5=%s" % hashlib.md5(k).hexdigest())
    print("PKG=%s" % OUT)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
