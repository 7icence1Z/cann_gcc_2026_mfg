# -*- coding: utf-8 -*-
# [v2373-c3fma] 补丁 2：本地门禁 shim 提前声明（v2335 的 MulAddDst shim 在 L1280，晚于本包首用）
import io, sys, hashlib
P = r"ops\radius\v2373-c3fma\op_kernel\radius.cpp"
src = io.open(P, "r", encoding="utf-8", newline="").read()
orig = src

def rep(old, new, tag):
    global src
    if src.count(old) != 1:
        sys.exit("FAIL[%s]: count=%d" % (tag, src.count(old)))
    src = src.replace(old, new)

MARK = "// ===== [v2373-c3fma] 单变量配套：FMA 掩码放宽 2% 后"
EARLY = """#if defined(FPGATE_LAND)
// ===== [v2373-c3fma] 本地门禁 shim（提前声明）=====
//   本包在 d2 链（远早于 v2335 shim 所在的 L1280）就用到 `MulAddDst`，C++ 要求先声明。
//   真机不定义 `FPGATE_LAND` ⇒ 本块不编，走 CANN 头里的真接口（`v2372-nkprobe` 已在判题机执行过它）。
namespace AscendC {
inline void MulAddDst(LocalTensor<float> dst, const LocalTensor<float> &s0,
                      const LocalTensor<float> &s1, uint32_t count) {
    for (uint32_t k = 0; k < count; ++k) {
        const float v = s0.GetValue(k) * s1.GetValue(k);
        dst.SetValue(k, dst.GetValue(k) + v);
    }
}
}
#define RADIUS_SHIM_MAD 1
#endif

"""
rep(MARK, EARLY + MARK, "early-shim")

OLD2 = """inline void MulAddDst(LocalTensor<float> dst, const LocalTensor<float> &s0,
                      const LocalTensor<float> &s1, uint32_t count)
{
    for (uint32_t k = 0; k < count; ++k) {
        const float v = s0.GetValue(k) * s1.GetValue(k);
        dst.SetValue(k, dst.GetValue(k) + v);
    }
}"""
NEW2 = """#if !defined(RADIUS_SHIM_MAD)   // [v2373-c3fma] 已在上方提前定义 ⇒ 这里略过，避免重定义
inline void MulAddDst(LocalTensor<float> dst, const LocalTensor<float> &s0,
                      const LocalTensor<float> &s1, uint32_t count)
{
    for (uint32_t k = 0; k < count; ++k) {
        const float v = s0.GetValue(k) * s1.GetValue(k);
        dst.SetValue(k, dst.GetValue(k) + v);
    }
}
#endif"""
rep(OLD2, NEW2, "dedupe-shim")

with io.open(P, "w", encoding="utf-8", newline="\n") as f:
    f.write(src)
chk = io.open(P, "r", encoding="utf-8", newline="").read()
assert "\r\n" not in chk and "\ufeff" not in chk and "\ufffd" not in chk
assert not [c for c in chk if ord(c) < 0x20 and c not in "\n\t"]
print("OK bytes=%d lines=%d md5=%s delta=%+d" % (
    len(chk.encode("utf-8")), chk.count("\n") + 1,
    hashlib.md5(chk.encode("utf-8")).hexdigest(),
    len(chk.encode("utf-8")) - len(orig.encode("utf-8"))))
