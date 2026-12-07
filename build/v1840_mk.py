# -*- coding: utf-8 -*-
"""v1840-c6bin3 生成器：从 v1830-c6bin2 整目录复制，只换 RadiusC6Bin 的函数体 + 头顶注释块。

不变量（脚本自检）：
  · 只有 op_kernel/radius.cpp 变；另外 3 个源文件逐字节同 v1830；
  · 换掉的只有 2 个连续行区间（L2314-2338 注释块、L2383-2676 函数体）；
  · 产出文件 LF only（\\r\\n 计数必须 0）。
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
SRC = ROOT / "ops/radius/v1830-c6bin2"
DST = ROOT / "ops/radius/v1840-c6bin3"
HEAD = ROOT / "build/v1840_head.txt"
ARM = ROOT / "build/v1840_arm.txt"

FILES = [
    "op_host/radius.cpp",
    "op_kernel/radius.cpp",
    "op_kernel/radius_tiling.h",
    "op_kernel/tiling_key_radius.h",
    "NOTES.md",
]

# 被替换的两段（1-based，闭区间）
HEAD_RANGE = (2314, 2338)
ARM_RANGE = (2383, 2676)


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    if DST.exists():
        print("RESULT: FAIL 目标目录已存在 ->", DST)
        return 1
    DST.mkdir(parents=True)
    for f in FILES:
        d = DST / f
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC / f, d)

    kp = DST / "op_kernel/radius.cpp"
    old = kp.read_bytes()
    print("v1830 kernel: %d B md5=%s crlf=%d" % (len(old), md5(old), old.count(b"\r\n")))
    assert old.count(b"\r\n") == 0, "源文件里有 CRLF"
    lines = old.decode("utf-8").split("\n")   # split('\n') ⇒ 行号与 read 工具一致（raw-LF 口径）
    assert len(lines) in (3124, 3125), len(lines)

    # --- 锚点自检（行号一旦漂了立刻炸，别静默改错地方）---
    a = lambda i: lines[i - 1]
    assert a(2314).startswith("// ===== [v1830"), a(2314)
    assert a(2339).startswith("#ifndef V1830_BIN_OFF"), a(2339)
    assert a(2338).startswith("// 【开关】"), a(2338)
    assert "template <int DD, bool FP16>" in a(2382), a(2382)
    assert a(2383).startswith("__aicore__ __attribute__((noinline)) bool RadiusC6Bin"), a(2383)
    assert a(2676) == "}", repr(a(2676))
    assert a(2677) == "", repr(a(2677))
    assert a(2678).startswith("#endif  // RADIUS_HAVE_VEC"), a(2678)

    head_new = HEAD.read_text(encoding="utf-8")
    arm_new = ARM.read_text(encoding="utf-8")
    assert "\r" not in head_new and "\r" not in arm_new
    if not head_new.endswith("\n"):
        head_new += "\n"
    if not arm_new.endswith("\n"):
        arm_new += "\n"

    out = []
    out.extend(lines[:HEAD_RANGE[0] - 1])
    out.extend(head_new.split("\n")[:-1])          # 去掉末尾空段（因为原文下一行不是 "")
    out.extend(lines[HEAD_RANGE[1]:ARM_RANGE[0] - 1])
    out.extend(arm_new.split("\n")[:-1])
    out.extend(lines[ARM_RANGE[1]:])
    new = "\n".join(out)
    kp.write_bytes(new.encode("utf-8"))

    nb = kp.read_bytes()
    print("v1840 kernel: %d B md5=%s crlf=%d lines=%d"
          % (len(nb), md5(nb), nb.count(b"\r\n"), len(new.split("\n"))))
    assert nb.count(b"\r\n") == 0
    s = nb.decode("utf-8")
    for bad in ("fprintf", "PRINTF", "getenv"):
        assert bad not in s, bad
    tot = sum((DST / f).stat().st_size for f in FILES[:4])
    print("4 源文件合计 %d B（上限 399360）" % tot)
    for f in FILES:
        b = (DST / f).read_bytes()
        print("  %-34s %7d B md5=%s" % (f, len(b), md5(b)))
    print("RESULT: OK ->", DST)
    return 0


if __name__ == "__main__":
    sys.exit(main())
