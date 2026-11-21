# v515-f2head —— F2 归并：把「每槽 3 次 UB 标量读」砍成 1 次

血统：`v511-f2cast`（现任纪录包，官方均分 **24.867**，内核 md5 `578A5F72D1078AB46483E2DB7076E1DA`，140 591 B）。
本包只改 `op_kernel/radius.cpp` 里 `RadiusBucketScan` 的 **3 路归并内循环**一处。

## 1. 唯一变量

```cpp
// 改前（v511）：每推进一槽，三路表头各读一次 UB
const float f0 = v0 ? jid.GetValue((uint32_t)(s0 + ln0)) : GRID_FAR;
const float f1 = v1 ? jid.GetValue((uint32_t)(s1 + ln1)) : GRID_FAR;
const float f2 = v2 ? jid.GetValue((uint32_t)(s2 + ln2)) : GRID_FAR;
// 改后（v515）：三路表头各缓存一份，只有被选中那一路推进时才重读
float cf0 = (ln0 < l0) ? jid.GetValue(...) : GRID_FAR;  // 循环外初始化一次
...
const float f0 = cf0; const float f1 = cf1; const float f2 = cf2;
if (pick == 0) { ln0 = RadiusF2Next(...); cf0 = (ln0 < l0) ? jid.GetValue(...) : GRID_FAR; }
```

**为什么是逐槽等价的**：`f_p` 是游标 `ln_p` 的纯函数（`ln_p < l_p` 时取 `jid[s_p+ln_p]`，否则 `GRID_FAR`）。
每轮只有 `pick` 那一路的游标变化，另两路的值按定义不变 ⇒ 缓存与重读**逐位相同**。不涉算法、不涉累加次序、不涉 UB 布局。

## 2. 为什么打的是 c4

本地探针 `build/_probe_wburst.py`（2026-11-22 00:4x，shim 真跑 + 注入）已经把**臂选择**钉死（判题机给不出这个信息）：

| 档（重建形状，每核口径） | 臂 |
|---|---|
| c4 档 `n=1024/2048 · d=2 · k=64 · f32` | **`RadiusBucketScan` = F2**（F2=1，不下沉） |
| c6 档 `n=2048 · d=2 · k=32 · f32` | F2=0 → 稠密臂 |
| c3 档 `n=2048 · d=3 · k=64 · f16` | 稠密臂（fp16 分支本来无 F2） |

F2 拿到 c4 之后的结构（探针实测）：`ns=64` 个桶、`nblk=1`、`nqmax = F2_WSLOT/kk = 32`、
`nslot=2048` 恰好等于 `F2_WSLOT` ⇒ **写端攒批本来就是开的**（不是 v514 那种「关着」的状态）。
⇒ c4 的 **3892 cyc/查询**（1332.9 µs ÷ 650 查询/核 × 1.9 GHz）里没有「GM 标量写」这一项，
剩下的主项就是本包动的这个**逐槽归并**：`kk=64` 槽 ×（3 次 UB 读 + 1 次掩码推进 + 2 次 UB 写）。
把 3 次读压成 1 次，是这条链上唯一「不改算法、不动顺序」的可砍项。

## 3. 为什么不是已封方向

`build/research/c45/DESIGN.md` §1 封的是「按字节/按代数化简 c4/c5 的候选计算」；`build/devlab/notes/WRITEEND_CLOSED.md`
封的是「写端攒批在稠密臂上的收益」。本包两者都不碰：**纯标量游标状态复用**，写端与候选计算一字未改。

## 4. 预期与判据

- 每槽省 2 次 UB 标量读。按 UB `GetValue` ≈ 7 cyc 估，每查询省 ≈ 64×2×7 ≈ 900 cyc ⇒
  **c4 1332.9 → 950~1100 µs（−17%~−29%）**，衍生分 13.71 → 14.9~15.8，**均分 +0.15~+0.26**。
- 其它格预期 **精确 no-op**（F2 只吃 c4 这一档）。
- 判据：**c4 < 1250 µs 即算这条线成立**，可继续沿「归并内循环」往下砍；
  若 c4 ≥ 1290（−3% 以内），说明 UB 标量读不是主项 ⇒ 归并线关闭，别再往这儿投炮。

## 5. 本地验收（都已跑）

- `python -X utf8 -B build\_suite_vec.py v515-f2head` ⇒ **RESULT: PASS（0/29 不一致）**。
- `python -X utf8 -B build\_probe_wburst.py v515-f2head` ⇒ c4 档 / smallm 档 / c6 档 / c3 档 **A==B 全 True**
  （A 列 = 标量路径，B 列 = 向量臂，同用例同 `RadiusCoreArgs` 逐字节对拍）。
  这条比 `_suite_vec` 更针对：它真的走进 F2 的归并（`m=650 · k=64 · ns=64`），并以数据驱动。

## 6. 上机

- 内核 md5：见 `build/shotlog.tsv` 本行。
- 本包 sid：**未发**（发射后回填 §7）。
