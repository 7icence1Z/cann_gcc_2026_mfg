# v386-dotprefix —— `RadiusGridScan` 前 128 点精确前缀（远端 dot 批次的 B 臂）

**未发。真机未编译、未测时 —— 本文件一切时间/收益判断均为 `[UNVERIFIED]` 预期值。**

## 血统与指纹

| 项 | 值 |
|---|---|
| 血统 | `ops/radius/v373-ntab`（第 161 炮基线） |
| 基线 kernel md5 | `7CB9B829557423C8F0D011D845853ACA`（98056 B） |
| 本包 kernel md5 | `B1099DEFFDC507E8F5955A691606811D`（98178 B，**+122 B**） |
| 本包 kernel sha256 | `1bf4b45abf9fdcd39828eb2990caee008302ea63575d4d2baab7872eb01785c9` |
| 来源 | 分支 `dot/radius-device-batch-20261120`（提交 `1a3e30e5`），目录 `handoff/gpt/radius-device-batch-20261120/` |
| 上游文档 | `01-prefix-notes.md`（论证）/ `patches/01-dense-exact-prefix.diff`（唯一补丁） |
| sid | **未发** |

sha256 与上游 `evidence/prepared-sha256.txt` 的 `B-dense-prefix` 行**逐字相符**（复核办法：该目录
`prepare_variants.py` 复制基线 + `git apply` 两个补丁后对 `op_kernel/radius.cpp` 取 sha256；
本机 `core.autocrlf=true` 会让 `git apply` 写出 CRLF，需先规整为 LF 才对齐）。

## 唯一变量（一处）

`RadiusGridScan` 在走普通全宽 tile 之前，先用**原有的 FP32 `d²` 管线**精算前 **128** 个真实 lane；
仅在 `!seg && 64 ≤ K ≤ 128 && 1 ≤ K − qct ≤ 64 && nvu ≥ 512` 时尝试，且只有「裁剪后的有序选择本身就
够填满本查询」才提交前缀。`raw == need` 且开了自剔除时，还需在选中索引表里扫一次自身；否则
`raw ≥ need+1` 已证明剔除一个不影响可行性。前缀失败 ⇒ **不写 GM、不动 `qct/qfl/remain`**，按原全宽
算术重放覆盖 scratch；两条路都用原来的有序循环 + 两道归属守卫。无新增 AscendC 调用、无新 UB 缓冲、
无近似筛选、无形状假设。

## 为什么不是已封方向

已封的是：造表（4 次 RE）、写端攒批（169–172 全负并动摇写端理论）、`NB` 一刀切、体积/镜像（0.005 µs/KB）、
编译实例数（第 173 炮）、dtype-key 合并（第 173 炮）。本条打的是**扫描宽度调度**——「大部分查询的
命中集中在前 128 点、却仍按 2048 lane 全宽算完」这件事，至今没有被单变量打过。

## 预期增益与判据（`[UNVERIFIED]`）

- 可赢的格只有 **c3**（`K ≥ 64`，我们最好的一格 1.84×，`tbest` 50.449）与 c4（若其 `K ≥ 64` 成立）。
  其余用例 `K < 64` 或不满足 `nvu ≥ 512` ⇒ 严格 no-op。
- **破平衡点**：2048 lane 时 `p > 128/2048 = 6.25%`，512 lane 时 `p > 25%`
  （`p` = 前 128 点就能填满的查询-块占比）。该算式**忽略固定事件与标量工**，是乐观上界。
- 发炮门禁不变：**预期均分增益 > +0.5**（等价于把某一格拉低 ≥20%）。若 `p` 低于平衡点、或命中率
  高但固定事件吃光收益 ⇒ **停车，不发**。

## 门禁现状（本机，2026-11-20 21:3x）

- `python -B build\_suite_vec.py v386-dotprefix` ⇒ **29/29 PASS**（crc32 定种，逐字节可复现；同批
  `v373-ntab` 也 29/29）。
- `handoff/ours/04_sandbox/suite.py --kernel …` ⇒ **29/29 PASS**。
- 以上只证**语义**（向量臂 == 逐查询标量链）。**不证明**真机编译、异步时序、OUTBIN 正确、性能。

## 真机验收（未做，0 额度优先）

1. devlab `bisheng` 编译 + install `rc=0`，**双 dtype 派发**；
2. **OUTBIN 与 `v373-ntab` 逐字节对拍**（本项目已出现两发「双门全绿仍判 WA」，形状改动必须补这一步）；
3. 同锁交错计时，正对照 = 稠密前 128 点（`p` 高）、负对照 = 稀疏（该回退）；
4. 只有 1–3 全过且均分预期 > +0.5 才发。

## 停止条件

低命中率导致额外向量链；或高命中率仍无净收益；或 OUTBIN 出现任何一处不等（含填充精度尾）。
