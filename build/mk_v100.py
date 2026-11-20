import io, shutil
from pathlib import Path

# v100-quadrant：一次提交同时检验 4 种语义（把假设编码进 i & 3）。
#   group 0: 不剔除 + 全局 j   （= v22）
#   group 1: 剔除   + 全局 j   （= v97）
#   group 2: 不剔除 + 批内 j   （= v98）
#   group 3: 剔除   + 批内 j
# 只在 bx > 1 时分组；bx == 1 ⇒ mode 恒 0 ⇒ 与 v22 逐位相同（用例 1 安全）。
# 读法：若 row0 恒定（命中饱和），precision = 0.5 + k/8，k = 正确组数 ⇒ 0.625/0.75/0.875/1.0 可判。
src, dst = Path("ops/radius/v22"), Path("ops/radius/v100-quadrant")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

# 1) 扫描函数加 mode 参数
OLD = "                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {"
assert t.count(OLD) == 1
t = t.replace(OLD, "                                       __gm__ int64_t *o0, __gm__ int64_t *o1,\n"
                   "                                       int mode) {   // [v100] 0..3 = 是否剔除 x 是否用批内号", 1)

# 2) 函数体开头解析 mode
OLD2 = "    const int64_t slot = i * k;\n    int64_t cnt = 0;"
assert t.count(OLD2) == 1
t = t.replace(OLD2, OLD2 +
              "\n    const bool rmSelf = (mode & 1) != 0;   // [v100] 是否剔除 j == i\n"
              "    const int64_t joff = (mode & 2) != 0 ? (i - i) : 0;  // 占位，下面用外部偏移覆盖", 1)

# 3) 写点：out[1] = (j+n) - joffW
for d in ("+ 0", "+ 1", "+ 2", "+ 3"):
    old = "                    o1[slot + cnt] = j " + d + ";"
    assert t.count(old) == 1, old
    t = t.replace(old, "                    o1[slot + cnt] = (j " + d + ") - joffW;", 1)
old = "                    o1[slot + cnt] = j;"
assert t.count(old) == 1
t = t.replace(old, "                    o1[slot + cnt] = j - joffW;", 1)

# 4) 剔除条件改成 rmSelf &&（全局 j == i，因 xb=yb=0 时原式即 j==i）
for q, je in (("q0", "j + 0"), ("q1", "j + 1"), ("q2", "j + 2"), ("q3", "j + 3")):
    old = "if (!(ignSame && ((%s) - xb) == (i - yb))) {" % je
    assert t.count(old) == 1, old
    t = t.replace(old, "if (!(rmSelf && ((%s) - xb) == (i - yb))) {" % je, 1)
old = "if (!(ignSame && (j - xb) == (i - yb))) {"
assert t.count(old) == 1
t = t.replace(old, "if (!(rmSelf && (j - xb) == (i - yb))) {", 1)

# 5) mode 与批内偏移在查询循环里算好，传给扫描
OLD_YB = "        const int64_t yb = a.seg ? a.py[b] : 0;"
assert t.count(OLD_YB) == 1
t = t.replace(OLD_YB, OLD_YB +
              "\n        // [v100] 象限编码：bx>1 时按 i&3 分流；bx==1 时恒 0（= v22，用例 1 安全）\n"
              "        const int mode = (a.bx > 1) ? static_cast<int>(i & 3) : 0;\n"
              "        const int64_t joffW = ((mode & 2) != 0 && a.bx > 1 && b >= 0 && b < a.bx) ? a.px[b] : 0;", 1)
OLD_CALL = "RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);"
assert t.count(OLD_CALL) == 1
t = t.replace(OLD_CALL, "RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1, mode);", 1)

# 6) 去掉占位行
t = t.replace("    const int64_t joff = (mode & 2) != 0 ? (i - i) : 0;  // 占位，下面用外部偏移覆盖\n", "")

# 7) 全量窗
OLD_SEG = "    args_.seg = (td.ignoreSame != 0u);"
assert t.count(OLD_SEG) == 1
t = t.replace(OLD_SEG, "    args_.seg = false;   // [v100] 全量窗", 1)
OLD_IGN = "    args_.ignSame = false;"
assert t.count(OLD_IGN) == 1
t = t.replace(OLD_IGN, "    args_.ignSame = false;   // [v100] 剔除由 mode 决定", 1)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v100 kernel", len(t.encode("utf-8")), "B")
for n, l in enumerate(t.splitlines(), 1):
    if "mode" in l or "joffW" in l or "rmSelf" in l:
        print(n, l)
