import io, shutil, os
src = "ops/radius/v115-suffixlocal"; dst = "ops/radius/v150-fp16arith"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
p = dst + "/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
anchor = "__aicore__ inline float RadiusHalf2Float(uint16_t h) {"
assert s.count(anchor) == 1
add = """// [v150] float -> fp16（round-to-nearest-even）：\u4e3a\u4e86\u9010\u6b65\u590d\u73b0 golden \u7684 numpy fp16 \u7b97\u672f
__aicore__ inline uint16_t RadiusFloat2Half(float f) {
    union { float f; uint32_t u; } cv;
    cv.f = f;
    const uint32_t x = cv.u;
    const uint16_t sign = (uint16_t)((x >> 16) & 0x8000u);
    const uint32_t exp = (x >> 23) & 0xFFu;
    const uint32_t man = x & 0x7FFFFFu;
    if (exp == 0xFFu) return (uint16_t)(sign | 0x7C00u | (man ? 0x200u : 0u));
    int32_t e = (int32_t)exp - 127 + 15;
    if (e >= 31) return (uint16_t)(sign | 0x7C00u);
    if (e <= 0) {
        if (e < -10) return sign;
        const uint32_t m0 = man | 0x800000u;
        const uint32_t sh = (uint32_t)(14 - e);
        uint32_t m = m0 >> sh;
        const uint32_t rem = m0 & ((1u << sh) - 1u);
        const uint32_t half = 1u << (sh - 1u);
        if (rem > half || (rem == half && (m & 1u))) ++m;
        return (uint16_t)(sign | (uint16_t)m);
    }
    uint32_t m = man >> 13;
    const uint32_t rem = man & 0x1FFFu;
    if (rem > 0x1000u || (rem == 0x1000u && (m & 1u))) {
        ++m;
        if (m == 0x400u) { m = 0u; ++e; if (e >= 31) return (uint16_t)(sign | 0x7C00u); }
    }
    return (uint16_t)(sign | ((uint16_t)e << 10) | (uint16_t)m);
}

// [v150] \u56db\u820d\u4e94\u5165\u5230 fp16 \u518d\u8fd8\u539f\uff08= golden \u6bcf\u4e00\u6b65\u90fd\u843d\u56de\u534a\u7cbe\u5ea6\uff09
__aicore__ inline float RadiusHalfRound(float v) { return RadiusHalf2Float(RadiusFloat2Half(v)); }

"""
s = s.replace(anchor, add + anchor, 1)
old = """        float a0 = RadiusHalf2Float(p[0]) - y0;
        float a1 = RadiusHalf2Float(p[1]) - y1;
        float d2 = a0 * a0 + a1 * a1;"""
assert s.count(old) == 1, s.count(old)
new = """        // [v150] golden \u662f numpy\uff1a (x - y) \u3001**2 \u3001.sum() \u5747\u5728 fp16 \u91cc\u9010\u6b65\u820d\u5165
        float a0 = RadiusHalfRound(RadiusHalf2Float(p[0]) - y0);
        float a1 = RadiusHalfRound(RadiusHalf2Float(p[1]) - y1);
        float d2 = RadiusHalfRound(RadiusHalfRound(a0 * a0) + RadiusHalfRound(a1 * a1));"""
s = s.replace(old, new, 1)
old2 = """            float a2 = RadiusHalf2Float(p[2]) - y2;
            d2 = d2 + a2 * a2;"""
assert s.count(old2) == 1, s.count(old2)
new2 = """            float a2 = RadiusHalfRound(RadiusHalf2Float(p[2]) - y2);
            d2 = RadiusHalfRound(d2 + RadiusHalfRound(a2 * a2));"""
s = s.replace(old2, new2, 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("kernel:", len(s), "bytes")
