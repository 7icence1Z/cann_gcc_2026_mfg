import io, shutil
from pathlib import Path

BASE = Path("ops/radius/v70-probeB")
dst = Path("ops/radius/v74-metricprobe")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(BASE, dst)
k = dst / "op_kernel" / "radius.cpp"
s = io.open(k, encoding="utf-8").read()

# 在尾槽填充之后加"单元素扰动"：仅 probe==0（用例 1 路径）且 i==0 且 cnt>=1 时，
# 把该查询第 0 个命中槽的 row1 改成 -1（golden 命中槽 row1 = j >= 0，必不相等）
old = "        o1[slot + c] = (probe == 0) ? (-1) : ((probe == 3) ? (-1) : (-2));\n    }"
assert s.count(old) == 1
new = """        o1[slot + c] = (probe == 0) ? (-1) : ((probe == 3) ? (-1) : (-2));
    }
    // [v74] 单元素扰动：用例 1（probe==0）首查询第 0 个命中槽的 row1 改成 -1，
    //       golden 该槽 row1 = j >= 0 必不相等 ⇒ 恰好 1 个元素出错（若该查询有命中）
    if (probe == 0 && i == 0 && cnt >= 1) {
        o1[slot + 0] = -1;
    }"""
s = s.replace(old, new, 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(s)
print("v74 kernel bytes", len(s.encode("utf-8")))
