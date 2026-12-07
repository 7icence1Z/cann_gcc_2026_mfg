import io

p = 'build/c4sel_mknotes.py'
s = io.open(p, encoding='utf-8').read()

PAIRS = [
    ("""    one='删掉阶段 5 点池填充里**每个 run 的 x/y（DD=3 还有 z）平面 DMA**，保留 `j` DMA（`u.ppj`）与 '
        '`wr` 记账 ⇒ 点坐标不刷新，但格号/顺序表照旧构建。DD=2 是 3 run × 2 发 = **6 发/格**、'
        'DD=3 是 9 发/格 ⇒ c4 共 **157 发/核**（约 delC 的 3 倍）。',""",
     """    one='删掉阶段 5 点池填充里**每个 run 的 x/y（DD=3 还有 z）平面 DMA**，保留 `j` DMA（`u.ppj`）与 '
        '`wr` 记账 ⇒ 点坐标不刷新，但格号/顺序表照旧构建。每次喂池的 run 数 = `nsl`，每 run 删 '
        '2 发（DD=2）/ 3 发（DD=3）⇒ c4 删掉的发射数 = 26.2 格/核 × `nsl` × 2。'
        '按 9 run/格 ⇒ **≈471 发/核**（delC 是 52.4 发/核，约 9 倍）；若 `nsl` 实为 3/格 ⇒ ≈157 发/核。'
        '⚠️ **本机没有 `DataCopyPad` 计数器 ⇒ 这个数 [UNVERIFIED]**，只作量级参考。',"""),
    ("""    var='`op_kernel/radius.cpp` **L5095–5100**：基线 L5095(x)/L5096(y)/`if (DD==3)` L5098(z) 三行 '
        '`DataCopyPad` 被删；`u.ppj` 的 DMA（L5101）与 `wr` 记账（L5102）原样保留。',""",
     """    var='`op_kernel/radius.cpp` **L5095–5100**：基线 L5095(x)/L5096(y)/`if (DD==3)` L5098(z) 三行 '
        '`DataCopyPad` 被 6 行注释取代；`u.ppj` 的 DMA（包内 L5101）与 `wr` 记账（L5102）**原样保留**'
        '（`wr` 不变 ⇒ `used / real / al64 / nsl / spOK 门` 与基线逐位相同，只有池里的坐标是残值）。',"""),
    ("""    pred='[UNVERIFIED] **−3 … −10 %**（157 发/核；按 delC 的 −1…−4 % 外推约 3 倍）。',""",
     """    pred='[UNVERIFIED] **−3 … −15 %**。删掉的发射数在 157…471 发/核 区间（delC 52.4 发/核，−1…−4 %）'
         '⇒ 若"价 ∝ 发射次数"，本发应是 delC 的 3…9 倍。**区间给得宽是诚实的**：`nsl` 没实测过。',"""),
    ("""    reg='- **Δ ≥ 20 %** ⇒ 点池 DMA 是主成本（每核 157 发 × ~1 000 cycle 才能凑到 20 %）⇒ '
        '要重做点池的落地方式（整格一次、或换平面布局）。\\n'""",
     """    reg='- **Δ ≥ 20 %** ⇒ 点池 DMA 是主成本（要让 157…471 发/核 值 20 % 的 805 cycle，'
        '每发就得 1.7…5.1 cycle，与"每发 DMA 一个固定价"的假设相容）⇒ '
        '要重做点池的落地方式（整格一次、或换平面布局）。\\n'"""),
    ("""        '- **`ΔE / ΔC`** 的比值是本发真正的产品（见 §8）。',""",
     """        '- **`ΔE / ΔC`** 的比值是本发真正的产品（见 §8）：比值 ≈3 ⇒ `nsl = 3`/格；≈9 ⇒ `nsl = 9`/格。'
        '**反推 `nsl` 本身就是一条新事实**（全仓从没测过 c4 的 run 数）。',"""),
]

for old, new in PAIRS:
    n = s.count(old)
    assert n == 1, (n, old[:50])
    s = s.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched all', len(PAIRS))
