# v2244-us4-combo —— 两条正交 µs-4 收益合包

- **母包**：`ops/radius/v2242-us4-floor/`（kernel `24A5B8C1FB6D9BD937F9088629A3CA0E`，交付者 `distill-refs-us`）
- **移植源**：`ops/radius/v2237-us4-d3gmask-nosync/`（本线，kernel `F1379D963B4E111B9797BD3F6600BFEA`）
- **本包**：kernel **344 506 B** `02830D59F05C7339E214DE80CE9F4A88`；四文件合计 **374 182 B**（限 390 000，**余量 15 818**）；
  其余三文件与母包逐字节相同：host `E3CA48D6…` / tiling `1036A150…` / key `AFADA4AE…`。
- **母包 `K_MAX_SHAPE_DIM` = 0**（已断言，那个旋钮永久封杀）。
- sid：未发。生成器 `build/v2244_us4invert_make.py`，审计 `build/v2244_us4invert_audit.py`，对齐 `build/v2237_align_check.py`。

## 1. 合一件事还是两件事？

母包已有的四项（H5 低核数 `B=15/6`、H7 `bx>1 ∧ by>1` 修复、E3 切掉 `SMALL_US` 下的
`RadiusTile4Scan` 实例化、E1/E2 两处出口 `PIPE_ALL` → 精确事件）与我的移植项（`DD == 3` 解交错换机身）
**锚点互不相交**：

| 项 | 改在哪 | 与另一条的关系 |
|---|---|---|
| E1 | `DD == 2` 支的毒尾（母包 L2533–2538） | 在 `if constexpr (DD == 2)` 分支内，与我改的 `else` 支**不同分支** |
| E2 | `RadiusSmallDirect` 出口（母包 L2905 注释处） | 在函数末尾，我在函数中段 |
| H5/H7/E3 | 核数选择 / 走臂路由 / 实例化面 | 都不在本函数体 |
| **本次移植** | `else` 支（母包 L2546–2557） | 只在 `DD == 3` 上跑 |

审计（`build/v2244_us4invert_audit.py`，difflib 逻辑块合并）确认：**与母包的差异恰好 3 个逻辑块**
（H1 删字节下标表倍长行、H0 一行注释、H2 整体换 `else` 支），母包侧删 14 行 / 合包侧增 60 行（净 +57 行）。
移植过来的**掩码铺设段代码行与 `v2237` 逐字相同**（29 行代码，注释除外）。

## 2. 移植的内容（逐字来自 `v2237`）

`RadiusSmallDirect` 里 `DD == 3` 的解交错，从「造 `ix` 字节偏移表 + 3 次 `Gather`」换成
「周期-3 用户掩码 + 3 次 `GatherMask`」：

```cpp
const uint32_t nw3 = (nvu * 3u + 31u) / 32u;   // ceil(3n/32) <= 192
uint32_t spw = (nw3 + 7u) & ~7u;  if (spw < 24u) { spw = 24u; }   // 8 字 = 32 B 对齐
// 3 通道各铺 24 字种子（周期 3 的三字轮换），然后**只发一次** S_V
SetFlag<HardEvent::S_V>(0);  WaitFlag<HardEvent::S_V>(0);
for (uint32_t k = 24u; k < nw3; k <<= 1) {          // 24 / 48 / 96
    const uint32_t nb = ((nw3 - k) < k) ? (nw3 - k) : k;
    Adds(ixs[k], ixs, 0, (int32_t)nb);              // 基址 96 B 的整数倍
    Adds(ixs[spw + k], ixs[spw], 0, (int32_t)nb);
    Adds(ixs[2u*spw + k], ixs[2u*spw], 0, (int32_t)nb);
    PipeBarrier<PIPE_V>();
}
GatherMask(c0, rawI, mka, true, nvu*3u, {1,1,0,0}, rsv);   // ×3（x/y/z），各自 PIPE_V 隔开
// 毒尾 [nvu, al)：标量补毒 + 一次 S_V + 整数段 Duplicate + PIPE_V（与 DD==2 支同法）
```

同时退役为 `Gather` 服务的 `ix` 字节下标表倍长：
`if constexpr (DD != 2) { Adds(ixs[sp], ixs, (int32_t)sp * st, c8); }` **删除**（表已无人读；
`ixf` 倍长保留 —— 掩码链仍读它，`L2690`/`L2718` 的 `ReinterpretCast<int32_t>()`）。

## 3. 静态红线（全绿）

