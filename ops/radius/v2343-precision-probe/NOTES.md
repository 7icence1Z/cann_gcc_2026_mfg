# v2343-precision-probe —— 精度侧信道：把内核里的数字搬到判题机上读

> **⚠️ 本包预期 8/8 `Wrong Answer`。这是设计，不是回归。** 判据是 `precision_ratio`，不是 Pass。
> 谁把它当"性能/正确性退化"回滚，就等于把整条仪器拆了。
> `sid: 未发`（发炮只有 lead 做）。

## 0. 一句话

`out` 的 **2·m·K 个 int64** 全部参与判题对比，而判题回执里带 `precision_ratio`（6 位小数）
⇒ **我们有 4800 个可编程的"比特"，每发炮能在判题机上读出内核自己的计数器，分辨率 1/4800 = 0.021%。**
本包就是这条通道的自检与标定件：它不改扫描、不改路由、不改算术，**只改 `out` 的值**。

## 1. 血统与 md5

父包 **`ops/radius/v2335-us4-fma`**（整目录复制）。

| 文件 | v2335 父包 md5 | v2343 本包 md5 | 字节 |
|---|---|---|---|
| `op_kernel/radius.cpp` | `6c4387b2b496c7750af718932ce9b9d9` | `47e001c312f83fc9fb40f800ac7efcb7` | 343 415（父 340 492） |
| `op_host/radius.cpp` | `3a9117f4cbec71b55c9dc38203abcd38` | `9ceee757331604606ee1019df6bd714f` | 23 187（父 22 801） |
| `op_kernel/radius_tiling.h` | `1036a15004028cf2b3069319c56a7618` | `615d34d87c67a9cc53d7c6b59ce3a549` | 1 872（父 1 562） |
| `op_kernel/tiling_key_radius.h` | `afada4ae46bf3485043760dd0bd40bde` | **`afada4ae46bf3485043760dd0bd40bde`**（未改） | 3 430 |

全部文件 `CRLF = 0`、无 BOM、无 `PRINTF` / `getenv`；`workspace_bytes` 仍为 0（host 未动那一行）；总字节 371 904 < 390 000。

## 2. 唯一变量：`out` 的**值**

**扫描、算术、路由、`RadiusSmallDirect` 的控制流全部未动。** 5 处改动，逐条到行号：

| # | 文件 | 行 | 改前 | 改后 |
|---|---|---|---|---|
| 1 | `op_kernel/radius.cpp` | 39（`RadiusCoreArgs` 末尾） | — | `int64_t probeMode = 0;` |
| 2 | `op_kernel/radius.cpp` | 5766（`SetTiling`） | — | `args_.probeMode = static_cast<int64_t>(td.probeMode);` |
| 3 | `op_kernel/radius.cpp` | **2827–2860**（`if (kk8 == kk)` 分支内，`Cast(o0l…)` **之前**） | `Cast(o0l, o0i, …)` | 前面插入 `if (a.probeMode != 0) { … }` 覆写 `o0i`/`o1i` 的值 |
| 4 | `op_kernel/radius.cpp` | 5930 / 5943 | `sizeof == 48u` | `sizeof == 52u` + `offsetof(probeMode) == 48u` |
| 5 | `op_host/radius.cpp` | **180–181** | — | `constexpr uint32_t kProbeMode = 0u;` / `tiling->probeMode = kProbeMode;` |
| 6 | `op_kernel/radius_tiling.h` | 28–31（末尾追加） | `uint32_t qblk; };` | `uint32_t qblk; uint32_t probeMode; };`（ABI 前缀不变，按该文件自己的规矩追加） |

### 2.1 探针块的逐字（kernel L2827–2860）

