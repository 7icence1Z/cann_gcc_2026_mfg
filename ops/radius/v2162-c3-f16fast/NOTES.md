# v2162-c3-f16fast —— c3 单格：阶段 4 免掉逐点 f32→f16 软件转换（P1）

> 血统：`ops/radius/v2136-c2-thin-unlock`（干净基线，只读）
> sid：**未发**（本包没提交过，别借别人的 sid）
> 本包只改 `op_kernel/radius.cpp` 的两处、都被 `if (f16s)` 守住。

## 0. 一句话

判题 **c3**（`fp16 D=2 K=64 m≈1250 n∈[16385,20480]`）走 `RadiusGlobalCSR<2,true>` 的 `f16s` 支。
阶段 4 的逐点散列里，每个点原先要做 **2 次** `RadiusHalfFromFloat<half>(vx/vy)`（软件 RNE：约 20 条标量
op + 3~5 个分支）。但 `RadiusCsrLoadPts` **其实已经把原始 half DMA 进 `u.halves`**，而 `half -> float`
是**精确**映射 ⇒ 直接落原始位型即可，**逐位等价**，每点省掉这两次转换。

**只动 `f16s`（c3 单格）；其余 7 格（c1/c2/c4/c5/c6/c7/c8）指令流逐字节不变。**

## 1. 血统与体积

| 文件 | 血统 md5 | 本包 md5 | 是否改动 |
|---|---|---|---|
| `op_kernel/radius.cpp` | `f1c4236dce5f6642a1446dedff3938a3` (314 012 B) | `516017083d9c9ae28dd847b940c4463a` (316 555 B) | **改了 2 处**（+2 543 B） |
| `op_kernel/radius_tiling.h` | `1036a15004028cf2b3069319c56a7618` (1 562 B) | 同左 | 逐字节相同 |
| `op_kernel/tiling_key_radius.h` | `afada4ae46bf3485043760dd0bd40bde` (3 430 B) | 同左 | 逐字节相同 |
| `op_host/radius.cpp` | `3a9117f4cbec71b55c9dc38203abcd38` (22 801 B) | 同左 | 逐字节相同 |

4 文件合计 **344 348 B**（< 390 000 上限，404 KB 会全 8 格编译超时），**CRLF = 0**。

## 2. 唯一变量（具体到文件与行）

`ops/radius/v2162-c3-f16fast/op_kernel/radius.cpp`，两处，都被 `if (f16s)` 守住；
`f16s = F16P && !kW && !haloG = (DD==2) && FP16 && !kW && !haloG`（L3988）是**编译期可折叠常量**
（`haloG` 在 L3982 恒 `false`）⇒ fp32 实例里整块被消除。

**① L4511–L4537（新增：尾段补齐）**
`RadiusCsrLoadPts`（L3726–3755）只对 `bulk = len & ~15` 段做 `DataCopy`（FP16 ⇒ `unit = 16`，同函数 L3730），
`[bulk, len)` 只写进 `u.raw`。所以这里**一次性**把该段也写进 `u.halves`（用 `RadiusF32ToF16Bits`，
与旧式算出的位型逐个相同），**热循环里因此不需要任何分支**。

**② L4575–L4585（改：散列落盘取原始位型）**

```cpp
// 旧：hSX[dst] = RadiusHalfFromFloat<half>(vx);  … hSY 同理
// 新：
LocalTensor<uint16_t> hb16 = u.halves.template ReinterpretCast<uint16_t>();
hSX[(uint32_t)dst] = RadiusHalfFromBits<half>(hb16.GetValue((uint32_t)(t * DD + 0)));
hSY[(uint32_t)dst] = RadiusHalfFromBits<half>(hb16.GetValue((uint32_t)(t * DD + 1)));
```

`vx/vy` 仍被 `else` 分支（`pSX/pSY` 的 fp32 落盘）使用 ⇒ 无 unused 告警；fp32 落盘一字未动。
死掉的 halo 双胞胎（L4531–L4533，`d2` 那套）**没碰**。

## 3. 为什么不是已封方向

- 不在 AGENTS §0.5 的九类已闭线里（造表向量化 / blockDim / 屏障与依赖深度 / 写端攒批 / FMA / fp16 打包 /
  块级 AABB / 一维 F2 桶 / 标量 qgrid）。
- 是**纯删除**：删掉每点 2 次软件转换，**不新增任何 GM 访问、不加屏障、不改 UB 布局、不改分区**。
- 与 `v1031-netdel`（净 −677 B 仍 −4.536 分）的教训一致：**净删除只保证不加税，不保证兑现** ⇒ 见 §5。