| 项 | 值 |
|---|---|
| 四文件总字节 | **374 182** < 390 000（余量 15 818） |
| `CRLF` | **0** |
| `PipeBarrier<PIPE_ALL>` 全文件 | **133**（与母包相同 —— 一道都没多） |
| `PIPE_ALL`@薄路径（L2289–2930） | **0** |
| `Gather(`@薄路径 | **0** |
| `GatherMask(` | 43（母包 40 + 薄路径 3） |
| `K_MAX_SHAPE_DIM` / `PRINTF` / `getenv` | 0 / 0 / 0 |
| `currentWorkspace[0] = 0;` | 1（host 未动） |
| 32 B 全域对齐 | **ALIGN OK**（`nw3 ∈ [1,192]` 192 个点违规 0 条；`Adds` 基址 96/192/384 B） |

判题相关三点：`n=448 ⇒ nw3=42, spw=48, 1 轮`；`n=1024 ⇒ 96/96/2 轮`；`n=2048 ⇒ 192/192/3 轮`。
`3·spw` 最大 576 字 = 2304 B ≤ 8192 B（`oIX` 区）。

## 4. 四门

| 门 | v2244 | 母包 v2242 | 判读 |
|---|---|---|---|
| ① `run_suite.py`（34，`SMALL_US=false`） | **34/34 PASS** | 34/34 | ✓ |
| ② `v2225_gate.py`（34，`SMALL_US=true` 真实例化） | **34/34 PASS**（md5 复原 `02830D59…`） | 34/34 | ✓ |
| ③ `--cases=thin`（28） | **28/28 PASS** | 28/28 | ✓（`RESULT: FAIL（一次 Sort32 都没跑）` 是**该合成集不含排序路径**的固有产物，与母包逐字同） |
| ④ `--cases=thin --probe=skip`（入口探针变体） | **4/28 PASS**，红集 = 24 条 `lb-c1/c7/c8-*` | **完全相同的 24 条红** | ✓ **入口面零回退**：插 `return true` 后变红的正是"真进了 `RadiusSmallDirect`"的那些用例，两包逐条一致 ⇒ 移植没有改变谁进薄路径 |

## 5. 预期增益：**次可加**，不要线性相加

- `v2237` 单独：−0.2 ~ −0.6 µs（去掉解交错段 4 道 `PIPE_ALL` + `n=448` 少 2 轮 `Adds`）。
- `v2242` 单独：−0.4 ~ −0.6 µs（去掉毒尾/出口 2 道 `PIPE_ALL`）。
- **合包预期 −0.5 ~ −0.9 µs，而不是 −1.0 ~ −1.2**：两者省的都是"排干在飞 MTE2"的**等待**，
  而同一段在飞 DMA 只能被排干一次 ⇒ 后去掉的那道屏障本来也常被前一道的等待覆盖 ⇒ **次可加**。
  真机必须分开发、逐格比，别拿单发的 Δ 直接相加。
- **主判据（预登记）**：相对同夜 `v2242` 基线，`c7` **≥0.15 µs** ⇒ 承认叠加；`<0.1 µs` ⇒ 判定两条收益
  被同一段重叠吃掉，回滚到单发最强者（大概率 `v2242`）。
- **回滚**：`D=3` 任一格 WA / RE / `507035`（32 B 对齐是这条唯一的历史炸点）⇒ 立刻回滚 `v2242`。

## 6. 覆盖口径（诚实声明）

本机制**只有**在"进了 `RadiusSmallDirect` 且 `DD == 3`"时生效。本地门禁用的是合成 shape，
**不能**判定哪个官方格会进薄路径；按仓内已核事实（`n ∈ [64, 2048]` 是 `RadiusSmallDirect` 的入口门，
且 `nq ≤ 16` 与 `nq*fk ≤ 1024` 两道闸），官方 8 格中**确定命中**的是 `c7`（`n = 1025`、fp16、`D = 3`）；
`c1`（`n = 4097`）走不走 L6055 那一臂，需真机读数反解。⇒ 报账时**只认 `c7` 为确定受益格**。

## 7. 依赖与生成方式（防并发串味）

生成器**自包含**（不 import 任何 `build/*.py`），起名带后缀防撞：
`build/v2244_us4invert_make.py`。它先校验母包 kernel md5（`24A5B8C1…`，不符立即中止）与
"母包不含 `K_MAX_SHAPE_DIM`"，再从母包落盘文件按锚点替换。
（背景：`build/v2235_make.py` 曾在 00:07:31 被别的 agent 覆盖成另一套 `E1/E2/E3` 设计，
`import` 方式因此失效 —— 见 `v2237/NOTES.md` §4。）
