# -*- coding: utf-8 -*-
"""[v776-pairgrid] = v775 去掉分段支那两处成对取出（c2/c8 回 v773 原样）。

依据：v775 判题 c5/c6 创本格历史最好（299.769 / 388.554），而 µs 格 c7/c8 慢 1.5~3%，
c8 正是分段支 ⇒ 疑为分段支 +1.3 KB 的体积税/循环开销。本包只回退分段支，其余逐字不动。
"""
import hashlib
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path("build").resolve()))
from cloud24_mk775 import CELL_NEW, CELL_OLD, grid_new, grid_old  # noqa: E402

BASE = "v773-gridhoist"
NEW = "v776-pairgrid"
SRC = pathlib.Path(f"ops/radius/{BASE}")
DST = pathlib.Path(f"ops/radius/{NEW}")


def rep(text, old, new, tag):
    n = text.count(old)
    assert n == 1, f"{tag}: 期望 1 次，实际 {n} 次"
    return text.replace(old, new)


def main():
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = DST / "op_kernel" / "radius.cpp"
    src = kp.read_bytes()
    assert b"\r\n" not in src
    text = src.decode("utf-8")
    old_md5 = hashlib.md5(src).hexdigest().upper()

    text = rep(text, CELL_OLD, CELL_NEW, "cells-arm")
    text = rep(text, grid_old(" " * 20), grid_new(" " * 20), "grid-nonseg")
    # 分段支保持 v773 原样（不做替换）

    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    print(f"base md5 {old_md5}  {len(src)} B")
    print(f"new  md5 {hashlib.md5(out).hexdigest().upper()}  {len(out)} B  ({len(out)-len(src):+d})")


if __name__ == "__main__":
    main()
