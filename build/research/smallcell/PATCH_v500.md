# 第一发的逐行改法（`v500-smallcell`）—— 造表 1024 写 ⇒ 128 写

> 唯一变量：**表长 `T`（`ntab = min(n, T)`）** + 装载段按 `T` 分块（`T=256`）。
> **扫描段（L1232 之后）、写端、`Duplicate`、路由、host、tiling 一字不动。**
> 血统：`ops/radius/v468-mixaiv`，内核 md5 `473BE1DA0185CCBD90AF6C8BBD6CC6F2`。
> 所有时间 `[UNVERIFIED]`；机制依据见 [REPORT.md](REPORT.md) §1/§5。

## 0. 为什么不是已封方向

- 不是 `NB=512`（`v381`，已实测 c4 +98%/c5 +111%）：那条**连扫描粒度一起改**，本改法**只切装载段**，扫描仍是整块 `NB=2048`。
- 不是免表（`v380-notab` `NRC_GM_PLANE=1`，实测 0.29×/0.41×/0.81×）：不引入任何跨步 DMA。
- 不是向量化造表（4 个 API 5 连 RE）：仍是标量 `SetValue`，**只是少写 896 次**。
- 语义零漂移：`Gather` 的 `base ∈ {0,4,8}` 与表项 `e·DD·4` 逐位不变，只是 `e` 的定义域从 `[0,2048)` 缩到 `[0,256)`，
  由 `dst` 偏移 `c·T` 承接。**表项最大值 255×12 = 3060 B，远小于已证上限 24 564 B**（比现状更保守）。

## 1. 改点 A —— 表长（L1109）

```cpp
// 改前
const uint32_t ntab = (uint32_t)((n < NB) ? n : NB);
// 改后（唯一新增常数 T；T 必须是 64 的倍数、且 T*DD*4 与 T*4 都是 32 B 倍数 ⇒ T ∈ {64,128,256,512}）
constexpr int64_t T = 256;                      // ← 唯一旋钮
const uint32_t ntab = (uint32_t)((n < T) ? n : T);
```
造表循环（L1122）不动 ⇒ 写次数 `ntab/2`：2048→1024 写，256→**128 写**。

## 2. 改点 B —— 装载段分块（L1200 `#else` 分支，即 `!NRC_GM_PLANE`）

把 L1201–1224 那一段（一次 `DataCopy` + 一次 `Cast` + 3 次 `Duplicate` + 3 次 `Gather`）
拆成「3 次 `Duplicate` 在块外一次」+「`for` 块内：`DataCopy`/`Cast` → `Gather(base=c·T)`」：

```cpp
Duplicate(c0, GRID_FAR, (uint32_t)NB);
Duplicate(c1, GRID_FAR, (uint32_t)NB);
if (DD == 3) { Duplicate(c2, GRID_FAR, (uint32_t)NB); }
PipeBarrier<PIPE_V>();
for (int64_t cbase = 0; cbase < valid; cbase += T) {
    const int64_t vc  = ((valid - cbase) < T) ? (valid - cbase) : T;
    const int64_t off = (nbase + cbase) * DD;              // 元素偏移，恒 (cbase*DD*4) B 的整数倍
    if (FP16) {
        const uint32_t nfh = (uint32_t)(((vc * DD) + 15) & ~((int64_t)15));
        DataCopy(rawH, gxh[(uint32_t)off], nfh);
        SetFlag<HardEvent::MTE2_V>(0);  WaitFlag<HardEvent::MTE2_V>(0);
        Cast(raw, rawH, RoundMode::CAST_NONE, (int)(((vc + 63) / 64) * 64 * DD));
    } else {
        const uint32_t nf8 = (uint32_t)(((vc * DD) + 7) & ~((int64_t)7));
        DataCopy(raw, gx[(uint32_t)off], nf8);
        SetFlag<HardEvent::MTE2_V>(0);  WaitFlag<HardEvent::MTE2_V>(0);
    }
    const uint32_t d0 = (uint32_t)cbase;                  // dst 偏移：cbase*4 B（T=256 ⇒ 1024 B，32 B 对齐）
    Gather(c0[d0], raw, ix, 0u, (uint32_t)vc);
    Gather(c1[d0], raw, ix, 4u, (uint32_t)vc);
    if (DD == 3) { Gather(c2[d0], raw, ix, 8u, (uint32_t)vc); }
    PipeBarrier<PIPE_V>();
    // ★必须加：下一块的 DataCopy 会覆盖 raw，而 Gather 还在读 raw ⇒ V 才能放 MTE2。
    //   本内核已用 6 处 V_MTE2（不是新形态），与 L1198/L1209 的 MTE2_V 配对。
    SetFlag<HardEvent::V_MTE2>(0);  WaitFlag<HardEvent::V_MTE2>(0);
}
```

⚠️ 这一条是**块内循环新造出来的依赖**（原代码每块只 load 一次、靠块尾的 `PipeBarrier<PIPE_ALL>` 与
`SetFlag<V_S>/<MTE3_S>` 顺带隔开）。**漏掉它 = 读到半覆盖的 `raw` = 偶发 WA**，是本改法唯一的新增风险点，
也是 `_suite_vec` 能抓的那一类（异步 DMA 塞进循环）。

## 3. 判据（按顺序，缺一步不准发炮）

1. `python -X utf8 -B build\_suite_vec.py v500-smallcell` ⇒ **29/29**（`n=256/257/1025/2048/2049/4097/16385` × D=2/3 × fp32/fp16 全覆盖）。
2. `python -B handoff/gpt/tools/check_scope.py --check` ⇒ `RESULT: SCOPE OK`（新包须自带 `NOTES.md`，sid 写「未发」）。
3. devlab 真机 `rc=0` + **OUTBIN 与 `v468` 逐字节对拍**（`v383/v384` 是双门全绿仍 WA ⇒ OUTBIN 不可省）。
4. 本机积压尺 `HBK=8`、`RUNS=6`：**c3 必须 71.3 → ≤68.5（−4%）**；这是唯一有分辨率的读判格。
   若 c3 不降 ⇒ 5.2 ns/写的模型错，**整条线就地作废**，不要再去调 `T`。
5. 台上预期（`[UNVERIFIED]`）：c1 18.163→~13.5、c7 22.053→~18.6、c8 19.157→~15.7、c3 71.3→67.6，
   均分 `+1.0~+1.4`；**c2 走标量链，预期 no-op**（若 c2 变动 >1% ⇒ 说明它其实进了向量臂，须记进档案）。

## 4. 失败模式与兜底

| 症状 | 原因 | 兜底 |
|---|---|---|
| c4/c5/c6 任一 +1% | `n≫NB` 的格子仍每块 1 次 `DataCopy`，未受影响；若真变慢只可能是 `T` 引入的额外分支 | `T=512` |
| WA | 尾块 `vc < T` 的 64/16 对齐没处理 | 对照 `al` 的现写法：`CompareScalar` 仍用块级 `al`（未改），本改法只影响 `[0,valid)` 的覆盖 |
| 本机没有改善但语义 PASS | 造表其实不在关键路径（`Gather` 等待把表的时间藏起来了） | 说明 §1 的模型错，转去打 **H3（tiling）** |
