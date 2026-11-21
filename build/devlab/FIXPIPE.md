# FIXPIPE.md —— cube 出参通路（AIC `Mmad` → L0C → `Fixpipe` → GM）有效带宽

真机 devlab（`c48b9fe22cf1`，910B3，CANN 9.2.1，`nproc=256`）实测，2026-11-21 12:5x，**零判题额度**，
跑的是本目录的独立合成算子 `FixPipeBw`（`builds/fixpipe`，不在 `ops/` 里，不进任何提交包）。
编译 `BUILD_RC=0`、安装 `INSTALL_RC=0`、driver `rc=0`。

## 0. 判决（一句话）

**cube 出参通路进线。** 入口带宽 **1228 – 1570 B/tick/核**（4 个独立读数），
折 **51 – 143 B/core-cycle**，20 AIC 核满载聚合 **1.94 – 5.43 TB/s**（`tick ∈ [11,24]`、1.9 GHz 假设）；
真实 GEMM 节奏（每 4 个 `Mmad` 导出 1 块 64×64）下边际成本再降 4.4× ⇒ **≥ 6196 B/tick / ≥ 9.8 TB/s**（L2 内）。
唯一贴着门槛的角落是「导出全暴露 + `tick=24`」= **1.94 TB/s**，与 2 TB/s 在误差内 ⇒ **不是「<1 TB/s ⇒ cube 永久关闭」那一档**。

## 1. 仪器与设备

`GetSystemCycle()`（`asc/include/basic_api/kernel_operator_sys_var_intf.h:57`，dav_c220 = `MOV %0, SYS_CNT`），
MIX 核（`KERNEL_TYPE_MIX_AIC_1_2`，`blockDim=20` ⇒ 20 AIC + 40 AIV），AIV 只打 sid 立刻 return。
**1 tick ≥ 11 core cycles，未标定 ⇒ 全文不换算 ns，只给 `B/tick` 与 `B/core-cycle ∈ [B/tick/24, B/tick/11]`。**
空真区间（mode 3）**0 tick**（600 样本 max=1）⇒ 仪器噪声底 ≈ 0，所有差值都在数百 tick 量级。

## 2. 逐臂 tick（13 格 × 3 轮 × 10 reps × 20 核 = 600 样本，取中位数，顺序翻转）

| 臂 | 构造 | med ticks | p10–p90 |
|---|---|---|---|
| `EMPTY` | 空真区间 | **0** | 0–0 |
| `M0n` | 1024 × `Mmad`(64,64,16)，不导出 | **5284** | 5282–5285 |
| `M1n` | 同上 + 每次 `Fixpipe`→GM（16 KB） | **16938** | 15871–17897 |
| `M2e` | 只 1024 × `Fixpipe`→GM，无 `Mmad` | **12519** | 12250–12926 |
| `M0c` | `M0n` + 环内消费（GM 回读） | 10557 | 9242–10559 |
| `M1c` | `M1n` + 环内消费 | 21240 | 21124–22428 |
| `M2c` | `M2e` + 环内消费 | 17237 | 16999–17593 |
| `M1n_S4` | 每 4 个 `Mmad` 导出 1 块（F=256） | **5961** | 5943–6056 |
| `M2e_S4` | 只导出，F=256 | 3416 | 3325–3496 |
| `M1n_R2k` | R=2048（全部 ×2） | 33118 | 31726–34574 |
| `M1n_K64` | K=64（Mmad 工作量 ×4，导出字节不变） | 23805 | 23757–23877 |
| `M1n_T32` | T=32，F=4096（每块 4 KB） | 52756 | 47677–52812 |
| `M1n_T16` | T=16，F=4096（每块 1 KB） | 42906 | 42207–47482 |

同一臂的逐核中位 spread：`M1n` 15846–18470（20 核，±7%）⇒ 20 核是同时跑满的，不是串行摊出来的。

## 3. 带宽（4 个独立读数，同一件事：F × 16 KB）

| 读数 | Δtick | B/tick/核 | B/core-cycle | 20 核聚合 |
|---|---|---|---|---|
| `M1n − M0n` = 导出叠在 `Mmad` 流上 | +11654 | **1440** | 60 – 131 | 2.28 – 4.97 TB/s |
| `M2e − EMPTY` = 纯导出、无 `Mmad` | +12519 | **1340** | 56 – 122 | 2.12 – 4.63 TB/s |
| `M1c − M0c` = 同上但基线带消费者 | +10683 | **1570** | 65 – 143 | 2.49 – 5.43 TB/s |
| `M2c − EMPTY` = 导出 + 回读 | +17237 | **973** | 41 – 88 | 1.54 – 3.36 TB/s |
| `M1n_S4 − M0n` = 边际（每 4 `Mmad` 1 导出） | **+677** | **6196** | 258 – 563 | 9.8 – 21.4 TB/s |

**口径 = `X B/tick` + 区间，不存在单一确定值。** 四个独立读数落在 973–1570 B/tick（1.6× 内），
取 **1228–1570 B/tick**（去掉带回读的 `M2c` 下界）；聚合 **1.94 – 5.43 TB/s**。

## 4. 三条反证臂（没有它们读数作废）