## 4. 本地跑了什么（等价性证明）

### 4.1 `python -B build/v2162_verify.py` ⇒ **PASS（30 项）**

- **A 位级穷举**：全 **65 536** 个 half 位型走 `half -> f32 -> RadiusF32ToF16Bits`（两个方向都按 C 代码
  逐行复刻）⇒ **63 492 个逐位回原值**、**2 044 个 NaN 归一成 ±`0x7E00`**、**真正相异 0 个**
  ⇒ 旧式算出的 `half(float(h))` 与 `h` **逐位同值**（NaN 见 §6 ③）。
- **B 尾段覆盖**：`len = 1..512` 逐一核 `len & ~15` 与 `RadiusCsrLoadPts` 的 `bulk` **同式**；
  最大索引 `2·511+1 = 1023 < 1536`（`3*pblk`，`u.halves` 容量）。
- **C 静态边界**：4 文件 344 348 B、CRLF=0、其余 3 文件 md5 与血统**逐字相同**、kernel diff **恰 2 个 hunk**
  （+29 / −2 行）、`haloG` 仍是常量 `false`、`f16s` 定义未变、无 `PRINTF`/`getenv`。
- **D 触发模型**：按 host gate 与 `Gs` 阶梯复算 c3 四个形状 ⇒ 全部 `CSR=1 / f16s=1 / Gs=16 (C=256)`；
  `n≈16385` ⇒ 每核 410 点 = 1 个 pblk 块、**尾段 10**；`n=20480` ⇒ 每核 512 点、**尾段 0**
  ⇒ 补齐循环的"非空/空"两条路都覆盖到了。

### 4.2 `python -B build/v2162_typecheck.py` ⇒ **PASS**

`_suite_vec` **给不了**向量臂的编译覆盖（原因见 §7），所以另建一份旁路 shim：把 `shim2dt.h` 缺的
`HardEvent::MTE2_S`（真机 CANN 有，kernel L2552/L5614 在用）与整族排序 API（`Sort32`/`MrgSort`/
`MrgSortSrcList`）补成**签名级**桩，`-O2` 编通整条 `RadiusGlobalCSR<2,true>`（驱动 L5882 有显式实例化）
⇒ **无语法 / 类型 / 模板实参错误**。排序桩**无语义**，该产物**禁止运行**、不许当语义或性能证据。

### 4.3 `python -B build/_suite_vec.py v2162-c3-f16fast`

`A` 列编译 OK、`B` 列失败（`MrgSort` 未声明）——**与血统 v2136 逐字同错**（同一份 shim、同一行）。
这个失败**不是本包引入的**，但它也**不提供任何覆盖率**，理由见 §7。

## 5. 预期增益 + 预登记判据

**机制账**（判题拓扑 40 核、每核约 410 点、31.25 查询/核）：
阶段 4 逐点散列约 **157 cycle/点**（旧账：3 次 UB 读 ≈22 + 游标 ≈15 + **2 次软件 f16 转换 ≈55** +
3 次 GM 散存 ≈45 + 循环 ≈10）。删掉转换 ⇒ 每点留 ~102 cycle。
每查询 `410/31.25 = 13.1` 点 ⇒ 省 `13.1 × 55 ≈ 720 cycle ≈ 0.40 µs/查询`（1.803 GHz）。
再乘兑现率 0.35~0.63 ⇒ **现实区间 −0.14 ~ −0.25 µs**。

**⚠️ 这个量级在 c3 上读不出来**（c3 同包重复性 1.33~8.79%，<2 µs 不可分辨）。故预登记**两条**判据：

1. **硬判据（这是主判据）**：与**同夜重交的 `v2136-c2-thin-unlock`** 逐格比 ——
   c1/c2/c4/c5/c6/c7/c8 **八格里除 c3 外一格都不许动**（±0.5% 内）、**c3 不许变慢**。
   这条验的是"编译期折叠真的把它消掉了、没碰别的格"，比收益本身重要。
2. **软判据（只记录，不据此判死）**：c3 若掉 ≥2 µs ⇒ 机制兑现（超出预期，须查是否连带删了别的）；
   若在 ±2 µs 内 ⇒ **不可判**，**不许写成"无效"**。

**反证条件（命中即回滚）**：c3 变慢 >1%，或除 c3 外任一格变慢 >0.5%。

## 6. 风险与已知未验

1. `u.halves.template ReinterpretCast<uint16_t>()`：同文件 L4764（halo 分支，`haloG=false` ⇒ 死代码）
   用过**同型**写法，但那条路径本地也从未编译过 ⇒ **真机首次**。本包已由 §4.2 编通，风险降为"语义面"。
