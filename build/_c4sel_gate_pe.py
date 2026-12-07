# -*- coding: utf-8 -*-
"""ARM_GATE_1204.md 追加 §7.2：v2409-pE（阶段 5 查询遍数探针）。"""
import io

P = 'build/ARM_GATE_1204.md'
s = io.open(P, encoding='utf-8', newline='').read()

anchor = '5. ⚠️ **本机 `lane` 差 ≠ cycle 差**：pA 的 `lane` 掉 17.1 %，模型账只有 1.16 %（差 15 倍）⇒ 两套账不可混用。\n'
assert s.count(anchor) == 1, s.count(anchor)

SEC = anchor + '''
### §7.2 `v2409-pE`：阶段 5 的**查询遍数**探针（PASS 型仪器，与 pA–pD 的用法相反）

序言线已关闭（§7.1 第 2 条）⇒ 靶心移到阶段 5/6。`v2409-pE` 把 `RadiusGlobalCSR` 阶段 5 spOK 臂里的
**查询循环整层跑两遍**（第二遍结果丢弃 —— 幂等写 ⇒ 输出逐字节相同），闸与 pA–pD 同一条
（`DD==2 ∧ !FP16 ∧ a.n >= 12288`）。**不新增 UB、不动 `u.ppz`**（不需要中转缓冲，只需一个循环）。

| 项 | 值 |
|---|---|
| kernel md5 / 字节 | `28801a2f09aa0dff6a0c35ae5b3d9a6d` / 342 788 B（其余三文件与基线**逐字节相同**；包合计 370 581 B） |
| 本地 golden | **34/34 PASS**（`build/v2202_suite/run_suite.py`，含闸开的 `csr-c4-d2k64-f32` n=16385 与 `csr-c4-n24k` n=24576） |
| 复跑自证 | c4 `lane` **44 285 140** vs 基线 28 919 700 ⇒ **+53.1 %**（+15.37 M = "一遍查询机身"） |
| 逃逸侧零副作用 | c6 `lane` **15 156 912 逐字不变**、`poolg=2` 不变；c4 `poolg=1047` 不变（池只排一遍） |
| 量级参照 | 若判题机 lane 与时间同比例 ⇒ `Δ ≈ 384 136 lane/核 × 1.057 ≈ 406 000 cycle ≈ **+225 µs**` ⇒ c4 ≈ 647 |

判据（预登记在该包 `NOTES.md` §4，发炮前已写死）：`Δ/T5 ≥ 0.8` ⇒ **纯吞吐**（唯一杠杆 = 减 (格,查询) 对数）；
`0.3–0.8` ⇒ 部分重叠（上界 `1/(1−Δ/T5)`）；`≤ 0.3` ⇒ **流水本来就没填满** ⇒ `query-tile`/`interleave` 族重新开张；
`Δ < 0.05 µs` ⇒ 按 `§19` 报"分辨率不足"，**不许**报"零"。

**这条读数为什么比 pA–pD 值钱（分母换了）**：c4 的 422 µs 除以"每核查询数"是 19 100–59 700 cycle/查询，
但阶段 5 的真实工作单位是 **(格, 查询) 对**（格循环在外 L4928、查询循环在内 L5106，`poolg=1047`/40 = 26.2 格/核）
⇒ 每核 **335–1 047 对** ⇒ 每对 **729–2 280 cycle**，而每对的实际向量算术只有 `39/512 × 0.156 ≈ 0.012 cycle`
⇒ **过路费是算术的 6 万倍**。复跑一遍 = 把配对数加倍、其它一切不变 ⇒ 直接测出"配对数是不是成本单位"。
'''
s = s.replace(anchor, SEC)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
b = io.open(P, 'rb').read()
assert b'\r\n' not in b and not b.startswith(b'\xef\xbb\xbf')
bad = [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
assert not bad
print('ARM_GATE', len(b), 'B')
