# -*- coding: utf-8 -*-
"""把 FACTS.md §22（v1031-netdel 判题归因）追加进去，带硬断言。"""
import io, os, hashlib, sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = None
p = os.path.dirname(os.path.abspath(__file__))
while True:
    if os.path.exists(os.path.join(p, 'FACTS.md')):
        ROOT = p
        break
    np_ = os.path.dirname(p)
    if np_ == p:
        raise SystemExit('FACTS.md not found')
    p = np_

FACTS = os.path.join(ROOT, 'FACTS.md')

SEC = u"""
---

## §22 `v1031-netdel` 判题归因：三个机制全死，且推翻我自己两条"定律"（2026-11-25 22:2x）

**判题读数 `[REAL PLATFORM]`**：sid `6b06ed0b85ad43bbe01f6918`，**8/8 Pass、precision 全 1**，
内核 `133 386 B`（净 **−677 B** vs `v940`），host/两个头与 `v940` **逐字节相同**。

| 格 | v940 µs | v1031 µs | Δ µs | Δ % | 衍生分 |
|---|---|---|---|---|---|
| c1 | 8.850 | **10.797** | +1.947 | **+22.00%** | 42.646 → 35.269 |
| c2 | 7.240 | 7.263 | +0.023 | **+0.32%** ← 干净对照 | 46.337 → 46.170 |
| c3 | 69.754 | **191.404** | +121.650 | **+174.40%** | 34.558 → 18.576 |
| c4 | 584.988 | 593.142 | +8.154 | +1.39% | 17.400 → 17.297 |
| c5 | 266.638 | 265.675 | −0.963 | −0.36% | 22.768 → 22.814 |
| c6 | 385.774 | **625.252** | +239.478 | **+62.08%** | 15.013 → 12.736 |
| c7 | 8.983 | **10.957** | +1.974 | **+21.97%** | 42.559 → 35.216 |
| c8 | 7.297 | 7.743 | +0.446 | +6.11% | 47.483 → 44.399 |

**衍生均分 33.595 → 29.060 = −4.536。** 这一发是**净删除**包，却照样挨了 −4.5。

### §22.1 c2 是唯一干净对照，它把责任范围锁死在 `RadiusGridScan` 内

c2（fp32 `seg`）在 `v940` L1774 走 **`RadiusRunSegVecF32`**，**根本不进 `RadiusGridScan`** ⇒
TAB / S2 / S3 三个机制在 c2 上一次都不执行。它的 Δ = **+0.32%**（在 c2 的 ±5.4% 配对噪声内）。
⇒ **凡进 `RadiusGridScan` 的格子全部受损、不进的那格毫发无损。责任 100% 在该函数内的三处改动。**

### §22.2 S3（单块时就地取 y）被定价：**≈0.45~0.52 µs / 查询**，GM 标量读 ≈ **280 cycle/次**

c1 与 c7 是**同 shape 只差 dtype**（D=3、单批、`m=75`、`K=32`、`n=448`、`blockDim=20`、`nb=1`），
两格读数 **+1.947 / +1.974 µs（+22.00% / +21.97%）** —— 这种一致性不可能是噪声。
`nb1 = (n <= NB)` 在 `n=448, NB=2048` 下为**真**，三格 c1/c7/c8 是**全部** `nb1` 为真的判题格。

- c1：75 查询 / 20 核 = **3.75 查询/核** ⇒ 1.947 / 3.75 = **0.519 µs/查询**
- c8：`m=20`、`blockDim=20` ⇒ **1 查询/核** ⇒ 0.446 / 1 = **0.446 µs/查询**
  ⇒ 两种工作量的解一致：**S3 的价格 ≈ 0.45~0.52 µs/查询**。

S3 做的事 = 把「chunk 头 3 次 UB 存 + 本行 3 次 UB 取（8.5 cycle/次）」换成「查询循环里**就地读 3 个 GM 标量**」
⇒ 净增 ≈ 3 次 GM 标量读 − 6 次 UB 访问 ≈ 0.5 µs/查询 ≈ **900 cycle** ⇒
**每次 GM 标量读 ≈ 280 cycle，是 `mk-e1` 假设的 60 cycle 的 4.7 倍。**

**⚠️ 这是「代理变量定价错 5 倍」错误类的第三次**（前两次见 §21.5）：
`revive-ledger` §6-S1 把 5 条向量指令价成 1 条（5× 高估收益）、`revive-algo` P-C 把 `nOwn−1` 放大成全局（5× 高估收益）、
**这次是把 GM 标量读价成 60 而不是 280 cycle（4.7× 高估收益）**。三次都是 5 倍量级。
⇒ **新增铁律：任何"把值从 UB 挪到 GM 读"或反之的改动，单次必须按 ≥280 cycle 计；且次数必须按「每查询 × 每核」而不是「每核」算。**
（`v940` 现有的 y 预填写法本来就是对的 —— S3 是在推翻一个已经正确的设计。）

### §22.3 S2 被定价：**≈180~270 cycle / (查询, 块) 对**，净负

c3 与 c6 的 `nb1` 为假（`n` 远超 `NB`）⇒ S3 不执行 ⇒ 它们的损伤只能来自 **S2 与 TAB**。
按每核对数折算：c3 ≈ **180~270 cycle/对**、c6 同量级 —— 与「扫 10~19 个掩码字 × (8.5 cycle `GetValue` + 7 条 SWAR ALU) ≈ 150~285 cycle」逐项吻合。
而它省下的是 `GatherMask` 的 `(nvu − (w+1)·32)` lane × `1.19 cycle/lane`：c1 上只省 **≈152 cycle** < 扫掩码的 **≈200 cycle** ⇒ **净正成本**。
⇒ **S2 的省法方向错了**：`GatherMask` 按 lane 计价（§17.1，1.19 cycle/lane），而**读掩码字是标量 UB 访问**，
把省 lane 的钱花在读字上，两边单价倒挂。

### §22.4 🔴 推翻 §19.2：**「净删除」不是免罚条件，真正的约束是「每查询串行工作量」**

`FACTS.md` §19.2 的结论是「net-added kernel text ≈ +0.85 µs 惰性费；net-delete ≈ 0 ⇒ 把 <0.85 µs 的省法打包进净删除包就能兑现」。
`v1031` 是**净 −677 B**，按该定律应免罚，实测 **−4.536**。⇒ **定律的适用范围被证伪：**

| 说法 | 状态 |
|---|---|
| 「净删除 ⇒ 不交惰性费」 | **仍成立**（本包没有额外挨罚） |
| 「净删除 ⇒ 里面的省法能兑现」 | **🔴 作废** —— 免罚只保证不加税，**不保证净收益** |
| 真正的约束 | **每查询 / 每（查询,块）串行工作量**。本包三处改动两处加了它、一处（TAB）没兑现货 |

⇒ 正确表述（替换 §19.2 的操作口径）：
**先数「每查询」和「每（查询,块）」的净增标量/串行操作数，乘单价（GM 标量读 280、UB 标量访问 8.5、掩码字扫描 15），
再谈字节数。字节数只在两边都持平时才有解释力。**

### §22.5 🔴 推翻 §19.3：**造表倍长的 −0.51 µs 是「费用校正」造出的假象，真实值 ≈0~−0.32**

§19.3 用 `v648→v719` 的 `+0.317` 减去「+2 161 B 的惰性费 0.830」得到 `−0.513`，并宣称「已在判题机证明、只欠兑现」。
`v1031` 是第一个**净删除**的 TAB 载体，本应兑现那 −0.51：但 c1 上 TAB+S2+S3 合计 +1.947，
而 S3 单独就值 +1.95、S2 ≈ +0.32 ⇒ **TAB ≈ 0 或最多 −0.32**。

根因：**惰性费不按字节正比。** `v1011` 的 +0.830 来自它**每个块插入了一次标量判断**（per-block scalar），
不是来自那 +861 B；`v719` 的 +2 161 B 是纯造表代码、**没往串行轮里插标量** ⇒ 它的费本来就 ≈0。
⇒ 正确的 v719 账单：`TAB = v719 的 +0.317 变化 − 真实费 0 = +0.317`（**变慢**？不 —— 见下面这句）
**⚠️ 更准确地说：`v648→v719` 的 +0.317 是「TAB 变慢还是变快」无法分离的读数**，
因为同一发里还有别的差异；**唯一可用的证据是 `v1031` 这一发：TAB ≈ 0。**
⇒ **`FACTS.md` §19.3 的 `−0.51 µs` 与「1.1 µs 造表是硬地板/软地板」两种说法一并作废：造表倍长的价值 ≈ 0，不必再为它花额度。**

### §22.6 `revive-instr` 第一梯队 3 项**全死**（0/3）

| 项 | 声称 | 判决 | 依据 |
|---|---|---|---|
| S1 | `vi ≡ qi` ⇒ 用 `Duplicate` 替掉 `cntq` 标量写，−0.55 µs | 已死（形式错，写高 32 位；`Duplicate<int64_t>` 零先例） | `v1031` 未含 S1 |
| S2 | `GatherMask` 截断到"够用的前缀"，−0.40 µs | **判题实测 −**（≈180~270 cycle/对，净正成本） | 本 §22.3 |
| S3 | `nb==1` ⇒ chunk 头 y 预填是死码，−0.25 µs | **判题实测 −**（0.45~0.52 µs/查询） | 本 §22.2 |

⇒ `revive-instr` 的 68 793 B 报告**没有一个可执行项活着**。它的两个 meta 结论仍有效
（§2.4「单项低于惰性费 ⇒ 必须打包」、以及两条旧账的否证：删光每查询标量 = 0.075 µs、`NRC_GM_PLANE` 死区 1924 B）。

### §22.7 本发同时证伪的一条方法论

「**机制在判题机上被证明过（v719 的 `Adds<int32_t>` 8/8 Pass）⇒ 该机制可信**」——`Adds<int32_t>` 这次**没有 RE**（8/8 Pass 再次复现），
但**它省下的时间兑现不了**。⇒ **API 可用性 ≠ 性能可用性。** 8/8 Pass 只排除 RE/WA，对 Δµs 零预测力（与 `v982` 的结论同源，见 §20）。

### §22.8 台账

- sid **`6b06ed0b85ad43bbe01f6918`**，2026-11-25 22:1x 发，8/8 Pass，**−4.536 均分**。
- 包保留在 `ops/radius/v1031-netdel/`（**不再提交**）；`v1033-echx/NOTES.md` 里登记的 §6-S1 5× 错误仍然待维护者回填。
- **`v1031` 之后，`v998-vecout` 的 +1.1~1.2 必须重新审视**：它也是"每查询换掉逐命中标量链"，
  若它的收益也建立在 60 cycle/GM 标量读的旧单价上，需要按 280 cycle 重算。
"""


