# -*- coding: utf-8 -*-
"""写 v2395-vechist / v2396-histrep 的 NOTES.md（raw LF，自检 CRLF/BOM/FFFD/控制字符）。"""
import hashlib
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
KEEP = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']


def md5f(p):
    return hashlib.md5(io.open(p, 'rb').read()).hexdigest()


def size(p):
    return len(io.open(p, 'rb').read())


def table(pkg):
    rows = []
    tot = 0
    for rel in KEEP:
        p = os.path.join(ROOT, 'ops', 'radius', pkg, rel)
        b = os.path.join(BASE, rel)
        tot += size(p)
        rows.append('| `%s` | %d | `%s` | %s |' % (
            rel, size(p), md5f(p), '同父包' if md5f(p) == md5f(b) else '**已改**（父包 %d / `%s`）' % (size(b), md5f(b)[:16])))
    return '\n'.join(rows), tot


def fill(tpl, pkg):
    tb, tot = table(pkg)
    kp = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    n = io.open(kp, encoding='utf-8', newline='').read().count('\n')
    return (tpl.replace('@@TBL@@', tb).replace('@@TOT@@', str(tot)).replace('@@LINES@@', str(n)))


A = r'''# v2395-vechist —— 阶段 2 `cidP` 缓存向量化（唯一变量）

> **一句话**：把阶段 2 里 `cidP[dst+t] = cid` 的 **790 次逐点标量 UB 存**，换成 **3 条 int32
> `Adds(dst, u.cidA, 0)`**（8 lane 对齐段）+ 余数标量。输出**逐位相同**。预期 **−0.75 %（c4）/
> −1.12 %（c6）** ⇒ **落在 lead 的 `<2 %` 排除线内：本包不单独发炮**。
> `cAcc[cid]++` 的标量读-改-写**故意不动** —— 向量化它的价目见 §4，**结构上更贵**。

## 1. 血统

父包 `ops/radius/v2335-us4-fma`（未改一个字节），本包为整目录副本 + 只改 `op_kernel/radius.cpp`。

| 文件 | 本包字节 | 本包 md5 | 关系 |
|---|---|---|---|
@@TBL@@

四文件合计 **@@TOT@@ B** < 390 KB（399 360 B）；kernel `@@LINES@@` 行（父包 6102 行）；
`\r\n`=0、BOM=0、`\ufffd`=0、控制字符=0。

## 2. 唯一变量（精确到行，附原文片段）

### 2.1 父包原文（`v2335-us4-fma` L4548–4553，点侧；L4567–4572，查询侧，逐字）

```cpp
        const int32_t pb0 = (int32_t)(st - p0);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = u.cidA.GetValue((uint32_t)t);
            u.cAcc.SetValue((uint32_t)cid, u.cAcc.GetValue((uint32_t)cid) + 1.0f);
            if (cidCache) { cidP.SetValue((uint32_t)(cidBase + pb0 + t), cid); }
        }
...
        const int32_t qb0 = (int32_t)(st - q0);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = u.cidA.GetValue((uint32_t)t);
            u.qAcc.SetValue((uint32_t)cid, u.qAcc.GetValue((uint32_t)cid) + 1.0f);
            if (cidCache) { cidP.SetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t), cid); }
        }
```

**唯一变量**：只把 `if (cidCache) { cidP.SetValue(...) }` 这一句换掉。`cAcc/qAcc` 的读-改-写、
`u.cidA` 的读、`cidCache` 的算术、任何 DMA/向量 op 一概不动。

### 2.2 本包（L4549–4571 点侧、L4586–4600 查询侧）

```cpp
        if (cidCache) {
            const int32_t len8 = len & ~7;
            if (len8 > 0) {
                Adds(cidP[(uint32_t)(cidBase + pb0)], u.cidA, (int32_t)0, (uint32_t)len8);
                PipeBarrier<PIPE_V>();
            }
            for (int32_t t = len8; t < len; ++t) {
                cidP.SetValue((uint32_t)(cidBase + pb0 + t), u.cidA.GetValue((uint32_t)t));
            }
        }
        // `cAcc[cid]++` 保持不变：价目见 §4。
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = u.cidA.GetValue((uint32_t)t);
            u.cAcc.SetValue((uint32_t)cid, u.cAcc.GetValue((uint32_t)cid) + 1.0f);
        }
```

### 2.3 为什么逐位相同（三条，缺一不可）

1. **语义**：`cidP[cidBase+pb0+t] = cid` 逐 t 展开就是「把 `u.cidA[0,len)` 拷到 `cidP[cidBase+pb0 ..)`」。
   `u.cidA` 是 `LocalTensor<int32_t>`、长度 `pblk`（`RadiusCsrUB` L3694），且 `cid` 恒等于
   `u.cidA.GetValue(t)`（父包同一行就写着）⇒ 源平面与旧值**逐 lane 同源**。
2. **算术**：整数 `x + 0` 无舍入、无溢出。`Adds(dst, src, (int32_t)0, n)` 是本仓真机已跑的形态
   （`Adds(ixi[sp], ixi, (int32_t)sp, c8)` L3033 一族；AGENTS §0.5 第 1 条：`Adds<int32>` 是活的，
   v719-tabdouble 判题 8/8 Pass）。
3. **边界（这条最要命）**：向量写**按 32 B 落盘、不按 `calCount` 截断**（AGENTS §4 第 1 条）。
   若直接写 `len`，硬件会写 `ceil(len/8)*8` lane；`cidP` 宿主是 `u.dd`（`oDD`..`oTM` =
   `oPJ+pcap*4`..`+pcap*4`，`RadiusCsrUB` L3626-3631），**多写 1 个 32 B 块就落进 `u.tmp`**。
   故：
   - 向量段一律 **`len & ~7`**（8 lane 的整数倍 ⇒ 不会有多余 lane）；
   - 余数 `[len8, len)` 仍走标量，地址与父包完全一致；
   - 覆盖范围**不越过** `[cidBase, cidBase+npt+nq)`（`cidCache` 本来就保证这一点）。

### 2.4 为什么不是已封方向

- 不是「造表向量化」（那是 `v365/370/371/640` 那族，**表本身**的构造），这里是**一份现成平面的连续拷贝**；
- 不是「写端攒批 / 空槽预填」（那是输出侧 GM 写，AGENTS §0.5 第 4 条）；
- 不是「换算法族」：直方图本体一字未动（§4 论证了它不能向量化）。

## 3. 价目（省多少串行访问、加多少向量 op）

### 3.1 省掉的串行访问（静态可数，不依赖探针）

每迭代父包是 **4 次 UB 标量访问**：`cidA.Get`、`cAcc.Get`、`cAcc.Set`、`cidP.Set`。

| 用例 | 每核标量迭代 `V = npt+nq` | 其中 `cidP.Set` | 改后 |
|---|---|---|---|
| c4（`n=24025/40≈600`，`m=7585/40≈190`） | **790** | **790 次存** | 0 次存 + 3 条 `Adds` + ≤14 次余数 |
| c6（`n=5184/40≈130`，`m=15232/40≈381`） | **511** | **511 次存** | 0 次存 + 2 条 `Adds` + 0 次余数 |

### 3.2 加上的向量 op（`总计` 是确定性计数器，见 §8）

- 本仓价：UB 标量访问 **7.4 cycle/次**（`v867`/`v886`/`celltab`，`OPLAW.md` §2）；向量 op 按
  **0.156 cycle/lane**。
- c4：省 `790 × 7.4 = 5 846` cycle；加 `784 lane × 0.156 = 122` cycle ⇒ **净 −5 724 cycle**。
  以 c4 `763 875 cycle/核`（laneprobe 口径）为分母 = **−0.75 %**。
- c6：省 `511 × 7.4 = 3 781`；加 ≈ `511 lane × 0.156 = 80` ⇒ **净 −3 701 cycle / 337 500 = −1.10 %**。

### 3.3 仪器给出的唯一正面验证（这条可信，因为它是确定性的）

`python -X utf8 -B build/laneprobe.py`，**父包 vs 本包**：

| 量 | 父包 | 本包 | Δ |
|---|---|---|---|
| `总计`（全局 40 核） | 73 428 | **73 548** | **+120 = +3.0 op/核** |
| `lane`（每核） | 722 992 | **723 776** | +784 = +19.6 lane/核 |

**+3 op/核正是预测值**：点侧两批（512、88，均 8 对齐）⇒ 2 条 `Adds`；查询侧一批 190 lane
（`190 & ~7 = 184`）⇒ 1 条 `Adds` + 6 次标量余数。**逐批对上了，说明改动就在它该在的地方。**

## 4. 为什么不向量化 `cAcc[cid]++`（价目 + 三条否证）

**结构性事实**：每核要放进桶里的元素 ***比桶还少***：c4 `V = 790`，而桶数
`B = C = 1024`（`RadiusCsrUB` L3617 注释逐字：「`ccap = (DD == 2) ? 1280 : 1736` //
格数上限（**2D C=1024** / 3D C=1728 ⇒ 表容 1736）」；c6 同理 `V = 511`）。

标量版实价（按本仓 7.4）：`790 × 4 × 7.4 = 23 384 cycle`（点+查询合计 790 迭代）

- **方案①「按桶扫」（lead 提议的 `Duplicate+CompareScalar+GatherMask+ReduceSum`）**：
  每桶 = 1 `CompareScalar`（600 lane = 2 个 512-lane 发射）+ 1 `ReduceSum` ⇒
  `1024 桶 × 2 op × 600 lane × 0.156 ≈ 191 700 cycle`（按 512-lane 发射粒度算 ≈ 327 000）
  ⇒ **是标量版的 8–14 倍**。
  ⚠️ lead 原文「`C ≤ 1024`，扫 1024 桶只需 `1024/512 = 2` 轮 512 lane，比 790 次串行便宜 100 倍」
  **少算了 512 倍**：铺进 lane 的是**点**（每桶都要把全部 600 个点比一遍），桶本身**没有**进 lane。
  真正的轮数 = `B × ⌈V/512⌉ = 1024 × 2 = 2 048 个向量 op`。
- **方案②「按点扫」**（把 `cid` 广播成标量、桶号 ramp 进 lane，每点 2 op × `⌈C/512⌉ = 2` 块）：
  `600 × 2 × 2 × 512 × 0.156 ≈ 191 700 cycle` ⇒ 同档，**更贵**。
  交叉点：`V×⌈C/512⌉×2×80 < V×4×7.4` ⇒ **`C < 95` 才划算**；而 shHist arm 的门是
  `const bool shHist = (!useHalo) && (C >= 256) && ((C & 7) == 0);`（父包 L4585 / 本包 L4612）
  ⇒ **在这个 arm 里结构上不可能**。
- **方案③ 排序 + RLE**（`Sort32/MrgSort` → 相邻比较 → `Adds` 前缀和 → `GatherMask` 取段末）：
  排序本身只要 ~40 条 op（按 v2389 反解 ~20 cycle/条 ⇒ ~800 cycle，**这不算贵**），
  但 **没有 scatter 原语** ⇒ 段长仍得**逐桶标量 `SetValue`**。非空桶数
  `D_c = 1024·(1 − e^{−600/1024}) ≈ 455` ⇒ 散写从 `600×2 = 1 200` 次降到 `455×2 = 910` 次，
  **只省 290 次 = 2 146 cycle**，扣掉排序 ~800 ⇒ **净 ≈ −1 350 cycle = −0.18 %**。
  c6（`V=511`、`D_c ≈ 1024(1−e^{−511/1024}) ≈ 402`）几乎不省。

⇒ **结论：不向量化。** 天花板不是算法，而是「桶数 > 元素数」这个形状 + 没有 scatter 原语。
真要动它，正确方向是**改直方图的表示**（例如按 40 核分片直接铺进 `gPH`，省掉稠密表的转置），
那是阶段 3 的重写、归 lead 的排序臂，本包不碰。

## 5. 预登记判据（照 lead 口径）

- **P1 兑现线**：c4 **或** c6 单格 ≥ **−5 %**（`422.002 → ≤400.9`，`416.792 → ≤395.95`）才算兑现。
- **P2 排除线**：`<2 %` 即排除。
- **模型预测 −0.75 %（c4）/ −1.12 %（c6）⇒ 两格都落在 P2 排除线内。**
- **⇒ 本包的自我裁决：不发。** 它的价值是「把 `cidP` 这条 790 次标量存的账**清掉**」，
  以及证明这个方向的天花板只有 ~1 % —— 防止再有人为它花额度。
- 若日后与别的正向改动**合并**发炮，它不增加任何语义风险（34/34 逐字节 + c4/c6 PASS 已证）。

## 6. 门禁原始输出

```
# python -X utf8 -B build/v2202_suite/run_suite.py v2395-vechist
用例 34/34 PASS
排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个
单元自检(Sort32/MrgSort 语义, 绕过 kernel): PASS  编译 0.42 s + 运行 0.15 s
RESULT: PASS

# python -X utf8 -B build/laneprobe.py v2395-vechist
c4-n24025-m7585-k64-f32      PASS       28951060      43831    660.5   1205.04     0.1589
    [LOCAL COUNT] csrok=40 csrno=0 nbatch=None poolg=1047 spok=1047 dc=136529 gmsk=6020
    [逐原语指令预算] 总计 73548 条（全局，40 核合计）
c6-n5184-m15232-k17-f32      PASS       15177136      35136    432.0   2927.69     0.1922
    [LOCAL COUNT] csrok=40 csrno=0 nbatch=None poolg=2 spok=2 dc=99356 gmsk=7082
    [逐原语指令预算] 总计 76917 条（全局，40 核合计）
```

`c4/c6` 的 `csrok=40`（CSR 臂 40/40 核）、`poolg=1047 / spok=1047`（池排序臂真跑）与父包一致。

## 7. 对「标量直方图 = c4 的 44 %」的算术否证

（背景：`v2390-msfloor` 把 `RadiusGlobalCSR` 的 cell 循环整块 `break`，判题仍 8/8 Pass、c4 422.371
≈ 基线 422.002 ⇒ 那段**没执行**；于是「79 % 无归属」被重新归到阶段 2 的两条标量直方图上。）

1. **量级对不上**：44 % × 763 875 = 339 000 cycle ÷ 790 迭代 = **429 cycle/迭代**；
   每迭代 4 次访问 ⇒ **107 cycle/次 UB 标量访问**（若按 lead 的 3 次算则 143）。
   本仓价目里 UB 标量访问是 **7.4**，GM 标量读才 **73** ⇒ 该假设要求 **UB 标量访问比 GM 标量读还贵
   1.5–2 倍**，与本仓所有价目矛盾。
2. **上界**：即使给每次迭代额外罚一次满档依赖停顿（100 cycle/迭代，等于把 4 KB 常驻 UB 表当
   缓存缺失打），`790 × 100 = 79 000` = **10.3 %**；按 30 cycle/迭代算是 **5.7 %**。
   ⇒ 这个 loop 的**合理上界是 6–10 %**，不是 44 %。
3. **c6「几乎 100 %」也过不去**：需要 `337 500 × 1.0 / 511 = 660 cycle/迭代` = **165 cycle/次访问**
   （比 GM 标量读贵 2.3 倍）。
4. **`v2390-msfloor` 本身不提供价目**：8/8 Pass 只证明「那段没跑」，不证明「那段便宜或贵」。
   用「break 之后仍然 Pass」去推断某段的耗时是**无效推理**（见 §8 与 `v2396-histrep`）。

## 8. ⚠️ 新硬事实：`[LOCAL COUNT]` / 「真标量」计数器**不确定**，不能用于归因

同一份父包字节（`v2335-us4-fma`，md5 未变）连跑三次：

| 量 | 跑 1 | 跑 2 | 跑 3 | 重复性 |
|---|---|---|---|---|
| `dc`（DataCopy 计数） | 141 764 | 141 285 | 142 500 | **±0.4 %** |
| `gmsk` | 6 344 | 6 352 | 6 226 | ±1 % |
| 每核 `get+set` | 65 180 | 64 369 | 61 772 | **±5 %** |
| 「真标量」（扣 Gather lane 后） | 7 494 | 6 683 | **4 086** | **差 1.8 倍** |
| `总计` | 73 428 | 73 428 | 73 428 | **完全一致** |
| `lane` | 722 992 | 722 992 | 722 992 | **完全一致** |

⇒ 这些计数来自 `RadiusProbeHook` 的 **40 核非原子读-改-写**（丢更新），**不是测量**。

后果（都成立）：
- 我 v2386 那份报告里引用的 `每核 DataCopyPad=13.8 次 / 2.4 %` 本身就是**这个计数器的输出** ⇒
  连「分母」都不可信（lead 已采信 §22.4 口径错）；
- 任何「各相位占比」如果建立在 `dc/gmsk/get+set/真标量` 上，都在噪声里；
- 我上一份报告里的「真标量 = −3 802 次」（负数）就是这个竞态的直接产物。
- **唯一可信的本地量**：`总计`、`lane`、逐用例 PASS/字节、以及真实 µs。

## 9. 复现

```bash
python -X utf8 -B build/v2395_build.py build      # 由父包生成本包（幂等）
python -X utf8 -B build/v2202_suite/run_suite.py v2395-vechist
python -X utf8 -B build/laneprobe.py v2395-vechist
```
'''
A = fill(A, 'v2395-vechist')

