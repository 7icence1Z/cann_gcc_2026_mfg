# -*- coding: utf-8 -*-
"""追加 §21：v2402-c5cells 弃包 + c5 入臂由 m 决定这一结构事实。"""
import io, hashlib

P = r'build\OVERNIGHT_1204_STATUS.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t
print('BEFORE bytes=%d lines=%d md5=%s' % (len(t.encode('utf-8')), t.count('\n') + 1,
                                          hashlib.md5(t.encode('utf-8')).hexdigest()))

SEC = u"""

---

## §21 ★★★ `v2402-c5cells` 弃包；以及一条新结构事实：**c5 的入臂由 `m` 决定**（`c5gate` 交付，2026-12-04 11:4x）

### 21.1 三条独立硬伤（读数全文 `build/c5gate_readout.md`，仪器 `build/c5gate_probe.py` 46 个 `__atomic_fetch_add`）

**（D1）语义错，到行**：`RadiusCellExact4` L2233 把 `first + qs4[k]` 当 `ExactFast` 的 `first` 传下去，
而 `ExactFast` 只用 `first` 索引 `u.rows`（L1941），**`u.ys` 是 0 基读**（L1956、L2008）；
`u.ys` 由 `RadiusCellGroup` 从 0 填（L2246）。
⇒ **段 0 正确，段 1~3 拿别的查询的坐标算距离**，命中写进段 k 的行 ⇒ 约 **3/4 的查询丢命中**。
三连 A/B（同 fixture、同 `bn=40`、只改一行）：

| 变体 | 判决 |
|---|---|
| 原样 | **DIFF 1 689 tok**（首个 `q0[s0] got(-1,-1) gold(0,8733)`）|
| `--close`（机制旁路） | **OK** |
| `--fix`（只给 `u.ys` 读加段基址） | **OK** |

同族潜伏第二处：`Exact4` 内部 L2089/2092/2109/2143/2153/2165 **一律 `first+`**，只在 `first==0` 时才与 0 基填法一致
（c5 每格 `nq≈38~128` ⇒ 本次未触发）。修法 ≤12 行，见 readout §6。

**（D2）会崩，与 D1 独立**：`bn ∈ {1,2,5,10,20}` 全部 **`0xC0000005` 访问违例**（5 s 内死、stderr 空）；
`--close` 同 `bn=1` 跑完 40 组 OK；**`--fix` 仍崩**。
可疑首选（**假设，未证**）：L2223–2228 毒尾按 `off4[k]+(cnt4[k]+63)&~63` 写，容量门 L2197 只按 `Σcnt4` 比
⇒ 最多越 `capacity(4096)` ~252 B。⇒ **真机上会表现为 Runtime Error（比 WA 更贵：直接 0 分）**。

**（D3）真数据上仍是空炮**：见 21.2。

### 21.2 ★★★ 新结构事实：**c5 的入臂由 `m` 决定，而 CSR 臂吃满 40 核**

| fixture | cells 臂 | `RadiusCellExact4` 调用 | 谁接走 40 核 |
|---|---|---|---|
| **`m=1515`** | 进入 | **40** | cells 臂 |
| **`m=5100`**（`r=20` 判题密度复测同结果） | **求值 0 次** | **0** | **`RadiusGlobalCSR` 40/40** |

⇒ **若 c5 的真身是 `m≈5.1e3`（`AGENTS §0.3` 标"更可能"），则 c5 从来不走 cells 臂 ⇒ 所有 c5 的 cells 臂工作从根上是空的。**
⇒ 这同时解释了为什么 **`v2414` 的 c5 `−2.6 %` 是 c5 唯一的真实收益**：`RadiusSortCalib` 在 `RadiusGlobalCSR` 内部，而 c5 确实走那条路（`calib` 29/28/31 → **40/40/40**）。

**`m=1515` 档的其余读数**（只有这一档机制才跑）：
- `nq`：min **25** / p50 **37** / p95 **53** / max **57** / mean **37.88**；`used`：min **1368** / p50 **1752** / p95 **2248** / max **2328** / mean **1714.4**；**`u.slab = 2048`**
- `Σnq = 1515 = m` ✓；分段候选 `Σcnt4 = 41 087` vs 整表 `Σused = 59 504` ⇒ 距离对 **0.173×**（这是**计数**，不是时间）
- 闸开 **36/40**：四个子条件违反次数 `DD!=3` **0** ｜ `nq<12` **0** ｜ `used<256` **0** ｜ **`used>u.slab` 4**
  （4 核 `used = 2320/2328/2176/2248 > 2048`，bid 0/5/10/15）⇒ **`§9` ⑳ 的「全部核 ok=1」本就不满足**

### 21.3 为什么 `34/34` 对这个包零覆盖
29 个本机用例（`n ≤ 16 385`、`m ≤ 4 097`）的 **`armWorth` 全部 ≤ −1 080.9**（最差 −63 165）
⇒ **`RadiusQueryCells` 一次没进** ⇒ 包改的那段代码在门禁里**执行 0 次**。`AGENTS §9` ⑳ 的又一次教科书复现。

### 21.4 处置
- **弃包 `v2402-c5cells`**（D1 + D2 + 空炮三条并存；改完还得先证明真数据上 CSR 会吐回 cells 臂）。
- `ops/radius/v2402-c5cells/NOTES.md` 仍是父包副本（md5 `470755D8FEE896FD2C52293C52EF09D2`）⇒ **正好标记"没有任何人签过发炮预登记"**，保持原样，不改不删。
- **c5 剩下的唯一活口 = `v2414` 的 `calib` 修复（已判 −2.6 %）**，已由新载荷 `v2415-armclass` 收编（见 §22）。
- ⚠️ **包号重号**：`v2402-c5cells` 与既存 `v2402-c6stage5` 撞号（两个 v2402）。本包弃用后此冲突自然消解，但**任何未来复用必须改名到 `v2417+`**。

### 21.5 教训（并入 `AGENTS §0.5` 候选）
**「闸开了」不等于「机制跑过」再进一层：`v2402-c5cells` 的闸在 `m=1515` 开了 36/40，在 `m=5100` 开了 0/40 —— 而 `m` 从来没测准过。**
⇒ **凡是入臂依赖 `m` 的包，必须先在两个 `m` 候选上都报「臂进入次数」，否则连"机制是否可达"都不知道。** 这与 §18 的「`m(c4)` 分箱被证伪」是同一类错误的两个面。
"""
t2 = t.rstrip('\n') + '\n' + SEC
assert '\r' not in t2 and '\ufffd' not in t2
assert not [c for c in t2 if ord(c) < 0x20 and c not in '\n\t']
b = t2.encode('utf-8')
io.open(P, 'w', encoding='utf-8', newline='\n').write(t2)
print('AFTER  bytes=%d lines=%d md5=%s' % (len(b), t2.count('\n') + 1, hashlib.md5(b).hexdigest()))
