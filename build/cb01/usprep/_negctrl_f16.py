"""Negative control on the fp16 prefetch branch of v1340-usprep.

1) 先把 fp32 侧恢复原样（上一轮 negctrl 留下的 8u）
2) 存档 good 版 + 记 md5
3) 只把 fp16 预取长度 pnfh 改成 16u（其余不动）
4) 跑 _suite_vec.py，打印所有不一致行
5) 从存档恢复，打印 md5（必须回到 good）
只写 ops/radius/v1340-usprep/op_kernel/radius.cpp（本包自己的文件）。
"""
import hashlib
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
P = ROOT / "ops/radius/v1340-usprep/op_kernel/radius.cpp"
BAK = pathlib.Path(__file__).with_suffix(".cpp.goodbak")

F32_BAD = "DataCopy(raw, gx[(uint32_t)(pLo * DD)], 8u);   // NEGCTRL"
F32_GOOD = "DataCopy(raw, gx[(uint32_t)(pLo * DD)], pnf8);"
F16_GOOD = "DataCopy(rawH, gxh[(uint32_t)(pLo * DD)], pnfh);"
F16_BAD = "DataCopy(rawH, gxh[(uint32_t)(pLo * DD)], 16u);"


def rd(p):
    return p.read_bytes().decode("utf-8")


def wr(p, s):
    p.write_bytes(s.encode("utf-8"))


def md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest().upper()


s = rd(P)
if F32_BAD in s:
    s = s.replace(F32_BAD, F32_GOOD)
    wr(P, s)
    print("[1] fp32 negctrl 已恢复")
assert F32_GOOD in rd(P), "fp32 侧未回到原样"
good = md5(P)
BAK.write_bytes(P.read_bytes())
print("[2] good md5 =", good)

s = rd(P)
assert s.count(F16_GOOD) == 1, "fp16 预取行不唯一/未找到: %d" % s.count(F16_GOOD)
wr(P, s.replace(F16_GOOD, F16_BAD))
print("[3] fp16 预取长度 -> 16u, md5 =", md5(P))

r = subprocess.run(
    [sys.executable, "-B", str(ROOT / "build/_suite_vec.py"), "v1340-usprep"],
    cwd=str(ROOT), capture_output=True, text=True, errors="replace")
print("[4] ---- suite 输出（不一致行 + RESULT）----")
for line in (r.stdout + r.stderr).splitlines():
    if "A==B: False" in line or "RESULT" in line:
        print("   ", line.strip())

wr(P, BAK.read_bytes())
BAK.unlink()
print("[5] 已从存档恢复, md5 =", md5(P), " 一致 =", md5(P) == good)
