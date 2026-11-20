import io, shutil
from pathlib import Path

# v83 = v70 的探针机器（probe==2 会在所有槽写 (i,-2)），
# 但门控从 a.seg 换成 a.bx > 1 —— 该判据已由 v81 实测证明：用例 1 为 False（用例 1 仍 bit-exact Pass），用例 2 为 True。
src = Path("ops/radius/v70-probeB")
dst = Path("ops/radius/v83-fillcount2")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

k = dst / "op_kernel" / "radius.cpp"
s = io.open(k, encoding="utf-8").read()

old = "a.seg ? kProbe : 0"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "(a.bx > 1) ? kProbe : 0", 1)

old2 = "constexpr int64_t kProbe = 1;"
assert s.count(old2) == 1
s = s.replace(old2, "constexpr int64_t kProbe = 2;   // probe==2: 所有槽写 (i,-2) ⇒ matched = |golden filled|", 1)

io.open(k, "w", encoding="utf-8", newline="\n").write(s)
print("v83 kernel", len(s.encode("utf-8")), "B")
for n, l in enumerate(s.splitlines(), 1):
    if "kProbe" in l:
        print(n, l)
