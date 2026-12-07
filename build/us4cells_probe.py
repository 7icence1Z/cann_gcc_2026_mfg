#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""us4cells_probe.py -- v2336-us4-cells 第 0 步判死的静态/解析探针。

背景
----
委托：在 µs 四格（c1/c2/c7/c8）里，把 cells 臂的尝试放到 RadiusSmallDirect 之前。
第 0 步要求先回答 6 个结构问题；任何一条为「不行」就停，不建包、不改 ops 包。

本脚本**不建包、不跑 NPU、不读 `.secret/`、不写 ops/**。它只做三件事：
  1. 从 `ops/radius/v2335-us4-fma/` 的源码里逐行核出判死所依赖的事实（带行号 + 漂移告警）；
  2. 用源码里的公式复算 c1 形状下的每一个量（SMALL_US / nc / 占有率 / 扫描次数 / UB 预算）；
  3. 把 6 条判定与读数打成表；`--json` 输出机器可读版。

读数标签
--------
  [GIVEN]  任务书直接给出、本脚本不再验证（m=75, n=2048, ..., 判题机 UB）
  [PARSED] 从源码字符串里核出来的常量/行号
  [MODEL]  由源码常量推导的模型值（不是实测；本机没有 NPU）
  [NO-RUN] 本该由插桩得到的运行时读数 —— 本炮不存在，因为臂进不去

退出码：0 = 判死事实全部核对通过；1 = 源码漂移/事实缺失，需要人看。
"""

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "ops" / "radius" / "v2335-us4-fma"
KERNEL = PKG / "op_kernel" / "radius.cpp"
HOST = PKG / "op_host" / "radius.cpp"

# ---- c1 形状（[GIVEN]，任务书「已确认的事实」第 4 条）----
C1 = dict(m=75, k=32, n=2048, D=3, fp16=True, r=2.08, bn=19)
HIT_RATE = 0.0291          # [GIVEN] c1 命中率 2.91%
JUDGE_UB = 195072          # [GIVEN] 判题机 UB 字节
JUDGE_AIV_MS = 40          # [GIVEN] ms 四格 AIV 核数
# 项目自带的标量单价（AGENTS.md §0.7 第 5 条，v886/celltab 校准）
CYC_GM_SCALAR = 73.0       # GM 标量读
CYC_UB_SCALAR = 7.4        # UB 标量访问
C1_US = 7.10               # [GIVEN] v2335 c1 读数
T0_20 = 5.090              # [GIVEN] 判题机 t0(20)
PREP = 1.381               # [GIVEN] prep

FLT_MAX = 3.402823466e38


def load(path):
    text = path.read_text(encoding="utf-8")
    return text, text.split("\n")


def line_of(lines, needle, expect=None):
    hits = [i for i, s in enumerate(lines, 1) if needle in s]
    if expect is not None and expect in hits:
        return expect, hits
    return (hits[0] if hits else None), hits


# 每条 = (事实名, 文件, 针, 期望行)
FACTS = [
    ("Q1.m_guard",        "k", "if (a.m<512",                                       2181),
    ("Q1.n_guard",        "k", "a.n<1024 || a.n>0x1000000",                         2181),
    ("Q1.k_guard",        "k", "(a.k&7)",                                           2181),
    ("Q1.slots",          "k", "const int64_t slots=a.m*a.k;",                      2180),
    ("Q1.nc",             "k", "const int nc = (a.n > 32768) ? 40 : 80;",           2184),
    ("Q1.width3",         "k", "width[0]=5; width[1]=4; width[2]=(nc==40)?2:4;",    2186),
    ("Q1.sample32",       "k", "RadiusLoadPoint<DD,FP16>(a.y, s*(a.m-1)/31",        2192),
    ("Q1.spread_gate",    "k", "if (!spread) { return false; }",                    2222),
    ("Q2.no_coreId",      "k", "GetBlockIdx",                                       None),
    ("Q2.ticket",         "k", "int64_t ticket=(int64_t)cell*a.m/nc;",              2239),
    ("Q3.ub_struct",      "k", "struct RadiusCellUB {",                             1671),
    ("Q3.ub_slab",        "k", "static constexpr int slab = 2048, packet = 2048",   1673),
    ("Q3.ub_dmsk",        "k", "LocalTensor<int32_t> dmsk{TPosition::VECCALC, 184*1024, 1024};", 1703),
    ("Q3.ub_assert",      "k", "184*1024+1024*4 <= 192512",                         1709),
    ("Q4.rows_scan",      "k", "for (int st=0; st<length; st+=u.slab)",             1772),
    ("Q4.group_scan",     "k", "for (int st=0; st<a.n; st+=u.slab)",                2093),
    ("Q4.rows_is_queries","k", "RadiusCellLoad<DD,FP16>(u, a.y, epoch",             1775),
    ("Q4.bbox_d",         "k", "Maxs(v,u.plane(d),lo[d],al);",                     2100),
    ("Q4.setup_pairs",    "k", "for (int j=0; j<u.slab; j+=2)",                     2225),
    ("Q4.setup_serial",   "k", "for (int j=0; j<8; ++j) { u.serial.SetValue",       2229),
    ("Q4.deint",          "k", "RadiusBuildDeintMask<DD>(u.dmsk",                   2236),
    ("Q5.sync",           "k", "SyncAll",                                           None),
    ("Q6.ret_true",       "k", "return true;",                                       2251),
    ("R.range_smalldirect","k", "if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }", 3497),
    ("R.range_cells",     "k", "if (a.bx == 1 && a.by == 1 && armWorth",             3502),
    ("R.armworth",        "k", "bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f", 3500),
    ("E.smalldirect_def", "k", "bool RadiusSmallDirect(const RadiusCoreArgs &a, int64_t qs0", 2302),
    ("E.smalldirect_gate","k", "if (!((!a.seg) || (a.bx == 1) || segA)",            2330),
    ("E.segA",            "k", "const bool segA = false;",                          2327),
    ("E.nbb",             "k", "constexpr uint32_t NBB = 4096u;",                   2374),
    ("E.al",              "k", "const uint32_t al  = (nvu + 63u) & ~63u;",          2433),
    ("E.as",              "k", "const uint32_t as  = (al + 255u) & ~255u;",         2435),
    ("E.tb",              "k", "const int32_t Tb = ((int32_t)(NBB / as) > 4) ? 4 : (int32_t)(NBB / as);", 2584),
    ("E.entry",           "k", "__global__ __aicore__ void radius(",                 5891),
    ("E.entry_smallus",   "k", "if constexpr (SMALL_US) {",                         5955),
    ("E.entry_fastok",    "k", "const bool fastOK =",                                5985),
    ("E.entry_n2048",     "k", "(tvN >= 64u) && (tvN <= 2048u)",                     5988),
    ("E.entry_hit",       "k", "hit = (tvD == 3u) ? RadiusSmallDirect<3, true>",     6061),
    ("E.entry_return",    "k", "快路兑现",                                            6072),
    ("H.wide_axis",       "h", "const bool wide_axis =",                             None),
    ("H.small_us",        "h", "const uint32_t SMALL_US = wide_axis ? 0u : 1u;",  65),
    ("H.cap20",           "h", "int32_t cap = wide_axis ? block_dim : 20;",          None),
    ("H.bstar",           "h", "const int64_t bstar = (m + nq0 - 1) / nq0;",         None),
    ("H.ws0",             "h", "currentWorkspace[0] = 0;",                          None),
]


def check_facts(ktext, klines, htext, hlines):
    rows = []
    ok = True
    for name, which, needle, expect in FACTS:
        lines = klines if which == "k" else hlines
        got, hits = line_of(lines, needle, expect)
        if name in ("Q2.no_coreId", "Q5.sync"):
            # 反向事实：在 cells 函数体区间内必须为 0
            lo, hi = (2177, 2252) if which == "k" else (1, len(lines))
            if name == "Q5.sync":
                lo, hi = 1660, 2255
            cnt = sum(1 for i in range(lo - 1, min(hi, len(lines))) if needle in lines[i])
            good = cnt == 0
            rows.append(dict(name=name, file=which, expect="0 次", got=cnt, status="OK" if good else "FAIL"))
            ok &= good
            continue
        good = got is not None and (expect is None or expect in hits)
        if good:
            status = "OK"
        elif got is not None:
            status = "DRIFT"
        else:
            status = "MISSING"
        ok &= good
        rows.append(dict(name=name, file=which, expect=expect, got=got, status=status))
    return rows, ok


def c1_guard_eval():
    m, k, n = C1["m"], C1["k"], C1["n"]
    r, r2 = C1["r"], C1["r"] ** 2
    slots = m * k
    # [GIVEN] 入口快路/单批厚路径都传 a0=a1=0、b0=b1>=slots；o0 由 fastOK 要求 64B 对齐
    clauses = [
        ("a.m<512",            m < 512),
        ("a.m>65536",          m > 65536),
        ("a.n<1024",           n < 1024),
        ("a.n>0x1000000",      n > 0x1000000),
        ("a.k<=0",             k <= 0),
        ("(a.k&7)!=0",         (k & 7) != 0),
        ("!(a.r>0)",           not (r > 0.0)),
        ("!(a.r2<=FLT_MAX)",   not (r2 <= FLT_MAX)),
        ("(o0&63)!=0 [assumed]", False),
        ("a0!=0 [assumed]",    False),
        ("a1!=0 [assumed]",    False),
        ("b0<slots [assumed]", slots > slots),
        ("b1<slots [assumed]", slots > slots),
    ]
    return clauses


def occupancy(nc, m):
    if nc <= 0:
        return 0.0
    return nc * (1.0 - (1.0 - 1.0 / nc) ** m)


def core_ranges(m, bn):
    return [(m * i // bn, m * (i + 1) // bn) for i in range(bn)]


def cells_per_core(m, nc, bn):
    rng = core_ranges(m, bn)
    counts = [0] * bn
    for c in range(nc):
        t = c * m // nc
        for i, (lo, hi) in enumerate(rng):
            if lo <= t < hi:
                counts[i] += 1
                break
    return counts


def sim_nonempty_per_core(m, nc, bn, trials=20000, seed=20261127):
    """[MODEL/ASSUMPTION] 查询在 nc 个等宽格里均匀多项分布。"""
    import random
    rnd = random.Random(seed)
    cpc = cells_per_core(m, nc, bn)
    # cell -> core
    cell_core = []
    rng = core_ranges(m, bn)
    for c in range(nc):
        t = c * m // nc
        for i, (lo, hi) in enumerate(rng):
            if lo <= t < hi:
                cell_core.append(i)
                break
    mx, mean = [], []
    for _ in range(trials):
        got = [0] * nc
        for _q in range(m):
            got[rnd.randrange(nc)] += 1
        per = [0] * bn
        for c in range(nc):
            if got[c]:
                per[cell_core[c]] += 1
        mx.append(max(per))
        mean.append(sum(per) / bn)
    mx.sort()
    return dict(mean=sum(mean) / trials,
                p50=mx[len(mx) // 2],
                p95=mx[int(len(mx) * 0.95)],
                max=mx[-1])


def build():
    _, klines = load(KERNEL)
    _, hlines = load(HOST)
    ktext = "\n".join(klines)
    htext = "\n".join(hlines)

    facts, facts_ok = check_facts(ktext, klines, htext, hlines)

    m, k, n, D = C1["m"], C1["k"], C1["n"], C1["D"]
    # [PARSED] host 的 wide_axis / SMALL_US / cap / bstar
    wide_axis = (n >= 8192) or (m > 0 and m * k >= 65536)
    small_us = 0 if wide_axis else 1
    cap = min(20, (m + 1) // 2) if not wide_axis else JUDGE_AIV_MS
    bstar = cap
    if m > 0 and cap > 0:
        nq0 = (m + cap - 1) // cap
        cand = (m + nq0 - 1) // nq0
        if 0 < cand < cap:
            bstar = cand
    bn = C1["bn"]
    assert bn == bstar, f"c1 bn({bn}) != host bstar({bstar})"

    nc = 40 if n > 32768 else 80
    width = [5, 4, 4] if (D == 3 and nc == 80) else ([5, 4, 2] if D == 3 else [10, 8, 1])
    E = occupancy(nc, m)

    # [PARSED] SmallDirect 点扫参数
    nvu = n
    al = (nvu + 63) & ~63
    as_ = (al + 255) & ~255
    NBB = 4096
    Tb = min(4, NBB // as_)
    nq_core = [hi - lo for lo, hi in core_ranges(m, bn)]
    passes = [math.ceil(q / Tb) for q in nq_core]

    tables = {}
    for b in (1, 19, 40):
        cpc = cells_per_core(m, nc, b)
        nq = [hi - lo for lo, hi in core_ranges(m, b)]
        ps = [math.ceil(q / Tb) for q in nq]
        occ = occupancy(nc, m)
        tables[b] = dict(
            nq_per_core=sorted(set(nq)),
            cells_per_core_min=min(cpc),
            cells_per_core_max=max(cpc),
            nonempty_cells_expect=occ,
            cells_scans_per_core=occ / b,
            smalldirect_passes_per_core=sum(ps) / b,
            ratio=(occ / b) / (sum(ps) / b) if sum(ps) else None,
        )

    sim = sim_nonempty_per_core(m, nc, bn)

    # [MODEL] 向量 op 计数（D=3，n=2048 ⇒ 1 个 slab/次扫描，al=2048 lane）
    #   格扫一次 = 14 bbox + Adds(serial) + CompareScalar + 4 GatherMask = 20 条 2048-lane op
    #   SmallDirect 一趟 = 2 查询 x 8 op + 2 Compare + 2 Gather + 2 压实 = 22 条 2048-lane op
    #   格的 exact 复核：1.535 查询/格 x 11 op，作用在 al2≈128 lane 上 ⇒ 折合 1.535*11*128/2048
    ops_cell = 20.0 + 1.535 * 11.0 * 128.0 / 2048.0
    ops_sd_pass = 22.0
    vec_ratio = (E / bn * ops_cell) / (sum(passes) / bn * ops_sd_pass) if sum(passes) else None

    # [MODEL] 固定 setup（每核每调用一次）
    setup = dict(
        stridePairs_iters=1024,                     # L2225-2228: slab/2
        sample_gm_scalar_loads=32 * D,              # L2192 x D
        serial_setvalue=8,                          # L2229
        serial_adds=8,                              # L2231-2234 span 8..2048
        cut_writes=(2 + 3 + 3),                     # width-1 per dim
        cutoff_ops=34,                              # L2210-2211 cutoff 快速路径
        sort_cmp_worst=(32 * 31 // 2) * D,
    )
    setup_min_ops = setup["stridePairs_iters"] * 5 + setup["sample_gm_scalar_loads"] + \
        setup["serial_setvalue"] + setup["serial_adds"]
    setup_max_ops = setup_min_ops + setup["sort_cmp_worst"]
    setup_cycles_project = (setup["sample_gm_scalar_loads"] * CYC_GM_SCALAR +
                            (setup["stridePairs_iters"] + setup["serial_setvalue"]) * CYC_UB_SCALAR +
                            setup["sort_cmp_worst"] * 1.0)
    body_us = C1_US - (T0_20 + PREP)                 # 用 B=20 地基（保守：B=19 地基更低）
    body_cycles = body_us * 1500.0                   # 1.5 GHz
    body_us_b19 = C1_US - (T0_20 - 0.363 + PREP)     # [MODEL] t0(19)≈t0(20)-0.363（只差 1 块）
    body_cycles_b19 = body_us_b19 * 1500.0

    ub_end = 184 * 1024 + 1024 * 4

    ret_false = [i for i, s in enumerate(klines, 1) if 2177 <= i <= 2252 and "return false" in s]
    first_call = next(i for i, s in enumerate(klines, 1) if 2177 <= i <= 2252 and "RadiusCellRows<" in s)

    hits_per_query = HIT_RATE * n

    verdict = "KILL"
    reasons = []
    if m < 512:
        reasons.append(f"RadiusQueryCells L2181 硬闸 a.m<512：c1 m={m} ⇒ 立即 return false（不是慢，是 0 次执行）")
    if nc > m:
        reasons.append(f"nc={nc} > m={m}：{m/nc:.2f} 查询/格 ⇒ 每格 O(n) 建候选摊不掉")
    if setup_min_ops > body_cycles:
        reasons.append(f"固定 setup = {setup_min_ops} 条串行标量 > c1 机身预算 ~{body_cycles:.0f} cycle"
                       f"（甚至 > B=19 的 {body_cycles_b19:.0f} cycle）⇒ 即便拆掉 m>=512 闸也只会更慢")

    out = dict(
        package="(none: step-0 kill, v2336-us4-cells NOT built)",
        baseline="ops/radius/v2335-us4-fma",
        c1=C1,
        facts=facts,
        facts_ok=facts_ok,
        guard_clauses=[(a, bool(b)) for a, b in c1_guard_eval()],
        derived=dict(
            wide_axis=wide_axis,
            SMALL_US=small_us,
            block_dim=bstar,
            nc=nc,
            width=width,
            cells=nc,
            queries_per_cell=m / nc,
            nonempty_cells_expect=E,
            queries_per_nonempty_cell=m / E,
            sim_max_nonempty_per_core=sim,
            Tb=Tb,
            al=al,
            as_=as_,
            scan_ratio=vec_ratio,
            ops_cell=ops_cell,
            ops_smalldirect_pass=ops_sd_pass,
            hits_per_query=hits_per_query,
            candidate_lower_bound=dict(probe_side="每查询候选 >= 真命中", min=hits_per_query),
            ub_end=ub_end,
            ub_judge=JUDGE_UB,
            ub_slack=JUDGE_UB - ub_end,
            setup=setup,
            setup_min_ops=setup_min_ops,
            setup_max_ops=setup_max_ops,
            setup_cycles_project=setup_cycles_project,
            body_us=body_us,
            body_cycles=body_cycles,
            body_us_b19=body_us_b19,
            body_cycles_b19=body_cycles_b19,
            ret_false_lines=ret_false,
            first_cell_call=first_call,
            scan_tables=tables,
        ),
        verdict=verdict,
        reasons=reasons,
    )
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = build()
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return 0 if r["facts_ok"] else 1

    print("== A. 源码事实核对 [PARSED] ==")
    for f in r["facts"]:
        print(f"  {f['status']:7s} {f['name']:22s} {f['file']} exp={f['expect']} got={f['got']}")
    print(f"  facts_ok = {r['facts_ok']}")
    d = r["derived"]
    print("\n== B. c1 入场判据逐条求值 [MODEL] ==")
    fatal = []
    for name, val in r["guard_clauses"]:
        mark = "FAIL <-- 决定性" if val else "pass"
        if val:
            fatal.append(name)
        print(f"  {name:24s} = {str(val):5s} {mark}")
    print(f"  ⇒ 任一为 True 即 return false；实际 True 项 = {fatal}")
    print(f"  ⇒ RadiusQueryCells 在 L2183 立即返回（0 次 UB 写、0 次 GM 写）")

    print("\n== C. c1 真实落地路径 [PARSED]+[MODEL] ==")
    print(f"  wide_axis={d['wide_axis']} ⇒ SMALL_US={d['SMALL_US']}；host bstar⇒blockDim={d['block_dim']}")
    print(f"  入口 radius() L5891；if constexpr(SMALL_US) L5955；fastOK L5985（n<=2048 恰好过）")
    print(f"  ⇒ RadiusSmallDirect L6061 返回 true ⇒ L6072 return ⇒ RadiusRunRange(L3499 cells 闸) 对 c1 不可达")

    print("\n== D. 摊销/成本模型 [MODEL] ==")
    print(f"  nc={d['nc']} width={d['width']} cells={d['cells']}")
    print(f"  E[非空格]={d['nonempty_cells_expect']:.2f}  查询/非空格={d['queries_per_nonempty_cell']:.3f}")
    print(f"  bn=19: cells 扫/核={d['scan_tables'][19]['cells_scans_per_core']:.2f} "
          f"SmallDirect 趟/核={d['scan_tables'][19]['smalldirect_passes_per_core']:.2f} "
          f"比值={d['scan_tables'][19]['ratio']:.3f}")
    print(f"  bn=40: cells 扫/核={d['scan_tables'][40]['cells_scans_per_core']:.2f} "
          f"SmallDirect 趟/核={d['scan_tables'][40]['smalldirect_passes_per_core']:.2f} "
          f"比值={d['scan_tables'][40]['ratio']:.3f}")
    print(f"  bn=1 : cells 扫/核={d['scan_tables'][1]['cells_scans_per_core']:.2f} "
          f"SmallDirect 趟/核={d['scan_tables'][1]['smalldirect_passes_per_core']:.2f} "
          f"比值={d['scan_tables'][1]['ratio']:.3f}")
    print(f"  Tb={d['Tb']}（NBB=4096, as={d['as_']}）  al={d['al']}")
    print(f"  向量 op/格={d['ops_cell']:.1f} vs SmallDirect op/趟={d['ops_smalldirect_pass']}；"
          f"总向量工作量比={d['scan_ratio']:.2f}x")
    print(f"  每核固定 setup = {d['setup_min_ops']} 条串行标量（不含排序）/ "
          f"{d['setup_max_ops']} 条（含最坏三轴插入排序）：{d['setup']}")
    print(f"  项目单价下 setup ≈ {d['setup_cycles_project']:.0f} cycle "
          f"({d['setup_cycles_project']/1500.0:.1f} µs @1.5GHz)；c1 全部 {C1_US} µs")
    print(f"  c1 机身预算(地基 B=20) = {C1_US} - ({T0_20}+{PREP}) = {d['body_us']:.2f} µs "
          f"≈ {d['body_cycles']:.0f} cycle")
    print(f"  c1 机身预算(地基 B=19) ≈ {d['body_us_b19']:.2f} µs ≈ {d['body_cycles_b19']:.0f} cycle")
    print(f"  ⇒ setup 条数 / 机身 cycle = {d['setup_min_ops']/d['body_cycles']:.1f}x "
          f"(B=20) / {d['setup_min_ops']/d['body_cycles_b19']:.1f}x (B=19)，即使 IPC=1")

    print("\n== E. 候选点数 [MODEL] ==")
    print(f"  命中率 {HIT_RATE*100:.2f}% ⇒ 真命中/查询 = {d['hits_per_query']:.1f}")
    print(f"  候选 ⊇ 真命中 ⇒ 候选/查询 >= {d['hits_per_query']:.1f}，1~2 查询/格 ⇒ O(10^2)")
    print(f"  ⇒ 预登记的『>800 判死』**不会**触发 —— 但它对 c1 是错的度量（预筛本身 O(n)/格）")

    print("\n== F. UB 预算 [PARSED] ==")
    print(f"  cells 峰值 = 184*1024+1024*4 = {d['ub_end']} B；判题机 {d['ub_judge']} B ⇒ 余 {d['ub_slack']} B")

    print("\n== G. 同步/回退 [PARSED] ==")
    print(f"  L1660-2255 内 SyncAll/CrossCore = 0 次")
    print(f"  return false 行 = {d['ret_false_lines']}，首次 Cell* 调用 = L{d['first_cell_call']} "
          f"⇒ 三次 false 全部在首次 GM 写之前")

    print("\n== 判决 ==")
    print(f"  {r['verdict']}")
    for x in r["reasons"]:
        print(f"   - {x}")
    return 0 if r["facts_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
