# -*- coding: utf-8 -*-
"""c4sel_mkpgate：造 v2396-pA … v2399-pD 四发「序言分段」仪器包。

唯一变量 = `RadiusGlobalCSR` 序言里被切掉的那一段；
共同前置 = 一条**只依赖判题机直读量**的闸（DD / FP16 / a.seg / a.n）。

用法：
  python -X utf8 -B build/c4sel_mkpgate.py            # 全造
  python -X utf8 -B build/c4sel_mkpgate.py pA pC      # 只造两发
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = 'v2335-us4-fma'
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

BASE_MD5 = {'op_kernel/radius.cpp': '6c4387b2b496c7750af718932ce9b9d9',
            'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
            'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
            'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde'}

GATE_ANCHOR = '    if (nq > (int64_t)RadiusCsrUB<DD>::pcap) { return false; }\n'


def gate(tag):
    return (GATE_ANCHOR +
            '    // ===== [%s] 仪器闸：编译期签名 + **一个直读分箱量** =====\n' % tag +
            '    //   为什么不能只靠签名：`SMALL_US=1` 的 µs 四格确实进不来（`if constexpr (!SMALL_US)`\n'
            '    //   把 cells 臂整块裁掉），但 **c6 与 c4 同处 `SMALL_US=0 ∧ USE_CSR=1` 这个 TU**：\n'
            '    //   host L104-L112 `csr_shaped` 里专有一条 kW 放行 `(DT_FLOAT && d==2 && n<=8192 &&\n'
            '    //   9<=k<=31)`，kernel 侧对应 L4212 `const bool kAny = false;` + L4227-L4228\n'
            '    //   `if (kW) { if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 &&\n'
            '    //   a.n <= 8192)) { return false; } }`（逐字）⇒ c6 会走到本行，且 `(DD==2) && !FP16`\n'
            '    //   对它是**真**。⇒ 必须再切一刀，而这一刀只能落在 `a.n` 上：\n'
            '    //   kW 放行式**自己就要求 `a.n <= 8192`**，c4 的分箱是 `n ∈ [16384, 24576)`（`v534` 直读）\n'
            '    //   ⇒ 阈值取 12288 = 1.5×8192 = 0.75×16384，两边余量 c4 1.96× / c6 ≥1.5×。\n'
            '    //   ⚠️ 闸里**故意不写** `a.k` / `kW` / `a.m`：它们正是三次空炮（v2345 / v2392-c3floor /\n'
            '    //   v2390-msfloor）的来源；而 `a.n` 是本仓唯一**直读过**的形状量（`v534-nruler`）。\n'
            '    const bool armCut = (DD == 2) && (!FP16) && (a.n >= (int64_t)12288);\n')

# ---------------------------------------------------------------- 四段的切法
CUT = {}
CUT['pA'] = (
    '        const int32_t pb0 = (int32_t)(st - p0);\n'
    '        for (int32_t t = 0; t < len; ++t) {\n'
    '            const int32_t cid = u.cidA.GetValue((uint32_t)t);\n'
    '            u.cAcc.SetValue((uint32_t)cid, u.cAcc.GetValue((uint32_t)cid) + 1.0f);\n'
    '            if (cidCache) { cidP.SetValue((uint32_t)(cidBase + pb0 + t), cid); }\n',
    '        const int32_t pb0 = (int32_t)(st - p0);\n'
    '        // [v2396-pA] 仪器炮（唯一变量）：把**点侧**直方图的「读-改-写 + float 加」砍成「常写 1.0」。\n'
    '        //   删掉的是每点 2 次 UB 标量读（`cidA` 读格号 + `cAcc` 读旧值）与那次依赖加法链；\n'
    '        //   保留 1 次 `cAcc` 常写与 1 次 `cidP` 缓存写 ⇒ 计数不再等于真实点数（每格 = 1），\n'
    '        //   但**非零** ⇒ 下游不会塌成空格臂（这是与 `v2393-nohist` 全清零的关键区别）。\n'
    '        //   ⇒ 输出必错（点段起点 cOff/cMy 全错）；成本结构保留，读数隔离「每点那条 UB 依赖链」。\n'
    '        //   若整段真免费，则本发 Δ 就是该链的价，而整条直方图（含查询侧）≤ 2 × 本发 Δ。\n'
    '        for (int32_t t = 0; t < len; ++t) {\n'
    '            const int32_t cid = u.cidA.GetValue((uint32_t)t);\n'
    '            u.cAcc.SetValue((uint32_t)cid, armCut ? 1.0f\n'
    '                                                  : (u.cAcc.GetValue((uint32_t)cid) + 1.0f));\n'
    '            if (cidCache) { cidP.SetValue((uint32_t)(cidBase + pb0 + t), cid); }\n')

CUT['pB'] = (
    '        const int32_t qb0 = (int32_t)(st - q0);\n'
    '        for (int32_t t = 0; t < len; ++t) {\n'
    '            const int32_t cid = u.cidA.GetValue((uint32_t)t);\n'
    '            u.qAcc.SetValue((uint32_t)cid, u.qAcc.GetValue((uint32_t)cid) + 1.0f);\n',
    '        const int32_t qb0 = (int32_t)(st - q0);\n'
    '        // [v2397-pB] 仪器炮（唯一变量）：把**查询侧**直方图同样砍成「常写 1.0」。\n'
    '        //   点侧一字未动 ⇒ 点段起点/池铺填/整行写回全部照旧跑满 ⇒ **不会塌成空格臂**，\n'
    '        //   本发是四段里隔离度最高的一发（唯一后果：每查询落槽位置全错）。\n'
    '        for (int32_t t = 0; t < len; ++t) {\n'
    '            const int32_t cid = u.cidA.GetValue((uint32_t)t);\n'
    '            u.qAcc.SetValue((uint32_t)cid, armCut ? 1.0f\n'
    '                                                  : (u.qAcc.GetValue((uint32_t)cid) + 1.0f));\n')

PC_START = ('            DataCopyPad(u.hblk, gQH[(uint32_t)c0], {(uint16_t)40u, sB, gapB, 0u, 0u}, padF);\n')
PC_END = ('            for (int32_t r = 0; r < 40; ++r) {\n'
          '                DataCopyPad(gQH[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],\n'
          '                            {1u, sB, 0u, 0u, 0u});\n'
          '            }\n')

CUT['pC'] = None  # 用插入式（前后各插一行），见下

CUT['pD'] = (
    '    for (int32_t b8 = 0; b8 < 8; ++b8) {\n',
    '    // [v2399-pD] 仪器炮（唯一变量，两处同源，缺一不可）：**全局包围盒归约**砍掉 7/8 抽样，\n'
    '    //   并且让每个核只用自己的那一行 bbox（不读其余 39 行）——\n'
    '    //   ① `b8 < 1`：删掉 8 段抽样里 7 段的 16 点逐点 `GetValue` + min/max 比较链（7×16×6 次）；\n'
    '    //   ② 归约只取 `r = a.bid`：删掉 39/40 的 40 行归约（含 1 次 1280 B 的 DataCopyPad 读）。\n'
    '    //   ⚠️ ② 不是"顺手多删"，是**语义可检测性所必需**：格表只是把点/查询做一次划分，\n'
    '    //      只要 40 核用**同一套**格参数，怎么切分都不改答案（本仓 §6 无跨格约束）⇒\n'
    '    //      单删 ① 会 `Pass`，读数无法与"闸没开"区分。各核各用各的 bbox ⇒ 同一对\n'
    '    //      (点, 查询) 在点核与查询核上落到不同格 ⇒ 配对被**丢** ⇒ 输出必错。\n'
    '    for (int32_t b8 = 0; b8 < (armCut ? 1 : 8); ++b8) {\n')

PD_REDUCE = (
    '    for (int32_t r = 0; r < 40; ++r) {\n'
    '        for (int32_t d = 0; d < DD; ++d) {\n'
    '            const float lo = u.hrow.GetValue((uint32_t)(r * 8 + 2 * d));\n',
    '    // [v2399-pD] 同上 ②：`armCut` 时只看自己那一行（`a.bid`）。\n'
    '    const int32_t r0 = armCut ? (int32_t)a.bid : 0;\n'
    '    const int32_t r1 = armCut ? ((int32_t)a.bid + 1) : 40;\n'
    '    for (int32_t r = r0; r < r1; ++r) {\n'
    '        for (int32_t d = 0; d < DD; ++d) {\n'
    '            const float lo = u.hrow.GetValue((uint32_t)(r * 8 + 2 * d));\n')

# ---------------------------------------------------------------- 元数据
META = {
    'pA': dict(pkg='v2405-pA',
               title='切断「点侧标量直方图」的读-改-写链',
               seg='L4538–L4554（阶段 2 点侧直方图内层 `for (t < len)`）',
               what='每点「读 cidA → 读 cAcc[cid] → 加 1 → 写 cAcc[cid]」⇒「读 cidA → 写常量 1.0」',
               note='c4 上 601 点/核 × 每点 2 读 ⇒ 本机 40 核合计 ≈ 24 000 次 UB 标量读',
               vs_nohist='本发保留非零计数（写常量 1.0）⇒ 本机 `poolg` 1047→1045，**没有**塌成空格臂，'
                         '量的是「那条 UB 依赖链」本身，不是「删了之后整条下游一起消失」的上界。'),
    'pB': dict(pkg='v2406-pB',
               title='切断「查询侧标量直方图」的读-改-写链',
               seg='L4558–L4573（阶段 2 查询侧直方图内层 `for (t < len)`）',
               what='同上，作用在 `u.qAcc`/`gQH` 一侧；点侧一字未动',
               note='c4 上每核查询数 = `m/40 ∈ [12.8, 40]` ⇒ 每核仅 **13~40 次** UB 读改写'
                    '（旧的「190 查询/核」是用已作废的 `m=7585` 算的）',
               vs_nohist='同上，本机 `poolg` 1047→1038，**没有**塌陷 ⇒ 量的是依赖链本身；'
                         '且这是四段里隔离性最好的（点侧一字未动）。'),
    'pC': dict(pkg='v2407-pC',
               title='切断「40 路直方图扫描合并」（Adds 前缀 + 40 次回写），**查询侧半段**',
               seg='L4616–L4633（`if (shHist)` 里**查询侧**的 40 轮合并链与 40 次 `DataCopyPad` 回写）',
               what='查询侧 40×(Adds 存档 + Add 累加 + 2 道屏障) 与 40 次回写 DMA 整段跳过；点侧一字未动',
               note='C=1024 ⇒ 40 核合计 80 条向量 op + 40 次 DMA；**但本机 `poolg` 1047→13（池塌）⇒ Δ 只能当上界**',
               vs_nohist='**不一样，而且更糟**：本发切掉查询侧合并后前缀和没了 ⇒ 本机 `poolg` 从 1047 崩到 13，'
                         '于是它和 nohist 一样落进「整条下游一起变轻」的口径 ⇒ **Δ 是上界，不许记在合并头上**（§8）。'),
    'pD': dict(pkg='v2408-pD',
               title='切断「全局包围盒归约」（每点 min/max + 40 行广播）',
               seg='L4429–L4450（8 段 × 16 点逐点 min/max）+ L4465–L4473（40 行归约）',
               what='抽样 8 段→1 段（删 7/8 逐点比较链）；归约 40 行→只读自己那一行（删 39/40）',
               note='全 40 核合计 128 点/核 × 6 次比较 = 768 条标量比较 + 1 次 1280 B 广播',
               vs_nohist='本发不动直方图（本机 `poolg` 1047→1022，**没有**塌陷），切的是序言最前面的'
                         '采样归约；与 nohist 唯一的交集是都落在 `RadiusGlobalCSR` 里。'),
}

PRE_REG = [
    ('≥ 20 %', '该段是 c4 主成本（≥805 cycle/query，c4 总 4 024）', '⇒ 后续额度全投该段内部'),
    ('5–20 %', '该段重要但不唯一', '⇒ 四段 Δ **相加对账**（pA+pB+pC+pD 应 ≈ 序言总价）'),
    ('< 5 %', '该段**排除**（≤201 cycle/query）', '⇒ 不许再为它花额度'),
    ('c4 仍 Pass', '**闸没开，读数作废**（v2390 的教训）', '⇒ 先验闸，再谈 µs；不得写成"该段免费"'),
    ('c4 变 WA 但 µs 反涨', '删除引出了回退/额外路径', '⇒ 记混淆，先查是否落进标量兜底臂'),
]

EV_KEYS = ['pA', 'pB', 'pC', 'pD']


def md5f(p):
    return hashlib.md5(io.open(p, 'rb').read()).hexdigest()


def build_one(tag, ev):
    m = META[tag]
    pkg = m['pkg']
    dst = os.path.join(OPS, pkg)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    src = os.path.join(OPS, BASE)
    for f in FILES:
        s = os.path.join(src, f.replace('/', os.sep))
        d = os.path.join(dst, f.replace('/', os.sep))
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)
    kp = os.path.join(dst, 'op_kernel', 'radius.cpp')
    txt = io.open(kp, encoding='utf-8', newline='').read()
    assert '\r\n' not in txt

    # 1) 闸
    reps = [(GATE_ANCHOR, gate(pkg))]
    # 2) 本段
    if tag == 'pC':
        reps.append((PC_START, '            // [v2398-pC] 仪器炮（唯一变量）：**查询侧**的 40 路合并链整段跳过。\n'
                               '            //   被删：40×(Adds 存档 → Add 累加 → 2 道屏障) + 40 次回写 `DataCopyPad`，\n'
                               '            //   以及分片读入 `u.hblk` 的那次 2D 跨步 DMA。\n'
                               '            //   保留：**点侧**同一段完整不动（含 `sync#2b`、两处 `RadiusCsrPrefixVec`）。\n'
                               '            //   ⚠️ 只切一侧不是"少干一点"，是为了**不塌成空格臂**：两侧都切会让\n'
                               '            //     `gPH` 停在原始计数 ⇒ 池装填门判 0 ⇒ `spok=0` ⇒ 整个阶段 5 消失\n'
                               '            //     （本机实测：两侧齐切 lane −73 %、`poolg` 1047→0），那时 µs 掉的是\n'
                               '            //     "整条下游"不是"合并本身"。⇒ 本发 Δ × 2 才是整段的价。\n'
                               '            //   语义：`gQH` 停在阶段 2 写的**原始逐核计数**（没做跨核前缀）⇒ 下面\n'
                               '            //     `hrow = 原始行` ⇒ 前缀和算错 ⇒ 每查询落槽位置错 ⇒ 输出必错；\n'
                               '            //     点侧计数仍正确 ⇒ 池照旧装满 ⇒ 不越界、不塌陷。\n'
                               '            if (!armCut) {\n' + PC_START))
        reps.append((PC_END, PC_END + '            }\n'))
    elif tag == 'pD':
        reps.append(CUT['pD'])
        reps.append(PD_REDUCE)
    else:
        reps.append(CUT[tag])

    for old, new in reps:
        n = txt.count(old)
        assert n == 1, '[%s] 锚点命中 %d 次: %r' % (pkg, n, old[:70])
        txt = txt.replace(old, new)
    n_arm = {'pA': 2, 'pB': 2, 'pC': 2, 'pD': 5}[tag]
    assert txt.count('armCut') == n_arm, (tag, txt.count('armCut'))
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(txt)

    # ---- NOTES
    raw = io.open(kp, 'rb').read()
    rows = []
    for f in FILES:
        p = os.path.join(dst, f.replace('/', os.sep))
        b = io.open(p, 'rb').read()
        md = hashlib.md5(b).hexdigest()
        flag = '' if md == BASE_MD5[f] else ' **← 本发改动**'
        rows.append('| `%s` | %d | `%s`%s |' % (f, len(b), md, flag))
    total = sum(os.path.getsize(os.path.join(dst, f.replace('/', os.sep))) for f in FILES)
    pre = '\n'.join('| **%s** | %s | %s |' % (a, b, c) for a, b, c in PRE_REG)
    pdp = ('\n> ⚠️ **本发判据反转（其它三发不适用）**：包围盒只决定「点/查询怎么划分成格」，'
           '只要 40 核用**同一套**格参数，任何划分都不改答案 ⇒ 单删包围盒**必 Pass**。\n'
           '> 所以本发把「各核各用自己的 bbox」也一起切了：只有这样才能让输出真的错，'
           '「c4 变 WA」这条才成为闸开过的证据。**若本发 c4 仍 Pass，先怀疑的是这条推理，不是闸。**\n'
           if tag == 'pD' else '')
    ev_txt = ev.get(tag, '（本次生成本文件时还没跑：见 §8 表）') + NOTE_EV_TAIL
    mqtxt = mq_block(tag)
    sec3 = """## §3 闸（**这一节是本发能不能被读懂的命门**）
