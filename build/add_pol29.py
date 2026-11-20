import io
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
assert "hparith" not in s
# 1) helper
a1 = "// ====== \u8bed\u4e49\u5f00\u5173"
assert s.count(a1) == 1
helper = """// [v150] float->fp16 (RNE) + \u843d\u56de\u534a\u7cbe\u5ea6\uff1a\u590d\u73b0 numpy fp16 \u9010\u6b65\u820d\u5165
static uint16_t ref_f2h(float f) {
    union { float f; uint32_t u; } cv; cv.f = f;
    const uint32_t x = cv.u;
    const uint16_t sign = (uint16_t)((x >> 16) & 0x8000u);
    const uint32_t exp = (x >> 23) & 0xFFu, man = x & 0x7FFFFFu;
    if (exp == 0xFFu) return (uint16_t)(sign | 0x7C00u | (man ? 0x200u : 0u));
    int32_t e = (int32_t)exp - 127 + 15;
    if (e >= 31) return (uint16_t)(sign | 0x7C00u);
    if (e <= 0) {
        if (e < -10) return sign;
        const uint32_t m0 = man | 0x800000u, sh = (uint32_t)(14 - e);
        uint32_t m = m0 >> sh;
        const uint32_t rem = m0 & ((1u << sh) - 1u), hf = 1u << (sh - 1u);
        if (rem > hf || (rem == hf && (m & 1u))) ++m;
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
static float ref_hr(float v) { return ref_half(ref_f2h(v)); }

"""
s = s.replace(a1, helper + a1, 1)
# 2) flag + case
a2 = "    bool pyslice = false;"
assert s.count(a2) == 1
s = s.replace(a2, a2 + "\n    bool hparith = false;   // [v150] fp16 \u8f93\u5165\u6309 numpy \u534a\u7cbe\u5ea6\u9010\u6b65\u820d\u5165", 1)
a3 = "    case 28: win = 1; rm = c.ign; pyslice = true; break;"
assert s.count(a3) == 1, s.count(a3)
s = s.replace(a3, "    case 29: win = 1; rm = c.ign; openr = true; rmlocal = true; hparith = true; break;   // [v150] v115 + fp16\u9010\u6b65\u820d\u5165\n" + a3, 1)
# 3) d2 \u8ba1\u7b97\uff08\u4e3b\u5faa\u73af + policy7 \u5757\uff09
old = """                        float d2 = 0.0f;
                        for (int64_t d = 0; d < c.D; ++d) {
                            const float a = rd(c, c.xbuf, j, d) - rd(c, c.ybuf, i, d);
                            d2 = (d == 0) ? (a * a) : (d2 + a * a);
                        }"""
old2 = """                    float d2 = 0.0f;
                    for (int64_t d = 0; d < c.D; ++d) {
                        const float a = rd(c, c.xbuf, j, d) - rd(c, c.ybuf, i, d);
                        d2 = (d == 0) ? (a * a) : (d2 + a * a);
                    }"""
new2 = """                    float d2 = 0.0f;
                    for (int64_t d = 0; d < c.D; ++d) {
                        float a = rd(c, c.xbuf, j, d) - rd(c, c.ybuf, i, d);
                        if (hparith && c.fp16) { a = ref_hr(a); const float sq = ref_hr(a * a); d2 = (d == 0) ? sq : ref_hr(d2 + sq); }
                        else { d2 = (d == 0) ? (a * a) : (d2 + a * a); }
                    }"""
assert s.count(old2) == 1, s.count(old2)
s = s.replace(old2, new2, 1)
new = new2.replace("\n                    ", "\n                        ").replace("                    float d2", "                        float d2")
assert s.count(old) == 1, s.count(old)
s = s.replace(old, new, 1)
# 4) whitelist + choices
s = s.replace("G_POLICY == 21 || G_POLICY == 28", "G_POLICY == 21 || G_POLICY == 28 || G_POLICY == 29", 1)
s = s.replace("'prefixnone', 'pyslice'", "'prefixnone', 'pyslice', 'hparith'", 1)
s = s.replace("'pyslice': 28", "'pyslice': 28, 'hparith': 29", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("hostsim patched ok")
