#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""[v2102-c3-csr-unlock] 40 线程真同步门禁 + c3 解锁账。

被测包：ops/radius/v2102-c3-csr-unlock（父包 ops/radius/v2098-us4-break6）
唯一目的：让 `RadiusGlobalCSR` 吃下 **c3 档**（D=2 / fp16 / n≈16384 / m∈[512,1023] / k∈{16,24,32}）：
  A 静态门放宽：`m` 下界 1024→512（仅 !kW）、`k` 下界 32→16（仅 D=2 ∧ fp16）
  B 容量自适应：`Gs/Cp` 从 {32,24,16,12,8} / {1024,576,256,144,64} 里挑**装得下的最大**一档
  C 布局瘦身：H 组（bbox + 2 张 40×Cp 直方图）搬进 `a.o1`；`pSX/pSY` 改 fp16 面（2n 而非 4n）

四步：
  [0/4] 静态检查：A/B/C 逐条在位、tiling 两头文件与父包逐字节相同、父包本体 md5 未变、CRLF=0、<390 KB
  [1/4] prefire 差分体检（--parent=v2098-us4-break6）
  [2/4] 子包矩阵：40 线程真同步 A/B（A=出厂标量链 golden，B=内核）逐字节 + 逐用例 ok/pfx/part/gs/cp
  [3/4] 父包同用例跑一遍（不断言，只记 ok）⇒ 算出「父包命中 / 新包解锁」两列
  [4/4] 汇总：c3 逐形状的 Gs/Cp 与解锁原因、c4/c5 非 kW 回归逐例一致

