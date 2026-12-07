# -*- coding: utf-8 -*-
"""c4sel_mknotes：给 v2390-delA … v2394-delE 五发仪器炮写 NOTES.md（统一体例，newline='\\n'）。

不许手改既有包；本脚本只写这五个新包的 NOTES.md。写完自检：CRLF=0 / BOM=0 / 控制字符=0。
用法：python -X utf8 -B build/c4sel_mknotes.py
"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

BASE_MD5 = '6c4387b2b496c7750af718932ce9b9d9'
HOST_MD5 = '3a9117f4cbec71b55c9dc38203abcd38'
TIL_MD5 = '1036a15004028cf2b3069319c56a7618'
KEY_MD5 = 'afada4ae46bf3485043760dd0bd40bde'

# 基线读数（`build/c4sel_out_v2335-us4-fma.txt`，本机 shim，c4-n24025-m7585-k64-f32，bn=40，原子计数）
BASE_FAM = [
    ('bar', 59370), ('Adds', 27391), ('Add', 9998), ('Duplicate', 7871),
    ('gmsk', 7585), ('gath', 5148), ('mrg', 3721),
    ('Mul', 2368), ('Muls', 2334), ('Sub', 1607), ('Maxs', 1527), ('Mins', 1527),
    ('s32', 1167), ('cmp', 1064), ('castf', 120),
]
FAM_NOTE = ('`bar`=PipeBarrier，`gmsk`=GatherMask，`gath`=Gather，`mrg`=MrgSort，'
            '`s32`=Sort32，`cmp`=CompareScalar，`castf`=Cast(int32←float)')

PK = {}

PK['v2390-delA'] = dict(
    title='第 1 级：DD==2 侧 **z 平面的投毒写**（每格 1 发 `Duplicate`）',
    one='D=2 时 `u.ppz` 是死平面（无人读它的内容），阶段 5 点池填充里的 '
        '`Duplicate(u.ppz, POISON, al)` 是**每格一次的白写**（c4 共 1 047 发 ≈ 26.2 发/核）。'
        '本发把它收进 `if (DD == 3)`：对 D=2 是**逐位语义保持的净删除**，因此它同时是'
        '梯子的**零风险对照组**和**噪声底标定器**。',
    var='`op_kernel/radius.cpp` **L5002–5007**：基线 L5002 的单行 `Duplicate(u.ppz, POISON, al);` '
        '被 6 行注释 + `if (DD == 3) { Duplicate(u.ppz, POISON, al); }` 取代'
        '（L5002–5007 共 6 行替代基线的那 1 行；341 068 B = 基线 340 492 B + 576 B，**全是注释**）。'
        '除此之外**一个字节都没动**。',
    why='① 已封方向里的「`Duplicate` 按 32 B 白写」指的是**逐命中/逐批**的批量写（`v381`-族），'
        '对象与量级都不同；本发是**每格一次**的死平面写。\n'
        '② 台账把「删基线 L5002」记成过一次单独试删（读数 +0.10，**单位/口径未复核**）——本发的用途'
        '**不是**再赌那 0.10，而是当梯子的**噪声底**：如果连 1 047 发死区写都读不出 ≥1 %，'
        '那么后面四发的 5 %/20 % 判据也可以直接读。\n'
        '③ 与「写端攒批 / burst sink」（逐命中落盘）无关：那是阶段 6。',
    pred='[UNVERIFIED] **−0.2 … −0.9 %**（≈ −0.8 … −3.8 µs @422 µs）。模型：1 047 发 × 8 KB 死区写；'
         '按 UB 32 B/cycle ⇒ 256 cycle/格 × 26.2 格/核 = 6.7 k cycle = 763 875 的 0.88 %；'
         '按 128 B/cycle ⇒ 0.22 %。**上界很硬**（这是纯写，无依赖、可流水）。',
    reg='主判据是「**这条读数的量级**」，不是收益：\n'
        '- **|Δ| < 1 %** ⇒ 台账那条 +0.10 被确认为 <1 % 级；且证明梯子其余四发在 1 % 内可分辨 ⇒ 判据表原样使用。\n'
        '- **Δ ≥ 5 %** ⇒ **c4 的窗口漂移 >5 %**（一个死区写不可能值 5 %）⇒ 五发的 5 %/20 % 判据必须同步放宽，'
        '本发这唯一的副产品就是拦住这个坑。\n'
        '- **Δ < −2 %** ⇒ 记负结果（删了反而慢）⇒ 说明该写在一次关键路径上"预热"了什么，属新事实。',
    mech='`fam:Duplicate` **−1058**，其余 15 族 **±0**（原子计数）。\n'
         '- −1058 与 spOK 格数 1 047 差 11（1.1 %）⇒ 这一行 `Duplicate` 除 spOK 格外还有 11 次'
         '从别的路径执行（本发一并删掉），**量级自洽**。\n'
         '- **只命中一族**是本发作为"零风险对照组"的核心：16 项里 15 项逐位 ±0 ⇒ 计数栈本身没有伪差异。\n'
         '- **语义未受影响**：同一轮里 c4 **PASS**、c6 **PASS**，输出与基线逐字节相同。',
    sem='c4 **PASS** / c6 **PASS**（`[LOCAL] csrok=40 csrno=0 poolg=1047 spok=1047`）⇒ 本发是全梯子'
        '**唯一语义保持**的一发（另四发按设计必错）。',
    extra='',
)

PK['v2391-delB'] = dict(
    title='第 2 级：**阶段 5 整段短路**（把每格点集当"空"，落空格臂）',
    one='在阶段 5 入口把 `real` 与 `used` 清零 ⇒ 三个 `if (real > 0 …)`（spOK 臂 / useHalo 臂 / '
        '标量回退臂）**全部为假** ⇒ 直接落到基线 L5466 的**空格臂**：只写 -1 行 + `pCN[qi]=0`。'
        '这是梯子**最大的块**，也是 delA / delC / delE 三发的**母集**。',
    var='`op_kernel/radius.cpp` **L4978–4985**：基线 L4978 `real` 之前的 6 行注释 + 两行 '
        '`real = 0;` / `used = 0;`（净 +8 行，341 215 B）。三个 `if` 链一行都没改。',
    why='① `v2382`（关 spOK 整池臂）−1.01 分、`v2389`（`nspok` 归零）−1.2 %：那两发是**把工作搬到'
        '标量回退臂**，不是删块——本发把 `real` 直接清零，**任何臂都不许接活**，与那两发不同类。\n'
        '② 与「抬查询分块 `Tb`」（`v2378` −1.6 %）不同类：那是改批量大小，这是删整段。\n'
        '③ 与「关写端」(`v604`/`v649` 族) 不同类：那些是阶段 6，本发留着。',
    pred='[UNVERIFIED] 我押 **−10 … −50 %**。理由：单元臂把全部点集工作都堆在这一段；'
         '但 `v2389` 的前车之鉴（向量指令 −35.5 % 只换 −1.2 %）说"op 数"与"µs"可能脱钩，'
         '所以**最可能的真值区间反而更宽**。判据按三档读，不做点估计。',
    reg='本发是梯子的**分水岭**：\n'
        '- **Δ ≥ 20 %** ⇒ 阶段 5 是主成本 ⇒ 后续额度全部在阶段 5 内部（delA/delC/delE 的读数正好用来归因）。\n'
        '- **Δ < 5 %** ⇒ **阶段 5 不是 c4 的主成本** ⇒ 4 024 cycle/query 落在阶段 1–4（网格/点撒/格号）'
        '或阶段 6 ⇒ **整个 c4 的成本模型要重写**，此前"每格/每查询计算太贵"的所有叙述作废。\n'
        '- 附带的必然结果：本发对**走单元臂的 c4 / c5 / c6** 输出 -1；其余 5 格（c1/c2/c3/c7/c8，走 grid/seg 臂）**根本进不了这段代码** ⇒ 输出不变 ⇒ 判题整体必 WA（三格错就够），`Pass` 掉是设计意图。',
    mech='16 族**全部**掉，合计 **−75 176**（−56.6 %）：`bar −38 168` / `Adds −19 351` / `Duplicate −5 291` / '
         '`Add −5 078` / `gmsk −7 585` / `gath −4 188` / `mrg −3 721` / `Mul −2 128` / `Muls −2 094` / '
         '`Sub −1 047` / `Maxs −1 047` / `Mins −1 047` / `s32 −1 167` / `cmp −1 064` / `castf −120`。\n'
         '- `bar −38 168` 单这一项 = **954 道/核**（按 1.04 cycle/道 ≈ 992 cycle/核 ≈ 0.13 %），'
         '说明阶段 5 是屏障的主力消耗者，但恢复率按 `FACTS` §24 只有 1.04 cycle/道 ⇒ **别指望它**。\n'
         '- `[LOCAL] poolg=0 spok=0` ⇒ 机制确实把整段关掉了（不是"改写去向"）。',
    sem='c4 **FAIL** / c6 **FAIL**——**设计意图**。本包对 8 格全部输出 -1（空格臂语义），判题必 WA。',
    extra='',
)

PK['v2392-delC'] = dict(
    title='第 3 级：**查询池每批坐标 DMA**（DD=2 两发 / DD=3 三发）',
    one='删掉 spOK 臂里 `for (qp…)` 循环内**每批查询的 x/y（DD=3 还有 z）坐标 DMA**，保留 `qif` DMA 与'
        '随后的 `PipeBarrier<PIPE_ALL>`。cells 臂的 MTE2 发射数从 **78.6 发/核 → 26.2 发/核**'
        '（每格 3 发变 1 发；c4 共 1 047 格 ≈ 26.2 格/核）。',
    var='`op_kernel/radius.cpp` **L5109–5115**：基线 L5109/L5110（x、y 各一发 `DataCopyPad`）与 '
        'L5111–5113（`if (DD == 3)` 的 z）被 5 行注释取代；`qif` 的 DMA 与 `PipeBarrier<PIPE_ALL>()` '
        '**原样保留**（340 911 B = 基线 340 492 B + 419 B，全是注释）。',
    why='① 已封的"写端 / `DataCopyPad`"族全是**输出落盘**或 `Gather` 跨步，从来没有把**输入侧每批 DMA**'
        '当独立成本项、按**发行次数**（不是字节数）测过。\n'
        '② 历史读数只证明「DMA 总周期 <3 %」（体积律），而 4 024 cycle/query 里还剩一个大数 ⇒ '
        '本发专门回答：**MTE2 的"发射次数"本身是不是价**（4 024 里 78.6 发/核 若每发 ~10 cycle 也只有 0.03 %，'
        '所以若读数大，价就必然不在"发射"而在**每发后面的落地等待**）。\n'
        '③ 与 `Adds(tab, r, 0, nb)` 型"删向量 op"不同：本发一行向量 op 都没动（见 §5 的 ±0）。',
    pred='[UNVERIFIED] **−1 … −4 %**（52.4 发/核）。若超过 5 %，则"每发 DMA 一个价"这个假设成立，'
         'delE（157 发/核）应当是同量级的 3 倍。',
    reg='- **Δ ≥ 20 %** ⇒ 每批查询坐标 DMA 是主成本 ⇒ **整个 UI 的 MTE2 结构要重做**（把查询铺进向量宽度、'
        '一次搬一批而不是逐查询）。\n'
        '- **Δ < 5 %** ⇒ 排除（且与"体积律"一致：删 2/3 的 DMA 发数都不值 5 %）⇒ 不许再去动 MTE2 发射。\n'
        '- **与 delE 联合判读**（见 §8）：两发都 >5 % 且 `ΔE/ΔC ≈ 3` ⇒ 价 ∝ 发行次数；'
        '若 `ΔE ≫ 3·ΔC` ⇒ 价在**每格一次的收尾/落地**，不在发行次数。',
    mech='**16 族全部 ±0**（原子计数）⇒ 本发只改了 MTE2 的发行数，**一个向量 op 都没变**。'
         '这正是它作为隔离实验的价值：它把"向量工作量"这个混淆项完全钉死。',
    sem='c4 **FAIL** / c6 **FAIL**——**设计意图**（`u.qcb` 不被刷新 ⇒ 用上一批的查询坐标 ⇒ 距离全错）。'
        '`[LOCAL] poolg=1047 spok=1047` ⇒ 格照常被处理（不是"提前 return"），失败来自坐标错。',
    extra='''
### 5.2 ⚠️ 本发读数是**上界**，不是点估计（必须写进报告）

伪坐标（上一批的 y、未初始化的 z）算出来的距离可能是 **NaN / 巨大值** ⇒ `nhx = 0` ⇒ 连带
**每查询的 `Cast(int32←float)` 与逐命中 `pCN` 写也会一起消失**（见 `c4sel_count` 的 `castf=120`
只有 3 次/核，与 `nhx` 无关的那部分保留）。

⇒ 本发的 Δ **⊇ "删掉坐标 DMA" + "删掉因坐标错而没发生的写/转换"**。
**读法**：Δ < 5 % 仍然能**证伪**（上界都不到 5 %，真值更小）；Δ 大则不能把全部功劳记给 DMA。
同样的混淆在 delE 上存在。
''',
)

PK['v2393-delD'] = dict(
    title='第 4 级：**阶段 6 整段**（写回：`syncAll #5` + 逐行 `DataCopyPad` int64 输出）',
    one='把阶段 6 **整段** `#if 0` 掉：gCN 头的 `DataCopyPad`、`syncAll #5`、逐行 8 槽/`-1` 写回全部不执行 ⇒ '
        '本核**一行输出都不写**。这是唯一与阶段 5 **完全不重叠**的块（delB/delC/delE/delA 都在阶段 5 内）。',
    var='`op_kernel/radius.cpp` **L5508–5515**（`#if 0` + 注释）… **L5666 `#endif`**；'
        'L5667–5669 补 `PipeBarrier<PIPE_ALL>(); return true; }` 让函数正常收尾。',
    why='① `v604-msbulk` / `v606-kk512` 在 c4/c5/c6 只差 **0.03 %**、`v649-outprefill` / `v650-coldprefill` 判负、'
        '`v626-vecfill` 是"填充/落盘"最小化的终点。⇒ 那些全是**改形态**，**从没测过"整块删掉"的上界**。\n'
        '② 本发的产品 = "写回最多能值多少"的**上界**：若 <5 %，`v604/v606/v649` 那一族被判死得更彻底，'
        '`FACTS` 的写端结论从"改形态无效"硬化成"整块删都没用"。\n'
        '③ 与「命中先攒进 UB 再分段落盘」（burst sink，`v372` 起一直开着）不冲突：它就在被删的这段里。',
    pred='[UNVERIFIED] **−8 … −20 %**。模型：每核 190 行 × (8 槽 × int64 = 512 B 行头) ≈ 97 KB 的 '
         '`DataCopyPad` + 每行前的 `PipeBarrier` + 每命中 2 次标量存。'
         '`FACTS` §23 ④ 说判题机上"逐命中 2 次标量存"只值 39.3 cycle/查询（c4 的 2.9 %）'
         '⇒ 标量部分小，**大头只能是"192 次 `DataCopyPad` 的每发固定价"**。',
    reg='- **Δ ≥ 20 %** ⇒ 写回是主成本 ⇒ 141 行/核 级别的 `DataCopyPad` 发射是"每发 ~1 000 cycle"量级 ⇒ '
        '值得重做落盘（合并行、常量长度、`Cast(int64←int32)` 加宽写）。\n'
        '- **Δ < 5 %** ⇒ 排除 ⇒ "写端"这条线在 c4 上**连上界都不值 5 %**，此后不再派工。\n'
        '- 本发的 Δ 与 delB 的 Δ **不会重叠**（阶段 5 vs 阶段 6）⇒ 两发可以相加对账。',
    mech='`bar −2 760` / `Adds −1 960` / `Duplicate −1 280` / `gath −480` / `Mul −240` / `Sub −480` / '
         '`Maxs −240` / `Mins −240`，合计 **−7 680**（−5.8 %）。\n'
         '- **`cmp` 不变（±0）** ⇒ 距离/比较链完整保留，只删了写回 ⇒ 干净的单块隔离。\n'
         '- 每核 `bar` 少 69 道、`Adds` 少 49 道、`Duplicate` 少 32 道 ⇒ 与"每核 190 行输出"'
         '（`0.363 µs/块` 量级）自洽。',
    sem='c4 **FAIL** / c6 **FAIL**——**设计意图**（int64 输出是上一轮的残留/垃圾）。'
        '`[LOCAL] poolg=1047` ⇒ 阶段 5 照常跑完，失败只来自"没写"。\n'
        '**死锁自查**：被跳过的 `syncAll #5` 是**全核一致**跳过（条件不依赖任何核的私有数据）⇒ '
        '不存在"部分核在等"。本机 c4/c6 在 bn=40（40 线程、真线程屏障）实跑无挂死，是本机最强的反证。',
    extra='',
)

PK['v2394-delE'] = dict(
    title='第 5 级：**点池每个 run 的坐标平面 DMA**（DD=2 两发/run / DD=3 三发）',
    one='删掉阶段 5 点池填充里**每个 run 的 x/y（DD=3 还有 z）平面 DMA**，保留 `j` DMA（`u.ppj`）与 '
        '`wr` 记账 ⇒ 点坐标不刷新，但格号/顺序表照旧构建。每次喂池的 run 数 = `nsl`，每 run 删 '
        '2 发（DD=2）/ 3 发（DD=3）⇒ c4 删掉的发射数 = 26.2 格/核 × `nsl` × 2。'
        '按 9 run/格 ⇒ **≈471 发/核**（delC 是 52.4 发/核，约 9 倍）；若 `nsl` 实为 3/格 ⇒ ≈157 发/核。'
        '⚠️ **本机没有 `DataCopyPad` 计数器 ⇒ 这个数 [UNVERIFIED]**，只作量级参考。',
    var='`op_kernel/radius.cpp` **L5095–5100**：基线 L5095(x)/L5096(y)/`if (DD==3)` L5098(z) 三行 '
        '`DataCopyPad` 被 6 行注释取代；`u.ppj` 的 DMA（包内 L5101）与 `wr` 记账（L5102）**原样保留**'
        '（`wr` 不变 ⇒ `used / real / al64 / nsl / spOK 门` 与基线逐位相同，只有池里的坐标是残值）。',
    why='① 与 delC 同一族（MTE2 发行次数），但**对象与频率不同**：点池是"每格 × 每 run"，查询池是"每格 × 1"。'
        '两发一起发才能把"每发 DMA 的价"与"每格收尾的价"分开（见 §8）。\n'
        '② 已封的 `Gather`/`GatherMask`/`v378`（per-query GM DMA of hits）全在**向量/GM 侧**，'
        '不是 MTE2 输入侧。\n'
        '③ 本发保留 `ppj` 是刻意的：`ppj` 一经丢失，`RadiusSortPoolG` 的排序键（`-j`）会全错 ⇒ '
        '混淆项从"坐标错"扩大到"排序错"。删坐标只影响距离。',
    pred='[UNVERIFIED] **−3 … −15 %**。删掉的发射数在 157…471 发/核 区间（delC 52.4 发/核，−1…−4 %）'
         '⇒ 若"价 ∝ 发射次数"，本发应是 delC 的 3…9 倍。**区间给得宽是诚实的**：`nsl` 没实测过。',
    reg='- **Δ ≥ 20 %** ⇒ 点池 DMA 是主成本（要让 157…471 发/核 值 20 % 的 805 cycle，'
        '每发就得 1.7…5.1 cycle，与"每发 DMA 一个固定价"的假设相容）⇒ '
        '要重做点池的落地方式（整格一次、或换平面布局）。\n'
        '- **Δ < 5 %** ⇒ 排除 ⇒ "DMA 发行次数"这条线在 c4 上死（与 delC 同结论则双证）。\n'
        '- **`ΔE / ΔC`** 的比值是本发真正的产品（见 §8）：比值 ≈3 ⇒ `nsl = 3`/格；≈9 ⇒ `nsl = 9`/格。'
        '**反推 `nsl` 本身就是一条新事实**（全仓从没测过 c4 的 run 数）。',
    mech='**16 族全部 ±0** ⇒ 纯 MTE2 发行数的删除，零向量 op 变化（与 delC 同）。',
    sem='c4 **FAIL** / c6 **FAIL**——**设计意图**（点坐标是上一格的 ⇒ 距离全错）。'
        '`[LOCAL] poolg=1047` ⇒ 格照常处理。\n'
        '**与 delC 的混淆相同**：伪坐标 ⇒ `nhx` 可能变 0 ⇒ 逐命中写/转换也可能一起消失 ⇒ **Δ 是上界**。',
    extra='',
)


# ---- 逐发 Δ（`build/c4sel_count.py` 的原子计数，c4-n24025-m7585-k64-f32 @bn=40）----
PK['v2390-delA']['delta'] = {'Duplicate': -1058}
PK['v2391-delB']['delta'] = dict(bar=-38168, Adds=-19351, Add=-5078, Duplicate=-5291,
                                 gmsk=-7585, gath=-4188, mrg=-3721, Mul=-2128, Muls=-2094,
                                 Sub=-1047, Maxs=-1047, Mins=-1047, s32=-1167, cmp=-1064,
                                 castf=-120)
PK['v2392-delC']['delta'] = {}
PK['v2393-delD']['delta'] = dict(bar=-2760, Adds=-1960, Duplicate=-1280, gath=-480,
                                 Mul=-240, Sub=-480, Maxs=-240, Mins=-240)
PK['v2394-delE']['delta'] = {}

# ---- c5 形状探针（DD=3 + fp16，`build/c4sel_c5probe.py`，n=60000 m=5100 k=64 r=6.0 @bn=40）----
C5 = {
    'v2390-delA': '**PASS**（`poolg=1664`，41.6 格/核）⇒ DD=3 + fp16 路径上语义**也**保持：'
                  '本发唯一的新风险面（`if (DD == 3)` 包裹）实测无损。这是本地能给出的最强证据。',
    'v2391-delB': 'FAIL（`poolg=0 spok=0`，TRACKED 219 881 → 50 450）⇒ 阶段 5 在 DD=3 上也被关掉；**不崩、不挂**。',
    'v2392-delC': 'FAIL（`poolg=1664`）⇒ DD=3 的**三发**坐标 DMA 删除后**不崩、不挂**（删除的是 MTE2，不新增任何下标算术）。',
    'v2393-delD': 'FAIL（`poolg=1664`，TRACKED −8 079）⇒ 在 DD=3 上跳过 `syncAll #5` **无死锁**'
                  '（40 线程真屏障、全核一致跳过）⇒ delD 最大的风险在本机能测的范围内被排除。',
    'v2394-delE': 'FAIL（`poolg=1664`）⇒ DD=3 的九发/格坐标 DMA 删除后**不崩、不挂**。',
}
for _k, _v in C5.items():
    PK[_k]['c5'] = _v


def md5(p):
    with io.open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def fam_table(delta=None, pkg=''):
    out = ['| 族 | 全部核合计 | 每核（÷40） | 本发 Δ |', '|---|---|---|---|']
    tot = 0
    for name, v in BASE_FAM:
        tot += v
        d = '±0'
        if delta and name in delta:
            d = '%+d' % delta[name]
        out.append('| `%s` | %d | %.1f | %s |' % (name, v, v / 40.0, d))
    out.append('| **合计（15 族 + bar）** | **%d** | **%.0f** | |' % (tot, tot / 40.0))
    out.append('')
    out.append('> %s。基线在 `build/c4sel_out_v2335-us4-fma.txt`，本发在 '
               '`build/c4sel_out_%s.txt`，差值由 `build/c4sel_deltab.py` 生成。'
               % (FAM_NOTE, pkg))
    return '\n'.join(out)


PRE_REG = '''| c4 判题读数 Δ | 含义（**开题前写死**） |
|---|---|
| **≥ 20 %** | 这一块是 c4 的**主成本**（≥ 805 cycle/query）⇒ 后续所有额度都在它内部继续拆，其余四发的读数降级为旁证 |
| **5 % ~ 20 %** | 重要但不唯一 ⇒ 与其它四发的 Δ **相加**对账，看能否拼出 4 024 cycle/query |
| **< 5 %** | 这一块被**排除**（≤ 201 cycle/query）⇒ 不许再为它花任何额度 |
| **< −2 %（变慢）** | 落在"删了反而更慢"区 ⇒ 它掩盖了更贵的替代路径（删 DMA 后标量回退变多）⇒ 记负结果，不回滚、不重发 |

> **归一**：4 024 cycle/query = 763 875 cycle/核 ÷ 190 查询/核（`v2335-us4-fma` 判题 c4 **422.002 µs**，38.83 分）。
> 20 % = 804.8 cycle/query；5 % = 201.2 cycle/query。
> **精度前提**：µs 四格的逐格重复性此前测到 c1 ±0.05 / c7 ±0.15 µs，但 c2 曾同码漂 18 % ⇒
> 5 % 只当"排除线"，不当"精确值"；**若本发读数落在 3~7 % 的边界，按"不排除"处理**（宁可多拆一次）。'''

LADDER = '''## 8. 梯子里的位置（五发的关系）

```
阶段 1–4  网格/点撒/格号        ← 五发都没碰（若 delB 读数 ≈0，这里是嫌疑）
阶段 5    ┌ delB  整段短路     ← 母集
          ├ delA  z 平面投毒写（每格 1 发）
          ├ delE  点池坐标 DMA（每格 6 发）
          └ delC  查询池坐标 DMA（每格 2 发）
阶段 6    └ delD  写回整段      ← 与阶段 5 完全不相交
```

- **delB ⊃ delA + delE + delC**：三发都在 delB 的块内 ⇒ 正常读数是
  `ΔB ≈ ΔA + ΔE + ΔC + Δ(阶段5 的其余部分)`。若 `ΔA+ΔE+ΔC > ΔB`，说明三发里有**非加性**成分
  （短路改变了后续路径）⇒ 以 delB 为准，三发只作归因。
- **delD 与 delB 可相加**（阶段 5 / 阶段 6 不相交）⇒ `ΔB + ΔD` 是"把阶段 5 与阶段 6 全删"的预测值；
  若实测远小于两发之和，说明两段**流水重叠**（前面删了后面就露出来）——这本身就是一条重要事实。
- **五发全 µs 独立、互不依赖**：任何一发都可以单独发；不需要等前一发读数。
- **梯度设计**：delA（1 发/格）< delC（2 发/格）< delE（6 发/格）< delB（整段）⇒ 三条 DMA 读数构成
  一条**价格曲线**，可以直接解出"每发 DMA 值多少 cycle"，比单点读数信息量大。
'''


def build(pkg, d):
    p = os.path.join(ROOT, 'ops', 'radius', pkg)
    rows = []
    for f in FILES:
        fp = os.path.join(p, f.replace('/', os.sep))
        rows.append('| `%s` | %d B | `%s` |' % (f, os.path.getsize(fp), md5(fp)))
    tail = '''
## 9. 本机证据的**能力边界**（哪些是绿的、哪些根本没跑到）

| 本机门禁 | 结果 | 它能证明什么、不能证明什么 |
|---|---|---|
| 29 例 × `bn=40`（`build/c4sel_smoke29.py`） | **编译 OK / 零崩溃 / 与基线逐字节相同 29/29** | ⚠️ **不能当语义证据**：那 29 例（n ≤ 16 385、m ≤ 4 097）**进不了单元臂**（`poolg=0`），而本发改动全在单元臂体内 ⇒ 在那 29 例里是**死代码**。它只证明「没编坏、没改坏别的臂」。 |
| c4 / c6 两格 `bn=40`（`build/c4sel_count.py`） | 见 §5 | 单元臂**真跑**的两格：`poolg=1047 spok=1047` ⇒ 计数与语义都是真的。 |
| c5 形状（DD=3 + fp16，`build/c4sel_c5probe.py`） | C5LINE | c5 是**唯一**在单元臂里跑 DD=3 的判题格；本机没有 c5 fixture，`n/m` 也未测出。 |
| 判题机拓扑 | ✗ | µs 四格 `blockDim=20`、ms 三格 40；本机恒 `bn=40`。**本机没有任何 µs 读数**。 |
| CANN 编译 | ✗ | 本机是 g++ + 自写 shim。**AICore 的编译器语义（如禁 `unsigned↔float`）只在真机生效**；本发没写任何算术，风险为 0。 |
| `Pass` / WA | ✗ | 只有判题机能判。 |

## 10. 交付状态

- **sid = 未发**。本包由 `c4sel` 生成、由 `lead` 决定是否发；一个包**只写自己的 sid**。
- 五发是**仪器炮**：允许 `Pass` 掉、允许语义失败（除 delA）。任何一发读数到手后，**本包即作废、不再重发**。
- 生成脚本：`build/c4sel_mkdel.py`（五个包都由它从 `v2335-us4-fma` 逐字节复制 + 单点改）；本文件由
  `build/c4sel_mknotes.py` 生成（`newline='\\n'`，CRLF=0）。
'''
    txt = '''# %s —— c4 积木删除梯 · %s

> **这是仪器炮，不是候选优化。** 允许语义失败、允许 `Pass` 掉；它唯一的产品是
> 「删掉这一块，c4 的 µs 会掉多少」这一条**因果读数**。读数到手后本包即作废。
> **sid = 未发**（包内只写自己这一炮，没发过就写"未发"，不许借别人的 sid）。

## 0. 一句话

%s

## 1. 血统与指纹

血统包：`ops/radius/v2335-us4-fma`（c4 判题 **422.002 µs**、38.83 分、8/8 Pass 的干净基点）。
五发全部由 `build/c4sel_mkdel.py` 从它**整目录复制**后只改 `op_kernel/radius.cpp`，逐字节可复现。

| 文件 | 大小 | md5 |
|---|---|---|
%s

对照基线同样的 4 个文件：`op_kernel/radius.cpp` = `%s`，`op_host/radius.cpp` = `%s`，
`op_kernel/radius_tiling.h` = `%s`，`op_kernel/tiling_key_radius.h` = `%s`。
⇒ **只有 `op_kernel/radius.cpp` 变了，另外三个逐字节同基线**（host 未动 ⇒ `workspace` 红线自动保持）。

## 2. 唯一变量

%s

## 3. 为什么不是已封方向

%s

## 4. 预期增益与预登记判据

**预期**：%s

**预登记读法**（读数到手前写死，不许事后改）：

%s

**本发的专项判据**：

%s

## 5. 机制自检（本机 `[LOCAL]`，`build/c4sel_count.py`）

基线（`v2335-us4-fma`，c4-n24025-m7585-k64-f32，`bn=40`，**原子计数**）：

%s

**本发 Δ**：%s

**语义**：%s
%s

## 6. UB 反账（本发**零新增 UB**）

本发是**纯删除/短路**：没有新增任何 `LocalTensor`、没有改 `RadiusCsrUB<DD>` 的任何
`constexpr` 偏移、没有改 `pcap / nmax / spcap` ⇒ **UB 布局与基线逐字节相同**（§1 的
`radius_tiling.h` md5 已证；UB 偏移全在 `radius.cpp` 的 `RadiusCsrUB<2>/<3>` 里，本发没碰）。

基线布局（只列本发相关的上界，源 = `radius.cpp` L3612–3725）：

| 常量 | DD=2 | DD=3 | 本发 |
|---|---|---|---|
| `pcap` | 4096 | 2048 | 不变 |
| `nmax` | 1024 | 1728 | 不变 |
| `spcap` | 2048 | 3456 | 不变 |
| `ubEnd` | **188 928** | `cidIOff + 5·pblk·4` | 不变 |
| `ubEndR`（ramp 尾） | 190 976 | = `ubEnd` | 不变 |
| static_assert | `spBOff + 2048·4 ≤ 40 960`（L3708）、`ubEnd ≤ 192 512`（L3709）、`ubEndR ≤ 192 512`（L3707）、`oRM == ubEnd`（L3706）… | `ubEnd ≤ 188·1024`（L3710）、`ubEnd ≤ 192 512`（L3725）… | 全部原样成立 |

⇒ 188 KB 自留线（192 512 B）下 DD=2 余 **3 584 B**，与基线完全一致。

## 7. 边界自检（交付面）

| 项 | 状态 |
|---|---|
| **只 4 个文件** | `op_kernel/radius.cpp` + 3 个同基线文件 ⇒ 判题上传面不变 |
| **< 390 KB** | `op_kernel/radius.cpp` 约 341 KB（见 §1）⇒ 远低于 404 KB 编译超时线 |
| **`workspace` = 0** | `op_host/radius.cpp` **逐字节未改** ⇒ `GetWorkspaceSizes(1)[0] = 0`（host L154–156）原样 |
| **无新头文件** | `#include` 行零变化（判题只上传 4 文件，自造头文件必 `No such file`） |
| **禁用 API** | 无 `printf` / `getenv` / 环境变量 |
| **AICore 禁 `unsigned↔float`** | 本发**没有新增任何算术表达式**（只有注释、`if (DD==3)`、两行赋值、`#if 0`）⇒ 不可能引入该类错误 |
| **32 B 写粒度 / 基址对齐** | 未新增任何 `Duplicate` / 向量写 / 行跨步 |
| **`PipeBarrier<PIPE_V>` 纪律** | 未新增相邻 UB 读写（删代码不会造出新的读写依赖） |
| **`SyncAll` 只在最外层** | 未新增同步；本发若跳过 `syncAll`（delD）也是**全核一致**跳过 |
| **git** | 未执行任何 git 操作 |

%s
%s
''' % (pkg, d['title'], d['one'], '\n'.join(rows), BASE_MD5, HOST_MD5, TIL_MD5, KEY_MD5,
       d['var'], d['why'], d['pred'], PRE_REG, d['reg'], fam_table(d.get('delta'), pkg),
       d['mech'], d['sem'], d['extra'], LADDER, tail.replace('C5LINE', d.get('c5', '未跑')))
    return txt


def main():
    for pkg, d in PK.items():
        p = os.path.join(ROOT, 'ops', 'radius', pkg, 'NOTES.md')
        txt = build(pkg, d)
        bad = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
        assert not bad, '%s 控制字符 %r' % (pkg, bad[:5])
        with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(txt)
        raw = io.open(p, 'rb').read()
        assert b'\r\n' not in raw, pkg + ' CRLF'
        assert not raw.startswith(b'\xef\xbb\xbf'), pkg + ' BOM'
        print('%-12s %6d B  %d 行  md5=%s'
              % (pkg, len(raw), txt.count('\n'), hashlib.md5(raw).hexdigest()))


main()
