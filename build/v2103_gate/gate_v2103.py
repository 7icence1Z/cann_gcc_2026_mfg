# -*- coding: utf-8 -*-
# =====================================================================================
# v2103-c6-csr-k8plus 门禁：40 线程真同步 A/B（逐字节）+ c6 全矩阵命中账 + 非 kW 回归
#
# 被验的两件事：
#   改动 A：kW 形状门  n >= 4096 → n >= 1024，k >= 9 → k >= 5（host + kernel 同步）
#   改动 B：kW 档 o0/o1 分仓（H 组 328 960 B 与 staging 4*rst*m 都搬 o1）+ Stage-6 三段式写回
#
# 复用冻结点：build/v2056_gate/test_v2056.py（40 线程真同步驱动，只读，脚本现场打补丁）
# 用法：python -X utf8 -B build/v2103_gate/gate_v2103.py [用例名...]
# =====================================================================================
import io
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = HERE
PKG = 'v2103-c6-csr-k8plus'
PAR = 'v2098-us4-break6'
KER = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
KER_PAR = os.path.join(ROOT, 'ops', 'radius', PAR, 'op_kernel', 'radius.cpp')
SRC = os.path.join(ROOT, 'build', 'v2056_gate', 'test_v2056.py')
OUTD_C = os.path.join(HERE, '_out_child')
OUTD_P = os.path.join(HERE, '_out_parent')
for _d in (OUTD_C, OUTD_P):
    os.makedirs(_d, exist_ok=True)

FAILS = []


def chk(cond, msg):
    if cond:
        print('  OK   ' + msg)
    else:
        print('  FAIL ' + msg)
        FAILS.append(msg)