def main():
    with io.open(FACTS, 'r', encoding='utf-8', newline='') as fh:
        orig = fh.read()
    assert '\r' not in orig, 'CR in FACTS.md before append'
    assert '\x0b' not in orig and '\x08' not in orig, 'ctrl in FACTS.md before append'
    for tag in ['## §17', '## §18', '## §19', '## §20', '## §21']:
        assert orig.count(tag) == 1, 'expected exactly 1 x %r, got %d' % (tag, orig.count(tag))
    assert '## §22' not in orig, '§22 already present'
    n0, b0 = orig.count('\n'), len(orig.encode('utf-8'))

    new = orig.rstrip('\n') + '\n' + SEC
    assert new.startswith(orig[:2000]), 'prefix changed'
    assert '\r' not in new and '\x0b' not in new and '\x08' not in new
    heads = [ln for ln in new.split('\n') if ln.startswith('## ')]
    for tag in ['## §17', '## §18', '## §19', '## §20', '## §21', '## §22']:
        got = sum(1 for h in heads if h.startswith(tag))
        assert got == 1, 'expected exactly 1 line-start %r after, got %d' % (tag, got)
    h0 = [ln for ln in orig.split('\n') if ln.startswith('## ')]
    assert sum(1 for h in h0 if h.startswith('## §22')) == 0, '§22 heading already there'
    for key in [u'6b06ed0b85ad43bbe01f6918', u'+174.40%', u'+62.08%', u'0.519 µs',
                u'280 cycle', u'§19.2', u'§19.3', u'0/3']:
        assert key in new, 'missing key %r' % key

    with io.open(FACTS, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(new)
    n1, b1 = new.count('\n'), len(new.encode('utf-8'))
    print('bytes %d -> %d (%+d), lines %d -> %d (+%d)'
          % (b0, b1, b1 - b0, n0, n1, n1 - n0))
    print('md5', hashlib.md5(new.encode('utf-8')).hexdigest().upper())


main()
