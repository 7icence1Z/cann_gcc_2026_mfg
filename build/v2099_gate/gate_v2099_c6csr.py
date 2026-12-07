#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""[v2099-c6-csr-unlock] 40 线程真同步门禁 + c6 解锁账。

被测包：ops/radius/v2099-c6-csr-unlock（父包 ops/radius/v2095-combo-qbt-us4）
唯一目的：把 `RadiusGlobalCSR` 的 kW（c6 档）gO0 scratch 预算硬省 329 KB + 放宽 n 下界到 1024。

四步：
  [0/4] 静态检查：三处改动逐条在位、tiling 两个头文件与父包逐字节相同、CRLF=0、4 文件 < 390 KB
  [1/4] prefire 差分体检（--parent=v2095-combo-qbt-us4）
  [2/4] 子包 42 用例：40 线程真同步 A/B（A=出厂标量链 golden，B=内核）逐字节 + 逐用例 ok/pfx/part
  [3/4] 父包同 c6 用例（32 例）跑一遍，逐例记 ok ⇒ 算出「父包命中 / 新包解锁」两列
  [4/4] 汇总：n<4096 解锁若干例、改动 B 独有解锁若干例、c4/c5 非 kW 回归若干例

用法： python -X utf8 -B build/v2099_gate/gate_v2099_c6csr.py [用例名过滤...]
"""
import io
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = HERE
PKG = 'v2099-c6-csr-unlock'
PAR = 'v2095-combo-qbt-us4'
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
#   hit = 1 ⇒ 40 核必须**全部**真进 `RadiusGlobalCSR`（ok=40、pfx=80、part=ceil(m/40)）
#   hit = 0 ⇒ 40 核必须**一致回退**（ok=0、pfx=0），且输出仍逐字节等于标量链
# =====================================================================
def pred(n, m, d, k, r, f16):
    """按 v2099 内核的入场门逐条复算「应不应该进 CSR」（hit 列的唯一来源）。"""
    if not (r > 0.0):
        return 0
    # 网格退化门（L3831）：点数在 [-1,1] ⇒ span≈2，c=max(span/G, r)，gg=ceil(span/c)
    #   r >= 1.0 ⇒ gg <= 2 ⇒ 40 核一致回退
    if r >= 1.0:
        return 0
    if m < 1024 or m > 131072:
        return 0
    if m % 8 != 0:            # 驱动侧 a.o1 = out + m*k*8 B ⇒ 需 m*k%8==0（k 奇数）
        return 0
    kW = (k & 7) != 0
    nqmax = -((-m) // 40)
    if kW:
        if d != 2 or f16:
            return 0
        if not (1024 <= n <= 8192):
            return 0
        if not (9 <= k <= 31):
            return 0
        if nqmax > 4096:
            return 0
        rst = (k + 7) & ~7
        pSE = (4 * n + 31) & ~31
        qStep = (4 * m + 31) & ~31
        stB = (4 * rst * m + 31) & ~31
        sqF = 3 * pSE + 4 * qStep            # npA=3, nqA=4（DD=2）
        hB = 1280 + 2 * (40 * 1024 * 4)
        b = 8 * m * k
        if sqF + stB + 32 > b:
            return 0
        if hB + 32 > b:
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
# ---- ① n 轴（m=16000, k=31, r=0.126）：1024/2048 是父包**进不去**的档 ----
for _n in (1024, 2048, 4096, 6000, 7500, 8192):
    RAW.append(('c6-n%d' % _n, _n, 16000, 2, 31, 0.126, 0, 0, 0, 0))
# ---- ② m 轴（n=6000, k=25, r=0.126）：4096 不整除 40，8192 不整除 40 ----
for _m in (4096, 8192, 12000, 16000, 20000):
    RAW.append(('c6-m%d' % _m, 6000, _m, 2, 25, 0.126, 0, 0, 0, 0))
# ---- ③ k 轴（n=6000, m=16000）：rst 三档全覆盖 16/24/32；k=9/10 预算不可能满足 ----
for _k in (9, 10, 11, 12, 13, 15, 17, 20, 25, 31):
    RAW.append(('c6-k%d' % _k, 6000, 16000, 2, _k, 0.126, 0, 0, 0, 0))
# ---- ④ 密度 / 语义（n=7500, m=12000, k=17）：极稀疏→空命中→极密→退化网格 ----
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
    # ★n<4096 的第二种形状（不只靠 n 轴的 k=31）：证明 n 下界放宽与 k/rst 无关
    ('c6-n1024-k17', 1024, 12000, 2, 17, 0.350, 0, 0, 0, 0),
    ('c6-n1500-k11', 1500, 16000, 2, 11, 0.126, 0, 0, 0, 0),
]
# ---- ⑤ 非 kW 回归（c4 / c5 / D=3 / k=512 / fail-closed）——父包这两条路一个字节都不许变 ----
RAW += [
    ('c4-real', 20480, 22272, 2, 64, 0.126, 0, 0, 0, 0),
    ('c4-r012', 20480, 8192, 2, 64, 0.120, 0, 0, 0, 0),
    ('c4-k32', 20480, 8192, 2, 32, 0.126, 0, 0, 0, 0),     # ★非 kW 的 k 下边界（k>=32 门边）
    ('c4-f16', 20480, 8192, 2, 64, 0.126, 1, 0, 0, 0),     # ★D=2 + fp16（RadiusGlobalCSR<2,true>）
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
               "        okc = True   # [v2099 gate] 父包只报不断言")

CHILD_TAIL = r'''    print()
    print('  ================ [v2099] c6 解锁逐用例账（B 列 = %s）================' % PKG)
    _hitw = _misw = _un = _ub = _bad2 = 0
    _rows = {}
    for (_nm, _n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht) in CASES:
        _ok, _nq, _eq, _pfx, _pt = CSTAT.get(_nm, (-1, -1, False, -1, -1))
        _want = 40 if _ht else 0
        _pfxok = (_pfx >= 40) if _ht else (_pfx == 0)   # 命中 ⇒ 每核至少跑过一次向量前缀；回退 ⇒ 一次都不许跑
        _part_ok = (_pt == (-((-_m) // 40))) if _ht else True
        _good = (_eq and _ok == _want and _nq == _m and _pfxok and _part_ok)
        _hitw += 1 if _ht else 0
        _misw += 0 if _ht else 1
        if _nm.startswith('c6-') and _ht:
            if _n < 4096: _un += 1
            else: _ub += 1
        if not _good: _bad2 += 1
        _rows[_nm] = [_n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht, _ok, _nq, _eq, _pfx, _pt]
        print('  %s %-13s n=%-6d m=%-6d d=%d k=%-4d r=%-8.4g f16=%d ign=%d same=%d hot=%d'
              '  ok=%2d/40(期望%2d) pfx=%2d part=%-4d A==B:%-5s'
              % ('PASS' if _good else 'FAIL', _nm, _n, _m, _d, _k, _r, _f16, _ig, _sm, _ho,
                 _ok, _want, _pfx, _pt, str(_eq)))
    print('  小计：期望命中 %d 例 / 期望一致回退 %d 例；c6 命中里 n<4096 **%d** 例、n>=4096 %d 例'
          % (_hitw, _misw, _un, _ub))
    bad += _bad2
    if _hitw < 24:
        bad += 1
        print('  FAIL：kW 命中用例只有 %d 例（< 24，矩阵覆盖不足）' % _hitw)
    if _misw < 6:
        bad += 1
        print('  FAIL：kW 回退用例只有 %d 例（< 6，fail-closed 覆盖不足）' % _misw)
    if _un < 3:
        bad += 1
        print('  FAIL：n<4096 的 kW 命中只有 %d 例 ⇒ 改动 A（n 下界 1024）没被真正验证' % _un)
    if _ub < 3:
        bad += 1
        print('  FAIL：n>=4096 的 kW 命中只有 %d 例 ⇒ 改动 B（H 组搬 o1）没被真正验证' % _ub)
    if bad == 0:
        print('  RESULT: PASS   (%d 例：40 线程真同步 A/B 逐字节相同 + 命中/回退全对 + 机制探针全对)'
              % len(CASES))
    else:
        print('  RESULT: FAIL   (%d 处不通过)' % bad)
    with open(os.path.join(OUTD, 'v2099_child.json'), 'w') as _f:
        json.dump(_rows, _f, ensure_ascii=False, indent=1)
    return 0 if bad == 0 else 1
'''

PARENT_TAIL = r'''    print()
    print('  ================ 父包 %s 同用例报告（不断言，只记 ok）================' % PKG)
    _rows = {}
    for (_nm, _n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht) in CASES:
        _ok, _nq, _eq, _pfx, _pt = CSTAT.get(_nm, (-1, -1, False, -1, -1))
        _rows[_nm] = [_n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht, _ok, _nq, _eq, _pfx, _pt]
        print('  PCASE %-13s n=%-6d m=%-6d k=%-4d r=%-8.4g ok=%2d/40 pfx=%2d A==B:%-5s'
              % (_nm, _n, _m, _k, _r, _ok, _pfx, str(_eq)))
    with open(os.path.join(OUTD, 'v2095_parent.json'), 'w') as _f:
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
        ("import struct", "import struct\nimport json"),
    ] + PROBE12 + [
        (PARSE_OLD, PARSE_NEW),
        (DICT_OLD, DICT_NEW),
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
    print('================ [0/4] 静态检查：三处改动逐条在位 ================')
    k = io.open(KER, encoding='utf-8', newline='').read()
    h = io.open(os.path.join(ROOT, 'ops/radius', PKG, 'op_host/radius.cpp'),
                encoding='utf-8', newline='').read()
    kp = io.open(KER_PAR, encoding='utf-8', newline='').read()

    # 改动 A：kW 判据前置 + kW 分支 n>=1024
    ia = k.index('const bool kW = ((a.k & 7) != 0);')
    ib = k.index('if (a.n < 4096 || a.n > 16777216) { return false; }')
    chk(ia < ib, 'A1 `kW` 判据在 n 首检之前（L%d < L%d）' % (k[:ia].count('\n') + 1, k[:ib].count('\n') + 1))
    chk('a.k >= 9 && a.k <= 31 && a.n >= 1024 && a.n <= 8192' in k, 'A2 kW 形状门 n>=1024')
    chk('if (a.n < 1024 || a.n > 8192) { return false; }' in k, 'A3 kW 分支 n 下界 1024')
    chk('a.n >= 4096' not in k,
        'A4 内核里不再有 `a.n >= 4096` 形状门（kW 已放宽；!kW 由 `a.n < 4096` 反向兜住）')
    chk(k.count('if (a.n < 4096 || a.n > 16777216) { return false; }') == 1,
        'A5 !kW 分支 n 下界仍是 4096（逐字 = 父包）')

    # 改动 B：H 组搬 o1
    chk('const uint64_t outBytes = (uint64_t)m * (uint64_t)kk * 8ull;' in k, 'B1 outBytes')
    chk('const uint64_t hB = 40ull * 8ull * 4ull + 2ull * histB;' in k, 'B2 hB = 1280 + 2*histB')
    chk('uint64_t o = kW ? 0ull : hB;' in k, 'B3 kW 时 SQ 组从 o0[0) 起排')
    chk('if (kW && (hB + 32ull > outBytes)) { return false; }' in k, 'B4 o1 侧 H 组容量检查')
    chk('__gm__ uint8_t *bH = kW ? reinterpret_cast<__gm__ uint8_t *>(a.o1) : b0;' in k, 'B5 bH = kW?a.o1:b0')
    chk('gBB.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bH));' in k, 'B6 gBB ← bH')
    chk('gPH.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bH + phOff));' in k, 'B7 gPH ← bH+phOff')
    chk('gQH.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bH + qhOff));' in k, 'B8 gQH ← bH+qhOff')
    chk('const uint64_t phOff = 40ull * 8ull * 4ull;' in k, 'B9 phOff=1280（相对 bH）')
    chk(k.count('reinterpret_cast<__gm__ float *>(b0 + phOff)') == 0, 'B10 o0 侧无残留 gPH 偏移')

    # !kW 必须逐字节等于父包：把 kW 分支剔掉后偏移公式一致（结构对比）
    chk(k.count('const uint64_t sxOff = o; o += pSE;') == 1 and
        kp.count('const uint64_t sxOff = o; o += pSE;') == 1, 'B11 !kW 偏移链原样保留')

    # host
    chk('(dtype_x == ge::DT_FLOAT) && (d == 2) && (n >= 1024) && (n <= 8192)' in h,
        'H1 csr_shaped kW 分支 n>=1024（原 >8192 上界保留）')
    chk('((n >= 4096) && (k >= 32) && (k <= 2048) && ((k & 7) == 0))' in h,
        'H2 csr_shaped 非 kW 分支仍 n>=4096')
    chk('(n <= 16777216) &&\n' in h, 'H3 去掉全局 (n>=4096) 前置（只在两分支里各自约束）')

    # tiling 头文件逐字节相同
    import hashlib
    for nm in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        a = hashlib.md5(open(os.path.join(ROOT, 'ops/radius', PKG, nm), 'rb').read()).hexdigest()
        b = hashlib.md5(open(os.path.join(ROOT, 'ops/radius', PAR, nm), 'rb').read()).hexdigest()
        chk(a == b, '%s 与父包逐字节相同 (md5 %s)' % (nm, a[:8]))

    # 体积 / CRLF / 4 文件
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
    chk('GetWorkspaceSizes' in h, 'host 仍有 GetWorkspaceSizes')
    i = h.index('GetWorkspaceSizes')
    print('       workspace 片段: %s' % h[i:i + 120].replace('\n', ' | '))

    # 差分统计（新增/改动行数）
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
    chk(25 <= add <= 45 and 10 <= rem <= 25,
        '内核改动规模 %d 增 / %d 删 在预期范围（增 25–45、删 10–25 ⇒ 只有 A/B 两组 hunk）' % (add, rem))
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
    print('\n================ [4/4] 父包 vs 新包：c6 解锁账 ================')
    pc = os.path.join(OUTD_C, 'v2099_child.json')
    pp = os.path.join(OUTD_P, 'v2095_parent.json')
    if not (os.path.isfile(pc) and os.path.isfile(pp)):
        print('  FAIL：缺少 json（child=%s parent=%s）' % (os.path.isfile(pc), os.path.isfile(pp)))
        return 1
    C = json.load(open(pc, encoding='utf-8'))
    P = json.load(open(pp, encoding='utf-8'))
    nh = n_un_n = n_un_b = 0
    tot_c6 = sum(1 for nm in C if nm.startswith('c6-'))
    print('  %-13s %6s %6s %4s  %4s  %5s  %5s  %s' %
          ('case', 'n', 'm', 'k', 'hit', '父ok', '新ok', '结论'))
    for nm, v in C.items():
        if not nm.startswith('c6-'):
            continue
        n, m, d, k, r, f16, ig, sm, ho, ht, ok, nq, eq, pfx, pt = v
        pok = P.get(nm, [0] * 15)[10]
        if ht:
            nh += 1
        if pok == 0 and ok == 40:
            verdict = '★新解锁'
            if n < 4096:
                n_un_n += 1
                verdict += '(n 下界)'
            else:
                n_un_b += 1
                verdict += '(H 组搬 o1)'
        elif pok == 40 and ok == 40:
            verdict = '两包都命中'
        elif pok == 0 and ok == 0:
            verdict = '两包都回退'
        else:
            verdict = '!!异常'
            FAILS.append('%s 父=%d 新=%d' % (nm, pok, ok))
        print('  %-13s %6d %6d %4d  %4d  %5d  %5d  %s'
              % (nm, n, m, k, ht, pok, ok, verdict))
    print('  c6 期望命中 %d 条（另 %d 条两包一致回退）：父包命中 %d、新包命中 %d、新解锁 %d（n 下界 %d + H 组搬 o1 %d）'
          % (nh, tot_c6 - nh,
             sum(1 for nm, v in C.items() if nm.startswith('c6-') and P.get(nm, [0] * 15)[10] == 40),
             sum(1 for nm, v in C.items() if nm.startswith('c6-') and v[10] == 40), n_un_n + n_un_b,
             n_un_n, n_un_b))
    if n_un_n < 3:
        print('  FAIL：靠 n 下界解锁的只有 %d 条（改动 A 未被验证）' % n_un_n)
        FAILS.append('n-unlock<3')
    if n_un_b < 3:
        print('  FAIL：靠 H 组搬 o1 解锁的只有 %d 条（改动 B 未被验证）' % n_un_b)
        FAILS.append('o1-unlock<3')
    # 非 kW 回归：与父包逐例一致
    for nm, v in C.items():
        if nm.startswith('c6-'):
            continue
        pok = P.get(nm, [0] * 15)[10]
        if nm in P:
            same = (pok == v[10] and P[nm][13] == v[13])
            print('  非kW %-13s 父ok=%2d 新ok=%2d pfx 父/新=%d/%d  %s'
                  % (nm, pok, v[10], P[nm][13], v[13], 'OK' if same else 'FAIL'))
            if not same:
                FAILS.append('非kW %s 父/新不一致' % nm)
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
    print('GATE PASSED ON %s（40 线程真同步 A/B 逐字节 + c6 全矩阵命中账 + c4/c5 回归）' % PKG)
    return 0


if __name__ == '__main__':
    sys.exit(main())
