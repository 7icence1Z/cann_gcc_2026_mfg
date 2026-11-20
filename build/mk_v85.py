import io, shutil
from pathlib import Path

# ---------- A) hostsim 加 policy 7: b 由 ptr_x 决定（查询区间与窗口共用 px）+ 窗口 [px[b], N) ----------
p = Path("tools/radius_hostsim.py")
s = io.open(p, encoding="utf-8").read()
old = "    for (int64_t b = 0; b < by; ++b) {\n        const int64_t yb = c.py[b], ye = c.py[b + 1];"
assert s.count(old) == 1, "loop anchor"
new = ("    if (G_POLICY == 7) {   // [v85] golden 用同一套 ptr_x 同时决定「扫哪些点」和「处理哪些查询」\n"
       "        for (int64_t b = 0; b < bx; ++b) {\n"
       "            const int64_t yb = c.px[b], ye = c.px[b + 1];\n"
       "            const int64_t xb = c.px[b], xe = c.N;\n"
       "            for (int64_t i = yb; i < ye; ++i) {\n"
       "                int64_t cnt = 0;\n"
       "                if (c.r > 0.0f) {\n"
       "                    for (int64_t j = xb; j < xe; ++j) {\n"
       "                        float d2 = 0.0f;\n"
       "                        for (int64_t d = 0; d < c.D; ++d) {\n"
       "                            const float a = rd(c, c.xbuf, j, d) - rd(c, c.ybuf, i, d);\n"
       "                            d2 = (d == 0) ? (a * a) : (d2 + a * a);\n"
       "                        }\n"
       "                        if (d2 <= r2) {\n"
       "                            out[i * c.K + cnt] = i;\n"
       "                            out[E + i * c.K + cnt] = j;\n"
       "                            ++cnt;\n"
       "                            if (cnt == c.K) break;\n"
       "                        }\n"
       "                    }\n"
       "                }\n"
       "                for (int64_t t = cnt; t < c.K; ++t) {\n"
       "                    out[i * c.K + t] = -1;\n"
       "                    out[E + i * c.K + t] = -1;\n"
       "                }\n"
       "            }\n"
       "        }\n"
       "        return out;\n"
       "    }\n" + old)
s = s.replace(old, new, 1)
s = s.replace("'bjlocal': 5, 'suffix': 6}", "'bjlocal': 5, 'suffix': 6, 'pxquery': 7}", 1)
s = s.replace("choices=['spec', 'full', 'v25', 'v22', 'v12', 'bjlocal', 'suffix']", "choices=['spec', 'full', 'v25', 'v22', 'v12', 'bjlocal', 'suffix', 'pxquery']", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("hostsim ok", len(s))

# ---------- B) v85 = v84 但批号由 ptr_x 决定（查询区间 [0,N)，窗口 [px[b],N)） ----------
src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v85-pxquery")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

OLD = """    int64_t b = 0;
    // 查询 q0 落在 y 的哪个 batch：二分（B 可能到 1e6，不能线性找）
    if (a.by > 0) {
        int64_t lo = 0;
        int64_t hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= a.q0) {
                lo = mid;
            } else {
                hi = mid - 1;
            }
        }
        b = lo;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // 批边界只前进：i 单调 ⇒ b 单调
        while ((b + 1) < a.by && a.py[b + 1] <= i) {
            ++b;
        }"""
NEW = """    int64_t b = 0;
    // [v85] golden 只用 ptr_x：查询区间取自 px，窗口起点也取自 px[b]。
    //   依据：v83 探针实测用例 2 只填 1890/2400 槽；v84（窗口 [px[b],N)、批号取自 py）
    //   matched = 3210，与「填充集合一致时的上限 2*1890 = 3780」相差 570 ≈ 9*32*2
    //   ⇒ 约 9 个查询的"填空/留空"状态不同 ⇒ 查询区间应改为 [0, px[bx]) = [0, N)。
    if (a.bx > 0) {
        int64_t lo = 0;
        int64_t hi = a.bx - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.px[mid] <= a.q0) {
                lo = mid;
            } else {
                hi = mid - 1;
            }
        }
        b = lo;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // 批边界只前进：i 单调 ⇒ b 单调
        while ((b + 1) < a.bx && a.px[b + 1] <= i) {
            ++b;
        }"""
assert t.count(OLD) == 1, "batch lookup anchor"
t = t.replace(OLD, NEW, 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v85 kernel", len(t.encode("utf-8")), "B")
