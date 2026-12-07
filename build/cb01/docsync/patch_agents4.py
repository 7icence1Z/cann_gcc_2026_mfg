import io, os, sys

P = 'AGENTS.md'
t = io.open(P, encoding='utf-8', newline='').read()
b0 = os.path.getsize(P)
print('before: %d B, lines %d' % (b0, t.count('\n')))
edits = []

def rep(old, new, tag):
    global t
    n = t.count(old)
    if n != 1:
        print('FAIL %s count=%d' % (tag, n)); sys.exit(1)
    edits.append((tag, len(new.encode('utf-8')) - len(old.encode('utf-8'))))
    t = t.replace(old, new, 1)

# (1) §0.6 过期额度数字
rep("- **50 发/天，北京 00:00 重置**；11-23 已用 **约 38 发**（平台 20:16 自报 `used=29`，其后又发 9）⇒ 剩约 **12**。\n"
    "  **平台侧权威计数**：`submit` 的 429 回执里带 `used` / `remaining` / `reset_at`，别自己数台账。\n",
    "- **50 发/天，北京 00:00 重置**。**平台侧权威计数**：`submit` 的 429 回执里带 `used` / `remaining` / `reset_at`，别自己数台账。\n",
    'C1-quota')

# (2) Arange 段再压一行
rep("""   **🔴 补第 5 条：`Arange` 不是第五条逃路。** 官方 `Arange`（`07_0856`，高阶API／索引计算）确实支持 `int32_t`、
   `dst` 只要 `count*sizeof(T)`、无 32 B 对齐或长度上限约束；但同页「实现原理」自述**「使用 SetValue 实现等差数列扩充，
   扩充长度最大为 8」「再用 `Adds` 进行扩充，最大循环 7 次扩充至 64」** ⇒ 它内部就是"8 个 `SetValue` 种子 + 倍长 `Adds`"，
   即 `v365`/`v640` 的 int32 RE 现场 ⇒ **同一条路、风险更高、无收益证据**（实测价值见 `FACTS.md` §22.5/§22.9）。
""",
    """   **🔴 补第 5 条：`Arange` 不是第五条逃路。** 官方 `Arange`（`07_0856`）支持 `int32_t`、`dst` 只要 `count*sizeof(T)`、无对齐/长度约束；
   但同页「实现原理」自述**「使用 SetValue 实现等差数列扩充，扩充长度最大为 8」「再用 `Adds` 进行扩充，最大循环 7 次扩充至 64」**
   ⇒ 它内部就是"8 个 `SetValue` 种子 + 倍长 `Adds`"（`v365`/`v640` 的 int32 RE 现场）⇒ **同一条路、风险更高、无收益证据**。
""",
    'C2-arange')

# (3) §0.2 新加的"绝对值"告诫压成两行
rep("""**⚠️ 这张表只能用来看"量级"，不许把"每 1% ⇒ 均分"当常数外推**：`score` 是 `ln` 压缩的，同一个"1%"在
不同比值上的**绝对价值完全不同** —— c2 从 1.60× 修到 1.24× 值 **+2.4 均分**（46.3 → 65.4），而 1.24× 修到 1.10× 只值 **+1.0**。
⇒ **报账一律用"两端都算一遍分"的差**，不要用中间某一档的斜率乘跨度。
""",
    """**⚠️ 这张表只能看量级，不许把"每 1% ⇒ 均分"当常数外推**：`score` 是 `ln` 压缩 ⇒ c2 从 1.60× 修到 1.24× 值 **+2.4 均分**（46.3 → 65.4），
再修到 1.10× 只值 **+1.0** ⇒ **报账一律用"两端各算一遍分再相减"**，别拿某一档斜率乘跨度。
""",
    'C3-item9')

# (4) §0.0 DECOMP_1124 段：压两行 + 补判题机上的校正
rep("""- **cells 臂成本分解**（千域云实测，40 reps，[`2_roxy/qianyucloud/DECOMP_1124.md`](2_roxy/qianyucloud/DECOMP_1124.md)，探针 `v742-probe-build` / `v743-probe-nostore`）：
  判题密度下 **建候选 26% / 精确复核 18% / 标量写回 56%**（≈**128 次标量 GM 存/查询**，≈24 cycle/次。
  稠密 = 64 命中×2；稀疏 = 20 命中×2 + 54 个尾槽 `-1`×2）⇒ **唯一值得动的是写回**：尾槽回填 → 整段向量预填 + `DataCopyPad`。
""",
    """- **cells 臂成本分解**（千域云 910B2，40 reps，[`DECOMP_1124.md`](2_roxy/qianyucloud/DECOMP_1124.md)，探针 `v742/v743`）：建候选 26% / 精确复核 18% / 标量写回 56%
  （≈128 次标量 GM 存/查询 ≈24 cycle/次）。**⚠️ 这是千域云价**：判题机上逐命中 2 次标量存只值 **39.3 cycle/查询 = c4 的 2.9%**（`FACTS.md` §23 ④）⇒ 写回不是判题机瓶颈。
""",
    'C4-decomp')

