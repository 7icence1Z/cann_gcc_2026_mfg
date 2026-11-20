import io, shutil, os
from pathlib import Path

# v113 = v112（px 批窗 + 全局 j==i + 单坐标预筛）+ v110 的 Tier A 向量路径（补窗口约束）
src, dst = Path("ops/radius/v112-prefilter"), Path("ops/radius/v113-vec-win")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

# ---- 从 v110 抽出向量块（从标记行到 RadiusRunRange 定义之前）----
v = io.open("ops/radius/v110-vec/op_kernel/radius.cpp", encoding="utf-8").read()
M0 = "// ======== [v110] Tier A"
M1 = "template <int DD, bool FP16>\n__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {"
i0, i1 = v.find(M0), v.find(M1)
assert i0 != -1 and i1 != -1 and i0 < i1, (i0, i1)
block = v[i0:i1]
assert "RadiusVecRun" in block and len(block) > 6000, len(block)
print("抽到向量块 bytes:", len(block))

# ---- 1) 向量块里的逐查询收点：加窗口约束 ----
old = """        for (int64_t rb = 0; rb < rep && !full; ++rb) {
            if (gg.GetValue((uint32_t)(rb * 8)) <= 0.0f) { continue; }          // \u6574\u5757\u65e0\u547d\u4e2d \u21d2 \u96f6\u6210\u672c\u8df3\u8fc7
            for (uint32_t e = 0; e < 64u; ++e) {
                const uint32_t off = (uint32_t)(rb * 64) + e;
                if (tt.GetValue(off) <= 0.0f) { continue; }
                const int64_t j = rb * 64 + (int64_t)e;
                if (j >= n) { full = true; break; }                       // \u8865\u9f50\u533a\uff0c\u4e4b\u540e\u5168\u662f\u5047\u7684"""
assert block.count(old) == 1, block.count(old)
new = """        for (int64_t rb = 0; rb < rep && !full; ++rb) {
            // [v113] 只扫与本查询窗口 [xb,xe) 相交的 64 点块（块外整块零成本跳过）
            if (rb * 64 + 63 < xb || rb * 64 >= xe) { continue; }
            if (gg.GetValue((uint32_t)(rb * 8)) <= 0.0f) { continue; }          // \u6574\u5757\u65e0\u547d\u4e2d \u21d2 \u96f6\u6210\u672c\u8df3\u8fc7
            for (uint32_t e = 0; e < 64u; ++e) {
                const uint32_t off = (uint32_t)(rb * 64) + e;
                if (tt.GetValue(off) <= 0.0f) { continue; }
                const int64_t j = rb * 64 + (int64_t)e;
                if (j >= n) { full = true; break; }                       // \u8865\u9f50\u533a\uff0c\u4e4b\u540e\u5168\u662f\u5047\u7684
                if (j < xb || j >= xe) { continue; }                      // [v113] \u7a97\u53e3\u5916\uff08\u8fb9\u754c\u5757\uff09"""
block = block.replace(old, new, 1)

# ---- 2) 向量块里补上"按 px 找批号"的游标 + 每查询窗口 ----
old = """    const int64_t kk = a.k;
    for (int64_t i = a.q0; i < a.q1; ++i) {
        if (!(a.r2 > 0.0f)) { continue; }                     // r <= 0\uff1a\u6574\u6bb5\u4fdd\u6301 (-1,-1)"""
assert block.count(old) == 1
new = """    const int64_t kk = a.k;
    // [v113] \u4e0e\u6807\u91cf\u8def\u5f84\u540c\u4e00\u5957\u7a97\u53e3\u8bed\u4e49\uff1a\u6279\u53f7\u6309 ptr_x \u627e\uff08\u4e8c\u5206\u8d77\u5934 + \u968f i \u5355\u8c03\u524d\u8fdb\uff09
    int64_t bp = 0;
    if (a.seg && a.bx > 0) {
        int64_t lo = 0, hi = a.bx - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.px[mid] <= a.q0) { lo = mid; } else { hi = mid - 1; }
        }
        bp = lo;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
        if (!(a.r2 > 0.0f)) { continue; }                     // r <= 0\uff1a\u6574\u6bb5\u4fdd\u6301 (-1,-1)
        int64_t xb = 0, xe = n;
        if (a.seg && a.bx > 0) {
            while ((bp + 1) < a.bx && a.px[bp + 1] <= i) { ++bp; }
            if (bp < a.bx) { xb = a.px[bp]; xe = a.px[bp + 1]; } else { xb = 0; xe = 0; }
            if (xe > n) { xe = n; }
            if (xb > xe) { xb = xe; }
        }"""
block = block.replace(old, new, 1)

# ---- 3) 从 v110 抽 RadiusFillRange（v112 血统里没有这个函数）----
vv = io.open("ops/radius/v110-vec/op_kernel/radius.cpp", encoding="utf-8").read()
fi = vv.find("inline void RadiusFillRange")
assert fi != -1
head = vv.rfind("\n//", 0, fi)          # 连同上面的注释一起抽
assert head != -1
seg = vv[head:fi]
depth = 0
k2 = vv.index("{", fi)
end = None
for idx in range(k2, len(vv)):
    if vv[idx] == "{": depth += 1
    elif vv[idx] == "}":
        depth -= 1
        if depth == 0: end = idx + 1; break
assert end is not None
fill_fn = vv[head:end]
assert "RadiusFillRange" in fill_fn and fill_fn.count("{") >= 2, fill_fn[:200]
print("抽到 RadiusFillRange bytes:", len(fill_fn))

# ---- 4) 插入向量块 + fill 函数 + 分派 ----
anchor = M1
assert t.count(anchor) == 1
t = t.replace(anchor, block + "\n" + fill_fn + "\n\n" + anchor, 1)

old = """    for (int64_t i = a.q0; i < a.q1; ++i) {
        // 批边界只前进：i 单调 ⇒ b 单调"""
assert t.count(old) == 1, t.count(old)
new = """    // [v113] Tier A 分派：fp32 且 n 能整列驻留 UB 才走向量路径，其余走 v112 标量兜底。
    //   向量路径只写命中槽 ⇒ 先把本核区间刷满 (-1,-1)（与标量路径每查询尾部刷的结果一致）
    if (!FP16 && a.n >= 256 && a.n <= VEC_NMAX) {
        RadiusFillRange(a.o0, a.q0 * a.k, a.q1 * a.k);
        RadiusFillRange(a.o1, a.q0 * a.k, a.q1 * a.k);
        RadiusVecRun<DD>(a);
        return;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // 批边界只前进：i 单调 ⇒ b 单调"""
t = t.replace(old, new, 1)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v113 kernel bytes:", os.path.getsize(k))