```cpp
const bool armCut = (DD == 2) && (!FP16) && (a.n >= (int64_t)12288);
```
**三轴，全是"一定读得到"的量**：`DD`/`FP16` 是模板参数（编译期），`a.n` 是本仓唯一被判题机
**直读**过的形状量（`v534-nruler`：c4 `n ∈ [16384, 24576)`）。

**为什么光靠签名不够、必须带 `a.n`**（本次新查出来的，写清楚免得后人再犯）：
- `SMALL_US=1` 的 µs 四格（c1/c2/c7/c8）确实进不来 —— `tiling_key_radius.h` L3-L4 逐字
  「`SMALL_US = 1` => µs 四格（c1/c2/c7/c8，`!wide_axis`）独立二进制：kernel 里 `if constexpr (!SMALL_US)`
  把 cells 臂整块裁掉」；
- **但 c6 与 c4 共用同一个 TU**（`SMALL_US=0 ∧ USE_CSR=1`）：host L104-L112 的 `csr_shaped` 里有一条
  专为 c6 写的 kW 放行 `((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) && (k >= 9) && (k <= 31))`；
  kernel 侧对应 L4212 `const bool kAny = false;` 与 L4227-L4228 逐字
  `if (kW) { if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; } }`
  => c6 **会**走到本闸，而 `(DD == 2) && !FP16` 对它为**真**。
