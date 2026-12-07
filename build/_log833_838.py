# -*- coding: utf-8 -*-
"""把 v833 / v838 两炮补进 build/shotlog.tsv（submit 工具只登记了包名，没有读数行）。"""
import math
import pathlib

TB = [5.130, 4.527, 32.367, 91.613, 67.390, 38.860, 5.197, 4.660]


def mean8(t):
    s = 0.0
    for a, b in zip(t, TB):
        s += 100.0 / (1.0 + math.log(a / b) / math.log(1.5))
    return s / 8.0


ROWS = [
    (
        "2026-11-25 00:59",
        "v833-probe-notexact",
        "6b05c27d85ad43bbe06b218c",
        ["9.110", "6.963", "71.961", "355.797", "-", "-", "-", "-"],
        "**决定性仪器**：整段跳过 `RadiusCellExact`（顶部 `return 1`）⇒ c4 WA prec=0.0034（证明确已执行）"
        "、c5-c8 被平台 Skipped。⇒ **精确复核 = 659.090 − 355.797 = 303.3 µs，占 c4 的 46%**（c1/c2/c3 同窗口 ±1%）。"
        "连带**作废**旧注释里 `nc=40: 714.664 / nc=80: 655.416` 那对联立解：它与「E ∝ 1/nc」不自洽（会算出 C<0），"
        "是别的内核版本的读数，不许再当证据。",
    ),
    (
        "2026-11-25 01:29",
        "v838-nodry",
        "6b05c98585ad43bbe07c8ca8",
        ["9.347", "7.320", "77.537", "667.473", "316.977", "430.023", "9.767", "7.877"],
        "**8/8 Pass prec 1**，衍生 31.58。删掉逐行干跑校验（`ids.GetValue` × nh）+ 全行走 Duplicate/Cast/DataCopyPad，"
        "哨兵 lane 毒成 3.4e38 兜底。⇒ **中性偏负**：c4 +8.4 µs、c5 +6.8 µs，同发窗口六格中位 **+1.1%**（c3 +7.4% / c2 −3.7% 互斥）"
        "⇒ 折算后 c4 ≈ 0%、c5 ≈ +1.3%。**写回族（含删干跑）至此关门**：被删的 37 次逐条读 + 74 次标量存，"
        "换回的 3 次 `Cast` + 2 次 `DataCopyPad` + 一次 flag 往返正好抵消。"
        "⇒ 与 v835（只删存 = −17.6 µs）合看：**标量 V→S 读在真机上是免费的（被流水吃掉），只有 GM 存有价**。",
    ),
]

p = pathlib.Path("build/shotlog.tsv")
text = p.read_text(encoding="utf-8")
assert text.endswith("\n")
add = []
for tm, name, sid, t, note in ROWS:
    if name in text:
        print("skip existing", name)
        continue
    add.append("\t".join([tm, name, sid, " / ".join(t), note, ""]))
    print(f"{name} mean {mean8([float(x) for x in t if x != '-'] or [1]):.2f}" if "-" not in t else f"{name} (部分格)")
p.write_text(text + "\n".join(add) + "\n", encoding="utf-8", newline="\n")
print("rows now", len(p.read_text(encoding='utf-8').splitlines()))