# (5) §0.0 仪器换代段：压三行 + blockDim 限定
rep("""- **仪器换代**：devlab 已关（`HTTP 418` WAF + 用户停机）。新主测量台 = **千域云 910B2**
  （SSH、48 AIV、CANN 9.0.0、¥3.58/h、**数据不持久**）：手册 [`2_roxy/qianyucloud/QIANYU.md`](2_roxy/qianyucloud/QIANYU.md)，
  连接/自检/从零重建 4 条命令 + `2_roxy/qianyucloud/{np,setup}.py`、`step2_install.sh`、`m.sh`/`f.sh`（A/B 模板）、`oracle_x.py`
  （**`build/` 整棵树在 `.gitignore` 里，所以正式副本只认 `2_roxy/qianyucloud/`**）。
  ⚠️ **它不是判题机拓扑**（判题机 `blockDim = 40`，910B3 类）⇒ 格数这类核数敏感旋钮**不可照搬**。
""",
    """- **仪器换代**：devlab 已关，新主测量台 = **千域云 910B2**（48 AIV、CANN 9.0.0、数据不持久）：手册
  [`2_roxy/qianyucloud/QIANYU.md`](2_roxy/qianyucloud/QIANYU.md)（`build/` 在 `.gitignore` ⇒ 正式副本只认 `2_roxy/qianyucloud/`）。
  ⚠️ **它不是判题机拓扑**（判题机 ms 三格 `blockDim=40`、µs 四格 20，§4(b)）⇒ 核数敏感旋钮**不可照搬**。
""",
    'C5-instr')

# (6) §9 ⑳ 新增行压缩
rep("""   ⚠️ **`bn=40` 通过也不等于机制被验证**：`v1231-idrow` 七门全绿（含 `bn=40` 8/8），但它的新向量写在本机 37 条用例里**只真跑 2 条**（`build/cb01/rowvec/NOTES.md` L20）⇒ 必须报"新代码实际执行了几次"的插桩计数。
""",
    """   ⚠️ **`bn=40` 通过 ≠ 机制被验证**：`v1231-idrow` 七门全绿（含 `bn=40` 8/8），但新向量写在本机 37 条用例里**只真跑 2 条**（`build/cb01/rowvec/NOTES.md` L20）⇒ 必须报插桩执行计数。
""",
    'C6-a8')

# (7) §0.1 表 prep 行缩短
rep("| ＋ 造表 / 点 DMA / 解交错（prep） | **+1.597**（`v624` 口径）/ **1.381**（`v940`：`pfl=0` 跳掉 3×`Duplicate`） | `v624-setfloor` = 6.687；`FACTS.md` §22.9 |",
    "| ＋ 造表 / 点 DMA / 解交错（prep） | **+1.597**（`v624` 口径）/ **1.381**（`v940`，`pfl=0`） | `v624-setfloor` = 6.687；`FACTS.md` §22.9 |",
    'C7-prep')

# (8) §0.5 第 3 条压缩
rep("（关的是「换原语」，不是「减数量」：一道 ≈**1.04 cycle**，`v836` 加 2 904 道 ⇒ c4 +0.36%；旧账「1 098 道 = c5 的 40~52%」把 177~228 cycle 的**依赖链 op 价**误记成屏障价 ⇒ 作废，`FACTS.md` §24 律 1）",
    "（关的是「换原语」不是「减数量」：一道 ≈**1.04 cycle**，`v836` 加 2 904 道 ⇒ c4 +0.36%；旧账「1 098 道 = c5 的 40~52%」把依赖链 op 价（177~228 cycle）误记成屏障价 ⇒ 作废，`FACTS.md` §24 律 1）",
    'C8-a2')

# (9) §0.4 收尾一句压缩
rep("⇒ **c2/c8 都是 `seg`，但两臂都仍进 `RadiusGridScan`**（c2 经 L1792、c8 经 L1857）；对它们零覆盖的是 cells 臂。",
    "⇒ **c2/c8 都是 `seg`，但两臂都仍进 `RadiusGridScan`**（c2 经 L1792、c8 经 L1857）；零覆盖它们的是 cells 臂。",
    'C9-a4')

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)

b1 = os.path.getsize(P)
print('after : %d B, lines %d, headroom vs 65536 = %d, vs 65143 = %d' % (b1, t.count('\n'), 65536 - b1, 65143 - b1))
for tag, d in edits:
    print('  %-11s %+6d B' % (tag, d))
print('NET vs 63820 = %+d B' % (b1 - 63820))