用法： python -X utf8 -B build/v2102_gate/gate_v2102_c3csr.py [用例名过滤...]
"""
import io
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = HERE
PKG = 'v2102-c3-csr-unlock'
PAR = 'v2098-us4-break6'
KER = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
KER_PAR = os.path.join(ROOT, 'ops', 'radius', PAR, 'op_kernel', 'radius.cpp')
SRC = os.path.join(ROOT, 'build', 'v2056_gate', 'test_v2056.py')
OUTD_C = os.path.join(HERE, '_out_child')
OUTD_P = os.path.join(HERE, '_out_parent')
for _d in (OUTD_C, OUTD_P):
    os.makedirs(_d, exist_ok=True)

# 父包 4 个文件的 md5（**冻结核对**：本包只许新加/改自己，不许回头动血统包）
PAR_MD5 = {
    'op_host/radius.cpp': '0fcd05c723968f4a95dc3d494526fdb8',
    'op_kernel/radius.cpp': '5f5d712abfdf62167b372675bbd77c97',
    'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
    'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde',
}

FAILS = []


def chk(cond, msg):
    if cond:
        print('  OK   ' + msg)
    else:
        print('  FAIL ' + msg)
        FAILS.append(msg)


# =====================================================================
# 容量方程（与内核 L3765-3788 逐式同形）：算出「应不应该进 CSR」+「应选哪个 Gs/Cp」
#   返回 (hit, gs, cp)；回退时 (0, 0, 0)。
#   Cp = ((Gs*Gs + 7) & ~7)  —— Gs² 上界取 8 的倍数（32 B 写对齐）
#   两半输出区各 m*k*8 B：
#     o0 = nqA*qStep + 平面(2*pHB + pSE 或 npA*pSE) + (fp16 ? 0 : hB)
#     o1 = (fp16 ? hB : 0)        hB = 1280 + 2*40*Cp*4
# =====================================================================
GS_CP = ((32, 1024), (24, 576), (16, 256), (12, 144), (8, 64))


def pred(n, m, d, k, r, f16):
    if not (r > 0.0):
        return (0, 0, 0)
    if (m * k) % 8 != 0:            # 驱动侧 a.o1 = out + m*k*8 B ⇒ 需 64 B 对齐
        return (0, 0, 0)
    if n < 4096 or n > 8388608:
        return (0, 0, 0)
    if m > 131072:
        return (0, 0, 0)
    kW = (k & 7) != 0
    if m < (1024 if kW else 512):
        return (0, 0, 0)
    if kW:
        if not (d == 2 and not f16 and 9 <= k <= 31 and 4096 <= n <= 8192):
            return (0, 0, 0)
    else:
        klo = 16 if (d == 2 and f16) else 32      # ★ [v2102] 唯一变量 A
        if k < klo or k > 2048:
            return (0, 0, 0)
    if d == 3 and k > 1024:
        return (0, 0, 0)
    # 网格退化门（L3895 `if (bad) return false`）：r >= 1.0 ⇒ gg <= 2；本矩阵 r <= 0.5 不进这条
    if r >= 1.0:
        return (0, 0, 0)
    nqmax = -((-m) // 40)
    pcap = 4096 if d == 2 else 2048
    if nqmax > pcap:
        return (0, 0, 0)
    pSE = (4 * n + 31) & ~31                  # pStep（haloG 恒 false ⇒ pSE == pStep）
    qStep = (4 * m + 31) & ~31
    gO = 8 * m * k
    npA, nqA = (3, 4) if d == 2 else (4, 5)
    if d == 2 and not kW:
        pHB = (2 * n + 31) & ~31              # ★ fp16 X/Y 面字节数
        f16s = bool(f16)
        plA = (2 * pHB + pSE) if f16s else (npA * pSE)
        for gs, cp in GS_CP:
            assert cp == ((gs * gs + 7) & ~7), 'Gs/Cp 表不自洽'
            hB = 40 * 8 * 4 + 2 * 40 * cp * 4
            a0 = nqA * qStep + plA + (0 if f16s else hB)
            a1 = hB if f16s else 0
            if a0 + 32 <= gO and a1 + 32 <= gO:
                return (1, gs, cp)
        return (0, 0, 0)
    # D=3（c5）或 kW（c6）：与父包**同式**，G/C 写死
    C = 1024 if d == 2 else 1000
    hB = 40 * 8 * 4 + 2 * 40 * C * 4
    stB = ((4 * ((k + 7) & ~7) * m + 31) & ~31) if kW else 0
    a0 = hB + nqA * qStep + npA * pSE + stB
    if a0 + 32 <= gO:
        return (1, (32 if d == 2 else 10), C)
    return (0, 0, 0)


RAW = []
# ---- ① c3 主矩阵：n=16384 / D=2 / fp16，m 轴 × k 轴 × 三密度 -----------------
#   k=16：新门放行但**容量恒不够**（o0 需 8n+16m ≈ 139 KB > 8*m*16 的最大 131 KB）⇒ 必须一致回退
for _m in (512, 640, 1024):
    RAW.append(('c3-k16-m%d' % _m, 16384, _m, 2, 16, 0.126, 1, 0, 0, 0))
#   k=24：m=752 起才装得下，且随 m 长档位 Gs 从 12 → 8 → 16 → 24
for _m in (512, 640, 752, 768, 800, 960, 1024):
    RAW.append(('c3-k24-m%d' % _m, 16384, _m, 2, 24, 0.126, 1, 0, 0, 0))
#   k=32：m=547 起装得下，m>=768 才升到 Gs=24
for _m in (512, 547, 640, 768, 800, 960, 1024):
    RAW.append(('c3-k32-m%d' % _m, 16384, _m, 2, 32, 0.126, 1, 0, 0, 0))
#   ★ 三密度（判题口径第一变量：r ∈ {0.1, 0.126, 0.5}，缺一个不许发炮）
RAW += [
    ('c3-r010-k32', 16384, 800, 2, 32, 0.100, 1, 0, 0, 0),
    ('c3-r0126-k32', 16384, 800, 2, 32, 0.126, 1, 0, 0, 0),
    ('c3-r050-k32', 16384, 800, 2, 32, 0.500, 1, 0, 0, 0),
    ('c3-r010-k24', 16384, 960, 2, 24, 0.100, 1, 0, 0, 0),
    ('c3-r050-k24', 16384, 960, 2, 24, 0.500, 1, 0, 0, 0),
    ('c3-r010-k16', 16384, 800, 2, 16, 0.100, 1, 0, 0, 0),   # k=16 容量不够 ⇒ 回退
    # ★ 语义三件套（同集 / ignSame / 聚簇）——只挑装得下的形状，验"回退与命中都逐字节对"
    ('c3-same', 16384, 800, 2, 32, 0.126, 1, 0, 1, 0),
    ('c3-ign', 16384, 800, 2, 32, 0.150, 1, 1, 1, 0),
    ('c3-hot', 16384, 800, 2, 32, 0.126, 1, 0, 0, 1),
    # ★ 退化网格（r 太大 ⇒ gg<=2）：必须一致回退
    ('c3-r1deg', 16384, 800, 2, 32, 1.000, 1, 0, 0, 0),
    ('c3-r2deg', 16384, 800, 2, 32, 2.000, 1, 0, 0, 0),
]
# ---- ② 非 fp16 / 非 D=2 的同形状：**不许**被新门放进 c3 档（k<32 仍回退）--------
RAW += [
    ('x-f32-k24', 16384, 800, 2, 24, 0.126, 0, 0, 0, 0),    # fp32 + k=24 ⇒ k 下界仍是 32
    ('x-d3-k24', 16384, 800, 3, 24, 0.126, 1, 0, 0, 0),     # D=3 + k=24 ⇒ 同上
    ('x-f32-k32', 16384, 800, 2, 32, 0.126, 0, 0, 0, 0),    # fp32 + k=32 + m=800 ⇒ 容量不够（4n 面）⇒ 回退
    ('x-f16-m511', 16384, 511, 2, 32, 0.126, 1, 0, 0, 0),   # m=511 < 512 ⇒ 回退
]
# ---- ③ c4 / c5 / c6 回归（父包这几条路一个字节都不许变）------------------------
RAW += [
    ('c4-real', 20480, 22272, 2, 64, 0.126, 0, 0, 0, 0),
    ('c4-r012', 20480, 8192, 2, 64, 0.120, 0, 0, 0, 0),
    ('c4-k32', 20480, 8192, 2, 32, 0.126, 0, 0, 0, 0),
    ('c4-f16', 20480, 8192, 2, 64, 0.126, 1, 0, 0, 0),
    ('c4-ign', 16384, 8192, 2, 64, 0.150, 0, 1, 1, 0),
    ('c4-k512', 16384, 4096, 2, 512, 0.300, 0, 0, 0, 0),
    ('c5-f16', 61440, 5120, 3, 64, 0.100, 1, 0, 0, 0),
    ('c5-f32', 61440, 5120, 3, 64, 0.100, 0, 0, 0, 0),
    ('d3-k128', 8192, 2048, 3, 128, 0.200, 1, 0, 0, 0),
    ('nofit-m2k', 20480, 2048, 2, 64, 0.120, 0, 0, 0, 0),
    ('c6-k25', 6000, 16000, 2, 25, 0.126, 0, 0, 0, 0),
    ('c6-k31', 8192, 16000, 2, 31, 0.126, 0, 0, 0, 0),
]
CASES = []
for (nm, n, m, d, k, r, f16, ign, same, hot) in RAW:
    _h, _gs, _cp = pred(n, m, d, k, r, f16)
    CASES.append((nm, n, m, d, k, r, f16, ign, same, hot, _h, _gs, _cp))

# =====================================================================
# 驱动生成：把冻结的 build/v2056_gate/test_v2056.py 当模板（只读），打补丁产
# `_run_child.py` / `_run_parent.py`（40 线程真同步 A/B）。
#   ★ 探针槽 8 → 16：新增 id=14 (Gs) / id=15 (Cp)，按**值累加**（每核一次 ⇒ 40*Gs / 40*Cp，
#     从而既能读档位、又能证明「40 核都选了同一档」）。
# =====================================================================
PROBE16 = [
    ("std::vector<long long> pbv(40 * 8, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);",
     "std::vector<long long> pbv(40 * 16, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);"),
    ("                for (int i = 0; i < 8; ++i) { pbv[t * 8 + i] = g_pb[i]; }",
     "                for (int i = 0; i < 16; ++i) { pbv[t * 16 + i] = g_pb[i]; }"),
    ("        long long pb[8] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};",
     "        long long pb[16] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};"),
    # slot 11 = 每核 Stage-5 实处理查询数（取 max）；slot 14/15 = Gs/Cp（求和 ⇒ 40 核一致时 = 40*值）
    ("            for (int i = 0; i < 8; ++i) { pb[i] += pbv[t * 8 + i]; }",
     "            for (int i = 0; i < 16; ++i) {\n"
     "                if (i == 11) { if (pbv[t * 16 + 11] > pb[11]) { pb[11] = pbv[t * 16 + 11]; } }\n"
     "                else { pb[i] += pbv[t * 16 + i]; }\n"
     "            }"),
    ('        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5]);',
     '        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld'
     ' pfx=%lld part=%lld gs=%lld cp=%lld cache=%lld fon=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5], pb[10], pb[11], pb[14], pb[15], pb[8], pb[9]);'),
    ("static thread_local long long g_pb[8] = {0};",
     "static thread_local long long g_pb[16] = {0};"),
    ("    if (id < 0 || id >= 8) { return; }\n    ++g_pb[id];",
     "    if (id < 0 || id >= 16) { return; }\n"
     "    if (id == 11 || id == 14 || id == 15) { g_pb[id] += v; return; }   // 值累加\n"
     "    ++g_pb[id];"),
]

PARSE_OLD = """        mhl = re.search(r'halo=(\\d+)', note[1])
        if mhl is not None:
            HALO[name] = int(mhl.group(1))"""
PARSE_NEW = """        mhl = re.search(r'halo=(\\d+) pfx=(\\d+) part=(\\d+) gs=(\\d+) cp=(\\d+)', note[1])
        if mhl is not None:
            HALO[name] = int(mhl.group(1)); PREFIX[name] = int(mhl.group(2))
            PART[name] = int(mhl.group(3)); GS[name] = int(mhl.group(4)); CP[name] = int(mhl.group(5))"""

DICT_OLD = "    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}"
DICT_NEW = ("    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CSTAT = {}\n"
            "    PREFIX = {}; PART = {}; GS = {}; CP = {}")

STAT_OLD = "        okc = (nok == (40 if hit else 0))"
STAT_COLLECT = ("        CSTAT[name] = (nok, nqsum, eq, PREFIX.get(name, -1), PART.get(name, -1),\n"
                "                       GS.get(name, -1), CP.get(name, -1))\n"
                "        okc = (nok == (40 if hit else 0))")
STAT_PARENT = ("        CSTAT[name] = (nok, nqsum, eq, PREFIX.get(name, -1), PART.get(name, -1),\n"
               "                       GS.get(name, -1), CP.get(name, -1))\n"
               "        okc = True   # [v2102 gate] 父包只报不断言")

CHILD_TAIL = r'''    print()
    print('  ================ [v2102] c3 解锁逐用例账（B 列 = %s）================' % PKG)
    _nh = _nmiss = _un_m = _un_k = _un_cap = _bad2 = 0
    _rows = {}
    _gsge = {}
    for (_nm, _n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht, _wgs, _wcp) in CASES:
        _st = CSTAT.get(_nm, (-1, -1, False, -1, -1, -1, -1))
        _ok, _nq, _eq, _pfx, _pt, _gs, _cp = _st
        _want = 40 if _ht else 0
        _pfxok = (_pfx == 40) if _ht else (_pfx == 0)
        _part_ok = (_pt == (-((-_m) // 40))) if _ht else True
        # ★ 40 核必须选同一档，且等于容量方程算出来的那一档（求和探针 ⇒ 40*值）
        if _ht:
            _gscp_ok = (_gs == 40 * _wgs) and (_cp == 40 * _wcp)
            _gsge[_wgs] = _gsge.get(_wgs, 0) + 1
        else:
            _gscp_ok = (_gs == 0) and (_cp == 0)
        _good = (_eq and _ok == _want and _nq == _m and _pfxok and _part_ok and _gscp_ok)
        if _ht:
            _nh += 1
            if _m < 1024:
                _un_m += 1
            elif _k < 32:
                _un_k += 1
            else:
                _un_cap += 1
        else:
            _nmiss += 1
        if not _good:
            _bad2 += 1
        _rows[_nm] = [_n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht, _ok, _nq, _eq, _pfx, _pt,
                      _gs // 40 if _ht else 0, _cp // 40 if _ht else 0, _wgs, _wcp]
        print('  %s %-13s n=%-6d m=%-6d k=%-4d r=%-7.4g f16=%d  ok=%2d/40(期望%2d) pfx=%2d part=%-3d'
              ' Gs/Cp=%d/%d(期望 %d/%d) A==B:%-5s'
              % ('PASS' if _good else 'FAIL', _nm, _n, _m, _k, _r, _f16, _ok, _want, _pfx, _pt,
                 (_gs // 40) if _ht else 0, (_cp // 40) if _ht else 0, _wgs, _wcp, str(_eq)))
    print('  小计：期望真进 CSR %d 例 / 期望一致回退 %d 例；解锁来源 m 下界 %d / k 下界 %d / 纯容量 %d'
          % (_nh, _nmiss, _un_m, _un_k, _un_cap))
    print('  ★ Gs 档位分布：' + '  '.join('Gs=%d×%d例' % (g, c) for g, c in sorted(_gsge.items(), reverse=True)))
    bad += _bad2
    if _nh < 16:
        bad += 1
        print('  FAIL：CSR 命中用例只有 %d 例（< 16，c3 覆盖不足）' % _nh)
    if _nmiss < 8:
        bad += 1
        print('  FAIL：一致回退用例只有 %d 例（< 8，fail-closed 覆盖不足）' % _nmiss)
    if _un_m < 6:
        bad += 1
        print('  FAIL：靠 m 下界解锁的只有 %d 例 ⇒ 唯一变量 A（m 1024→512）没被验证' % _un_m)
    if _un_k < 2:
        bad += 1
        print('  FAIL：k<32 的命中只有 %d 例 ⇒ 唯一变量 A（k 32→16，仅 D=2/fp16）没被验证' % _un_k)
    if _un_cap < 2:
        bad += 1
        print('  FAIL：m>=1024 的纯容量解锁只有 %d 例 ⇒ 唯一变量 B/C 没被验证' % _un_cap)
    if len(_gsge) < 3:
        bad += 1
        print('  FAIL：只覆盖到 %d 个 Gs 档位（< 3）⇒ 容量自适应没被真正走到' % len(_gsge))
    if bad == 0:
        print('  RESULT: PASS   (%d 例：40 线程真同步 A/B 逐字节相同 + 命中/回退全对 + Gs/Cp 全对)'
              % len(CASES))
    else:
        print('  RESULT: FAIL   (%d 处不通过)' % bad)
    with open(os.path.join(OUTD, 'v2102_child.json'), 'w') as _f:
        json.dump(_rows, _f, ensure_ascii=False, indent=1)
    return 0 if bad == 0 else 1
'''

PARENT_TAIL = r'''    print()
    print('  ================ 父包 %s 同用例报告（不断言，只记 ok）================' % PKG)
    _rows = {}
    for (_nm, _n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht, _wgs, _wcp) in CASES:
        _st = CSTAT.get(_nm, (-1, -1, False, -1, -1, -1, -1))
        _ok, _nq, _eq, _pfx, _pt, _gs, _cp = _st
        _rows[_nm] = [_n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht, _ok, _nq, _eq, _pfx, _pt,
                      _gs // 40 if _gs > 0 else 0, _cp // 40 if _cp > 0 else 0]
        print('  PCASE %-13s n=%-6d m=%-6d k=%-4d r=%-7.4g ok=%2d/40 pfx=%2d Gs/Cp=%d/%d A==B:%-5s'
              % (_nm, _n, _m, _k, _r, _ok, _pfx, _gs // 40 if _gs > 0 else 0,
                 _cp // 40 if _cp > 0 else 0, str(_eq)))
    with open(os.path.join(OUTD, 'v2098_parent.json'), 'w') as _f:
        json.dump(_rows, _f, ensure_ascii=False, indent=1)
    print('  RESULT: PARENT-REPORT（%d 例，不做断言）' % len(CASES))
    return 0
'''


def build_driver(mode):
    text = io.open(SRC, encoding='utf-8').read()
    outd = OUTD_C if mode == 'child' else OUTD_P
    patches = [
        ("PKG = 'v2056-csr-halo2d'", "PKG = '%s'" % (PKG if mode == 'child' else PAR)),
        ("OUTD = os.path.join(HERE, '_out')", "OUTD = %r" % outd),
        ("with io.open(ab.SHIM, encoding='utf-8') as f:", "with io.open(os.path.join(ROOT, 'build/v2098_us4/shim2098.h'), encoding='utf-8') as f:"),
        ("std::vector<int64_t> out((size_t)(m * k * 2), (int64_t)-999);\n    a.o0 = out.data();\n    a.o1 = out.data() + (size_t)(m * k);",
         "std::vector<int64_t> out((size_t)(m * k * 2 + 16), (int64_t)-999);\n    int64_t *o0p = (int64_t *)((((uintptr_t)out.data()) + 63u) & ~(uintptr_t)63u);\n    a.o0 = o0p;\n    a.o1 = o0p + (size_t)(m * k);"),
        ("std::fwrite(out.data(), sizeof(int64_t), out.size(), fp);",
         "std::fwrite(o0p, sizeof(int64_t), (size_t)(m * k * 2), fp);"),
        ("for (name, n, m, d, k, r, f16, ign, same, hot, hit) in CASES:", "for (name, n, m, d, k, r, f16, ign, same, hot, hit, _wgs, _wcp) in CASES:"),
        ("import struct", "import struct\nimport json"),
    ] + PROBE16 + [
        (PARSE_OLD, PARSE_NEW),
        (DICT_OLD, DICT_NEW),
    ]
    if mode == 'parent':
        patches.append((STAT_OLD, STAT_PARENT))
    else:
        patches.append((STAT_OLD, STAT_COLLECT))
    for old, new in patches:
        assert old in text, '[%s] 锚点缺失: %r' % (mode, old[:90])
        text = text.replace(old, new, 1)
    # ---- 整块换 CASES ----
    i = text.index('CASES = [')
    j = text.index('\n\n\ndef main():', i)
    body = 'CASES = [\n'
    for (nm, n, m, d, k, r, f16, ign, same, hot, hit, gs, cp) in CASES:
        body += "    (%-16r, %6d, %6d, %d, %4d, %r, %d, %d, %d, %d, %d, %d, %d),\n" % (
            nm, n, m, d, k, r, f16, ign, same, hot, hit, gs, cp)
    body += ']\n'
    text = text[:i] + body + text[j:]
    # ---- 换尾部汇总块 ----
    tail_end = '    return 0 if bad == 0 else 1'
    k0 = text.index('    if bad == 0:')
    k1 = text.index(tail_end)
    text = text[:k0] + (CHILD_TAIL if mode == 'child' else PARENT_TAIL) + text[k1 + len(tail_end):]
    dst = os.path.join(OUT, '_run_%s.py' % mode)
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    return dst


# =====================================================================
def step_static():
    print('================ [0/4] 静态检查：A/B/C 三组改动逐条在位 ================')
    import hashlib
    k = io.open(KER, encoding='utf-8', newline='').read()
    h = io.open(os.path.join(ROOT, 'ops/radius', PKG, 'op_host/radius.cpp'),
                encoding='utf-8', newline='').read()
    kp = io.open(KER_PAR, encoding='utf-8', newline='').read()

    # 父包冻结核对（谁回头动了血统包，这里立刻红）
    for nm, want in sorted(PAR_MD5.items()):
        got = hashlib.md5(open(os.path.join(ROOT, 'ops/radius', PAR, nm), 'rb').read()).hexdigest()
        chk(got == want, '父包 %s md5 未变（%s，与 v2102 的 NOTES 血统表逐位一致）' % (nm, got[:8]))

    # ---- 改动 A：两条静态门放宽 ----
    chk('if (a.m < (kW ? (int64_t)1024 : (int64_t)512)) { return false; }' in k,
        'A1 !kW 档 m 下界 1024 → 512（kW 档仍 1024）')
    chk('} else if (((((DD == 2) && FP16) ? (a.k < 16) : (a.k < 32))) || a.k > 2048) {' in k,
        'A2 k 下界 32 → 16 只对 D=2 ∧ FP16 生效（其余档仍是 32）')
    chk(k.count('(a.k < 16)') == 1, 'A3 `(a.k < 16)` 恰好一处（没有污染 kW / D=3 档）')
    chk(k.count('(a.k < 32)') == 1, 'A4 `(a.k < 32)` 恰好一处（非 fp16 档的判据仍在）')
    chk('if (a.n < 4096 || a.m < 1024 || a.m > 131072) { return false; }' in kp,
        'A5 父包确实是 m<1024 一刀切（对照可读，证明确实改了）')
    chk('} else if (a.k < 32 || a.k > 2048) { return false; }' in kp,
        'A6 父包 k 下界是 32 一刀切（对照可读）')

    # ---- 改动 B：容量自适应网格 ----
    chk('const int32_t gsC[5] = {32, 24, 16, 12, 8};' in k, 'B1 Gs 五档 {32,24,16,12,8}')
    chk('const int32_t cp = (gsC[ci] * gsC[ci] + 7) & ~7;' in k, 'B2 Cp = ((Gs*Gs + 7) & ~7)')
    chk('if ((a0 + 32ull <= gO) && (a1 + 32ull <= gO)) {' in k, 'B3 两半输出区**分开**判容量（+32 结束哨）')
    chk('int32_t G = (DD == 2) ? 32 : 10;' in k, 'B4 G 由 constexpr 改为运行期（D=3 仍 10）')
    chk('int32_t C = (DD == 2) ? 1024 : 1000;' in k, 'B5 C 由 constexpr 改为运行期（D=3 仍 1000）')
    chk('static_assert(((DD == 2) ? 1024 : 1000) <= RadiusCsrUB<DD>::ccap' in k,
        'B6 static_assert 改用编译期上界（运行期 C 不可入 assert）')
    chk('if (!picked) { return false; }' in k, 'B7 五档全不装 ⇒ 一致回退（在 sync#1 之前）')

    # ---- 改动 C：H 组搬 o1 + fp16 坐标面 ----
    chk('constexpr bool F16P = (DD == 2) && FP16;' in k, 'C1 F16P = (DD==2) && FP16')
    chk('const bool f16s = F16P && !kW && !haloG;' in k, 'C2 f16s = F16P ∧ !kW ∧ !haloG（与 halo 档互斥）')
    chk('const uint64_t pHB = (2ull * (uint64_t)n + 31ull) & ~31ull;' in k, 'C3 pHalf = (2n + 31) & ~31（32 B）')
    chk('__gm__ uint8_t *bH = hInO1 ? reinterpret_cast<__gm__ uint8_t *>(a.o1) : b0;' in k, 'C4 bH = hInO1?o1:o0')
    chk('gBB.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bH));' in k, 'C5 gBB ← bH')
    chk('gPH.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bH + phOff));' in k, 'C6 gPH ← bH+phOff')
    chk('gQH.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bH + qhOff));' in k, 'C7 gQH ← bH+qhOff')
    chk(k.count('__gm__ half *hSX = reinterpret_cast<__gm__ half *>(b0 + sxOff);') == 1, 'C8 hSX 半精度面')
    chk('__aicore__ inline void RadiusCsrPoolLoadH(' in k, 'C9 RadiusCsrPoolLoadH 定义在位')
    chk(k.count('RadiusCsrPoolLoadH(u.ppx') == 2 and k.count('RadiusCsrPoolLoadH(u.ppy') == 2,
        'C10 池装填两处（halo / 非 halo）各调 X/Y 两次')
    chk('if (bulk > 0) { Cast(dst, hbuf, RoundMode::CAST_NONE, (uint32_t)bulk); }' in k,
        'C11 Cast 只写 cnt&~15 个 lane（32 B 整数倍 ⇒ 不越写）')
    chk('dst.SetValue((uint32_t)t, RadiusHalf2Float(hb16.GetValue((uint32_t)t)));' in k,
        'C12 尾部 ≤15 lane 用 UB 标量补')
    chk('DataCopy(hbuf, gm[(uint32_t)st], (uint32_t)n16);' in k, 'C13 半精度面用 DataCopy（不用 DataCopyPad）')

    # ---- host 侧镜像 ----
    chk('const bool kW_h = ((k & 7) != 0);' in h, 'H1 host 侧 kW_h')
    chk('const bool f16d2 = (dtype_x == ge::DT_FLOAT16) && (d == 2);' in h, 'H2 host 侧 f16d2')
    chk('(m >= (kW_h ? 1024 : 512)) && (m <= 131072)' in h, 'H3 host 侧 m 下界镜像')
    chk('(((f16d2 && (k >= 16)) || (k >= 32)) &&' in h, 'H4 host 侧 k 下界镜像（D=2/fp16 才 16）')

    # ---- 禁项：本包没有引入任何已知真机炸弹 ----
    for pat, why in (('CAST_FLOOR', 'CAST_FLOOR 舍入域'),
                     ('Duplicate<int64_t>', 'int64 Duplicate'),
                     ('Muls<int32_t>', 'int32 Muls'),
                     ('Select(', 'Select('),
                     ('(float)((uint32_t)', '无符号→浮点强转')):
        chk(k.count(pat) == kp.count(pat), 'Z 未引入新增禁项 %s（%s）' % (pat, why))

    # ---- tiling 头文件逐字节相同 ----
    for nm in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        a = hashlib.md5(open(os.path.join(ROOT, 'ops/radius', PKG, nm), 'rb').read()).hexdigest()
        b = hashlib.md5(open(os.path.join(ROOT, 'ops/radius', PAR, nm), 'rb').read()).hexdigest()
        chk(a == b, '%s 与父包逐字节相同 (md5 %s)' % (nm, a[:8]))

    # ---- 体积 / CRLF ----
    sizes = {}
    for nm in ('op_kernel/radius.cpp', 'op_host/radius.cpp',
               'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        raw = open(os.path.join(ROOT, 'ops/radius', PKG, nm), 'rb').read()
        sizes[nm] = len(raw)
        chk(b'\r\n' not in raw, '%s CRLF=0' % nm)
    tot = sum(sizes.values())
    chk(tot < 390 * 1024, '4 文件合计 %d B = %.1f KB < 390 KB' % (tot, tot / 1024.0))
    for nm, sz in sorted(sizes.items()):
        print('       %-32s %7d B' % (nm, sz))
    i = h.index('GetWorkspaceSizes')
    print('       workspace 片段: %s' % h[i:i + 110].replace('\n', ' | '))

    # ---- 差分规模 ----
    import difflib
    old = kp.split('\n')
    new = k.split('\n')
    add = rem = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag in ('replace', 'insert'):
            add += j2 - j1
        if tag in ('replace', 'delete'):
            rem += i2 - i1
    print('       内核 diff：新增 %d 行 / 删除 %d 行（父包 %d 行 → 本包 %d 行）'
          % (add, rem, len(old), len(new)))
    chk(80 <= add <= 200 and 15 <= rem <= 60,
        '内核改动规模 %d 增 / %d 删 在预期范围（增 80–200、删 15–60）' % (add, rem))
    return 0 if not FAILS else 1


def step_prefire():
    print('\n================ [1/4] prefire 差分体检 ================')
    r = subprocess.run([sys.executable, '-X', 'utf8', '-B', 'build/_prefire_check.py',
                        'ops/radius/%s' % PKG, '--parent=ops/radius/%s' % PAR], cwd=ROOT)
    return r.returncode


def run_matrix(mode):
    print('\n================ [%s/4] 40-thread A/B matrix (%s) ================'
          % ('2' if mode == 'child' else '3', mode))
    dst = build_driver(mode)
    args = [sys.executable, '-X', 'utf8', '-B', dst]
    args += sys.argv[1:]
    r = subprocess.run(args, cwd=ROOT)
    return r.returncode


def step_summary():
    print('\n================ [4/4] 父包 vs 新包：c3 解锁账 ================')
    pc = os.path.join(OUTD_C, 'v2102_child.json')
    pp = os.path.join(OUTD_P, 'v2098_parent.json')
    if not (os.path.isfile(pc) and os.path.isfile(pp)):
        print('  FAIL：缺少 json（child=%s parent=%s）' % (os.path.isfile(pc), os.path.isfile(pp)))
        return 1
    C = json.load(open(pc, encoding='utf-8'))
    P = json.load(open(pp, encoding='utf-8'))
    nh = n_un_m = n_un_k = n_un_cap = 0
    tot_c3 = sum(1 for nm in C if nm.startswith('c3-'))
    print('  %-13s %6s %6s %4s %5s  %5s %5s  %-14s %s' %
          ('case', 'n', 'm', 'k', 'hit', '父ok', '新ok', 'Gs/Cp', '结论'))
    for nm, v in C.items():
        if not nm.startswith('c3-'):
            continue
        n, m, d, k, r, f16, ig, sm, ho, ht, ok, nq, eq, pfx, pt, gs, cp, wgs, wcp = v
        pok = P.get(nm, [0] * 16)[10]
        if ht:
            nh += 1
        if pok == 0 and ok == 40:
            if m < 1024:
                verdict = '★新解锁(m 下界)'
                n_un_m += 1
            elif k < 32:
                verdict = '★新解锁(k 下界)'
                n_un_k += 1
            else:
                verdict = '★新解锁(纯容量)'
                n_un_cap += 1
        elif pok == 40 and ok == 40:
            verdict = '两包都命中'
        elif pok == 0 and ok == 0:
            verdict = '两包都回退'
        else:
            verdict = '!!异常'
            FAILS.append('%s 父=%d 新=%d' % (nm, pok, ok))
        print('  %-13s %6d %6d %4d %5d  %5d %5d  %-14s %s'
              % (nm, n, m, k, ht, pok, ok,
                 ('%d/%d' % (gs, cp)) if ht else '-', verdict))
    print('  c3 期望命中 %d 条（另 %d 条一致回退）：父包命中 %d、新包命中 %d、新解锁 %d'
          '（m 下界 %d + k 下界 %d + 纯容量 %d）'
          % (nh, tot_c3 - nh,
             sum(1 for nm, v in C.items() if nm.startswith('c3-') and P.get(nm, [0] * 16)[10] == 40),
             sum(1 for nm, v in C.items() if nm.startswith('c3-') and v[10] == 40),
             n_un_m + n_un_k + n_un_cap, n_un_m, n_un_k, n_un_cap))
    if n_un_m < 3:
        print('  FAIL：靠 m 下界解锁的只有 %d 条（唯一变量 A 未被验证）' % n_un_m)
        FAILS.append('m-unlock<3')
    if n_un_k < 2:
        print('  FAIL：靠 k 下界解锁的只有 %d 条（唯一变量 A 的 k 半边未被验证）' % n_un_k)
        FAILS.append('k-unlock<2')
    # 非 c3 回归：与父包逐例一致（ok 与 pfx 都一致）
    for nm, v in C.items():
        if nm.startswith('c3-'):
            continue
        pok = P.get(nm, [0] * 16)[10]
        if nm in P:
            same = (pok == v[10] and P[nm][13] == v[13] and P[nm][15] == v[15])
            print('  非c3 %-13s 父ok=%2d 新ok=%2d pfx 父/新=%d/%d Gs/Cp 父/新=%d/%d/%d/%d  %s'
                  % (nm, pok, v[10], P[nm][13], v[13], P[nm][15], P[nm][16], v[15], v[16],
                     'OK' if same else 'FAIL'))
            if not same:
                FAILS.append('非c3 %s 父/新不一致' % nm)
    return 0


def main():
    rc = step_static()
    rc |= step_prefire()
    rcc = run_matrix('child')
    if rcc != 0 and len(sys.argv) == 1:
        print('\n  !! 子包矩阵 FAIL（rc=%d）—— 仍继续跑父包以便看差异' % rcc)
    rcp = run_matrix('parent')
    step_summary()
    print('\n================ 结论 ================')
    if FAILS or rcc != 0 or rcp != 0 or rc != 0:
        print('GATE FAILED on %s（静态/prefire=%d, 子包矩阵=%d, 父包矩阵=%d, 断言 %d 条）'
              % (PKG, rc, rcc, rcp, len(FAILS)))
        for f in FAILS:
            print('  - ' + f)
        return 1
    print('GATE PASSED ON %s（40 线程真同步 A/B 逐字节 + c3 全矩阵 Gs/Cp 账 + c4/c5/c6 回归）' % PKG)
    return 0


if __name__ == '__main__':
    sys.exit(main())