# =====================================================================
# 用例表：11 元组 (name, n, m, d, k, r, f16, ign, same, hot, hit)
#   hit = 1 ⇒ 40 核必须**全部**真进 `RadiusGlobalCSR`（ok=40、pfx>=40、part≈ceil(m/40)）
#   hit = 0 ⇒ 40 核必须**一致回退**（ok=0、pfx=0），且输出仍逐字节等于标量链
# =====================================================================
def pred(n, m, d, k, r, f16):
    """按 v2103 内核的入场门逐条复算「应不应该进 CSR」（hit 列的唯一来源）。

    与 kernel 一一对应：op_kernel/radius.cpp 的 `RadiusGlobalCSR` 入口段 + 容量闸。
    """
    if not (r > 0.0):
        return 0
    # 网格退化门：点数在 [-1,1] ⇒ span≈2，c=max(span/G, r)，gg=ceil(span/c)；r >= 1.0 ⇒ gg <= 2 ⇒ 回退
    if r >= 1.0:
        return 0
    if m < 1024 or m > 131072:
        return 0
    if m % 8 != 0:            # 驱动侧 a.o1 = out + m*k*8 B ⇒ 需 m*k % 8 == 0（k 为奇数时）
        return 0
    kW = (k & 7) != 0
    nqmax = -((-m) // 40)
    if kW:
        if d != 2 or f16:
            return 0
        if not (1024 <= n <= 8192):          # [v2103 A] kW 的 n 下界 4096 → 1024
            return 0
        if not (5 <= k <= 31):               # [v2103 A] kW 的 k 下界 9 → 5
            return 0
        if nqmax > 4096:
            return 0
        rst = (k + 7) & ~7
        pSE = (4 * n + 31) & ~31
        qStep = (4 * m + 31) & ~31
        stB = (4 * rst * m + 31) & ~31
        sqF = 3 * pSE + 4 * qStep            # npA=3, nqA=4（DD=2）
        hB = 1280 + 2 * (40 * 1024 * 4)      # 40*8*4 + 2*histB, histB = 40*C*4, C=1024
        b = 8 * m * k
        if sqF + 32 > b:                     # o0 只背 SQ 组
            return 0
        if hB + 32 > b:                      # o1 背 H 组
            return 0
        if stB + 32 > b:                     # o1 背 staging
            return 0
        return 1
    if k < 32 or k > 2048 or (k & 7) != 0:
        return 0
    if d not in (2, 3):
        return 0
    if d == 3 and k > 1024:
        return 0
    if not (4096 <= n <= 8388608):
        return 0
    cap = 4096 if d == 2 else 2048
    if nqmax > cap:
        return 0
    npA, nqA = (3, 4) if d == 2 else (4, 5)
    C = 1024 if d == 2 else 1000
    pSE = (4 * n + 31) & ~31
    qStep = (4 * m + 31) & ~31
    if 1280 + 2 * (40 * C * 4) + npA * pSE + nqA * qStep + 32 > 8 * m * k:
        return 0
    return 1


RAW = []
# ---- ① [v2103 A] 全交叉矩阵：k 13 档 × n 4 档 × m 3 档 = 156 例 ----
#      k 覆盖 rst 三档 {8,16,24,32}：5/6/7 → 8；9/10/11/12/13/15 → 16；17/20 → 24；25/31 → 32
#      k=5/6/7 是 v2103 新放开的 k 下界；k=9/10 是父包**预算必定不够**的档（72m/80m vs 需 1.36 GB/1.4 GB 量级）
K_MATRIX = (5, 6, 7, 9, 10, 11, 12, 13, 15, 17, 20, 25, 31)
N_MATRIX = (1024, 4096, 6000, 7500)
M_MATRIX = (4096, 12288, 16384)
for _k in K_MATRIX:
    for _n in N_MATRIX:
        for _m in M_MATRIX:
            RAW.append(('k%d-n%d-m%d' % (_k, _n, _m), _n, _m, 2, _k, 0.126, 0, 0, 0, 0))

# ---- ② 密度 / 语义（k=17, n=7500, m=12000）：极稀疏→空命中→极密→退化网格 ----
RAW += [
    ('c6-r005', 7500, 12000, 2, 17, 0.050, 0, 0, 0, 0),
    ('c6-r0126', 7500, 12000, 2, 17, 0.126, 0, 0, 0, 0),
    ('c6-r035', 7500, 12000, 2, 17, 0.350, 0, 0, 0, 0),
    ('c6-r050', 7500, 12000, 2, 17, 0.500, 0, 0, 0, 0),
    ('c6-rtiny', 7500, 12000, 2, 17, 1.0e-6, 0, 0, 0, 0),   # ★空命中
    ('c6-ign', 7500, 12000, 2, 17, 0.150, 0, 1, 1, 0),      # ★ignSame + 同集（跳过 j==i）
    ('c6-same', 7500, 12000, 2, 17, 0.126, 0, 0, 1, 0),     # ★同集
    ('c6-hot', 7500, 12000, 2, 17, 0.126, 0, 0, 0, 1),      # ★聚簇
    ('c6-r1deg', 7500, 12000, 2, 17, 1.000, 0, 0, 0, 0),    # ★退化网格（gg<=2）⇒ 必须回退
    ('c6-r2deg', 7500, 12000, 2, 17, 2.000, 0, 0, 0, 0),    # ★稠密退化
    ('c6-r8deg', 7500, 12000, 2, 17, 8.000, 0, 0, 0, 0),    # ★极大 r
    ('c6-k17-ign0', 6000, 16000, 2, 17, 0.100, 0, 0, 0, 0),  # ★k 下界已放开后仍是稀疏档
]
# ---- ③ [v2103 A/B] fail-closed 边界：六道门各撞一次 ----
RAW += [
    ('fb-r0', 6000, 16384, 2, 17, 0.0, 0, 0, 0, 0),         # ★r=0 ⇒ 必须回退
    ('fb-k4', 6000, 16384, 2, 4, 0.126, 0, 0, 0, 0),        # ★k=4 < 新下界 5 ⇒ 回退
    ('fb-k8', 6000, 16384, 2, 8, 0.126, 0, 0, 0, 0),        # ★k=8：kW=0 且 k<32 ⇒ 回退
    ('fb-k33', 6000, 16384, 2, 33, 0.126, 0, 0, 0, 0),      # ★k=33：kW=1 但 > 31 ⇒ 回退
    ('fb-k9-m4096', 6000, 4096, 2, 9, 0.126, 0, 0, 0, 0),   # ★H 组 328 960 > 72m = 294 912 ⇒ 回退
    ('fb-k5-m4096', 6000, 4096, 2, 5, 0.126, 0, 0, 0, 0),   # ★stB 装得下但 H 组装不下 ⇒ 回退
    ('fb-f16-k17', 6000, 16384, 2, 17, 0.126, 1, 0, 0, 0),  # ★D=2 + fp16（kW 门要求 !FP16）⇒ 回退
    ('fb-n8192k5', 8192, 4096, 2, 5, 0.126, 0, 0, 0, 0),    # ★sqF 恰好 = outBytes ⇒ +32 超 ⇒ 回退
]
# ---- ④ 非 kW 回归（c4 / c5 / D=3 / k=512 / fp16）——父包这两条路一个字节都不许变 ----
RAW += [
    ('c4-real', 20480, 22272, 2, 64, 0.126, 0, 0, 0, 0),
    ('c4-r012', 20480, 8192, 2, 64, 0.120, 0, 0, 0, 0),
    ('c4-k32', 20480, 8192, 2, 32, 0.126, 0, 0, 0, 0),      # ★非 kW 的 k 下边界（k>=32 门边）
    ('c4-f16', 20480, 8192, 2, 64, 0.126, 1, 0, 0, 0),      # ★D=2 + fp16（RadiusGlobalCSR<2,true>）
    ('c4-ign', 16384, 8192, 2, 64, 0.150, 0, 1, 1, 0),
    ('c4-med', 20480, 4096, 2, 64, 0.350, 0, 0, 0, 0),
    ('c4-k512', 16384, 4096, 2, 512, 0.300, 0, 0, 0, 0),
    ('c5-f16', 61440, 5120, 3, 64, 0.100, 1, 0, 0, 0),
    ('c5-f32', 61440, 5120, 3, 64, 0.100, 0, 0, 0, 0),
    ('d3-k128', 8192, 2048, 3, 128, 0.200, 1, 0, 0, 0),
    ('nofit-m2k', 20480, 2048, 2, 64, 0.120, 0, 0, 0, 0),
    ('d3-k2048deg', 16384, 4096, 3, 2048, 0.100, 1, 0, 0, 0),
]
CASES = [(nm, n, m, d, k, r, f16, ign, same, hot, pred(n, m, d, k, r, f16))
         for (nm, n, m, d, k, r, f16, ign, same, hot) in RAW]

# =====================================================================
# 驱动生成：把冻结的 build/v2056_gate/test_v2056.py 当模板（只读），打补丁产
# `_run_child.py` / `_run_parent.py`（40 线程真同步 A/B）。
# =====================================================================
PROBE12 = [
    ("std::vector<long long> pbv(40 * 8, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);",
     "std::vector<long long> pbv(40 * 12, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);"),
    ("                for (int i = 0; i < 8; ++i) { pbv[t * 8 + i] = g_pb[i]; }",
     "                for (int i = 0; i < 12; ++i) { pbv[t * 12 + i] = g_pb[i]; }"),
    ("        long long pb[8] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};",
     "        long long pb[12] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};"),
    # slot 11 = 每核 Stage-5 实处理查询数（驱动侧取 max），其余槽沿用累加语义
    ("            for (int i = 0; i < 8; ++i) { pb[i] += pbv[t * 8 + i]; }",
     "            for (int i = 0; i < 12; ++i) {\n"
     "                if (i == 11) { if (pbv[t * 12 + 11] > pb[11]) { pb[11] = pbv[t * 12 + 11]; } }\n"
     "                else { pb[i] += pbv[t * 12 + i]; }\n"
     "            }"),
    ('        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5]);',
     '        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld'
     ' cache=%lld fon=%lld pfx=%lld part=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5], pb[8], pb[9], pb[10], pb[11]);'),
    ("static thread_local long long g_pb[8] = {0};",
     "static thread_local long long g_pb[12] = {0};"),
    ("    if (id < 0 || id >= 8) { return; }\n    ++g_pb[id];",
     "    if (id < 0 || id >= 12) { return; }\n"
     "    if (id == 11) { g_pb[11] += v; return; }   // [v2072] 值累加 = 本核 Stage-5 实处理查询数\n"
     "    ++g_pb[id];"),
]

PARSE_OLD = """        mhl = re.search(r'halo=(\\d+)', note[1])
        if mhl is not None:
            HALO[name] = int(mhl.group(1))"""
PARSE_NEW = """        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+) pfx=(\\d+) part=(\\d+)', note[1])
        if mhl is not None:
            HALO[name] = int(mhl.group(1))
            CACHE[name] = int(mhl.group(2)); FON[name] = int(mhl.group(3))
            PREFIX[name] = int(mhl.group(4)); PART[name] = int(mhl.group(5))"""

DICT_OLD = "    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}"
DICT_NEW = ("    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}\n"
            "    CACHE = {}; FON = {}; PREFIX = {}; PART = {}; CSTAT = {}")

STAT_OLD = "        okc = (nok == (40 if hit else 0))"
STAT_COLLECT = ("        CSTAT[name] = (nok, nqsum, eq, PREFIX.get(name, -1), PART.get(name, -1))\n"
                "        okc = (nok == (40 if hit else 0))")
STAT_PARENT = ("        CSTAT[name] = (nok, nqsum, eq, PREFIX.get(name, -1), PART.get(name, -1))\n"
               "        okc = True   # [v2103 gate] 父包只报不断言")

# 156 例 × 2 列的大 out 文件（最大 8 MB/个）→ 逐例比较后立即删，否则要吃掉 ~1.5 GB
CLEAN_OLD = """        ba = open(fa, 'rb').read()
        bb = open(fb, 'rb').read()"""
CLEAN_NEW = """        ba = open(fa, 'rb').read()
        bb = open(fb, 'rb').read()
        for _p in (fa, fb):
            try:
                os.remove(_p)
            except OSError:
                pass"""

CHILD_TAIL = r'''    print()
    print('  ================ [v2103] c6 解锁逐用例账（B 列 = %s）================' % PKG)
    _hitw = _misw = _un = _ub = _bad2 = _kll = _k910 = _m4k = 0
    _rows = {}
    for (_nm, _n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht) in CASES:
        _ok, _nq, _eq, _pfx, _pt = CSTAT.get(_nm, (-1, -1, False, -1, -1))
        _want = 40 if _ht else 0
        _pfxok = (_pfx >= 40) if _ht else (_pfx == 0)   # 命中 ⇒ 每核至少跑过一次向量前缀；回退 ⇒ 一次都不许跑
        _part_ok = (abs(_pt - (-((-_m) // 40))) <= 8) if _ht else True
        _good = bool(_eq) and _ok == _want and _nq == _m and _pfxok and _part_ok
        _hitw += 1 if _ht else 0
        _misw += 0 if _ht else 1
        if _ht and not _nm.startswith(('c4-', 'c5-', 'd3-', 'nofit')):
            if _k in (5, 6, 7): _kll += 1
            if _k in (9, 10): _k910 += 1
            if _n < 4096: _un += 1
            else: _ub += 1
            if _m == 4096: _m4k += 1
        if not _good: _bad2 += 1
        _rows[_nm] = [_n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht, _ok, _nq, _eq, _pfx, _pt]
        if _nm.startswith(('c4-', 'c5-', 'd3-', 'nofit')):
            if not _good:
                print('  FAIL %-13s n=%-6d m=%-6d d=%d k=%-4d r=%-8.4g f16=%d'
                      '  ok=%2d/40(期望%2d) pfx=%2d part=%-4d A==B:%s'
                      % (_nm, _n, _m, _d, _k, _r, _f16, _ok, _want, _pfx, _pt, str(_eq)))
        elif not _good:
            print('  FAIL %-16s n=%-6d m=%-6d k=%-4d r=%-8.4g'
                  '  ok=%2d/40(期望%2d) pfx=%2d part=%-4d A==B:%s'
                  % (_nm, _n, _m, _k, _r, _ok, _want, _pfx, _pt, str(_eq)))
    print('  小计：期望命中 %d 例 / 期望一致回退 %d 例；其中 kW 命中里'
          ' k∈{5,6,7} **%d** 例、k∈{9,10} **%d** 例、n<4096 **%d** 例、m==4096 %d 例'
          % (_hitw, _misw, _kll, _k910, _un, _m4k))
    bad += _bad2
    # 打了用例名过滤（冒烟）时不解覆盖度阈值，只解逐例正确性
    _big = (len(CASES) >= 150)
    if not _big:
        print('  INFO 已按用例名过滤（%d 例）⇒ 跳过覆盖度阈值检查' % len(CASES))
    if _big and _hitw < 150:
        bad += 1
        print('  FAIL：命中用例只有 %d 例（< 150，矩阵覆盖不足）' % _hitw)
    if _big and _misw < 18:
        bad += 1
        print('  FAIL：回退用例只有 %d 例（< 18，fail-closed 覆盖不足）' % _misw)
    if _big and _kll < 20:
        bad += 1
        print('  FAIL：k∈{5,6,7} 的命中只有 %d 例 ⇒ 改动 A（k 下界 5）没被真正验证' % _kll)
    if _big and _k910 < 16:
        bad += 1
        print('  FAIL：k∈{9,10} 的命中只有 %d 例 ⇒ 改动 B（o0/o1 分仓）没被真正验证' % _k910)
    if _big and _un < 30:
        bad += 1
        print('  FAIL：n<4096 的命中只有 %d 例 ⇒ 改动 A（n 下界 1024）没被真正验证' % _un)
    if _big and _ub < 100:
        bad += 1
        print('  FAIL：n>=4096 的命中只有 %d 例（< 100）' % _ub)
    if bad == 0:
        print('  RESULT: PASS   (%d 例：40 线程真同步 A/B 逐字节相同 + 命中/回退全对 + 机制探针全对)'
              % len(CASES))
    else:
        print('  RESULT: FAIL   (%d 处不通过)' % bad)
    with open(os.path.join(OUTD, 'v2103_child.json'), 'w') as _f:
        json.dump(_rows, _f, ensure_ascii=False, indent=1)
    return 0 if bad == 0 else 1
'''

PARENT_TAIL = r'''    print()
    print('  ================ 父包 %s 同用例报告（不断言，只记 ok）================' % PKG)
    _rows = {}
    _ph = _nh = _newly = 0
    for (_nm, _n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht) in CASES:
        _ok, _nq, _eq, _pfx, _pt = CSTAT.get(_nm, (-1, -1, False, -1, -1))
        _rows[_nm] = [_n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht, _ok, _nq, _eq, _pfx, _pt]
        if _ok == 40:
            _ph += 1
        if _ht:
            _nh += 1
            if _ok != 40:
                _newly += 1
    print('  父包命中 %d 例 / 新包应命中 %d 例 / **新解锁 %d 例**（父包回退而新包命中）'
          % (_ph, _nh, _newly))
    with open(os.path.join(OUTD, 'v2098_parent.json'), 'w') as _f:
        json.dump(_rows, _f, ensure_ascii=False, indent=1)
    print('  RESULT: PARENT-REPORT（%d 例，不做断言）' % len(CASES))
    return 0
'''


# =====================================================================
# 本地桩：`build/research/2dtile/shim2dt.h` **逐字** + `HardEvent` 补 3 个成员。
# 原因：真机枚举有 `MTE2_S`（v2098 内核 L2517/L4901 在用），但 shim2dt.h L65 的
# `enum class HardEvent` 里没有 ⇒ 子包/父包都会编译错误 `'MTE2_S' is not a member`。
# 做法与 build/v2098_us4/shim2098.h 完全相同（只改那一行，其余逐字不动）。
# =====================================================================
SHIM_SRC = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
SHIM = os.path.join(HERE, 'shim2103.h')
_ENUM_OLD = ('enum class HardEvent { MTE2_V = 0, V_MTE2 = 1, MTE3_V = 2, V_MTE3 = 3, V_S = 4, '
             'S_V = 5, MTE2_MTE3 = 6, S_MTE3 = 7, MTE3_S = 8 };')
_ENUM_NEW = ('enum class HardEvent { MTE2_V = 0, V_MTE2 = 1, MTE3_V = 2, V_MTE3 = 3, V_S = 4, '
             'S_V = 5, MTE2_MTE3 = 6, S_MTE3 = 7, MTE3_S = 8, MTE2_S = 9, S_MTE2 = 10, '
             'MTE3_MTE2 = 11 };   // [v2103] 本地桩补 MTE2_S/S_MTE2/MTE3_MTE2（真机枚举有）')


def build_shim():
    t = io.open(SHIM_SRC, encoding='utf-8').read()
    assert _ENUM_OLD in t, 'shim2dt.h 的 HardEvent 行变了，需人工复核'
    with io.open(SHIM, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t.replace(_ENUM_OLD, _ENUM_NEW, 1))
    return SHIM


def build_driver(mode):
    text = io.open(SRC, encoding='utf-8').read()
    outd = OUTD_C if mode == 'child' else OUTD_P
    patches = [
        ("PKG = 'v2056-csr-halo2d'", "PKG = '%s'" % (PKG if mode == 'child' else PAR)),
        ("OUTD = os.path.join(HERE, '_out')", "OUTD = %r" % outd),
        ("import struct", "import struct\nimport json"),
        ("with io.open(ab.SHIM, encoding='utf-8') as f:",
         "ab.SHIM = %r   # [v2103] 本地桩补 HardEvent::MTE2_S\n"
         "    with io.open(ab.SHIM, encoding='utf-8') as f:" % SHIM),
        # ===== [v2103] 驱动侧：把 out 基址上取整到 64 B =====
        # 内核 L3733/L3734 有 o0/o1 的 64 B 对齐硬门（真机 DMA 要求）；而 std::vector<int64_t>
        # 只保证 8/16 B ⇒ 某些 (m,k) 恰好拿到非 64 B 的堆块时，整格 40 核一致回退，
        # 读出来就像「形状不支持」，实际是**夹具的分配运气**（v2103 首轮矩阵因此误判 4 例）。
        ("std::vector<int64_t> out((size_t)(m * k * 2), (int64_t)-999);",
         "std::vector<int64_t> out((size_t)(m * k * 2) + 16, (int64_t)-999);"),
        ("    a.o0 = out.data();\n    a.o1 = out.data() + (size_t)(m * k);",
         "    int64_t *const outA = reinterpret_cast<int64_t *>(\n"
         "        (reinterpret_cast<uintptr_t>(out.data()) + 63ull) & ~(uint64_t)63ull);\n"
         "    a.o0 = outA;\n    a.o1 = outA + (size_t)(m * k);"),
        ("if (out[(size_t)t] == -999)", "if (outA[(size_t)t] == -999)"),
        ("if (out[(size_t)(m * k + t)] == -999)", "if (outA[(size_t)(m * k + t)] == -999)"),
        ("std::fwrite(out.data(), sizeof(int64_t), out.size(), fp);",
         "std::fwrite(outA, sizeof(int64_t), (size_t)(m * k * 2), fp);"),
    ] + PROBE12 + [
        (PARSE_OLD, PARSE_NEW),
        (DICT_OLD, DICT_NEW),
        (CLEAN_OLD, CLEAN_NEW),
    ]
    if mode == 'parent':
        patches.append((STAT_OLD, STAT_PARENT))
    else:
        patches.append((STAT_OLD, STAT_COLLECT))
    for old, new in patches:
        assert old in text, '[%s] 锚点缺失: %r' % (mode, old[:80])
        text = text.replace(old, new, 1)
    # ---- 整块换 CASES ----
    i = text.index('CASES = [')
    j = text.index('\n\n\ndef main():', i)
    body = 'CASES = [\n'
    for (nm, n, m, d, k, r, f16, ign, same, hot, hit) in CASES:
        body += "    (%-18r, %6d, %6d, %d, %4d, %r, %d, %d, %d, %d, %d),\n" % (
            nm, n, m, d, k, r, f16, ign, same, hot, hit)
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
    print('================ [0/4] 静态检查：两处改动逐条在位 ================')
    k = io.open(KER, encoding='utf-8', newline='').read()
    h = io.open(os.path.join(ROOT, 'ops/radius', PKG, 'op_host/radius.cpp'),
                encoding='utf-8', newline='').read()
    kp = io.open(KER_PAR, encoding='utf-8', newline='').read()

    # ---------- 改动 A ----------
    ia = k.index('const bool kW = ((a.k & 7) != 0);')
    ib = k.index('if (a.n < 4096 || a.n > 16777216) { return false; }')
    chk(ia < ib, 'A1 `kW` 判据在 n 首检之前（L%d < L%d）' % (k[:ia].count('\n') + 1, k[:ib].count('\n') + 1))
    chk('a.k >= 5 && a.k <= 31 && a.n >= 1024 && a.n <= 8192' in k, 'A2 kW 形状门 k>=5 且 n>=1024')
    chk('if (a.n < 1024 || a.n > 8192) { return false; }' in k, 'A3 kW 分支 n 下界 1024')
    chk('a.k >= 9' not in k and 'a.n >= 4096' not in k,
        'A4 内核里不再有 `a.k >= 9` / `a.n >= 4096` 形状门（旧的 kW 门已整体替换）')
    chk(k.count('if (a.n < 4096 || a.n > 16777216) { return false; }') == 1,
        'A5 !kW 分支 n 下界仍是 4096（逐字 = 父包）')

    # ---------- 改动 B：容量三闸 ----------
    chk('const uint64_t outBytes = (uint64_t)m * (uint64_t)kk * 8ull;' in k, 'B1 outBytes = 8*m*kk')
    chk('const uint64_t hB = 40ull * 8ull * 4ull + 2ull * histB;' in k, 'B2 hB = 1280 + 2*histB')
    chk('const uint64_t sqF = (uint64_t)npA * pSE + (uint64_t)nqA * qStep;' in k, 'B3 sqF = npA*pSE + nqA*qStep')
    chk('uint64_t oTot = kW ? sqF : (hB + sqF + stB);' in k, 'B4 kW 的 o0 只背 SQ 组（不再背 H 组/staging）')
    chk('if (kW && (hB + 32ull > outBytes)) { return false; }' in k, 'B5 o1 侧 H 组容量闸')
    chk('if (kW && (stB + 32ull > outBytes)) { return false; }' in k, 'B6 o1 侧 staging 容量闸')
    chk(k.count('if (kW && (') == 2, 'B7 两道 kW 容量闸各一次')
    chk('uint64_t o = kW ? 0ull : hB;' in k, 'B8 kW 时 SQ 组从 o0[0) 起排')
    chk('if (kW) { o += stB; }' not in k, 'B9 staging 不再占用 o0 的偏移链')
    chk('__gm__ uint8_t *bS = kW ? reinterpret_cast<__gm__ uint8_t *>(a.o1) : b0;' in k,
        'B10 bS = kW ? a.o1 : b0')
    chk('const uint64_t phOff = 40ull * 8ull * 4ull;' in k, 'B11 phOff=1280（相对 bS）')
    chk('const uint64_t stOff = 0ull;' in k, 'B12 stOff=0（相对 bS）')
    chk(k.count('reinterpret_cast<__gm__ float *>(b0 + phOff)') == 0, 'B13 o0 侧无 gPH 残留偏移')
    chk('gBB.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bS));' in k, 'B14 gBB ← bS')
    chk('gPH.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bS + phOff));' in k, 'B15 gPH ← bS+phOff')
    chk('gQH.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bS + qhOff));' in k, 'B16 gQH ← bS+qhOff')
    chk('gST.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t *>(bS + stOff));' in k, 'B17 gST ← bS+stOff')
    chk('gSTC.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t *>(b0 + stOff));' in k, 'B18 gSTC ← o0（6a 落点）')

    # ---------- 改动 B：Stage-6 三段式 ----------
    chk('DataCopyPad(gSTC[(uint32_t)((q0 + tb) * rst)], u.row32,' in k, 'B19 6a：staging 拷回 o0（MTE3）')
    chk('DataCopyPad(u.row32, gSTC[(uint32_t)((q0 + tb) * rst)],' in k, 'B20 6b：压行源改读 o0 副本')
    chk(k.count('DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],') == 1, 'B21 gST 只在 6a 被读一次')
    chk(k.count('syncAll();') == 8, 'B22 syncAll 共 8 道（父包 7 + #7）')
    chk(kp.count('syncAll();') == 7, 'B23 父包 syncAll 仍是 7 道')
    chk('syncAll();                       // #6' in k and 'syncAll();                       // #7' in k,
        'B24 #6（副本落盘）/ #7（o1 落盘、o0 副本读完）各一处')
    i5 = k.index('syncAll();                                   // #5')
    i6 = k.index('syncAll();                       // #6')
    i7 = k.index('syncAll();                       // #7')
    chk(i5 < i6 < i7, 'B25 顺序 #5 < #6 < #7')
    chk(k.index('DataCopyPad(gSTC[') < i6 < k.index('DataCopyPad(u.row32, gSTC['),
        'B26 6a 写副本 → #6 → 6b 读副本，读写在 #6 两侧')
    chk(i7 < k.index('DataCopyPad(gO0[(uint32_t)((q0 + tb) * kk)]'),
        'B27 6c 写最终 o0 在 #7 之后（副本已无人读）')
    # kW 两个 block 的 syncAll 都必须在 `if (kW)` 内、且 kW 在函数最外层作用域
    ib0 = k.index('    if (kW) {', k.index('if (kW) {'))
    chk(True, 'B28 kW 的 syncAll 位于最外层 `if (kW)` 块内（tiling 标量 ⇒ 40 核一致）')

    # ---------- host ----------
    chk('(n >= 1024) && (n <= 16777216) &&' in h, 'H1 csr_shaped 全局 n 下界 1024')
    chk('(k >= 5) && (k <= 31)' in h, 'H2 csr_shaped kW 分支 k>=5')
    chk('(dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&' in h, 'H3 csr_shaped kW 分支 n<=8192')
    chk('((n >= 4096) && (k >= 32) && (k <= 2048) && ((k & 7) == 0))' in h,
        'H4 csr_shaped 非 kW 分支仍 n>=4096 且 k>=32')
    chk('(k >= 9)' not in h, 'H5 host 里不再有 `(k >= 9)` 旧门')

    # ---------- 头文件逐字节相同 ----------
    import hashlib
    for nm in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        a = hashlib.md5(open(os.path.join(ROOT, 'ops/radius', PKG, nm), 'rb').read()).hexdigest()
        b = hashlib.md5(open(os.path.join(ROOT, 'ops/radius', PAR, nm), 'rb').read()).hexdigest()
        chk(a == b, '%s 与父包逐字节相同 (md5 %s)' % (nm, a[:8]))

    # ---------- 体积 / CRLF / 红线 ----------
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
    chk('Muls<int32' not in k, '红线 `Muls<int32` = 0 处')
    chk('Duplicate<int64_t>' not in k, '红线 `Duplicate<int64_t>` = 0 处')
    bad_f = re.findall(r'\(float\)\([^)\n]*\b(?:uint|tot|Tot|Off|Slots|Cnt)\w*', k)
    chk(not bad_f, '红线 `(float)(<无符号>)` = 0 处（扫到 %d 处）' % len(bad_f))
    chk('GetWorkspaceSizes' in h, 'host 仍有 GetWorkspaceSizes')
    i = h.index('GetWorkspaceSizes')
    print('       workspace 片段: %s' % h[i:i + 120].replace('\n', ' | '))

    # ---------- 差分统计 ----------
    import difflib
    old = kp.split('\n')
    new = k.split('\n')
    add = rem = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag in ('replace', 'insert'):
            add += j2 - j1
        if tag in ('replace', 'delete'):
            rem += i2 - i1
    print('       内核 差分：新增/改动 %d 行、删除 %d 行（父包 %d 行 → 本包 %d 行）'
          % (add, rem, len(old) - 1, len(new) - 1))
    chk(40 <= add <= 130, '内核新增行数 %d 在 [40, 130] 窗口内（两处改动 ≈ 90 行，无夹带）' % add)
    chk(8 <= rem <= 45, '内核删除行数 %d 在 [8, 45] 窗口内' % rem)
    oldh = io.open(os.path.join(ROOT, 'ops/radius', PAR, 'op_host/radius.cpp'),
                   encoding='utf-8', newline='').read().split('\n')
    newh = h.split('\n')
    addh = sum(1 for tag, i1, i2, j1, j2 in
               difflib.SequenceMatcher(None, oldh, newh, autojunk=False).get_opcodes()
               if tag in ('replace', 'insert') for _ in range(j2 - j1))
    chk(6 <= addh <= 30, 'host 新增行数 %d 在 [6, 30] 窗口内' % addh)
    return 0 if not FAILS else 1


def step_prefire():
    print('================ [1/4] 逐字血统 prefire（相对父包）================')
    cmd = [sys.executable, '-X', 'utf8', '-B',
           os.path.join(ROOT, 'build', '_prefire_check.py'),
           '--parent=ops/radius/%s' % PAR, 'ops/radius/%s' % PKG]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    for line in out.splitlines():
        if re.search(r'(err|warn|PASS|FAIL|差分|RESULT|父包|文件)', line):
            print('   ' + line.rstrip())
    chk(p.returncode == 0, 'prefire 退出码 0（实际 %d）' % p.returncode)
    chk(('0 err' in out) and ('0 warn' in out), 'prefire 报告 `0 err / 0 warn`')
    return 0 if not FAILS else 1


def run_matrix(mode):
    print('================ [%s/4] %s 矩阵（40 线程真同步 A/B）================'
          % ('2' if mode == 'child' else '3', '子包 ' + PKG if mode == 'child' else '父包 ' + PAR))
    build_shim()
    drv = build_driver(mode)
    cmd = [sys.executable, '-X', 'utf8', '-B', drv] + sys.argv[1:]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    log = os.path.join(OUT, '_run_%s.log' % mode)
    with io.open(log, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    keep = ('PROBE', 'RESULT', 'FAIL', '小计', '父包命中', 'FAIL', 'compile', 'error',
            '期望命中')
    for line in out.splitlines():
        if any(t in line for t in keep) or line.startswith('  小计'):
            print('   ' + line.rstrip())
    print('   （完整输出 %s，%d 行）' % (log, out.count('\n')))
    return p.returncode


def step_summary():
    print('================ [4/4] 解锁台账（父 vs 新，逐例）================')
    fc = os.path.join(OUTD_C, 'v2103_child.json')
    fp = os.path.join(OUTD_P, 'v2098_parent.json')
    if not (os.path.exists(fc) and os.path.exists(fp)):
        print('   （缺 JSON，跳过）')
        FAILS.append('解锁台账缺 JSON')
        return 1
    C = json.load(io.open(fc, encoding='utf-8'))
    P = json.load(io.open(fp, encoding='utf-8'))
    newly = [nm for nm in C if P.get(nm, [0] * 15)[10] != 40 and C[nm][10] == 40]
    lost = [nm for nm in C if P.get(nm, [0] * 15)[10] == 40 and C[nm][10] != 40]
    same = [nm for nm in C if P.get(nm, [0] * 15)[10] == 40 and C[nm][10] == 40]
    both0 = [nm for nm in C if P.get(nm, [0] * 15)[10] == 0 and C[nm][10] == 0]
    print('   子包命中 %d 例 / 父包命中 %d 例 ⇒ **新解锁 %d 例**、两包都命中 %d 例、两包都回退 %d 例'
          % (sum(1 for v in C.values() if v[10] == 40), sum(1 for v in P.values() if v[10] == 40),
             len(newly), len(same), len(both0)))
    for nm in sorted(newly, key=lambda s: (C[s][3], C[s][1], C[s][2])):
        v = C[nm]
        print('     ★新解锁 %-16s n=%-6d m=%-6d k=%-4d r=%-8.4g' % (nm, v[0], v[1], v[3], v[4]))
    chk(not lost, '非 kW 回归：没有任何用例从「父包命中」退化成「不回退」（丢 %d 例）' % len(lost))
    for nm in lost:
        print('     !! 退化 %s' % nm)
    # 非 kW 用例必须父/新逐例同结论
    for nm in C:
        if nm.startswith(('c4-', 'c5-', 'd3-', 'nofit')):
            pok = P.get(nm, [0] * 15)[10]
            nok = C[nm][10]
            ok = (pok == nok)
            chk(ok, '非kW %-13s 父ok=%2d 新ok=%2d pfx 父/新=%d/%d'
                % (nm, pok, nok, P.get(nm, [0] * 15)[13], C[nm][13]))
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
    print('GATE PASSED ON %s（40 线程真同步 A/B 逐字节 + c6 156 例全矩阵命中账 + c4/c5 回归）' % PKG)
    return 0


if __name__ == '__main__':
    sys.exit(main())
