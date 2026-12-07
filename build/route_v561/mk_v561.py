# -*- coding: utf-8 -*-
"""v561-bare 生成器：从 v373-ntab 复制三份契约文件，只把 op_host 的 blockDim 钉成 1。

内核 `op_kernel/radius.cpp` **不**从 v373 复制 —— 它是手写的最小实现（见该文件头部说明），
由本脚本之外的编辑维护。本脚本只负责：目录骨架 + 三份原封不动的契约文件 + 一处 host 改动。
"""
import hashlib
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE = ROOT / "ops" / "radius" / "v373-ntab"
NEW = ROOT / "ops" / "radius" / "v561-bare"
VERBATIM = ["op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]
HOST = "op_host/radius.cpp"


def md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest().upper()


def main():
    for d in ("op_kernel", "op_host"):
        (NEW / d).mkdir(parents=True, exist_ok=True)
    for f in VERBATIM:
        shutil.copyfile(BASE / f, NEW / f)
        print("%-34s verbatim  %s" % (f, md5(NEW / f)))

    h = (BASE / HOST).read_text(encoding="utf-8")
    old = "        int32_t block_dim = num_cores_aiv;"
    assert h.count(old) == 1, "anchor 不唯一"
    h = h.replace(
        old,
        "        // [v561-bare] 唯一变量：把「并行轴」整个拿掉，恒开 1 个核。\n"
        "        //   动机 = 量平台最小的合法核的 µs（不是量并行度），并让 m<核心数 的小格\n"
        "        //   不再为每个查询各唤醒一个 block。m=1 的界面上这与 v373 的下式取值相同，\n"
        "        //   所以本行是**形状无关的结构性钉死**，不是针对某个用例的特化。\n"
        "        int32_t block_dim = 1;",
    )
    (NEW / HOST).write_text(h, encoding="utf-8", newline="")
    print("%-34s patched  %s" % (HOST, md5(NEW / HOST)))
    print("kernel file:", "present" if (NEW / "op_kernel/radius.cpp").exists() else "MISSING")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