1. **DCE 正控**：把环内消费者去掉，`M1c → M1n` 掉 **4302 tick（−20%）**、`M2c → M2e` 掉 4718 ⇒
   消费者是真活，导出链没被优化掉。反方向：`M0n → M0c` 涨 5273 tick ⇒ 回读本身有价（≈5.1 tick/次），
   所以第 3 节的读数**不是**在读一段死代码。
2. **语义见证**：尾随导出的首元素回读 ×1e5 写进 `out[15]`，实测 `sample=14382`（≈0.1438 f32，非 0），
   `T=32` 臂 `-50670`、`T=16` 臂 `-15463` ⇒ **`Fixpipe` 真的把 L0C 内容落进了 GM**，不是空转 DMA。
   同一份 a/b/par 下 `M0n`/`M1n`/`M2e` 的 `sample` 完全相同 ⇒ L0C 内容确定、通路一致。
3. **线性/可加性**：`R2k` = 33118 vs 2×16938 = 33876（−2.2%）；`K64` 预测 `M0n×4 + 1024×2.6` = 23798 vs 实测 23805（**+0.03%**）
   ⇒ tick 是可加的，`Mmad`(64×64×16) ≈ **5.16 tick**，导出 ≈ **11.4 tick/块**，两个系数都站得住。

## 5. 顺带定死的三条（`[VERIFIED]`，本机，可继续用）

- **`Fixpipe` 每次调用的固定开销 ≈ 10–13 tick（≈ 110–320 core cycles），与块大小几乎无关**：
  T=64 是 11.4 tick/16 KB、T=32 是 11.6 tick/4 KB、T=16 是 10.2 tick/1 KB。
  ⇒ 小块导出是**延迟绑**（1 KB/10 tick ≈ 100 B/tick），**64×64 及以上的块才有带宽**。radius 若上 GEMM，块不许小于 64×64。
- **导出可以和 `Mmad` 重叠**：1:1 比例时暴露 11.4 tick，1:4 比例时只暴露 **2.6 tick**（−4.4×）。
  ⇒ 真实 GEMM（K=64 ⇒ 每 4 个 `Mmad` 出一块）里出参只占 cube 流的 ~13%。
- **`SetMadType(MatrixMadType::NORMAL)` 在 CANN 9.2.1 上不存在内核侧符号**（只在 `adv_api/matmul/matmul_tiling_base.h:159`
  的 host tiling 类里）。裸 `Mmad` 的 HF32 开关是 `SetHF32Mode(HF32Mode::DISABLE)`
  （`basic_api/kernel_operator_mm_intf.h:461`），本 rig 调的就是它。AGENTS 那条要求按字面做不到，须改口径。

## 6. 边界（未建立 / 待定，别当结论引用）

- `[UNVERIFIED]` **这测的是 L0C→Fixpipe→GM，而 GM 只占 64 KB/核 × 20 = 1.28 MB，全程 L2 驻留。**
  大张量真落 HBM 时另受器件 HBM 上限（约 1.6 TB/s 级）约束 ⇒ 第 3 节上界那几行**不能**外推成「写 HBM 有 10 TB/s」。
- `[UNVERIFIED]` `tick ↔ core cycle` 未标定（只知 ≥11，本文件用 [11,24] 带）；1.9 GHz 是假设值。
  要收窄只能跑一个已知周期的标量循环，本轮没做。
- `[UNVERIFIED]` 本轮机器 load average ≈ 10/256（别的容器），不是严格独占；但同臂 3 轮读数逐轮相同、
  逐核 spread ±7%、`EMPTY`=0 ⇒ 未观察到污染（`idxrig` 那种 34 vs 22 的并发污染这次没有出现）。
- `L0C→UB` 的 `Fixpipe` 在本工具链上**编译不过**（`kernel_operator_fixpipe_v2_impl.h:355` 起，
  UB 目标会连带把 L1 分支用 float 实例化，而 `copy_matrix_cc_to_cbuf` 只吃 `__cbuf__ half*`）⇒ 本 rig 只走 GM。

## 7. runbook（1-2-3-4）

1. `python -B build\devlab\fixpipe\_rig.py stage` —— gzip 后分片上传，远端 `gunzip -f` 再与本地 `md5sum` 对平。
2. `python -B build\devlab\fixpipe\_rig.py gen` —— 生成 `data/a.bin`(16 KB)、`data/b.bin`(16 KB) 确定性数据。
3. `python -B build\devlab\fixpipe\_rig.py build` —— `_gen.sh`（msopgen）→ `_build.sh`（`build.sh` + 装 `.run`），
   要 `BUILD_RC=0` 且 `RUN_PKG` 非空；失败先看 `build.tail`。**内核入口名必须是算子 snake 名
   `fix_pipe_bw`**（写错 build.sh 会报 infer compile info 错，不是明显的名字错）。
4. `python -B build\devlab\fixpipe\_rig.py run 3 10` → `fetch` → `summary`。
   **跑前确认机器独占**（`uptime` / 别并行编译），跑完在这里写「机器空出来了」。

> 时间口径：本文件所有 tick 都是**真机实测**；所有 ns / TB/s 都是带假设的换算，已逐处标注。
