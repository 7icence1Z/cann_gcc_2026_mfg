# v2396-histrep —— 阶段 2 两条标量直方图的**复跑探针**（仪器包，不是优化包）

> **一句话**：把阶段 2 的「点直方图」「查询直方图」两段**逐字再跑一遍**，累计写进一张**丢弃表**
> `scr`；真实的 `u.cAcc / u.qAcc / cidP / gPH / gQH` 一个字节都不动 ⇒ **输出逐位相同**（34/34 已证）
> ⇒ 判题机上 8/8 Pass 仍然成立 ⇒ **Δµs 就是这两段直方图的边际价**。
> 这是「79 % 无归属」这条线索上**唯一能给出价目的一炮**。

## 1. 血统

父包 `ops/radius/v2335-us4-fma`（未改一个字节）。本包 = 整目录副本 + 只改 `op_kernel/radius.cpp`。

| 文件 | 本包字节 | 本包 md5 | 关系 |
|---|---|---|---|
| `op_kernel/radius.cpp` | 343897 | `eb0e5fd1afe8db5e8804ac3990bf4fdd` | **已改**（父包 340492 / `6c4387b2b496c775`） |
| `op_kernel/radius_tiling.h` | 1562 | `1036a15004028cf2b3069319c56a7618` | 同父包 |
| `op_kernel/tiling_key_radius.h` | 3430 | `afada4ae46bf3485043760dd0bd40bde` | 同父包 |
| `op_host/radius.cpp` | 22801 | `3a9117f4cbec71b55c9dc38203abcd38` | 同父包 |

四文件合计 **371690 B** < 390 KB；kernel `6156` 行；`\r\n`=0、BOM=0、`\ufffd`=0、控制字符=0。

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