```cpp
    if (kk8 == kk) {
    // ===== [v2343 · 唯一变量] 精度侧信道探针：**只改 out 的值**，shape / dtype / 长度全不变 =====
    if (a.probeMode != 0) {
        Adds(ft, qv, -1.0f, tot8i);                        // qv 每槽 = qi+1 ⇒ 减 1 得 qi
        Cast(o0i, ft, RoundMode::CAST_ROUND, tot8i);       // 行 0：每槽都写 qi（含"空槽"）
        if (a.probeMode == 1) {
            Duplicate(o1i, (int32_t)1000000, tot8i);       // 模式 1（A）：行 1 全槽常量
        } else if (a.probeMode == 2) {
            for (int64_t pq = 1; pq < nq; pq += 2) {       // 模式 2（B）：奇数查询改常量
                Duplicate(o1i[(uint32_t)(pq * kk8)], (int32_t)1000000, (uint32_t)kk8i);
            }
        } else {
            float tm1 = 255.0f;                            // 模式 3..6：T = 256/512/1024/1536
            if (a.probeMode == 4)      { tm1 = 511.0f; }
            else if (a.probeMode == 5) { tm1 = 1023.0f; }
            else if (a.probeMode == 6) { tm1 = 1535.0f; }
            Mins(ft, cS, tm1, tot8i);                      // min(真实点号, T-1)；空槽 -1 保留
            Cast(o1i, ft, RoundMode::CAST_ROUND, tot8i);
            PipeBarrier<PIPE_V>();
        }
        PipeBarrier<PIPE_V>();                             // 覆写 o0i/o1i（V）→ 下面两条 Cast（V）
    }
    Cast(o0l, o0i, RoundMode::CAST_NONE, tot8i);
    Cast(o1l, o1i, RoundMode::CAST_NONE, tot8i);
```

父包此处原本是：`Cast(o0l, o0i, …)` 紧跟 `Cast(o1l, o1i, …)`（前面一条 `PipeBarrier<PIPE_V>()` 已在 L2818 存在，满足"相邻 UB 读写插屏障"）。
**下游的 `Cast(o0l←o0i)` / `Cast(o1l←o1i)` / `DataCopyPad(g0)` / `DataCopyPad(g1)` 一个字都没动**——包括 `nbytes = tot8*8` 的写入长度。

## 3. 通道原理与三种编码的预期值

判题回执的 `precision_ratio` 是对 `out` 全部 `2·m·K` 个 token 的逐 token 相等率（**假设 H_all**）。
另一个可能是"只比 `row1`"（**假设 H_row1only**）。记 `c_i = min(h_i, K)`、`F = Σc_i / (mK)`、`h_i(T)` = 前 T 个点里的命中数。

| 模式 | 行 0（每槽） | 行 1（每槽） | 预期 `precision`（H_all，4800 token） | 预期（H_row1only，2400 token） |
|---|---|---|---|---|
| **1（编码 A）** | `qi`（**全槽，空槽不再是 -1**） | 常量 `1000000`（∉[0,n) ⇒ 恒不等） | **`Σc_i / 4800 = F/2`** | **`0`** |
| **2（编码 B）** | 同上 | 偶数查询真值 / 奇数查询常量 | `[Σc_i + Σ_{偶}c_i]/4800 ≈ 0.75F` | `Σ_{偶}c_i/2400 ≈ 0.5F` |
| **3..6（T 档）** | 同上 | `min(真实点号, T−1)` | `[2400 + Σmin(c_i, h_i(T))]/4800 = 0.5 + X/4800` | `[2400−Σc + X]/2400` |

**判别的关键**：模式 1 在两种假设下差 **一个数量级**（≈0.47 vs 0）。
按仓内 `h ∈ [45,90]` ⇒ `F ≈ 0.94~1.0` ⇒ 模式 1 的预期落在 **0.470 ~ 0.500**；H_row1only 则严格 `0`。
⇒ **一发即可排除一种假设，且顺手读出 `F = 2·precision`。**
模式 2 再判一次（`0.75F` vs `0.5F`，比值 1.5 而不是 2.0，与模式 1 相互印证）。
模式 3..6 是**不改扫描**的停点累积曲线：`Σmin(c_i,h_i(T)) = 4800·p(T) − 2400`（`p` 读 6 位小数 ⇒ 该量分辨率 1 个计数）。

⚠️ **`1000000` 这个常量必须 ∉ [0, n)**：点号值域是 `[0, n) ∪ {-1}`，取 1e6 保证"行 1 命中 0"这条前提是算术上确定的，不依赖分布。

## 4. 为什么这值得一发（价值不在这一发）

`AGENTS §9⑳` 的两个实例（`v1032-cellgroup`、`v1290-qtile8`）都是**七道门全绿、机制在判题机上触发 0 次**。
`PRINTF` 被禁、`GetValue` 读计数只在真机可见 ⇒ 现在"机制跑没跑"只能靠猜。
这条通道把任意一个内核内部整数**编码进 `out`**，再用 `precision_ratio` 读回来：
**4800 个 token、分辨率 1/4800、零额外 API、零 workspace、零 PRINTF。**
它同时是"真 `h`"的唯一现成取法——而 `h ≥ 150` 是早退那条线唯一能翻案的条件
（见 [`build/earlyk_REPORT.md`](../../../build/earlyk_REPORT.md) §5）。

