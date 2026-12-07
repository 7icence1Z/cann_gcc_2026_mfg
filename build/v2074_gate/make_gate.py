# -*- coding: utf-8 -*-
"""由 build/v2071_gate/gate_v2071_csr.py 生成 build/v2074_gate/gate_v2074_csr.py。

只改三个锚点（包名 / 输出目录两处），**门禁逻辑与 30 条用例逐字沿用 v2071 那一套**
（v2074 的唯一变量是 Stage 5 的池装载粒度，用例矩阵必须完全不变才能把 A/B 差异归因到它）。
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "build/v2071_gate/gate_v2071_csr.py"
DST = ROOT / "build/v2074_gate/gate_v2074_csr.py"

SUBS = [
    ('OUT = ROOT / "build/v2071_gate"', 'OUT = ROOT / "build/v2074_gate"'),
    ('PKG = "v2071-c6-c3-base"', 'PKG = "v2074-c5-slab-c4-wb"'),
    ("OUTD = \"os.path.join(ROOT, 'build', 'v2071_gate', '_out')\"",
     "OUTD = \"os.path.join(ROOT, 'build', 'v2074_gate', '_out')\""),
    ('"""40-thread full gate for v2071-c6-c3-base (c6 走 2D 格 CSR；k%8!=0 的 kW 写回).',
     '"""40-thread full gate for v2074-c5-slab-c4-wb（v2071 基线 + Stage 5 x 连续段池装载）.\n'
     '\n'
     '本文件由 build/v2074_gate/make_gate.py 从 build/v2071_gate/gate_v2071_csr.py 改锚点生成；\n'
     '用例矩阵 30 条、PROBE 11 槽、T9 光环翻转断言**一字未改**（唯一变量原则）。\n'
     'v2071 的原始说明：'),
]


def main():
    text = SRC.read_text(encoding="utf-8")
    for old, new in SUBS:
        assert old in text, "锚点没找到：%r" % (old[:80],)
        text = text.replace(old, new, 1)
    DST.parent.mkdir(parents=True, exist_ok=True)
    with open(DST, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("wrote %s  (%d B)" % (DST, len(text.encode("utf-8"))))


if __name__ == "__main__":
    main()
