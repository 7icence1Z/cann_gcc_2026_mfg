import io, shutil, os, re
from pathlib import Path

src = Path("ops/radius/v111-xbatch-skip")
dst = Path("ops/radius/v112-prefilter")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

# ---- 1) 在 RadiusDist2 之后插入：只取 a0 的装载器 + 复用 a0 的补算 ----
anchor = """// \u4e00\u6761\u67e5\u8be2\u7684\u5b8c\u6574\u626b\u63cf\uff1a\u4ece xb \u626b\u5230 xe\uff0c\u6536\u6ee1 k \u5c31\u505c\uff0c\u5269\u4e0b\u7684\u69fd\u4f4d\u586b (-1,-1)\u3002"""
assert t.count(anchor) == 1
add = """// [v112] \u5355\u5750\u6807\u9884\u7b5b\uff1a\u53ea\u53d6 x0\uff0c\u7b97 a0 = x0 - y0\u3002
//   \u5224\u636e\u7528 (a0*a0) > r2 \u800c\u4e0d\u662f fabs(a0) > r\uff1a\u524d\u8005\u4e0e\u540e\u7eed d2 \u7684\u9996\u9879\u540c\u4e00\u4e2a fp32 \u4e58\u6cd5\uff0c
//   \u800c fp32 \u52a0\u6cd5\u5bf9\u975e\u8d1f\u9879\u5355\u8c03 \u21d2 a0*a0 > r2 \u65f6\u5fc5\u6709\u5b8c\u6574 d2 > r2\uff0c**\u9010\u4f4d\u7b49\u4ef7\u3001\u4e0d\u53ef\u80fd\u6f0f\u5224**\u3002
template <int DD, bool FP16>
__aicore__ inline float RadiusDelta0(__gm__ uint8_t *base, int64_t j, float y0) {
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        return RadiusHalf2Float(p[0]) - y0;
    }
    __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
    return p[0] - y0;
}

// [v112] \u7528\u5df2\u7b97\u597d\u7684 a0 \u8865\u5b8c d2\uff08\u8fd0\u7b97\u987a\u5e8f\u4e0e RadiusDist2 \u9010\u4f4d\u4e00\u81f4\uff09
template <int DD, bool FP16>
__aicore__ inline float RadiusDist2Rest(__gm__ uint8_t *base, int64_t j, float a0, float y1, float y2) {
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        float a1 = RadiusHalf2Float(p[1]) - y1;
        float d2 = a0 * a0 + a1 * a1;
        if (DD == 3) {
            float a2 = RadiusHalf2Float(p[2]) - y2;
            d2 = d2 + a2 * a2;
        }
        return d2;
    }
    __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
    float a1 = p[1] - y1;
    float d2 = a0 * a0 + a1 * a1;
    if (DD == 3) {
        float a2 = p[2] - y2;
        d2 = d2 + a2 * a2;
    }
    return d2;
}

""" + anchor
t = t.replace(anchor, add, 1)

# ---- 2) 4 \u70b9\u5c55\u5f00\u5faa\u73af\uff1a\u6bcf\u4e2a lane \u5148\u9884\u7b5b ----
old = """        for (; j + 4 <= xe; j += 4) {
            const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
            const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
            const float q2 = RadiusDist2<DD, FP16>(xbase, j + 2, y0, y1, y2);
            const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);"""
assert t.count(old) == 1
new = """        for (; j + 4 <= xe; j += 4) {
            // [v112] \u6bcf\u4e2a lane \u5148\u53d6 x0 \u505a\u5fc5\u8981\u6761\u4ef6\u9884\u7b5b\uff1b\u8fdc\u70b9\u53ea\u8bfb 1 \u4e2a\u5206\u91cf\uff08\u539f\u672c\u8bfb DD \u4e2a\uff09
            const float a0_0 = RadiusDelta0<DD, FP16>(xbase, j + 0, y0);
            const float a0_1 = RadiusDelta0<DD, FP16>(xbase, j + 1, y0);
            const float a0_2 = RadiusDelta0<DD, FP16>(xbase, j + 2, y0);
            const float a0_3 = RadiusDelta0<DD, FP16>(xbase, j + 3, y0);
            const float q0 = (a0_0 * a0_0 > r2) ? 3.4e38f : RadiusDist2Rest<DD, FP16>(xbase, j + 0, a0_0, y1, y2);
            const float q1 = (a0_1 * a0_1 > r2) ? 3.4e38f : RadiusDist2Rest<DD, FP16>(xbase, j + 1, a0_1, y1, y2);
            const float q2 = (a0_2 * a0_2 > r2) ? 3.4e38f : RadiusDist2Rest<DD, FP16>(xbase, j + 2, a0_2, y1, y2);
            const float q3 = (a0_3 * a0_3 > r2) ? 3.4e38f : RadiusDist2Rest<DD, FP16>(xbase, j + 3, a0_3, y1, y2);"""
t = t.replace(old, new, 1)

# ---- 3) \u5c3e\u5faa\u73af ----
old = """        for (; j < xe; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (d2 <= r2) {"""
assert t.count(old) == 1
new = """        for (; j < xe; ++j) {
            const float a0_ = RadiusDelta0<DD, FP16>(xbase, j, y0);
            if (!(a0_ * a0_ > r2)) {                       // [v112] \u9884\u7b5b\uff1a\u8fdc\u70b9\u76f4\u63a5\u8df3\u8fc7\u5269\u4f59\u5206\u91cf
            const float d2 = RadiusDist2Rest<DD, FP16>(xbase, j, a0_, y1, y2);
            if (d2 <= r2) {"""
t = t.replace(old, new, 1)
# \u8865\u4e0a\u5c3e\u5faa\u73af\u591a\u51fa\u6765\u7684\u4e00\u5c42\u62ec\u53f7\uff1a\u5728\u8be5 for \u4f53\u672b\u5c3e\u5904\u3002\u5b9a\u4f4d\u5230 "\n        }\n    }\nradius_done:"
old = """        }
    }
radius_done:"""
assert t.count(old) == 1
new = """            }
        }
    }
radius_done:"""
t = t.replace(old, new, 1)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v112 kernel bytes:", os.path.getsize(k))
