# -*- coding: utf-8 -*-
"""生成计时探针臂 pkg593d：基线 v574 的造表**跑两遍**（第二遍写对，第一遍写错 1 位防 DCE）。

语义与基线逐字节相同（最终值由第二遍决定），用途只有一个：用 (2 遍 - 1 遍) 的差测出
「造一趟表」在真机上值多少 µs —— 这是主导钱的模型里唯一没有实测过的数。

    python -X utf8 -B build/tabslim/mk593d.py
"""
import hashlib
import io
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "ops" / "radius" / "v574-reblood536"
DST = pathlib.Path(__file__).resolve().parent / "pkg593d"

OLD = """        const uint32_t st = (uint32_t)(DD * 4);
        uint32_t e = 0;
        for (; e + 1u < ntab; e += 2u) {
            const uint64_t lo = (uint64_t)(e * st);
            const uint64_t hi = (uint64_t)((e + 1u) * st);
            ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));
        }
        if (e < ntab) { ix.SetValue(e, e * st); }"""

NEW = """        const uint32_t st = (uint32_t)(DD * 4);
        // [probe 593d] 造两遍：pass=0 的值故意错 1 位（防编译器把第一遍当死存储删掉），
        //   pass=1 写正确值 ⇒ 最终 UB 内容与基线逐字节相同，只有时间不同。
        for (uint32_t pass = 0u; pass < 2u; ++pass) {
            const uint64_t xo = (uint64_t)(pass ? 0u : 1u);
            uint32_t e = 0;
            for (; e + 1u < ntab; e += 2u) {
                const uint64_t lo = (uint64_t)(e * st);
                const uint64_t hi = (uint64_t)((e + 1u) * st);
                ix64.SetValue(e >> 1, (int64_t)(((hi << 32) | lo) ^ xo));
            }
            if (e < ntab) { ix.SetValue(e, (int32_t)((e * st) ^ (uint32_t)xo)); }
        }"""


def main():
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    p = DST / "op_kernel" / "radius.cpp"
    s = io.open(p, encoding="utf-8", newline="").read()
    assert s.count(OLD) == 1, "needle hits = %d" % s.count(OLD)
    s = s.replace(OLD, NEW)
    io.open(p, "w", encoding="utf-8", newline="").write(s)
    b = p.read_bytes()
    print("pkg593d kernel md5 %s  %d B" % (hashlib.md5(b).hexdigest().upper(), len(b)))


if __name__ == "__main__":
    main()
