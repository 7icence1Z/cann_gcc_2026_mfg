import io, os, shutil
from pathlib import Path

# v117 = v113（向量路径已接好）但把窗口改回 v84 的 [px[b], n)，并关掉剔除
src, dst = Path("ops/radius/v113-vec-win"), Path("ops/radius/v117-vec-suffix")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

# 1) 向量块里的逐查询窗口：pxwin -> v84 后缀窗（批号用 y 批游标 b，与标量路径一致）
old = """        int64_t xb = 0, xe = n;
        if (a.seg && a.bx > 0) {
            while ((bp + 1) < a.bx && a.px[bp + 1] <= i) { ++bp; }
            if (bp < a.bx) { xb = a.px[bp]; xe = a.px[bp + 1]; } else { xb = 0; xe = 0; }
            if (xe > n) { xe = n; }
            if (xb > xe) { xb = xe; }
        }"""
assert t.count(old) == 1, t.count(old)
new = """        int64_t xb = 0, xe = n;
        if (a.seg) {
            while ((bb + 1) < a.by && a.py[bb + 1] <= i) { ++bb; }   // [v117] y \u6279\u6e38\u6807
            if (bb < a.bx) { xb = a.px[bb]; xe = n; } else { xb = 0; xe = 0; }   // [v84] \u540e\u7f00\u7a97
            if (xb > xe) { xb = xe; }
        }"""
t = t.replace(old, new, 1)

# 2) 向量块里的游标声明：把 px 二分换成 y 批游标（向量块自己那份）
old2 = """    int64_t bp = 0;
    if (a.seg && a.bx > 0) {
        int64_t lo = 0, hi = a.bx - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.px[mid] <= a.q0) { lo = mid; } else { hi = mid - 1; }
        }
        bp = lo;
    }"""
assert t.count(old2) == 1, t.count(old2)
new2 = """    int64_t bb = 0;                                    // [v117] \u6309 ptr_y \u627e\u6279\u53f7\uff08\u4e0e\u6807\u91cf\u8def\u5f84\u540c\u4e00\u5957\uff09
    if (a.seg && a.by > 0) {
        int64_t lo = 0, hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= a.q0) { lo = mid; } else { hi = mid - 1; }
        }
        bb = lo;
    }"""
t = t.replace(old2, new2, 1)

# 3) 不剔除（v84 语义）
refs = [l for l in t.splitlines() if "args_.ignSame = (td.ignoreSame != 0u)" in l]
print("ignSame \u8d4b\u503c\u884c\u6570:", len(refs))
assert t.count("args_.ignSame = (td.ignoreSame != 0u)") == 1
t = t.replace("args_.ignSame = (td.ignoreSame != 0u)", "args_.ignSame = false", 1)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v117 kernel bytes:", os.path.getsize(k))
