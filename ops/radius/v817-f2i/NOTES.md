v817-f2i —— cells 臂写回段整段向量化（判 `Cast<float→int32>` 真机可用性）

唯一变量（相对 v735-qcells-ncby-n，双变量论证见下）：`RadiusCellExact` 里 cells 臂**最后一批候选**
（`st+len==a.n`）且该行 `count==0`、且 `ids` 里有效 id 是**纯前缀**时，整段走向量：

    Cast(u.i32b, u.hits.ReinterpretCast<float>(), CAST_ROUND, nacc)   // float → int32
    Cast(u.o1row, u.i32b, CAST_NONE, nacc)                            // int32 → int64（v580 已验可用）
    Duplicate(u.i32, (int32_t)i, nacc); Cast(u.o0row, u.i32, CAST_NONE, nacc)
    DataCopyPad(g0/g1, blockLen = nacc*8)                             // 尾槽交给 L2123-2126

⇒ 每查询标量 GM 存从 `2*nacc` 降到 **0**；尾槽一个字节都不写（`counts[q]=nacc`，`RadiusCellGroup`
L2123-2126 之后统一填 `-1`）。

**为什么这是一发值得赌的炮**：千域云 DECOMP（40 reps）测得判题密度下 cells 臂 = 建候选 26% /
精确复核 18% / **标量写回 56%**（≈128 次标量 GM 存/查询）。v814 用「整行镜像 + DMA」替换失败
（判题 c4 `696.0` vs `659.1`），根因已定位：**标量存次数一个没减**（尾槽 47 + 命中 17）+ 每行一次
`SetFlag/WaitFlag<MTE3_V>`。要真减，必须把 id 写成 int64 也向量化，而这只有 `Cast<float→int32>`
一条路。§0.5 的四条 RE 全在「造表」位置（`Muls`/`ArithProgression`/`CreateVecIndex`/`Cast` int↔float
换到 `oIXB` 仍首格 RE），**从没在写回路径上试过 `Cast`**。

**预登记判据**：
- 若 `Cast<float→int32>` 真机可用 ⇒ 写回段 56% → ~5%，预期 c4 `659 → ~330`（**2.0×**）、
  c5 `310 → ~170`（1.8×）⇒ 两格各 +6~7 分，均分 **+1.5 以上**（进前 6，摸前 5）。
- 若 RE（Runtime Error / 首格挂）⇒ 记一条 `[REAL PLATFORM]` 反证，**本条能力线永久关闭**
  （含 query-tile 里任何 int 索引构造），并把 56% 写回段标成「结构不可动」。

双改动的拆分说明：`nacc` 前缀判定 + 尾槽不写 是同一件事的两半（不知道 `nacc` 就不知道写多长；
写长就必须填尾槽）。二者缺一不可，且 `counts/pending` 与标量路径逐值同（否则调用方 `break` 提前）。

用法：python -B build/cloud24_mk817.py

## 落盘指纹

- 血统：`v735-qcells-ncby-n`
- 本包内核 md5 `F74359088B773D3D0606A139C0D34505`，165080 B（+4344 B，**UB 末端 182272 不变**）
- 生成：`build/cloud24_mk817.py`；**未发**。
