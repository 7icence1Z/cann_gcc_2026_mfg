import io, shutil
from pathlib import Path

src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v93-bclamp")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

# 1) 批次窗恒开（用例 1 的 bx==1 会退化成整个数组 = 已 Pass 数次的路径）
OLD_SEG = "    args_.seg = (td.bx > 1u);"
if t.count(OLD_SEG) != 1:
    # 兜底：打印实际那一行，避免瞎改
    for n, l in enumerate(t.splitlines(), 1):
        if "args_.seg" in l:
            print("SEG LINE", n, repr(l))
    raise SystemExit("seg line not found as expected")
t = t.replace(OLD_SEG, "    args_.seg = true;   // [v93] 批次窗恒开；bx==1 时 [px[0], n) == [0, n) = 已 Pass 的路径", 1)

# 2) 批号夹到最后一批，而不是整段留空
OLD_WIN = """        if (a.seg) {
            if (b < a.bx) {
                xb = a.px[b];
                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾
            } else {
                xb = 0;
                xe = 0;
            }
        }"""
NEW_WIN = """        if (a.seg) {
            // [v93] y 的 batch 数可以多于 x（by > bx）：多出来的那些查询在 golden 里**仍然有邻居**，
            //   它们落在最后一个 x batch 的后缀窗里。我之前写成"整段留空"，
            //   平台读数 v92 上表现为用例 1 少 13 个元素（用例 1 的 bx==1、by>1，只有几个查询落在这档）。
            int64_t bb = b;
            if (a.bx > 0 && bb >= a.bx) {
                bb = a.bx - 1;
            }
            if (a.bx > 0 && bb >= 0) {
                xb = a.px[bb];
                xe = a.n;          // [v84] 后缀窗：从该 batch 起点扫到数组末尾
            }
        }"""
assert t.count(OLD_WIN) == 1
t = t.replace(OLD_WIN, NEW_WIN, 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v93 kernel", len(t.encode("utf-8")), "B")
for n, l in enumerate(t.splitlines(), 1):
    if 215 <= n <= 240:
        print(n, l)
