# v2315-us4-fast

父包：`ops/radius/v2285-c3-c6-combo`（`op_kernel/radius.cpp` md5 a21eed8a55453ac887c274c32addc31c，349507 B，6207 行）。
本包 = 整目录复制 + **一个唯一变量**，`op_host/` / `*tiling*.h` **逐字节未改**。

## 唯一变量（具体到行）

`op_kernel/radius.cpp` 的 `RadiusSmallDirect`（父包 L2651-2678）压实段：

| | 父包 | 本包 |
|---|---|---|
| 预填 | `Duplicate(tmpf[t*asw], -1.0f, kk8i)` | `Duplicate(cS[rowOff], -1.0f, kk8i)` |
| 压实 | `GatherMask(tmpf[t*asw], ixf, mk8U[mOff], ...)` | `GatherMask(cS[rowOff], ixf, mk8U[mOff], ...)` |
| 发布 | `Adds(cS[rowOff], tmpf[t*asw], 0.0f, kk8i)` | **删除** |
| 屏障 | 3 道 | 2 道 |

删掉的那条 `Adds(..., 0.0f, ...)` 是逐位纯拷贝（f32 `+0.0f` 逐值恒等，含 `-0.0f`→`-0.0f`、
`-1.0f`→`-1.0f`、inf/nan 不动）；`tmpf` 在该支（`!segA`，而 `segA` 在父包 L2309 是 `const bool segA = false`）
此后不再被任何 op 读写 ⇒ 它的 `WAR` 屏障一并删除。

价：`Adds` 的价 `64.6 + 0.036*kk8`（`OPLAW.md` §2）。c1/c7 `kk=16` ⇒ `kk8=16` ⇒ **65.2 cycle/查询**；
c2/c8 同档。c1 每核 4 条查询 ⇒ 260 cycle/核 ≈ **0.16 µs**，与 t0/prep 无关，**四格同时受益**。

## 预期与预登记判据

- 预期：c1 `7.283 → ~7.10`、c7 `7.307 → ~7.13`、c2 `6.820 → ~6.70`、c8 `7.027 → ~6.90`（四格 −0.13~0.17 µs）
  ⇒ 均分 **+0.6~0.9**（超 +0.5 发炮线，但余量很薄）。
- 兑现：任一小格 −0.15 µs 以上且 ms 四格不动。
- 反证：四格全在 ±0.05 µs 内 ⇒ 该 op 不是热点（或者被编译器优化掉），此线关闭。
- **禁止**：本包不动 `blockDim` / 不动 `DD==3` 的 `Gather` / 不动 `op_host` / 不动 ms 四格。

## 为什么不发「砍 DD==2 的 `ix` 造表」（第 (1) 项）

`DD==2` 的 `Gather`（`ix` 字节偏移表）在父包 L2527-2539 的 `else` 支里，**只对 `DD==3` 编**；
`DD==2` 早在 v2006 就走 `GatherMask` + `pmsk`（L2502-2526），而且 `ixs`/`(ix == 2)` 的造表在 L2485
已被 `if constexpr (DD != 2)` 跳过 ⇒ **`DD==2` 的 `ix` 表已经不存在**，无可砍。
`DD==2` 里仍在造的那张表是 `ixf`（浮点恒等表 `0,1,2,...`），它是 L2670 `GatherMask` 的**源**
（压实后的点号就从它取）⇒ 删不掉；换 `CreateVecIndex`/`ArithProgression` 是已闭线
（`AGENTS.md` §0.5 第 1 条：4/4 RE）。

## 为什么不发「`SMALL_US` 降 blockDim」（第 (3) 项）

`ops/radius/v1943-us4-bd8/op_host/radius.cpp` 的 diff 显示它**只改了 µs 四格**
（`int32_t cap = wide_axis ? block_dim : 8;`，`wide_axis` 即 ms 四格一字未动），而它**是负结果**
（§0.5/§0.1 记的 +2.6~4.6 µs）。⇒ `B=8` 在 µs 四格已被判负，c1/c7 不许再降；
c2/c8 的 `m` 仍是未知量（父包 `bstar` 给出 `nq0=3, B*=14`），单独降 `c2/c8` 无独立证据 ⇒ 本包不碰。

## 自检

- 生成方式：`build/v2315_mk.py`（`newline='\n'`，断言父包锚点唯一）。
- 门禁：`python -B build/v2202_suite/run_suite.py` 34/34（见交接报告）。
- sid：**未发**。