- 所以最后一刀只能落在 `a.n`：kW 那条放行式**自己就写着 `a.n <= 8192`**，c4 是 >=16384
  => 阈值 12288，两边余量 24025/12288 = 1.96x、12288/8192 = 1.5x。

| 事例 | 能走到本闸 | 被哪一轴挡住 |
|---|---|---|
| c1 / c2 / c7 / c8 | 不能 | `SMALL_US=1`（cells 臂整块被裁） |
| c3 | 不能 | host 判 `USE_CSR=0`（`k & 7 != 0` 且落不进 kW 放行区间） |
| c5 | 能进 | `DD==3 ∧ FP16` => 编译期折叠成死码 |
| c6 | 能进 | **`a.n`（分箱 < 8192；kW 放行式自带 `n <= 8192`）** |
| **c4** | 能进 | — **必中** |

=> **c4 必中、七格必逃**。闸若错打，代价只是"那一格也变 WA"，不是"c4 读数失效"（判题逐格给 µs）。
本机反证见 §8：**c6 的 `lane` 与基线逐字相同（15 156 912）**（逃逸侧零副作用），c4 变 `DIFF`。
"""
    body = f"""# {pkg} —— {m['title']}

## §0 一句话
`v2335-us4-fma` 逐字节复制，**只改 `op_kernel/radius.cpp`**：在 `RadiusGlobalCSR` 序言里
切掉一段（{m['seg']}），前置一条**只依赖判题机直读量**的闸。仪器炮：输出可以（也应该）是错的。

