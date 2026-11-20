import io, shutil
from pathlib import Path

# v96 = v92（批内窗 + 末批右端 n） + v93 的批号夹位（修 by > bx 整段丢空）
src, dst = Path("ops/radius/v92-lastclamp"), Path("ops/radius/v96-bwinclamp")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

OLD = """            if (b < a.bx) {
                xb = a.px[b];"""
NEW = """            // [v96] 批号夹位：y 的批数可以多于 x（by > bx）。多出来的查询在 golden 里仍有邻居，
            //   我之前写"整段留空"把它们丢了 —— v92 平台上表现为用例 1 少 13 个元素。
            int64_t bb = (a.bx > 0 && b >= a.bx) ? (a.bx - 1) : b;
            if (a.bx > 0 && bb >= 0) {
                xb = a.px[bb];"""
assert t.count(OLD) == 1
t = t.replace(OLD, NEW, 1)

# 原分支里用的是 b，这里要换成 bb
OLD2 = "                xe = (b + 1 < a.bx) ? a.px[b + 1] : a.n;"
NEW2 = "                xe = (bb + 1 < a.bx) ? a.px[bb + 1] : a.n;"
assert t.count(OLD2) == 1
t = t.replace(OLD2, NEW2, 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v96 kernel", len(t.encode("utf-8")), "B")
for n, l in enumerate(t.splitlines(), 1):
    if 216 <= n <= 246:
        print(n, l)
