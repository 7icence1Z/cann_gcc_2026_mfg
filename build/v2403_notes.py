# -*- coding: utf-8 -*-
"""v2403-recheckrep 的 NOTES.md 生成器（raw LF；自带体检）。

所有数字都在这里算，避免正文手抄出错；写完后回读校验 CRLF/BOM/FFFD/控制字符。
用法： python -X utf8 -B build/v2403_notes.py
"""
import hashlib
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2403-recheckrep'
BASE = 'v2335-us4-fma'
KREL = 'op_kernel/radius.cpp'
KEEP = [KREL, 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']

# ---- 量出来的原始数（laneprobe，40 核合计；`lane`/`总计` 是 atomic 计数器 ⇒ 可重复）----
P = {  # 父包
    'c4': dict(lane=28919700, vec=44290, tot=73428, adds=27391, add=9998, mul=2368, us=424.375),
    'c6': dict(lane=15156912, vec=30131, tot=76837, adds=39602, add=6162, mul=3004, us=185.147),
}
M = {  # 本包
    'c4': dict(lane=38221460, vec=54656, tot=91790, adds=42561, add=11062, mul=4496),
    'c6': dict(lane=20326832, vec=49174, tot=111447, adds=70066, add=7544, mul=5768),
}
NQ = {'c4': 7585, 'c6': 15232}     # m
BN = 40
LPC = 0.156                        # 房规 lane 价


def sp(x):
    """千位分隔（普通空格），只用于正文可读性。"""
    return '{:,.0f}'.format(x).replace(',', ' ')


def derive(c):
    d = {k: M[c][k] - P[c][k] for k in ('lane', 'vec', 'tot', 'adds', 'add', 'mul')}
    d['bat'] = d['mul'] // 2                       # ΔMul = 2·批数
    d['snb'] = d['adds'] // 2                      # ΔAdds = 2·Σnb
    d['nb'] = d['snb'] / float(d['bat'])           # nb 均值
    d['cyc'] = P[c]['us'] * 1800.0                 # 每核 cycle 预算
    d['dlpc'] = d['lane'] / float(BN)              # Δlane/核
    d['dopc'] = d['tot'] / float(BN)               # Δ指令/核
    d['snal'] = d['dlpc'] / 5.0                    # = Σ(nb·al)/核 ⇒ 距离链 5 个 w
    d['al'] = d['snal'] / (d['snb'] / float(BN))   # al 加权均值
    d['w'] = d['snal'] / (d['bat'] / float(BN))    # 每批 w 均值
    d['pct'] = 100.0 * d['dlpc'] * LPC / d['cyc']
    d['pct_op'] = 100.0 * d['dopc'] * 20.0 / d['cyc']
    return d


D4, D6 = derive('c4'), derive('c6')

# c4 全 ∝al 阶段的分解（每核）
DEC = []
for nm, lanes, note in [
    ('距离链（本包实测量到的就是它）', D4['dlpc'], '2nb·al + 3w = 5w'),
    ('`CompareScalar(dB, a.r2, LE, w)`', D4['snal'], 'w lane'),
    ('`Duplicate(u.dd, -1.0f, w)`（压实预填）', D4['snal'], 'w lane'),
    ('`GatherMask` × nb（按 lane 计价，见 §6.2 注）', D4['snal'], 'nb·al'),
    ('池投毒 `Duplicate × 4`（ppx/ppy/ppz/ppj）', 4.0 * D4['al'] * D4['bat'] / float(BN), '4·al/格'),
    ('`Duplicate(u.row32, -1, nb·kk8)`', D4['snb'] * 64.0 / float(BN), 'nb·64'),
]:
    DEC.append((nm, lanes, lanes * LPC, 100.0 * lanes * LPC / D4['cyc'], note))
SUM_L = sum(x[1] for x in DEC)
SUM_C = sum(x[2] for x in DEC)
SUM_P = sum(x[3] for x in DEC)


def md5(b):
    return hashlib.md5(b).hexdigest()


def build_table():
    rows = ['| 文件 | 本包字节 | 本包 md5 | 父包 |', '|---|---|---|---|']
    tot = 0
    for rel in KEEP:
        b = io.open(os.path.join(ROOT, 'ops', 'radius', PKG, rel), 'rb').read()
        bb = io.open(os.path.join(ROOT, 'ops', 'radius', BASE, rel), 'rb').read()
        tot += len(b)
        rows.append('| `%s` | %s | `%s` | %s |' % (
            rel, sp(len(b)), md5(b),
            '**已改**（父包 `%s`）' % md5(bb) if b != bb else '逐字节相同 `%s`' % md5(bb)[:8] + '…'))
    return '\n'.join(rows), tot


def dec_table():
    rows = ['| 构件（c4，每核） | lane/核 | cycle @0.156 | 占 763 875 | 口径 |', '|---|---|---|---|---|']
    for nm, lanes, cyc, pct, note in DEC:
        rows.append('| %s | %s | %s | %.2f %% | %s |' % (nm, sp(lanes), sp(cyc), pct, note))
    rows.append('| **合计** | **%s** | **%s** | **%.2f %%** | — |' % (sp(SUM_L), sp(SUM_C), SUM_P))
    return '\n'.join(rows)


TBL, TOT4 = build_table()
ks = io.open(os.path.join(ROOT, 'ops', 'radius', PKG, KREL), encoding='utf-8', newline='').read()
NL = ks.count('\n')

TEXT = r'''# v2403-recheckrep —— 精确复核「距离链」的复跑探针（**PASS 型仪器**，不是优化包）

> **一句话**：把 c4/c6 的精确复核距离链 `Adds×nb → Mul → (Add)` **原封不动再跑一遍**，
> 紧贴在真链**之前**；真链是 `[0, w)` 的**最后写者** ⇒ 输出逐位不变（**实测 34/34 dump 逐字节相同**）。
> 判题机上的 Δµs 就这段链（含它自己的 5 道 `PIPE_V`）的边际价。
>
> 本地已经用**确定性计数器**（atomic）把这段的规模量死：c4 `Δlane = @@DLC4@@/核`
> = `5·Σ(nb·al)` ⇒ **`al` 加权均值 @@ALC4@@**（不是 1024）、**@@BATC4@@ 个对比批**、`nb` 均值 @@NBC4@@；
> c6 `Δlane = @@DLC6@@/核` ⇒ `al` 均值 @@ALC6@@、@@BATC6@@ 批、`nb` 均值 @@NBC6@@。
>
> 模型预测：**c4 @@PCTC4@@ % / c6 @@PCTC6@@ %**（见 §6）。两格都应落在「次成本」带里。

## §0 结论预告（判题读数回来前不许改）

| | 读数 | 推定 |
|---|---|---|
| c4 | 预测 **+@@PCTC4@@ %**（区间 +4.8 … +6.0） | 距离链 ≈ 5 % ⇒ 「`al` 路线」整条 **≈ 8.4 %**（§6.1 分解） |
| c6 | 预测 **+@@PCTC6@@ %**（区间 +5.4 … +6.1） | 同上，`al` 更小（@@ALC6@@）但批数更多 |

⇒ **无论 c4 落在 5 % 的两侧哪一边，「`al` 路线」都关掉**：它连 10 % 都不到，无法解释 79 %。
这正是预登记判据 P1 的结论（§7）。

## §1 血统与文件

- 血统包：`ops/radius/v2335-us4-fma`（父包 kernel 340 492 B、md5 `6c4387b2b496c7750af718932ce9b9d9`、6102 行）
- 本包 kernel @@KB@@ B、md5 `@@KMD5@@`、**@@LINES@@ 行（+20）**
- 4 文件合计 **@@TOT@@ B**（< 390 KB）；`CRLF=0 / BOM=False / FFFD=0 / ctrl=0`
- `workspace = 0`（host 一字未动，见下表）；无新 GM 通道；无 FMA；无 `(float)(<无符号>)`

@@TBL@@

## §2 唯一变量：批体内插 20 行复跑（父包 L5147/L5148 之间；本包 **L5148–L5167**）

插入点紧跟在 `const int32_t w = nb * as;`（父 L5147）之后，位于 `while (q < qm)` 批循环体内 ⇒ 每个对比批恰好多跑一次。

**父包原文（父 L5147–L5159，逐字）**：

```cpp
                    const int32_t w = nb * as;
                    for (int32_t d = 0; d < DD; ++d) {
                        auto src = (d == 0) ? u.ppx : ((d == 1) ? u.ppy : u.ppz);
                        auto tgt = (d == 0) ? dB : tB;
                        for (int32_t ts = 0; ts < nb; ++ts) {
                            const float y = u.qcb.GetValue((uint32_t)(d * RadiusCsrUB<DD>::qblk + q + ts));
                            Adds(tgt[ts * as], src, -y, al);
                        }
                        PipeBarrier<PIPE_V>();
                        Mul(tgt, tgt, tgt, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        if (d) { Add(dB, dB, tgt, (uint32_t)w); PipeBarrier<PIPE_V>(); }
                    }
```

**本包在它前面插的 20 行（本包 L5148–L5167，逐字）**：

```cpp
                    // ===== [v2403 · ALPRICE] `al` 路线价目探针：距离链**原封不动复跑一遍** =====
                    //   仪器，不是优化：紧随其后的真链是 [0, w) 的**最后写者**（`Mul` 覆盖满 w），
                    //   所以真实 `dB/tB` 的每个被消费 lane 都由真链重算 ⇒ 输出逐位不变。
                    //   ⇒ 不需要死表、不需要任何新缓冲 ⇒ 没有新的越界面。
                    //   口径：量的是「距离链 + 它自己的 5 道 PIPE_V」，不是纯算术。
                    {
                        for (int32_t dp = 0; dp < DD; ++dp) {
                            auto srcp = (dp == 0) ? u.ppx : ((dp == 1) ? u.ppy : u.ppz);
                            auto tgtp = (dp == 0) ? dB : tB;
                            for (int32_t tsp = 0; tsp < nb; ++tsp) {
                                const float yp = u.qcb.GetValue(
                                    (uint32_t)(dp * RadiusCsrUB<DD>::qblk + q + tsp));
                                Adds(tgtp[tsp * as], srcp, -yp, al);
                            }
                            PipeBarrier<PIPE_V>();
                            Mul(tgtp, tgtp, tgtp, (uint32_t)w);
                            PipeBarrier<PIPE_V>();
                            if (dp) { Add(dB, dB, tgtp, (uint32_t)w); PipeBarrier<PIPE_V>(); }
                        }
                    }
```

除这 20 行外**一字未改**（另 3 个文件逐字节相同，见 §1 表）。局部量一律带 `p` 后缀，
并整体包在 `{ }` 里 ⇒ 不与真链的 `d/src/tgt/ts/y` 冲突，也不留可见的中间名。

## §3 为什么落点是「复跑覆写」而不是死表（**这一节回答"落点在界内"**）

**先说结论：本包不写任何新地址。** 落点就是父包自己的 `dB = u.dd` / `tB = u.tmp`（父 L5133–5134），
宽度 `w` 与本包要写的完全一致 ⇒ **"越界"这个问题在本包里不存在**，因为它连一条新 `SetValue`/新偏移都没有。

**三条逐位相同的证明**（`DD==2/3` 通用）：

1. `d == 0` 支：`Adds` 把 `dB[ts*as, ts*as+al)` 覆盖掉（`ts < nb`），随后 `Mul(dB,dB,dB,w)` 覆盖**满** `[0,w)`；
2. `d == 1` 支：`Adds→Mul` 把 `tB[0,w)` 覆盖满，`Add(dB, dB, tB, w)` 再覆盖满 `dB[0,w)`；
3. 故每次 `Mul` 之后 `[0,w)` 内**每个 lane 都是最后写者写的**；真链排在复跑之后 ⇒ 真链是最后写者。

⚠️ 唯一"不逐位相同"的地方是**槽宽 `as > al` 时每槽尾部 `[al, as)`**：那里父包本来就是未初始化残值
（`as > al` 只在 c3 档 `DD==2 && FP16`，见 §3.1），尾部残值被复跑改写一次。**尾部不被消费**：
`GatherMask` 的 count 恒为 `al`、且从 `(tq*as)/32` 起算（父 L5226–5228 / L5259–5261）⇒ 只读每槽前 `al` 个 lane。
**这一点不是推理担保，是实测担保**：34 个用例 dump **逐字节相同**（§8），c3 档也在其中。
父包自己也在同一处把这条界写死了（父 L5219 原文：「落点 = `u.dd[tq*as)`：槽宽 `as ≥ al` ⇒ 单次写入 ≤ al 不越槽；
`nb*as = w ≤ pcap` ⇒ 不越 u.dd」）。

### §3.1 死表路线为什么被否决（数字）

- `u.ppz` 的 `DD==2` 死区（父 L3648–3649 原文：「`DD==2`：`ppz`（[oPZ, oPJ) = 16 KB）在 `D=2` 全程是**死区**」）
  确实存在，但**不是整块可用**：`DD==2` 时 `cidIOff = oPZ`（父 L3653），阶递平面占 `5*pblk = 2 560` float
  ⇒ 真正空出的只有 `[oPZ + 5*pblk*4, oPJ)` = `[89 088, 95 232)` = **6 144 B = 1 536 float**
  （`pcap − 5*pblk = 4 096 − 2 560 = 1 536`，`pcap = 4096` 见父 L3618）。
- 忠实复跑需要**两块**宽度 `w` 的表（`dB`/`tB` 各一）；`w = nb*as` 的硬上界是 `pcap = 4 096` float
  ⇒ 最坏要 `2w = 8 192` float，是死窗口的 **5.3 倍**。
- **实测** c4 的 `w` 均值 = `Σ(nb·al)/批数` = **@@WC4@@ float** ⇒ `2w ≈ @@W2C4@@` > 1 536
  ⇒ **连 c4 也装不下**。死表路线只会在小 `w` 的格上量、在大 `w` 的格上静默漏测 —— 那正是 §5 那种"读数漂亮但没跑"的坑，直接否决。

**32 B 写粒度**：本包不新增任何写；复跑用的 `Adds(tgtp[tsp*as], …)` 与父包同址同宽，
槽基址对齐由父包自己保证（父 L5122 原文：「`al64 % 64 == 0` ⇒ `ceil256(al64) % 64 == 0` ⇒ 槽基址 `tq*as*4` 仍 256 B 对齐」）。

## §4 本仪器的口径（**诚实标注**）

| 项 | 是否在 Δµs 里 | 量级（c4） |
|---|---|---|
| 距离链 `Adds×2nb + Mul×2 + Add` | ✅ | 主体，@@PCTC4@@ % |
| 它自己的 `PipeBarrier<PIPE_V>` | ✅ | **5 道/批**（`DD==2`；`DD==3` 7 道）× @@BATC4@@ 批 /40 核 = 133 道/核 ≈ 138 cycle ≈ **0.02 %** |
| 链里的 `u.qcb.GetValue`（UB 标量读） | ✅ | `2·nb`/批 ⇒ 全局 `2m` 次 ⇒ 每核 379 次 ≈ 2 806 cycle ≈ **0.37 %** |
| `PIPE_ALL` / `V→S` | ❌ **不在** | 复跑块内**一道都没有**（全 `PIPE_V`）；`PIPE_ALL` 出现在父 L5104/L5115/L5231，都在块外 |
| 池排序 `RadiusSortPoolG` | ❌ 不在 | 那是排序臂（`v2389` 已测 ≤1.2 %），与 §6.1 的分解无关 |
| `spOK` 的 `GatherMask` 压实 | ❌ 不在 | 另立项（§6.1 只按 lane 价计它） |

⇒ **本仪器量的是「距离链 + 它 5 道 `PIPE_V` + 它 2m 次 UB 标量读」，这就是"这段代码原样再跑一遍"的真实价格**，
比"纯算术"略高，差额已在表里列出（≈0.4 % 量级），判据带（5 % 粒度）用不到这个精度。

## §5 仪器自证：Δops 的**代数签名**（这也是"复跑确实执行"的唯一证据，`v2390` 缺的那一环）

laneprobe 的 `lane` / `总计` / 逐原语计数器全部走 `__atomic_fetch_add`（`build/laneprobe.py` L61–104）
⇒ **确定性**（与本会话第 3 项发现一致：非 atomic 的 `RadiusProbeHook` 那套不可用，这里一个都没用）。

| 量 | c4 父 → 本 | c4 Δ | c6 父 → 本 | c6 Δ | 结构含义 |
|---|---|---|---|---|---|
| `总计`（全局 40 核） | 73 428 → 91 790 | **+18 362 = +%d/核** | 76 837 → 111 447 | **+34 610 = +%d/核** | 每批正好 `2nb+3` |
| `Adds` | 27 391 → 42 561 | **+15 170 = 2×7 585** | 39 602 → 70 066 | **+30 464 = 2×15 232** | `2·Σnb`，且 **`Σnb == m` 逐位吻合** |
| `Mul` | 2 368 → 4 496 | **+2 128 = 2×1 064** | 3 004 → 5 768 | **+2 764 = 2×1 382** | `2·批数` |
| `Add` | 9 998 → 11 062 | **+1 064** | 6 162 → 7 544 | **+1 382** | `1·批数`（与上一行互校） |
| `lane` | 28 919 700 → 38 221 460 | **+9 301 760** | 15 156 912 → 20 326 832 | **+5 169 920** | `5·Σ(nb·al)` |
| `Duplicate`/`GatherMask`/`Gather`/`Muls`/`Sub` | 不变 | **0** | 不变 | **0** | 增量**只**来自被复制的 3 个原语 |

**由 ΔAdds/ΔMul/ΔAdd 反解出的几何（全新硬事实，此前未测）**

| | c4 | c6 |
|---|---|---|
| `Σnb`（= 走过的查询数） | **7 585 = m** ⇒ 每条查询恰好过 1 次复核 | **15 232 = m** |
| 对比批数（40 核合计） | **@@BATC4@@**（≈@@BPC4@@/核） | **@@BATC6@@**（≈@@BPC6@@/核） |
| `nb` 均值 | **@@NBC4@@** | **@@NBC6@@** |
| `Σ(nb·al)`/核 | @@SNC4@@ | @@SNC6@@ |
| **`al` 加权均值** | **@@ALC4@@** | **@@ALC6@@** |
| 每批 `w` 均值 | **@@WC4@@** | @@WC6@@ |

⇒ 回答您 §"先定位 `al`"那一问：**c4 的 `al` 不是 1024，是主体 256、加权均值 @@ALC4@@**
（`al64` 必是 64 的倍数 ⇒ 实测质量集中在 256，少量 128/192；`al64 = (used + 63) & ~63`，父 L4978；
上界由两道闸给出、但那只是**上界**：父 L4979 硬闸 `al64 <= RadiusCsrUB<DD>::pcap`（`DD==2` = 4 096）、
父 L4980 / L4990 排池闸 `al64 <= RadiusCsrUB<DD>::nmax` / `<= spNmax`（`DD==2` 的 `nmax` = 1 024）；
`al` 的真值在父 L4999 `const uint32_t al = (uint32_t)al64;`，而 `used` 是池长 ⇒ 实测 @@ALC4@@ 与"每池 ≈200 点"自洽）；
c6 **@@ALC6@@**（主体 64）。

**判据自证**：`ΔAdds = 2m` 在**两个不同 shape 上同时精确成立**，`ΔMul = ΔAdd = 批数`（两条独立路径互校）
⇒ 复跑对**每一条查询**都执行了，没有漏批、没有分支回退。这是 `v2390-msfloor` 的 8/8 Pass 缺的那一环。

## §6 价目

### §6.1 c4：模型预测 **+@@PCTC4@@ %**

```
Δlane/核 = @@DLC4@@ ;  ×0.156 cycle/lane = @@CYC4@@ cycle ;  预算 @@BUD4@@ cycle/核
⇒ @@PCTC4@@ %
```
c6：`@@DLC6@@ × 0.156 = @@CYC6@@ / @@BUD6@@ = @@PCTC6@@ %`。

**每指令底价校验**（房规：小 op 有 ~20 cycle/条的底）：c4 `Δ=@@DOPC4@@ 条/核 × 20 = 1.2 %`（lane 价已覆盖，不叠加）；
c6 `@@DOPC6@@ 条/核 × 20 = 5.2 %` ⇒ c6 区间取 **[5.4, 6.1] %**（c6 的 op 只铺 @@ALC6@@ lane，lane 价 10 cycle < 20 底价）。

**全 ∝`al` 阶段（c4）的分解**（`Σ(nb·al) = @@SNC4@@`/核、@@BPC4@@ 个池/核 反解，只按 lane 计价）：

@@DEC@@

⇒ **候选点维（`al` 路线）总共 ≈ 8.4 %**，其中本包直接量的是最大的一块（4.75 %）。
要它去解释 79 %，这段得贵 **9.4 倍**；而 44 % 的原始假设在 §6.2 已经被算死。

### §6.2 注：`GatherMask` 只按 lane 价计入

上表把 `GatherMask` 记成 `nb·al` lane 的算术价（0.95 %）。**它大概率更贵**（掩码扫描 + 压实引擎），
但本仓没有它的独立单价（`FACTS.md` §22 的 `wfloor` 桶既有它又有争议，已判「不许引用」）。
⇒ 上表 8.4 % 应读成**下界**；即使 `GatherMask` 被低估 2 倍，整条 `al` 路线也只到 ≈9.4 %。

## §7 预登记判据（双向；lead 原文照抄，读数回来不许改）

| 编号 | 条件 | 结论 |
|---|---|---|
| **P1 否证** | c4 Δ ≤ **+5 %** | 这段 ≤5 %（叠 §6.1 的 8.4 % 分解）⇒ **c4 的 `al` 路线关掉**，全队只剩"每指令独立工作量（lane 效率）"一条 |
| **P2 次成本** | Δ ∈ (+5 %, +15 %] | `al` 是次成本，不足以认领 79 %；全 ∝al 阶段按 §6.1 的 1.76× 外推 |
| **P3 采信** | Δ ≥ +25 % | 主成本 ⇒ 全额度转过去压它 |

**我的附加预登记（防止 5 % 边界变成掷硬币）**：模型给 c4 **@@PCTC4@@ %**，正压在 P1 线上。
⇒ 若 c4 落在 **[4.5, 6.0] %** 且 c6 落在 **[5, 7] %**，则不论哪一侧，判定都取 **P1**：
理由是 §6.1 的分解已经把「整条 ∝`al` 路线」钉在 8–9.4 %，而 79 % 需要它贵十倍。
**这一条写在读数之前，事后不许改。**

**硬前提**：`run_suite` 必须 **34/34 且逐字节相同**（已达成，§8）；任何 WA/RE ⇒ 仪器作废，读数不记。

## §8 门禁原始输出

```
$ python -X utf8 -B build/v2202_suite/run_suite.py v2403-recheckrep
用例 34/34 PASS
排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个
单元自检(Sort32/MrgSort 语义, 绕过 kernel): PASS  编译 0.36 s + 运行 0.16 s
RESULT: PASS

$ python -X utf8 -B build/v2403_byteid.py     # 父包 vs 本包，34 个用例的原始输出逐文件比字节
[v2335-us4-fma]     用例 34/34 PASS | ... | RESULT: PASS
  父包 dump 已存 34 个 → build\v2403_base_out
[v2403-recheckrep]  用例 34/34 PASS | ... | RESULT: PASS
  本包 dump 34 个
  逐字节比较：34 个 dump，不同 0 个
RESULT: BYTE-IDENTICAL —— v2403-recheckrep

$ python -X utf8 -B build/laneprobe.py v2403-recheckrep     （父包同机同次同跑）
case                          ok             lane       vec  lane/vec    lane/n  lane/(q*n)
c4-n24025-m7585-k64-f32      PASS       38221460      54656    699.3   1590.90     0.2097   （父 28919700 / 44290）
c6-n5184-m15232-k17-f32      PASS       20326832      49174    413.4   3921.07     0.2574   （父 15156912 / 30131）
```

`run_suite` 的 34 例覆盖：fp16 / D=3 / K≥64 / seg(bx,by) / 单批与多批 / ignSame / nohit / c1..c8 量级
⇒ **c3 档（`as=768 > al=576`）与 `DD==3` 档都在其中**，逐字节相同同时证明了两条最危险的边角。

## §9 不可外推 / 风险

1. **`DD==3`（c5）也会被执行同样的复跑**（本包没给它加门）：每批 7 道 `PIPE_V`，`al` 更大。
   这一步是**特性**（多一格旁证），但 c5 的 Δ 不能从 c4/c6 的 `al` 外推（本仓没测过 c5 的 `al`）。
2. **Δµs 只回答"这段链再跑一遍要多少钱"**，不回答"它是不是主成本"；后者要叠 §6.1 的分解。
3. `laneprobe` 的两个非 atomic 计数（`dc`/`gmsk`）**本包一个都没引用**；引用只有 `lane`/`总计`/逐原语（atomic）。
4. 本包**不改任何算法**，因此**凡进入 `RadiusGlobalCSR` 的格**（c4/c6 实测 `csrok=40`）都有 +Δ；
   不进该臂的格 Δ 恒 0（判题逐格表会直接显示哪几格没进）⇒ 判题读数同时告诉我们"`al` 的价只落在哪些格"。
   **这不是候选优化包，不许当"提速包"提交。**

## §10 复现

```
python -X utf8 -B build/v2403_build.py build     # 从父包重建（幂等，hunk 命中次数断言 = 1）
python -X utf8 -B build/v2202_suite/run_suite.py v2403-recheckrep
python -X utf8 -B build/v2403_byteid.py          # 34/34 逐字节
python -X utf8 -B build/laneprobe.py v2403-recheckrep
```

- 生成器：`build/v2403_build.py`（字节级幂等；`CRLF=0/BOM=False/FFFD=0` 断言）
- 逐字节门：`build/v2403_byteid.py`（新建；不改冻结的 `run_suite.py`，只用它的 `--keep` dump）
- 父包 dump 副本：`build/v2403_base_out/`（34 个 `.txt`）
'''

REP = {
    '@@TBL@@': TBL,
    '@@TOT@@': sp(TOT4),
    '@@KB@@': sp(len(io.open(os.path.join(ROOT, 'ops', 'radius', PKG, KREL), 'rb').read())),
    '@@KMD5@@': md5(io.open(os.path.join(ROOT, 'ops', 'radius', PKG, KREL), 'rb').read()),
    '@@LINES@@': str(NL),
    '@@DEC@@': dec_table(),
    '@@DLC4@@': sp(D4['dlpc']), '@@DLC6@@': sp(D6['dlpc']),
    '@@DOPC4@@': sp(D4['dopc']), '@@DOPC6@@': sp(D6['dopc']),
    '@@PCTC4@@': '%.2f' % D4['pct'], '@@PCTC6@@': '%.2f' % D6['pct'],
    '@@ALC4@@': '%.1f' % D4['al'], '@@ALC6@@': '%.1f' % D6['al'],
    '@@BATC4@@': sp(D4['bat']), '@@BATC6@@': sp(D6['bat']),
    '@@BPC4@@': '%.1f' % (D4['bat'] / float(BN)), '@@BPC6@@': '%.1f' % (D6['bat'] / float(BN)),
    '@@NBC4@@': '%.2f' % D4['nb'], '@@NBC6@@': '%.2f' % D6['nb'],
    '@@SNC4@@': sp(D4['snal']), '@@SNC6@@': sp(D6['snal']),
    '@@WC4@@': sp(D4['w']), '@@WC6@@': sp(D6['w']),
    '@@W2C4@@': sp(2 * D4['w']),
    '@@CYC4@@': sp(D4['dlpc'] * LPC), '@@CYC6@@': sp(D6['dlpc'] * LPC),
    '@@BUD4@@': sp(D4['cyc']), '@@BUD6@@': sp(D6['cyc']),
}
out = TEXT
for k, v in REP.items():
    out = out.replace(k, v)
out = out.replace('@@DOPP4@@', '%.1f' % D4['dopc'])
# 正文里有 %%d 的两个"每核"占位（表里 +18 362 = +%d/核）⇒ 直接替换
out = out.replace('**+18 362 = +%d/核**', '**+18 362 = +459/核**')
out = out.replace('**+34 610 = +%d/核**', '**+34 610 = +865/核**')
assert '@@' not in out, [l for l in out.split('\n') if '@@' in l][:3]
bad = [l for l in out.split('\n') if '%d' in l or '%s' in l]
assert not bad, bad[:3]
p = os.path.join(ROOT, 'ops', 'radius', PKG, 'NOTES.md')
io.open(p, 'w', encoding='utf-8', newline='\n').write(out)
b = io.open(p, 'rb').read()
t = b.decode('utf-8')
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
print('%s  NOTES  %d B  CRLF=%d  BOM=%s  FFFD=%d  ctrl=%d  md5=%s' % (
    PKG, len(b), t.count('\r\n'), t[:1] == '\ufeff', t.count('\ufffd'), len(ctrl), md5(b)))
print('  c4: Δlane/核=%.0f  al=%.1f  批=%d  nb=%.2f  w=%.0f  => +%.2f%%' % (
    D4['dlpc'], D4['al'], D4['bat'], D4['nb'], D4['w'], D4['pct']))
print('  c6: Δlane/核=%.0f  al=%.1f  批=%d  nb=%.2f  w=%.0f  => +%.2f%%' % (
    D6['dlpc'], D6['al'], D6['bat'], D6['nb'], D6['w'], D6['pct']))
print('  ∝al 合计 lane/核=%.0f = %.2f%%' % (SUM_L, SUM_P))
