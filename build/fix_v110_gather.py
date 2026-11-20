import io
from pathlib import Path
p = Path("build/mk_v110.py")
t = io.open(p, encoding="utf-8").read()

# 1) 只留一份索引表 i0
old = """    LocalTensor<uint32_t> i0(TPosition::VECCALC, oIdx, (uint32_t)VEC_CHUNK);
    LocalTensor<uint32_t> i1(TPosition::VECCALC, oIdx + (uint32_t)(VEC_CHUNK * 4), (uint32_t)VEC_CHUNK);
    LocalTensor<uint32_t> i2(TPosition::VECCALC, oIdx + (uint32_t)(VEC_CHUNK * 8), (uint32_t)VEC_CHUNK);"""
new = """    LocalTensor<uint32_t> i0(TPosition::VECCALC, oIdx, (uint32_t)VEC_CHUNK);"""
assert t.count(old) == 1
t = t.replace(old, new, 1)

# 2) 三列共用索引表，靠 base 字节偏移分开
old = """            Gather(v0, raw, i0, 0u, (uint32_t)valid);
            LocalTensor<float> v1 = c1[(uint32_t)base];
            Gather(v1, raw, i1, 0u, (uint32_t)valid);
            if (DD == 3) {
                LocalTensor<float> v2 = c2[(uint32_t)base];
                Gather(v2, raw, i2, 0u, (uint32_t)valid);
            }"""
new = """            Gather(v0, raw, i0, 0u, (uint32_t)valid);
            LocalTensor<float> v1 = c1[(uint32_t)base];
            Gather(v1, raw, i0, 4u, (uint32_t)valid);          // 第 1 分量：基址 +4 B
            if (DD == 3) {
                LocalTensor<float> v2 = c2[(uint32_t)base];
                Gather(v2, raw, i0, 8u, (uint32_t)valid);      // 第 2 分量：基址 +8 B
            }"""
assert t.count(old) == 1
t = t.replace(old, new, 1)

# 3) 规约换成本仓实证过的 WholeReduceMax(mask 位掩码 + dstRepStride)
old = """        ReduceMax(gg, tt, tp, 64, (int32_t)rep, 8);            // \u6bcf 64 \u70b9\u4e00\u4e2a gate"""
assert t.count(old) == 1, t.count(old)
new = """        // \u89c4\u7ea6\u7528 WholeReduceMax\uff08\u672c\u4ed3 refs/others/code/op_kernel/linalg_pinv.cpp:70 \u5b9e\u8bc1\u8fc7 7 \u53c2\u5f62\u5f0f
        //   `WholeReduceMax(red, prod, mask, 1, 1, 1, 8)`\uff1amask \u662f uint64_t[2] \u8f66\u9053\u4f4d\u63a9\u7801\uff09\u3002
        //   mask[0] \u5168 1 = fp32 \u4e00\u4e2a repeat \u7684 64 \u4e2a\u5143\u7d20\u5168\u9009\uff1bdstRepStride=1 \u21d2 \u7ed3\u679c\u843d\u5728 gg[r*8]\u3002
        uint64_t m64[2] = { ~0ull, 0ull };
        WholeReduceMax(gg, tt, m64, (int32_t)rep, 1, 1, 8);    // \u6bcf 64 \u70b9\u4e00\u4e2a gate"""
t = t.replace(old, new, 1)

old = """            if (gg.GetValue((uint32_t)rb) <= 0.0f) { continue; }"""
assert t.count(old) == 1
t = t.replace(old, """            if (gg.GetValue((uint32_t)(rb * 8)) <= 0.0f) { continue; }""", 1)

# 4) gate \u7f13\u5b58\u6539\u4e3a rep*8\uff08dstRepStride=1 \u21d2 \u6bcf\u4e2a\u7ed3\u679c\u5360 8 \u4e2a float\uff09
old = """    LocalTensor<float>    gg(TPosition::VECCALC, oGate, (uint32_t)rep);"""
assert t.count(old) == 1
t = t.replace(old, """    LocalTensor<float>    gg(TPosition::VECCALC, oGate, (uint32_t)((rep + 1) * 8));""", 1)
old = """    const uint32_t oTmp  = oGate + (uint32_t)(rep * 4) + 64u;"""
assert t.count(old) == 1
t = t.replace(old, """    const uint32_t oTmp  = oGate + (uint32_t)((rep + 1) * 8 * 4) + 64u;""", 1)

io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("mk_v110 patched: bytes-domain Gather + WholeReduceMax")
