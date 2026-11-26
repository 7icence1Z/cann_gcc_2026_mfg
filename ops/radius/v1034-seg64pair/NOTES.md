# v1034-seg64pair —— `segGate` 支标量回读按 64 位配对【**已退役：覆盖面被自己的变异测试否掉**】

- **sid：未发**（本 agent 无发炮权）
- **血统**：整目录复制 `ops/radius/v940-c2vec/`。内核 md5 `3FDCDA816CE866E4E122719D2524F237` → `F7E558A7D1B038724C3E12757174030C`（+3 697 B，>90% 注释）
- **门禁**：`_suite_vec` **29/29 PASS**、`build/v1032_pc.py v1034-seg64pair 40`（判题拓扑 bn=40）**8/8 PASS**、CRLF 0
- **状态**：**不发炮，不推荐**。理由在 §3，是本包自己的探针给出的否定结论。

## 1. 它改了什么（供复现）

基线 `radius.cpp` L1314–1348 的 `segGate` 分段支里，两处 **32 位**标量 V→S 回读改为 **64 位配对**：

1. **段零判**：`mkw.GetValue(s)` 逐段读 32 位掩码字 → 每偶数段读一次 `mkw64.GetValue(s>>1)`（`uint64` 视图覆盖两个 32-lane 段），奇数段复用高 32 位。
2. **逐命中取出**：`sel.GetValue(r)` 逐条读 → `sel.ReinterpretCast<int64_t>()` 一次读两个命中下标，`& 0xFFFFFFFF` / `>> 32` 拆包，`cntq + 1 < kk` 在**消耗这一对之前**判定，余槽不足 2 个就退回同一 `r` 起的单条尾循环（一个命中不丢）。

形态逐字抄自**同函数 `!segGate` 支 L1282–1312**（v775 真机 8/8 验过的同一形态，只是从 `sel` 搬到掩码字）。
动机：UB 标量访问单价 ≈8.5 cycle、掩码字扫描 ≈15 cycle（AGENTS §0.7 第 5 条）⇒ 回读次数减半应当直接减价。

## 2. 为什么它不是已闭方向

`v775` 的配对只做在 `!segGate` 支（c1/c2/c7/c8 走的那条），`segGate` 支（L1314–1348）**从未被配对化**；
`v653-bitscan` 只在 ms 三格扫掩码位、`v658-mk64` 只改「int64 掩码读」，都不是这条。

## 3. 🔴 为什么退役 —— 覆盖面实测（这才是本包的价值）

用 `build/spr-ms/_mutprobe.py`（变异锚点 = `auto selp = sel.ReinterpretCast<int64_t>();` → 追加 `nh = 0;`，
即清空整条命中取出），bn=40 下跑「真核 B 列 vs 变异 B 列」：

```
c4like-m6000-k64   perCore*k=9600  门=ON   执行:no
c5like-m5100-k64   perCore*k=8192  门=ON   执行:no
c6like-m7000-k32   perCore*k=5600  门=ON   执行:YES
c6like-m7000-k16   perCore*k=2800  门=off  执行:no
c3like-m1500-k64   perCore*k=2432  门=off  执行:no
c3like-m1500-k128  perCore*k=4864  门=ON   执行:YES
```

- **`segGate` 门 ON 且仍然不执行** ⇒ 说明 c4/c5 在到达 `RadiusGridScan` **之前**就被 `RadiusRunRange` L1815 的
  `armWorth` 判据接去 **`RadiusQueryCells`（cells 臂）**了。代入仓库自己的判据
  `n(ρ − 6/cells) > F + n·cells/m`（ρ=0.156、cells=128、F=1400）：
  c4（n=20000, m=6000）⇒ `2182 − 1400 − 427 = +355 > 0` ⇒ cells 臂收走；c5（n=61440, m=5100）⇒ **+3755** ⇒ 同样收走。
  旁证：c3（n=16384, m=1500）算得 **−1012 < 0**，与 `v725/v726` 笔记里逐字写下的 `−1012` 完全一致 ⇒ 我的判据读法是对的。
- ⇒ **本包真正覆盖的只有 c6（且仅当 `k ≥ 24`），可能再加 c3（仅当 `k = 128`）。**
  c6 每 1% 只值 0.007 均分，本包即便拿到 15% 也只有 **+0.1 均分**，远低于「预期 > +0.5 才发」。
- **同时纠正一条仓库内的错误说法**：`v998-vecout/NOTES.md` 写「c3/c4/c5/c6 走 `segGate` 分段支」——
  在 v940 基线上**不成立**（c4/c5 走 cells 臂）。任何后续改 `RadiusGridScan` 的包都受这条影响。

## 4. 本包留下的可复用资产

`build/spr-ms/_mutprobe.py`（参数化变异探针，`MUT_PKG` / `MUT_ANCHOR` / `MUT_REPL` 三个环境变量）：
一条命令就能回答「这条改动 8 格里哪几格真的会执行到」——即 AGENTS §9 ⑳ 要求的那个问题，
**且比「每核 ok 计数」更强**：它对任意分支都适用，不要求该分支有 `ok` 标志。
`v1035-celltailvec` 就是用同一个探针确认「c4/c5 执行、c6/稠密不执行」的。
