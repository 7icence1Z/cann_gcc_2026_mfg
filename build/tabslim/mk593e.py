# -*- coding: utf-8 -*-
"""探针臂 pkg593e：v593 内核 + 文件头 `#define V504_F2_OFF 1`。

目的：v593 在 F5（m=200 K=64 n=4096 D=2 fp32）上"PASS"，在**其它所有到达 GridScan 的形状**上 RE。
若 F5 的 PASS 是因为 fp32 臂 L1903 `if (RadiusBucketScan(...)) { return; }` 提前短路（GridScan 根本没跑），
那么关掉桶臂后 F5 也必须 RE ⇒ 假绿得到证明。若关掉桶臂后 F5 仍然 PASS ⇒ 那张向量表在 n>=NB 的 fp32 臂上
确实能跑，机制只死一半（但只在 ms 级格上有份，见 REPORT）。

    python -X utf8 -B build/tabslim/mk593e.py
"""
import hashlib
import io
import pathlib
import shutil

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parents[1] / "ops" / "radius" / "v593-tabvec"
DST = HERE / "pkg593e"

HEAD = """// [probe 593e] 关掉 F2 桶臂：验证 v593 在 F5 上的 PASS 是不是"桶臂短路、GridScan 没跑"造成的假绿
#define V504_F2_OFF 1
"""


def main():
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    p = DST / "op_kernel" / "radius.cpp"
    s = io.open(p, encoding="utf-8", newline="").read()
    assert "V504_F2_OFF" not in s.split("#ifndef V504_F2_OFF")[0], "define 已存在"
    s = HEAD + s
    io.open(p, "w", encoding="utf-8", newline="").write(s)
    b = p.read_bytes()
    print("pkg593e kernel md5 %s  %d B" % (hashlib.md5(b).hexdigest().upper(), len(b)))


if __name__ == "__main__":
    main()