2. **同步**：有尾段时 `RadiusCsrLoadPts` 末行（L3754）本就是 `PipeBarrier<PIPE_ALL>()`；且 c3 的
   `cidCache = false`（`npt + nq = 16385 + 1250 > pcap 4096`）⇒ L4510 还有一道 `PIPE_ALL`
   ⇒ S 读 `u.halves` 之前是排好序的，**不需要新增屏障**。
3. **NaN 位型**：旧式把任何 NaN 归一成 ±`0x7E00`，本包保留原 payload ⇒ **位型不同、语义相同**
   （kernel 里 NaN 距离 `CompareScalar` 恒 false ⇒ 永不入 top-K ⇒ 输出不变）。判题数据是
   整数格点 × 步长的**有限值**，正常不出现 NaN。
4. **未验**：真机编译 + 读数。本机无 NPU，且 910B3 机器当前离线 ⇒ 本节 4.1/4.2 是**本地最强证据**，
   性能一律 `[UNVERIFIED]`。

## 7. 本仓门禁对这条路径的覆盖（**影响后续所有 CSR 包，请 lead 记录**）

`build/_suite_vec.py` 的 A/B 两列对**整个 CSR 家族**都没有编译覆盖：

- **A 列**：`radius_hostsim.extract_core()` 从 `[CORE-BEGIN]` 切起，而 `#define RADIUS_HAVE_VEC 1` 在它
  **上一行**（kernel L10）⇒ 被切掉 ⇒ A TU 里 8 个 `#ifdef RADIUS_HAVE_VEC` **全为假**。
  实测：`g++ -E` 之后 A TU 里 `MrgSortSrcList` 出现 **0 次**（源文件里 5 次）、`MTE2_S` 0 次
  ⇒ **向量臂一行都没编**。⇒ "A 列编译 OK" 对向量臂**零信息**。
- **B 列**：宏被补在 core 之前 ⇒ 整臂编进来 ⇒ 撞 shim 缺口（`Sort32`/`MrgSort`/`MrgSortSrcList`
  与 `HardEvent::MTE2_S` **都没有**，已 grep 确认）⇒ B **必挂**，且与改了什么无关
  （血统 v2136 的报错逐字相同）。

⇒ **本包另建 `build/v2162_typecheck.py` 补这个洞**（排序桩无语义、产物禁止运行）。
**建议：以后凡是碰 `RadiusGlobalCSR` / vec 臂的包，都在 `_suite_vec` 之外加跑它。**

## 8. P2 为什么没做（原计划里把 `hSX/hSY` 交错成 half2 面）

P2 = 把 X/Y 半精度面交错成 GM 上一条 `uint32_t* hSXY` half2 面（1 次 store 代替 2 次、散列 3→2 次），
S5 读一条 DMA 再反交错。**卡在 S5 的反交错上没有干净手段**：

- `Gather` 要一张 stride-2 索引表（16 KB UB + 造表），而**造表族已闭**（§0.5 第 1 条：四发 RE + 换形态收益≈0）；
- `DataCopyPad` 用 `blockLen = 2 B` 违 32 B 写粒度（§4 第 1 条，真机 507035）；
- 按 32 B 块（16 half）搬仍然要二次反交错，省不了。

⇒ 违"唯一变量 / 低风险"，且会碰 S5 共用的 `u.row32` 暂存（`hPl`）。lead 已授权
"先做纯 P1 + `cidCache` 免 Cast 载入"。
**另**：`cidCache` 免 Cast 这条在 c3 **不适用** —— c3 的 `npt + nq > pcap` ⇒ `cidCache = false`，
走 L4508 重算那条路。所以 **P1 就是这一炮的全部**（没有叠第二个变量）。

## 9. 边界自检

`python -B handoff/gpt/tools/check_scope.py --check` 在本会话跑不起来：
`git rev-parse HEAD` 失败（`missing config key GIT_CONFIG_KEY_0` / `unable to parse command-line config`），
是 git config 解析错，**与本包无关**。等价证据自建：

- 本包目录是**新建**的 `ops/radius/v2162-c3-f16fast/`（血统目录整目录复制后改 1 个文件）；
- `op_host/radius.cpp`、`radius_tiling.h`、`tiling_key_radius.h` 与血统 **md5 逐字相同**；
- `data/`、`tools/`、`refs/`、`AGENTS.md`、`ops/radius/` 里所有既有包、`build/` 里既有脚本**一个字节都没碰**；
- 本次新增只有：`build/v2162_verify.py`、`build/v2162_typecheck.py`、`build/devlab9502_out/**`。