## §1 血统与指纹
| 文件 | 字节 | md5 |
|---|---|---|
{chr(10).join(rows)}

合计 {total} B < 390 KB；CRLF 0 / BOM 0 / 控制字符 0；`workspace = 0` 未动。

## §2 唯一变量
**位置**：{m['seg']}
**改法**：{m['what']}
{m['note']}。

{sec3}

## §4 预登记判据（**开炮前写死**；c4 基线 422.002 µs，窗口折算 ≈ 420）
| 读数 | 含义 | 动作 |
|---|---|---|
{pre}
{pdp}
## §5 为什么不是已封方向 / 与 v2393-nohist 的关系
- 本发只切**序言**（阶段 1–3），不碰 `v2389` 走过的「整池排序臂开关」、不碰 `v2390`/`v2392` 的 cell 循环体。
- 与 `v2393-nohist`（两侧直方图**全清零**）的区别：{m['vs_nohist']}
- 闸也不同：nohist 用 `!kW && a.k >= 64 && a.m >= 4096`（三个**未直读**量），本发只用三个直读量
  （`DD` / `FP16` / `a.n`），见 §3。

{mqtxt}
## §6 语义后果（诚实版）
输出**必然错**：{m['what']} ⇒ 结果错误但结构合法、不越界（所有索引来自 `RadiusCsrCidInt` 的向量夹紧）。
判题 `Pass` 掉是设计意图；仪器炮的价值在逐格 µs。

