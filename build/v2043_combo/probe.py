import pathlib

ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
BASE = ROOT / "ops/radius/v2032b-csr-sortpool-fix"
V2041 = ROOT / "ops/radius/v2041-csr-v3"
V2036 = ROOT / "ops/radius/v2036-c6-ubxband"
V2039 = ROOT / "ops/radius/v2039-c3-fast"

k41 = (V2041 / "op_kernel/radius.cpp").read_text(encoding="utf-8")
k36 = (V2036 / "op_kernel/radius.cpp").read_text(encoding="utf-8")
k39 = (V2039 / "op_kernel/radius.cpp").read_text(encoding="utf-8")
kb = (BASE / "op_kernel/radius.cpp").read_text(encoding="utf-8")

print("sizes: v2041=%d v2036=%d v2039=%d v2032b=%d" % (len(k41), len(k36), len(k39), len(kb)))

# --- c3 patch old strings (from T2 script) ---
old = []
old.append("""        //   d2b 32768 | ttb 32768 | sel 8192 | mk4 1088 | qy0/qy1/qct/qfl 各 128 |
        //   ⇒ ubEnd = 125 504；w0/w1 各 2048*8 = 16 384 ⇒ wEnd = 158 272 <= 188*1024""")
old.append("        const uint32_t oSEL  = cur; cur = ((cur + NBu * 4u + 63u) & ~63u);")
old.append("        LocalTensor<int32_t>  sel  (TPosition::VECCALC, oSEL, NBu);")
old.append("""#ifdef V2007_C3AN_PROBE
                    ++g_v2007_batches;
#endif
                    for (uint32_t t = 0; t < na; ++t) {
                        const int64_t qq = (int64_t)qi4[t];
                        const int64_t qi = cqs0 + qq;          // [v2007] 段内局部号 -> 全局查询号
                        const int64_t qrow = qi * kk;
                        uint32_t cntq0 = qct.GetValue((uint32_t)qq);
                        uint64_t selv = 0;
                        LocalTensor<uint32_t> mkt(TPosition::VECCALC,
                            (uint32_t)(oMK4 + (uint32_t)((t * al) >> 3)), 1u);
                        GatherMask(sel, ix.ReinterpretCast<int32_t>(), mkt, true, nvu,
                                   {1, 1, 0, 0}, selv);
                        PipeBarrier<PIPE_ALL>();
                        int64_t nh = (int64_t)selv;
                        if (nh > NB) { nh = NB; }
                        int64_t cntq = (int64_t)cntq0;
                        auto sel2 = sel.ReinterpretCast<int64_t>();""")
for i, s in enumerate(old):
    print("c3 old[%d] count in v2041 = %d ; in v2032b = %d" % (i, k41.count(s), kb.count(s)))

# --- c6 block anchors ---
b_lines = kb.splitlines()
anchor_3494 = "\n".join(b_lines[3493:3497])
anchor_4096 = "\n".join(b_lines[4095:4099])
print("\nanchor_3494:\n" + anchor_3494)
print("count v2041=%d v2032b=%d v2036=%d" % (k41.count(anchor_3494), kb.count(anchor_3494), k36.count(anchor_3494)))
print("\nanchor_4096:\n" + anchor_4096)
print("count v2041=%d v2032b=%d v2036=%d" % (k41.count(anchor_4096), kb.count(anchor_4096), k36.count(anchor_4096)))

k36_lines = k36.splitlines()
c6_block = "\n".join(k36_lines[3144:3687]) + "\n"
print("\nc6_block bytes=%d first line=%r last line=%r" % (len(c6_block), k36_lines[3144], k36_lines[3686]))
print("c6_block has RadiusC6UbXBand:", "RadiusC6UbXBand" in c6_block)
disp = "\n".join(k36_lines[4267:4271]) + "\n"
print("disp bytes=%d:\n%s" % (len(disp), disp))