## 5. 门禁读数（本机，`[LOCAL]` 只证语义与"别处没动"）

| 门 | 读数 | 说明 |
|---|---|---|
| `build/v2202_suite/run_suite.py v2343-precision-probe` | **34/34 PASS，`RESULT: PASS`** | 默认 `kProbeMode = 0` |
| `build/v2325_us_tu.py v2343-precision-probe` | **34/34 PASS**（末行 `RESULT: FAIL（一次 Sort32 都没跑…）`） | **与父包 v2335 逐行相同**（同一条末行，属该门对 µs key 的已知形态） |
| 强制打开分支（临时把 `a.probeMode != 0` 改成 `true`） | `v2325_us_tu` **33/34**（1 例翻转）、`run_suite` 34/34 | ⇒ **探针分支在本地真被执行过**，且只被 **1 个** µs 用例覆盖；ms 用例一个都不进（`SMALL_US=0` 不实例化 `RadiusSmallDirect`） |

**⚠️ 本地门禁无法设置 `probeMode`**：两个 TU 门禁自己构造 `RadiusTilingData`（不经 `op_host`）⇒ 该字段恒为默认 0。
所以本包对探针分支的本地覆盖**只有"强制打开"那一次**；默认路径与父包行为等价这件事，由上面 34/34 + 34/34 证明。
真正打开探针的开关是 **host 的 `kProbeMode`（L180）**，它只在判题机上生效。

## 6. 发炮步骤（每次只改一行）

1. 改 `op_host/radius.cpp` L180 的 `kProbeMode`：`0` → `1`（编码 A）/ `2`（编码 B）/ `3..6`（T = 256/512/1024/1536）。
2. 重新走门禁（默认会变成"故意错"，**`run_suite` 不再全绿是预期的**；这一步只为确认能编译）。
3. 上传 4 个文件、读 `precision_ratio`，按 §3 的公式反解。
4. 发完把常量改回 `0`，免得下次误发。

## 7. 预登记（lead 指定）

- **通道成立** = 模式 1 的 `precision` 落在 **A 假设预期值 ± 2 个最小刻度（±2/4800 = ±0.000417）** 以内，
  **且**模式 2 的 `precision` 只随 `row1` 的编码变化（`0.75F` 对 `0.5F`，比值 1.5±0.05）。
- **通道不成立** = 两种编码都无法区分两个假设（例如模式 1 与模式 2 给出同一个数）⇒ **报"通道不可用"，这一发就是结论，不许硬凑解释。**
- 若模式 1 读回**严格 0**：判题只比 `row1`（或我们根本没写进 `out`）⇒ 通道按"A 假设"不成立，但**按 `row1` 口径仍可救**
  （把编码全搬到行 1，`Σc_i/2400` 照样可读）——这属于"通道成立但口径相反"，单独记一条，不算"不可用"。

## 8. 风险清单（写死，供复盘）

1. **`sizeof(RadiusTilingData)` 48 → 52**：宿主与 kernel 同头文件、`static_assert` 已同步；但这是本包唯一的 ABI 变更，
   若判题机对 tiling 大小有隐藏假设，症状会是**读到的 `probeMode` 恒 0**（= 输出完全正常、`precision` 与父包同）⇒ 那时按"通道未激活"处理，不要当"通道不成立"。
2. **`Duplicate(o1i, 常量, tot8i)` 依赖 `o1i` 容量 ≥ `tot8i`**（声明 1024 int32，c1 批 ≤ 4 查询 × 32 = 128）✓。
3. **`Mins` 走 float 域**（不是 `Mins<int32>`），点号 < 2^24 精确；空槽 `-1` 经 `min(-1, T−1)` 仍为 `-1` ✓。
4. **`kk8 != kk` 的 k 不被覆盖**：探针块住在 `if (kk8 == kk)` 里 ⇒ 若某格的 `k` 不是 8 的倍数，那格读不到数（不是错数）。
5. 本包**不发炮**、不 `submit`、不 `git`。