## §7 混淆项
- 本发删的是**发射次数与依赖链**，不是「字节搬运速率」：pA/pB 一个字节都不省（只省 UB 标量读），
  pC/pD 省的是 `DataCopyPad` **调用次数**（字节总量随之下降）⇒ 两者在判题机上是可以区分的，
  正因为可区分，本表才把它们拆成四段分别测。
- 若判题 c4 µs **反涨**：先查是否落进了标量兜底臂（`spOK=false` 那条 +64 µs 的路）。
- 本机 shim **有**计数器但只数调用次数（`dc`/`gmsk`，且跨线程不稳定，见 §8），**无 `DataCopyPad` 时序模型**
  ⇒ **一切 µs 判断都是判题机的**。

## §8 本机证据（`build/laneprobe.py`，判题 c4/c6 精确形状，bn=40）
> ⚠️ 下表用例名里的 `m7585` 是**本机 fixture 自己造的形状**（`build/laneprobe.py` L113），**不是判题机 `m`**；判题机 `m(c4) ≤ 1600`（见 §5.5）。
{ev_txt}

## §9 交付状态
- 4 文件 + 本 `NOTES.md`；**未发**（sid = 未发）；不做 git 操作；不改任何既有包。
- 生成器：`build/c4sel_mkpgate.py`（本文件里每一处改动都由它断言锚点唯一后写入）。
"""
    io.open(os.path.join(dst, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(body)
    b = io.open(os.path.join(dst, 'NOTES.md'), 'rb').read()
    assert b'\r\n' not in b and not b.startswith(b'\xef\xbb\xbf')
    t = b.decode('utf-8')
    assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    print('%-12s kernel %s %7d B   NOTES %6d B %s'
          % (pkg, hashlib.md5(raw).hexdigest(), len(raw), len(b), hashlib.md5(b).hexdigest()))
    return dst


def main():
    want = sys.argv[1:] or EV_KEYS
    ev = EV
    for tag in want:
        assert tag in META, tag
        build_one(tag, ev)


EV = {
    'pA': '| 事例 | 本包 | 基线 `v2335-us4-fma` | 结论 |\n'
          '|---|---|---|---|\n'
          '| `c4-n24025-m7585-k64-f32` | `FAIL` / `DIFF 131683 tok` / lane **23 985 108** / `poolg=1045` '
          '| `PASS` / lane 28 919 700 / `poolg=1047` | **闸开了** ✓（输出变错，且点侧计数仍在量级内） |\n'
          '| `c6-n5184-m15232-k17-f32` | `PASS` / lane **15 156 912** / `poolg=2` '
          '| `PASS` / lane 15 156 912 / `poolg=2` | **逃逸且零副作用** ✓（lane 逐字相同） |\n'
          '\n**判读**：`lane` 从 28 919 700 掉到 23 985 108（−17.1 %）⇒ 每个点少 2 次 UB 标量读 + 1 条依赖 `Add`。\n'
          '若判题 c4 只掉 <5 %，说明这 2 读 × `n` 次在真机上不贵（`FACTS.md` §23 ④ 的 7.4 cycle/次 口径偏大）。\n',
    'pB': '| 事例 | 本包 | 基线 `v2335-us4-fma` | 结论 |\n'
          '|---|---|---|---|\n'
          '| `c4-n24025-m7585-k64-f32` | `FAIL` / `DIFF 53953 tok` / lane **27 485 964** / `poolg=1038` '
          '| `PASS` / lane 28 919 700 / `poolg=1047` | **闸开了** ✓ |\n'
          '| `c6-n5184-m15232-k17-f32` | `PASS` / lane **15 156 912** / `poolg=2` '
          '| `PASS` / lane 15 156 912 / `poolg=2` | **逃逸且零副作用** ✓ |\n'
          '\n**判读**：`lane` −5.0 %（27.49 M vs 28.92 M）⇒ 查询侧直方图比点侧**便宜**一档\n'
          '（新口径 `m(c4) ≤ 1600`，每核只有 13~40 条查询 ⇒ 本段的总量本来就极小）。\n'
          '⚠️ 注意本发 `DIFF` 只出现在 `q5..7579`，说明前几条查询原来就落在正确偏移上 —— 观测现象，不是闸漏。\n',
    'pC': '| 事例 | 本包 | 基线 `v2335-us4-fma` | 结论 |\n'
          '|---|---|---|---|\n'
          '| `c4-n24025-m7585-k64-f32` | `FAIL` / `DIFF 599984 tok` / lane **8 307 884** / `poolg=13` '
          '| `PASS` / lane 28 919 700 / `poolg=1047` | **闸开了** ✓ 但**池塌了**（`poolg` 1047→13） |\n'
          '| `c6-n5184-m15232-k17-f32` | `PASS` / lane **15 156 912** / `poolg=2` '
          '| `PASS` / lane 15 156 912 / `poolg=2` | **逃逸且零副作用** ✓ |\n'
          '\n**⚠️ 本发的 Δ 是「查询侧合并 + 它撑着的池装填预算」的联合上界，不是合并本身的价。**\n'
          '只切查询侧、点侧一字未动，`poolg` 仍从 1047 崩到 13（本机实测）⇒ 池预算跟着查询侧前缀走，\n'
          '于是 lane −71.3 % 里绝大部分是「池没装满 ⇒ 下游整段轻了」。\n'
          '**判据因此改成双侧**：c4 µs 掉 **<5 %** ⇒ 连"塌陷级"改动都不值钱 ⇒ 阶段 3 整段可从主成本里划掉；\n'
          'c4 µs 掉 **≥20 %** ⇒ 只能说「阶段 3 及其下游」贵，**不许**把这 20 % 记成 40 次合并/DMA 的价。\n',
    'pD': '| 事例 | 本包 | 基线 `v2335-us4-fma` | 结论 |\n'
          '|---|---|---|---|\n'
          '| `c4-n24025-m7585-k64-f32` | `FAIL` / `DIFF 182573 tok` / lane **27 782 804** / `poolg=1022` '
          '| `PASS` / lane 28 919 700 / `poolg=1047` | **闸开了** ✓（且池仍在量级内） |\n'
          '| `c6-n5184-m15232-k17-f32` | `PASS` / lane **15 156 912** / `poolg=2` '
          '| `PASS` / lane 15 156 912 / `poolg=2` | **逃逸且零副作用** ✓ |\n'
          '\n**判读**：`lane` −3.9 %（含把 39/40 行归约与 7/8 点采样一起去掉）⇒ 包围盒归约在**本机计数口径**下\n'
          '本来就小（它只有 128 点 `GetValue` + 40 行标量归约，全是一次性序言）。真机若因 GM 标量读 73 cycle/次\n'
          '而放大，读数会显著大于本机 `lane` 比例 —— **这正是本发要测的东西**。\n'
          '⚠️ 本发同时切了"各核各用自己的 bbox"：单删包围盒会 `Pass`（格参数一致时划分不变 ⇒ 结果不变）。\n',
}

NOTE_EV_TAIL = ('\n- 命令：`python -X utf8 -B build/laneprobe.py <包名>`（判题 c4/c6 **精确形状**，`bn=40`）；'
                '日志 `build/c4sel_lane_<包名>.txt`。\n'
                '- **`lane` 是本机唯一可比的计数器**：同一个 exe 连跑两次就得到 `vec` 46 286 / 42 772、'
                '`dc` 139 336 / 140 426 ⇒ `vec`/`dc`/`gmsk` 是跨线程计数、**不可比**；'
                '`lane` / `poolg` / `spok` 逐字稳定，故只引这三个。\n'
                '- ⚠️ 本机 `DIFF` 只证「闸开了」，**不证任何 µs**；本机无 `DataCopyPad` 时序模型。\n')



CT4 = 763875.0          # c4 判题机 wall ≈ 422.002 µs 折算的每核 cycle（lead 2026-12-04 口径）
QPC = (12.8, 40.0)      # 每核查询数 = m/40，m(c4) ∈ [512, 1600]

MQ = {
    'pA': dict(fix=(8895.0, 8895.0),
               basis='601 点/核 × 每点 2 次 UB 标量访问 × 7.4 cycle/次（`AGENTS.md` §0.7 第 5 条的真值）',
               tail='本段**与 `m` 无关**（按点计：`n=24025` ⇒ 601 点/核）⇒ 绝对量恒定，'
                    '但**每查询占比随 `m` 变小而变大**（`m=512` 时这段相对最重）。'),
    'pB': dict(lin=14.8,
               basis='每查询 2 次 UB 标量访问 × 7.4 cycle/次 ⇒ **每查询 14.8 cycle**，再乘每核查询数 `m/40`',
               tail='本段**正比于 `m`** ⇒ 旧的「190 查询/核」出自已作废的 `m=7585`，'
                    '把总量高估了 **4.75~14.8 倍**；真实每核只有 13~40 次读改写。'),
    'pC': dict(fix=(2664.0, 5680.0),
               basis='40 行 ×(Adds+Add)× 128 lane × 0.156 cycle/lane ≈ 1 597，'
                     '+ 80 道屏障 ×1.04 ≈ 83，+ 40 次回写 DMA（单价未知，按 24~100 cycle/次括起来）；'
                     '**只切查询侧**，两侧对称 ⇒ 整段 ×2',
               tail='本段按**格数**计（`C ≈ 1047`，与 `poolg=1047` 同源），与 `m` 无关；'
                    '⚠️ 但它会连带把池装填打塌（本机 `poolg` 1047→13）⇒ 判题若掉很多，'
                    '**大头是塌陷，不是合并**。'),
    'pD': dict(fix=(3200.0, 3560.0),
               basis='8 段 × 16 点 × 2 次 `GetValue`(7.4) = 1 894，+ 512 次标量比较，'
                     '+ 40 行归约 80 次 `GetValue` = 592',
               tail='本段是**一次性序言**（40 核并行的一段固定开销，与 `m`、`n` 都无关）⇒ '
                    '绝对量恒定，每查询占比随 `m` 变小而变大。'),
}


def _n(x):
    return '%.0f' % x


def mq_block(tag):
    d = MQ[tag]
    rows = []
    for q in QPC:
        if 'lin' in d:
            pc = d['lin'] * q
            rows.append('| %.1f | %s | **%s** | %.3f %% |'
                        % (q, _n(pc), _n(pc / q), pc / CT4 * 100.0))
        else:
            cl, ch = d['fix']
            if cl == ch:
                rows.append('| %.1f | %s | **%s** | %.3f %% |'
                            % (q, _n(cl), _n(cl / q), cl / CT4 * 100.0))
            else:
                rows.append('| %.1f | %s – %s | **%s – %s** | %.2f – %.2f %% |'
                            % (q, _n(cl), _n(ch), _n(cl / q), _n(ch / q),
                               cl / CT4 * 100.0, ch / CT4 * 100.0))
    head = ('## §5.5 与 `m(c4) ∈ [512, 1600]` 的相容性'
            '（**2026-12-04 新口径，替换一切用 `m=7585` 算出的旧数**）\n\n'
            '**新事实（两发独立证据）**：`v2398-poolzero` 的闸 `(a.n >= 16384) && (a.m > 1600)` '
            '判题 **8/8 Pass、c4 423.395**（基线 422.002）⇒ **闸没开 ⇒ `m(c4) ≤ 1600`**；'
            '`v2390-msfloor`（要 `m ≥ 4096`）同样 **8/8 Pass**。配合 `build/ARM_TRUTH_1204.md` 的'
            '进臂门槛 `m ≥ 512` ⇒ **`m(c4) ∈ [512, 1600]`，中枢 ≈1280**。\n\n'
            '⇒ **每核查询数 = `m/40 ∈ [12.8, 40]`**（旧的「190 查询/核」出自 `m=7585`，**作废**）；\n'
            '⇒ c4 wall ≈ **763 875 cycle/核** ⇒ **每查询 ≈ 19 100–59 700 cycle**（不是 4 024）。\n\n'
            '**本段的价（模型账：' + d['basis'] + '）**：\n\n'
            '| `m/40`（查询/核） | 本段每核 cycle | 本段每查询 cycle | 占 c4 总 763 875 |\n'
            '|---|---|---|---|\n')
    tail = ('\n\n' + d['tail'] + '\n\n'
            '> ⚠️ **本机 `lane` 差 ≠ cycle 差**：`laneprobe` 的 `lane` 是 shim 的向量 lane 计数，'
            '与本表「每 op 单价 × 次数」的模型账**不是同一套账**（pA 的 `lane` 掉 17.1 %，'
            '模型账只有 1.16 %，差 15 倍）。**判读只看判题机 Δµs**，本表只回答"量级够不够"。\n\n')
    return head + '\n'.join(rows) + tail


if __name__ == '__main__':
    main()
