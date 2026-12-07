# v2237-us4-d3gmask-nosync —— 掩码铺设内联：µs 路径 0 道 `PIPE_ALL`、轮数随 `nw3` 自适应

- **血统**：`ops/radius/v2237…` ← `v2235-us4-d3gmask-fix`（kernel `643243781F46C031066092A07D521279`）
  ← `v2231-us4-d3gmask`（已红头作废）← `v2230-us4-psync` ← `v2221-s4pack-c4dma`。
- **本包**：kernel **342 447 B** md5 `F1379D963B4E111B9797BD3F6600BFEA`，四文件合计 **370 240 B**，`CRLF=0`。
- **唯一变量**：掩码**怎么铺**（助手调用 → 内联）。机制（周期-3 掩码 + `GatherMask`）与 `v2235` 逐字相同。
- sid：未发。生成器 `build/v2237_us4invert_make.py`，对齐全域核查 `build/v2237_align_check.py`。

## 1. 两个亏，逐个还

| 亏 | 病 | 药 |
|---|---|---|
| ① 同步 | `RadiusBuildDeintMask<3>` 内部 **4 道 `PipeBarrier<PIPE_ALL>()`**（每通道种子后 1 道 ×3 + 末尾 1 道）。它被调在 `RadiusSmallDirect` 的 `else` 支，而该位置 **在 `rawY` 的 `MTE2_S`（L2552）之前** ⇒ 每道都排干在飞的 y DMA，正好抵消 `v2230` 省下的 0.4~0.6 µs | 三通道**先一起**做完 72 次种子 `SetValue`，**只发 1 次** `SetFlag/WaitFlag<HardEvent::S_V>(0)`；倍长只用 `PipeBarrier<PIPE_V>()`。⇒ 掩码段 `PIPE_ALL = 0` |
| ② 轮数 | 固定 `nwtot = 192` ⇒ `n=448`（`nw3=42`）白跑 `48→96` 两轮 `Adds` | `spw = max(24, round8(nw3))` ⇒ `n=448` 只要 **1 轮**（k=24）；`n=1024` 2 轮；`n=2048` 3 轮 |

内联的 20 行（`seed = lcm(3,8) = 24` 逐字沿用 `v2015` 的式子）：

```cpp
const uint32_t nw3 = (nvu * 3u + 31u) / 32u;   // ceil(3n/32) <= 192
uint32_t spw = (nw3 + 7u) & ~7u;               // 8 字 = 32 B 对齐
if (spw < 24u) { spw = 24u; }                  // 至少装得下 24 字种子
// 3 通道各铺 24 字（r = j % 3 轮换 W0/W1/W2）… 然后：
SetFlag<HardEvent::S_V>(0);  WaitFlag<HardEvent::S_V>(0);
for (uint32_t k = 24u; k < nw3; k <<= 1) {
    const uint32_t nb = ((nw3 - k) < k) ? (nw3 - k) : k;
    Adds(ixs[k], ixs, 0, (int32_t)nb);
    Adds(ixs[spw + k], ixs[spw], 0, (int32_t)nb);
    Adds(ixs[2u * spw + k], ixs[2u * spw], 0, (int32_t)nb);
    PipeBarrier<PIPE_V>();
}
```

## 2. 对齐与边界：全域核查通过（`build/v2237_align_check.py`）

`nw3 ∈ [1,192]` 全部 192 个点，**违规 0 条**：

- `spw` 恒为 8 字（32 B）整数倍且 `>= 24`；
- 每个 `Adds` 的 dst 字偏移 `k ∈ {24,48,96}` 都是 8 的倍数 ⇒ 字节偏移 **96 / 192 / 384 B**，全 32 B 对齐；
- 按硬件 **8 字写粒度**圆整后的写尾 ≤ `spw`（最大写尾 192 字 = `nw3=192` 那点，正好顶到 `spw`）；
- `3·spw` 最大 **576 字 = 2304 B ≤ 8192 B**（`oIX` 区 8 KB = 2048 字）。

| `n` | `nw3` | `spw` | `Adds` 轮数 | 通道跨度 |
|---|---|---|---|---|
| 448 | 42 | 48 | **1** | 192 B |
| 1024 | 96 | 96 | 2 | 384 B |
| 2048 | 192 | 192 | 3 | 768 B |

## 3. 门禁

| 门 | 结果 |
|---|---|
| `run_suite.py`（34，`SMALL_US=false`） | **34/34 PASS** |
| `v2225_gate.py`（34，`SMALL_US=true`） | **34/34 PASS**（kernel md5 复原 `F1379D96…`） |
| `--cases=thin`（28） | **24/28**，红 = `lb-c2-m28-b4/b6/b8/b10`（父包 v2221/v2230/v2231/v2235 同集同样 4 条，**既有** D=2 `bx≥2∧by≥2` bug） |

静态：`CRLF=0`、`PIPE_ALL@µs=`**0**、薄路径 `Gather(`=**0**、`GatherMask(`=43、`workspace[0]=0`、banned=0、
掩码段 `S_V` 恰好 1 次 / `PIPE_ALL` 0 次 / 助手调用 0 次（脚本自检）。

## 4. ⚠️ 并发事故记录（AGENTS §8.3）

`build/v2235_make.py` 在 **2026-12-03 00:07:31** 被别的 agent 覆盖成了另一套 `E1/E2/E3` 设计
（`PIPE_ALL`→`S_V`、`p1[...]`、`!USE_CSR && !SMALL_US`），我原先的 `import v2235_make` 因此失效。
处置：本包生成器改成**自包含**（不 import 任何 `build/*.py`），脚本名带后缀防撞
（`build/v2237_us4invert_make.py`），并从**落盘的 v2235 包**按标记切锚点 + **校验父包 kernel md5**，
父包一旦被并发改写就立刻中止。`ops/radius/v2235-us4-d3gmask-fix/` 本身完好（`64324378…` 未变）。

## 5. 预期增益与预登记

- 相对 `v2235`：省掉掩码段的 **4 道 `PIPE_ALL`**（在飞 `rawY` MTE2 不再被排干）+ `n=448` 少 2 轮 `Adds`。
  按"一道 `PIPE_ALL` ≈1.04 cycle"（`v836`）只是个位数；**真正的钱在"不再排干 y DMA"**，
  与 `v2230` 同一机制 ⇒ 预期 **−0.2 ~ −0.6 µs**（重叠窗口的那段时间被找回）。
- 相对 **`v2221` 基线（`Gather` 机身）** 的累计预期：解交错 0.888 → 种子 0.29 + 3 次 `GatherMask`
  + 0 屏障 ⇒ **−0.3 ~ −0.9 µs**。
- **主判据**：c1 或 c7 **≥0.15 µs**（相对同夜基线）。**反证**：两者 `< 0.1 µs` ⇒ 解交错换机身关闭。
- **回滚**：`D=3` 任一格 WA/RE/`507035` ⇒ 回滚 `v2230`。

## 6. 与 `< 6.0 µs` 的账

`c1(B=15)`：`t0(15)≈4.68 + prep 1.020 + 5×0.195 ≈ 6.68`。本包兑现 −0.4 ~ −0.6 且 `v2230` 再 −0.4 ~ 0.6
⇒ **≈5.5~5.9，`< 6.0` 首次真正可能**；若都只兑现下半区 ⇒ 落在 6.0~6.2 压线。