B = r'''# v2396-histrep —— 阶段 2 两条标量直方图的**复跑探针**（仪器包，不是优化包）

> **一句话**：把阶段 2 的「点直方图」「查询直方图」两段**逐字再跑一遍**，累计写进一张**丢弃表**
> `scr`；真实的 `u.cAcc / u.qAcc / cidP / gPH / gQH` 一个字节都不动 ⇒ **输出逐位相同**（34/34 已证）
> ⇒ 判题机上 8/8 Pass 仍然成立 ⇒ **Δµs 就是这两段直方图的边际价**。
> 这是「79 % 无归属」这条线索上**唯一能给出价目的一炮**。

## 1. 血统

父包 `ops/radius/v2335-us4-fma`（未改一个字节）。本包 = 整目录副本 + 只改 `op_kernel/radius.cpp`。

| 文件 | 本包字节 | 本包 md5 | 关系 |
|---|---|---|---|
@@TBL@@

四文件合计 **@@TOT@@ B** < 390 KB；kernel `@@LINES@@` 行；`\r\n`=0、BOM=0、`\ufffd`=0、控制字符=0。

## 2. 唯一变量（精确到行）

| 段 | 行 | 内容 |
|---|---|---|
| 点侧复跑 | **L4555–4581** | 对 `p0..p1` 再走一遍 `RadiusCsrLoadPts` + `RadiusCsrCidInt` + 标量 `scr[cid]++` |
| 查询侧复跑 | **L4601–4627** | 对 `q0..q1` 同上（`a.y`） |

锚点：插在父包 `DataCopyPad(gPH[...])`（点）/ `DataCopyPad(gQH[...])`（查询）**之前**，
即「把上面这段直方图整段再跑一遍」，其余一字未动。

```cpp
    {  // [v2396] 探针作用域
    const bool repOK = (DD == 2) && ((int32_t)(5 * RadiusCsrUB<DD>::pblk) + C <= (int32_t)RadiusCsrUB<DD>::pcap);
    if (repOK) {
        LocalTensor<float> scr = u.ppz[(uint32_t)(5 * RadiusCsrUB<DD>::pblk)];
        Duplicate(scr, 0.0f, (uint32_t)C);
        PipeBarrier<PIPE_V>();
        for (int64_t rs = p0; rs < p1; rs += (int64_t)RadiusCsrUB<DD>::pblk) {
            ... RadiusCsrLoadPts / RadiusCsrCidInt ...
            for (int32_t t = 0; t < rl; ++t) {
                const int32_t cid = u.cidA.GetValue((uint32_t)t);
                scr.SetValue((uint32_t)cid, scr.GetValue((uint32_t)cid) + 1.0f);
            }
        }
        // scr 到此丢弃（不参与任何后续计算）
    }
    }
```

### 2.1 为什么输出逐位不变（三条）

1. 复跑的**唯一写目标**是 `scr`；`u.cAcc / u.qAcc` 只被读（同父包一样，只在真实那段被写）。
2. `scr` 落在 `u.ppz[5*pblk .. 5*pblk+C)`：`ppz` 在 **DD==2 全程是死区**（只有 DD==3 才读写
   `pz = u.ppz`，父包 L3648-3649 逐字：「`DD==2`：`ppz`（`[oPZ, oPJ)` = 16 KB）在 `D=2` 全程是
   **死区**」；v2386 NOTES §2-C 已把 `ppz` 的 5 处读写全部核到 DD==3）。且
   `5*512 + 1024 = 3584 ≤ pcap = 4096` ⇒ 连形式上的越界都没有（`repOK` 就是这条断言）。
3. `u.cidA / u.raw / u.halves` 是**每批临时量**，阶段 2 之后不再被读（缓存路径已把 cid 落进
   `cidP`）。复跑重写它们无副作用。
4. `gPH/gQH` 的写、`syncAll()` 的位置、任何 DMA 的先后**全部未动**。

## 3. 预登记判据（**双向**，一炮定生死）

**硬前提**：8/8 Pass。任何 WA / RE ⇒ 仪器作废、读数一律不采信（`v2390-msfloor` 的教训）。

| 分支 | 读数 | 结论 |
|---|---|---|
| **P1 否证** | c4 **≤ +8 %** 且 c6 **≤ +8 %** | 两段直方图合计 ≤8 %（Δ 还是**下界**，≈真价 60–85 %）⇒ 真价 ≤10 % ⇒ **「44 % / 100 %」假设否证**，79 % 不在阶段 2 |
| **P2 采信** | c4 **≥ +20 %** 或 c6 **≥ +30 %** | 标量直方图确为主成本 ⇒ 值得继续（那时才轮到排序/RLE 折衷，见 v2395 NOTES §4 的 −0.18 % 天花板） |
| **P3 中间带** | 8 % < Δ < 20 % | 判为「次成本 3–15 %」，**仍不足以认领 79 %** |

**为什么分离度够**：模型预测 c4 **+2.3 %**、c6 **+3.4 %**（§4），与 P2 门槛差 **8–9 倍**，
单发即可判，不需要重复。

## 4. 模型预测（`[UNVERIFIED]`，只有依据，不是实测）

| 用例 | 每核 `V` | 标量访问 `3V`（get,get,set） | cycle @7.4 | 向量+DMA | 合计 / 分母 | 预期 |
|---|---|---|---|---|---|---|
| c4 | 790 | 2 370 | 17 538 | ≈320 | 17 858 / 763 875 | **+2.34 %** |
| c6 | 511 | 1 533 | 11 344 | ≈250 | 11 594 / 337 500 | **+3.44 %** |

依据：UB 标量 7.4 cycle/次（`v867/v886/celltab`）、向量 0.156 cycle/lane、DMA 4.8 KB/核。
若 lead 的假设成立（c4 44 % / c6 近 100 %），这两格应见 **+44 % / +100 %**。

## 5. 本地读数（校正性验证，非性能证据）

父包 → 本包，`laneprobe`：

| 量 | 父包 | 本包 | Δ |
|---|---|---|---|
| c4 `总计`（全局 40 核） | 73 428 | **75 668** | +2 240 = **+56 op/核** |
| c4 `lane`（每核） | 722 992 | **739 265** | **+407 lane/核** |
| c6 `总计` | 76 837 | **78 357** | +1 520 = **+38 op/核** |
| c6 `lane` | — | 390 158 | — |

`+56 op/核` 与「多点侧 2 批 + 查询侧 1 批 = 3 次 `CidInt` + 2 次 `Duplicate(C)`」吻合 ⇒ 复跑段
**确实执行了**（这正是 `v2390-msfloor` 缺的那条自证：仪器必须自带执行计数）。

## 6. 门禁原始输出

```
# python -X utf8 -B build/v2202_suite/run_suite.py v2396-histrep
用例 34/34 PASS
排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个
单元自检(Sort32/MrgSort 语义, 绕过 kernel): PASS
RESULT: PASS

# python -X utf8 -B build/laneprobe.py v2396-histrep
c4-n24025-m7585-k64-f32      PASS       29570600      52888    559.1   1230.83     0.1623
    [LOCAL COUNT] csrok=40 csrno=0 nbatch=None poolg=1047 spok=1047 dc=202834 gmsk=6608
    [逐原语指令预算] 总计 75668 条（全局，40 核合计）
c6-n5184-m15232-k17-f32      PASS       15606320      33595    464.5   3010.48     0.1976
    [LOCAL COUNT] csrok=40 csrno=0 nbatch=None poolg=2 spok=2 dc=134646 gmsk=6829
    [逐原语指令预算] 总计 78357 条（全局，40 核合计）
```

**34/34 逐字节相同**是本包最关键的一条：它证明复跑对输出零影响 ⇒ 判题 8/8 Pass 的前提成立。

## 7. 已知局限（必须与读数一起看）

1. **Δµs 是下界**：真实那两段还多 790 次 `cidP.SetValue`（复跑省了），故真价 ≈ Δµs + ≤2.3 %(c4)。
   用下界做**否证**是安全的（若下界都 ≤8 %，真价 ≤10 %），做**采信**则偏保守。
2. **只在 `DD == 2` 开**：c5（D=3）零增量 ⇒ **不能用它的读数否证 c5**；`DD==3` 的 UB 尾部
   没有 4 KB 富余（`ubEnd = cidIOff + 5*pblk*4` 正好收尾），要覆盖 c5 得另找死区。
3. `scr` 与 `cAcc` **不同地址但同在 UB 热区**，两者都是 4 KB 常驻表，命中行为同构。
4. 复跑会**暖掉** GM 上的 `a.x / a.y` 读通道（第 2 遍可能更快）⇒ 再次压低 Δ ⇒ 仍偏保守。

## 8. 复现

```bash
python -X utf8 -B build/v2396_build.py build        # 由父包生成本包（幂等）
python -X utf8 -B build/v2202_suite/run_suite.py v2396-histrep
python -X utf8 -B build/laneprobe.py v2396-histrep
```
'''
B = fill(B, 'v2396-histrep')

for pkg, text in [('v2395-vechist', A), ('v2396-histrep', B)]:
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'NOTES.md')
    io.open(p, 'w', encoding='utf-8', newline='').write(text)
    b = io.open(p, 'rb').read()
    s = b.decode('utf-8')
    ctrl = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
    print('%-16s NOTES %6d B  CRLF=%d  BOM=%s  FFFD=%d  ctrl=%d  md5=%s'
          % (pkg, len(b), b.count(b'\r\n'), b[:3] == b'\xef\xbb\xbf', s.count('\ufffd'),
             len(ctrl), hashlib.md5(b).hexdigest()))
