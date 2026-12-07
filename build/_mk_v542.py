# -*- coding: utf-8 -*-
"""v542-wrap8: seg scalar scan -> 8-way independent GM load chains (was 4).

Why: the seg cells (judge c2, the ONLY cell still on the scalar path) measured 24.1 / 49.1 us for
n=512 / 1024 with an EMPTY kernel on the same cell at 11.6 / 5.6 us => 12.5 / 43.5 us of real work
for ONE query over 512 / 1024 points = 24-42 ns/point (~50-80 cycles/point). That is latency, not
ALU: 2-3 dependent GM scalar loads per point and only 4 chains in flight.

Fix: prepend an 8-way unrolled loop (8 independent RadiusDist2 chains) and KEEP the existing 4-way
loop as the tail. Hit order, cnt, the radius_done goto and the empty-slot tail are untouched, so the
output must be byte-identical (checked by the driver's HASH arms).
"""
import hashlib
import io
import os
import shutil

SRC = "ops/radius/v511-f2cast"
DST = "ops/radius/v542-wrap8"


def once(s, a, b, tag):
    n = s.count(a)
    assert n == 1, "[%s] hits %d (need 1)" % (tag, n)
    return s.replace(a, b)


def cmp_block(ind, q, joff):
    p = " " * ind
    return (p + "if (q%d <= r2) {\n" % q +
            p + "    if (!(ignSame && (j + %d) == i)) {\n" % joff +
            p + "        RadiusPut(o0, o1, slot + cnt, i, j + %d, a0, b0, a1, b1);\n" % joff +
            p + "        ++cnt;\n" +
            p + "        if (cnt == k) { goto radius_done; }\n" +
            p + "    }\n" +
            p + "}\n")


N8 = 8
body = "".join("            const float q%d = RadiusDist2<DD, FP16>(xbase, j + %d, y0, y1, y2);\n" % (t, t)
               for t in range(N8))
body += "".join(cmp_block(12, t, t) for t in range(N8))

NEW = ("""        // [v542] **8 点展开**：本机实测 seg 路（judge c2 唯一还在走的那条）是**延迟受限**——
        //   同格空内核 11.6/5.6 µs，实跑 24.1/49.1 µs ⇒ 512 点一条查询要 12.5 µs（**24 ns/点**），
        //   1024 点要 43.5 µs（**42 ns/点**）⇒ 每点 2~3 条依赖的 GM 标量读、只有 4 条链在飞。
        //   这里在前面再放一个 8 路循环，下面原有的 4 路循环原样保留当尾巴（8 路走完 j 已推进，
        //   4 路只处理最后 4~7 点，**命中顺序 / cnt / radius_done / 空槽收尾全不动**）。
        for (; j + 8 <= jend; j += 8) {
""" + body + """        }
""")

ANCHOR = ("        // 4 \u70b9\u5c55\u5f00\uff1a4 \u6761\u72ec\u7acb\u7684 GM \u8bfb\u94fe\u53ef\u4ee5\u5e76\u884c\u53d1\uff0c\u538b\u6389\u4f9d\u8d56\u505c\u987f\n"
          "        for (; j + 4 <= jend; j += 4) {\n")


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    p = DST + "/op_kernel/radius.cpp"
    t = io.open(p, encoding="utf-8", newline="").read()
    t = once(t, ANCHOR, NEW + ANCHOR, "ins-8way")
    io.open(p, "w", encoding="utf-8", newline="").write(t)
    print("KERNEL_MD5= " + hashlib.md5(t.encode("utf-8")).hexdigest().upper())
    print("lines = %d  q7 = %d" % (t.count("\n"), t.count("q7")))


if __name__ == "__main__":
    main()
