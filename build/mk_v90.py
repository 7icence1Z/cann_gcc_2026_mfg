import io, shutil
from pathlib import Path

src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v90-hoistloads")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

# 1) 加入「把 4 个点的 12 个坐标一次性读进局部数组」的助手
anchor = "// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。"
assert t.count(anchor) == 1
HELPER = """// [v90] 把连续 4 个点的坐标一次读进局部数组。
//   动机：x 的读与 out 的写在 __gm__ 指针下可能别名，编译器必须把「读 x」串行在「条件写 out」之后，
//   4 点展开因此压不住 GM 延迟。这里把 12 次读集中在**任何写之前**，让 4 条加载并行飞行。
template <int DD, bool FP16>
__aicore__ inline void RadiusLoad4(__gm__ uint8_t *base, int64_t j,
                                   float *c0, float *c1, float *c2) {
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        if (DD == 3) {
            uint16_t raw[12];
            for (int u = 0; u < 12; ++u) { raw[u] = p[u]; }
            for (int u = 0; u < 4; ++u) {
                c0[u] = RadiusHalf2Float(raw[u * 3 + 0]);
                c1[u] = RadiusHalf2Float(raw[u * 3 + 1]);
                c2[u] = RadiusHalf2Float(raw[u * 3 + 2]);
            }
        } else {
            uint16_t raw[8];
            for (int u = 0; u < 8; ++u) { raw[u] = p[u]; }
            for (int u = 0; u < 4; ++u) {
                c0[u] = RadiusHalf2Float(raw[u * 2 + 0]);
                c1[u] = RadiusHalf2Float(raw[u * 2 + 1]);
                c2[u] = 0.0f;
            }
        }
    } else {
        __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
        if (DD == 3) {
            for (int u = 0; u < 4; ++u) {
                c0[u] = p[u * 3 + 0];
                c1[u] = p[u * 3 + 1];
                c2[u] = p[u * 3 + 2];
            }
        } else {
            for (int u = 0; u < 4; ++u) {
                c0[u] = p[u * 2 + 0];
                c1[u] = p[u * 2 + 1];
                c2[u] = 0.0f;
            }
        }
    }
}

// 单个点的 d2，保持与 numpy 完全相同的运算次序：先 (a0^2 + a1^2)，再加 a2^2
__aicore__ inline float RadiusDist2From(float x0, float x1, float x2,
                                        float y0, float y1, float y2, bool d3) {
    const float a0 = x0 - y0;
    const float a1 = x1 - y1;
    float d2 = a0 * a0 + a1 * a1;
    if (d3) {
        const float a2 = x2 - y2;
        d2 = d2 + a2 * a2;
    }
    return d2;
}

""" + anchor
t = t.replace(anchor, HELPER, 1)

# 2) 把 4 点展开段改成「先读、再算、最后按序写」
OLD = """        for (; j + 4 <= xe; j += 4) {
            const float q0 = RadiusDist2<DD, FP16>(xbase, j + 0, y0, y1, y2);
            const float q1 = RadiusDist2<DD, FP16>(xbase, j + 1, y0, y1, y2);
            const float q2 = RadiusDist2<DD, FP16>(xbase, j + 2, y0, y1, y2);
            const float q3 = RadiusDist2<DD, FP16>(xbase, j + 3, y0, y1, y2);"""
NEW = """        for (; j + 4 <= xe; j += 4) {
            // [v90] 12 次读全部先发出去（这一段里没有任何写），再把 4 个 d2 算出来
            float c0[4];
            float c1[4];
            float c2[4];
            RadiusLoad4<DD, FP16>(xbase, j, c0, c1, c2);
            const bool d3 = (DD == 3);
            const float q0 = RadiusDist2From(c0[0], c1[0], c2[0], y0, y1, y2, d3);
            const float q1 = RadiusDist2From(c0[1], c1[1], c2[1], y0, y1, y2, d3);
            const float q2 = RadiusDist2From(c0[2], c1[2], c2[2], y0, y1, y2, d3);
            const float q3 = RadiusDist2From(c0[3], c1[3], c2[3], y0, y1, y2, d3);"""
assert t.count(OLD) == 1
t = t.replace(OLD, NEW, 1)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v90 kernel", len(t.encode("utf-8")), "B")
