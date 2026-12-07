# -*- coding: utf-8 -*-
""" [v2108] 40-thread true-sync gate for ops/radius/v2108-c6-csr-unlock
Base = build/v2104_gate/_run_v2104_child.py (40-thread real-sync A/B + probe sum)
Patches:
  * PKG / OUTD / json -> v2108
  * probe slots extended to ids 0..23 (g_pb2[8] for ids 16..23, value-sum accumulation)
  * new counters (from the V2108_ALN macro inside the package kernel, probe-only):
        aln_n   (id20 = number of 32 B alignment checks executed)
        aln_rem (id21 = sum of (addr & 31) over those checks => 0 means all aligned)
  * CASES replaced by the v2108 c6-unlock matrix; expectations (hit, Gs, Cp, part) are
    computed by the model below BEFORE the run and frozen as literals (pre-registration).
  * ledger replaced: per case PASS needs A==B, ok==want, nqsum==m, pfx, part==want,
    Gs/Cp==want, and for hit cases aln_n>0 with aln_rem==0.
"""
import io
import os
import sys
import subprocess

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v2104_gate', '_run_v2104_child.py')
OUTD = os.path.join(ROOT, 'build', 'v2108_verify', '_out')
os.makedirs(OUTD, exist_ok=True)
GEN = os.path.join(ROOT, 'build', 'v2108_verify', '_run_v2108_child.py')
NL = chr(10)

with io.open(SRC, encoding='utf-8', newline='') as f:
    src = f.read()


def rep(old, new, cnt=1):
    global src
    n = src.count(old)
    if n != cnt:
        raise SystemExit('patch anchor %r found %d times (want %d)' % (old[:60], n, cnt))
    src = src.replace(old, new)


# ================= 设计模型（与 kernel 逐式同构，用来把期望值**先**算出来）=================
def gate_of(n, m, k, d, f16):
    """kernel L3744-3780 的形状门，True = 40 核都能进 CSR（是否真进还要过容量）。"""
    kW = (k & 7) != 0
    kS = (not kW) and d == 2 and (not f16) and 8 <= k <= 31
    if kW or kS:
        if n < 640 or n > 8192:
            return False
    else:
        if n < 4096 or n > 8388608:
            return False
    if m > 163840:
        return False
    if m < (1024 if kW else 512):
        return False
    if kW:
        if not (d == 2 and not f16 and 3 <= k <= 31):
            return False
    elif not kS:
        if k < (16 if (d == 2 and f16) else 32):
            return False
        if k > 2048:
            return False
    if d == 3 and k > 1024:
        return False
    return True


def qa_of(k):
    if (k & 7) == 0:
        return 1
    if k % 4 == 0:
        return 1
    if k % 2 == 0:
        return 2
    return 4


def part_of(m, k):
    """本核 Stage-5 实处理查询数的 40 核最大值（kernel L3785: q0/q1 在 qa 上取整、尾核 q1=m）。"""
    qa = qa_of(k)
    mx = 0
    for bid in range(40):
        q0 = (m * bid // 40 // qa) * qa
        q1 = m if bid == 39 else ((m * (bid + 1) // 40) // qa) * qa
        if q1 - q0 > mx:
            mx = q1 - q0
    return mx


def grid_of(n, m, k, d, f16):
    """kernel L3825-3860 的容量台阶，返回 (Gs, Cp)；(0,0) = 判 40 核一致回退。"""
    kW = (k & 7) != 0
    kk = k
    rst = ((kk + 7) & ~7) if kW else kk
    pStep = (4 * n + 31) & ~31
    qStep = (4 * m + 31) & ~31
    pHB = (2 * n + 31) & ~31
    npA = 3 if d == 2 else 4
    nqA = 4 if d == 2 else 5
    f16s = bool(f16) and d == 2 and not kW
    gO = m * kk * 8
    stB = (((4 * rst * part_of(m, kk)) + 31) & ~31) if kW else 0
    if d != 2:
        C = 1000
        hB = 40 * 8 * 4 + 2 * 40 * C * 4
        a0 = hB + nqA * qStep + npA * pStep + stB
        return (10, C) if a0 + 32 <= gO else (0, 0)
    o1H = f16s or kW
    plA = (2 * pHB + pStep) if f16s else npA * pStep
    for gs in (32, 24, 16, 12, 8):
        cp = (gs * gs + 7) & ~7
        hB = 40 * 8 * 4 + 2 * 40 * cp * 4
        a0 = nqA * qStep + plA + (0 if o1H else hB)
        a1 = hB if o1H else 0
        if a0 + 32 <= gO and a1 + 32 <= gO and (not kW or stB + 32 <= gO):
            return (gs, cp)
    return (0, 0)


# name, n, m, d, k, r, f16, ign, same, hot, want_hit
PLAN = [
    # ---- G1 c6 主矩阵：k 扫 10 档（4 个 kW + 6 个 !kW 小 k），n=4096 / m=32768 ----
    ('c6-k3-n4k', 4096, 32768, 2, 3, 0.126, 0, 0, 0, 0, 1),
    ('c6-k4-n4k', 4096, 32768, 2, 4, 0.126, 0, 0, 0, 0, 1),
    ('c6-k5-n4k', 4096, 32768, 2, 5, 0.126, 0, 0, 0, 0, 1),
    ('c6-k7-n4k', 4096, 32768, 2, 7, 0.126, 0, 0, 0, 0, 1),
    ('c6-k8-n4k', 4096, 32768, 2, 8, 0.126, 0, 0, 0, 0, 1),
    ('c6-k12-n4k', 4096, 32768, 2, 12, 0.126, 0, 0, 0, 0, 1),
    ('c6-k15-n4k', 4096, 32768, 2, 15, 0.126, 0, 0, 0, 0, 1),
    ('c6-k16-n4k', 4096, 32768, 2, 16, 0.126, 0, 0, 0, 0, 1),
    ('c6-k24-n4k', 4096, 32768, 2, 24, 0.126, 0, 0, 0, 0, 1),
    ('c6-k31-n4k', 4096, 32768, 2, 31, 0.126, 0, 0, 0, 0, 1),
    # ---- G2 n 下界 640 = 40×16（kW 与 kS 两档都要过；512 会在 bbox 抽样处退化，见 kernel 注释）----
    ('c6-n640-k8-m8k', 640, 8192, 2, 8, 0.126, 0, 0, 0, 0, 1),
    ('c6-n640-k3-m32k', 640, 32768, 2, 3, 0.126, 0, 0, 0, 0, 1),
    ('c6-n640-k7-m32k', 640, 32768, 2, 7, 0.126, 0, 0, 0, 0, 1),
    ('c6-n640-k8-m163k', 640, 163840, 2, 8, 0.126, 0, 0, 0, 0, 1),
    # ---- G2b 新开 band 的语义抽查（640~1024 是 v2108 才第一次进 CSR 的形状）----
    ('c6-n700-k8', 700, 16000, 2, 8, 0.126, 0, 0, 0, 0, 1),
    ('c6-n800-k3', 800, 32768, 2, 3, 0.126, 0, 0, 0, 0, 1),
    ('c6-n1023-k15', 1023, 8000, 2, 15, 0.126, 0, 0, 0, 0, 1),
    ('fb-n639', 639, 4096, 2, 8, 0.126, 0, 0, 0, 0, 0),
    # ---- G3 n 扫（k=8, m=16000）----
    ('c6-n640-k8-m16k', 640, 16000, 2, 8, 0.126, 0, 0, 0, 0, 1),
    ('c6-n1024-k8-m16k', 1024, 16000, 2, 8, 0.126, 0, 0, 0, 0, 1),
    ('c6-n2048-k8-m16k', 2048, 16000, 2, 8, 0.126, 0, 0, 0, 0, 1),
    ('c6-n4096-k8-m16k', 4096, 16000, 2, 8, 0.126, 0, 0, 0, 0, 1),
    ('c6-n6000-k8-m16k', 6000, 16000, 2, 8, 0.126, 0, 0, 0, 0, 1),
    ('c6-n8192-k8-m16k', 8192, 16000, 2, 8, 0.126, 0, 0, 0, 0, 1),
    # ---- G4 m 扫（k=3, n=1024），含 m=1024 的容量回退 ----
    ('c6-m1k-k3-fb', 1024, 1024, 2, 3, 0.126, 0, 0, 0, 0, 0),
    ('c6-m16k-k3', 1024, 16000, 2, 3, 0.126, 0, 0, 0, 0, 1),
    ('c6-m32k-k3', 1024, 32768, 2, 3, 0.126, 0, 0, 0, 0, 1),
    ('c6-m64k-k3', 1024, 65536, 2, 3, 0.126, 0, 0, 0, 0, 1),
    ('c6-m140k-k3', 1024, 140000, 2, 3, 0.126, 0, 0, 0, 0, 1),
    # ---- G5 稠密池（r=2.0）：kW 的 first-K 截断压力 ----
    ('c6-k3-r2', 8192, 44160, 2, 3, 2.0, 0, 0, 0, 0, 1),
    ('c6-k5-r2', 8192, 44160, 2, 5, 2.0, 0, 0, 0, 0, 1),
    ('c6-k7-r2', 8192, 44160, 2, 7, 2.0, 0, 0, 0, 0, 1),
    # ---- G6 m 上界（新 163840）----
    ('c6-m163k-k8', 1024, 163840, 2, 8, 0.126, 0, 0, 0, 0, 1),
    ('c6-m163841-fb', 1024, 163841, 2, 8, 0.126, 0, 0, 0, 0, 0),
    # ---- G7 回归：父包既有档（c3 fp16 / c4 / c5 / 大 k !kW / fp16 k>=16）----
    ('rg-c3-k16-m512', 16384, 512, 2, 16, 0.126, 1, 0, 0, 0, 0),
    ('rg-c3-k24-m1024', 16384, 1024, 2, 24, 0.126, 1, 0, 0, 0, 1),
    ('rg-c3-k32-m800-same', 16384, 800, 2, 32, 0.126, 1, 0, 1, 0, 1),
    ('rg-c3-k32-m800-ign', 16384, 800, 2, 32, 0.150, 1, 1, 1, 0, 1),
    ('rg-c4-k64', 20480, 22272, 2, 64, 0.126, 0, 0, 0, 0, 1),
    ('rg-c4-k32-m8k', 16384, 8192, 2, 32, 0.126, 0, 0, 0, 0, 1),
    ('rg-c5-d3-k64', 61440, 5120, 3, 64, 0.100, 0, 0, 0, 0, 1),
    ('rg-c5-d3-f16', 61440, 5120, 3, 64, 0.100, 1, 0, 0, 0, 1),
    ('rg-f16-k24-n8k', 8192, 32768, 2, 24, 0.126, 1, 0, 0, 0, 1),
    # ---- G8 fail-closed（必须一致回退）----
    ('fb-n300', 300, 4096, 2, 8, 0.126, 0, 0, 0, 0, 0),
    ('fb-k32-n512', 512, 32768, 2, 32, 0.126, 0, 0, 0, 0, 0),
    ('fb-d3-k8', 8192, 32768, 3, 8, 0.126, 0, 0, 0, 0, 0),
    ('fb-f16-k8', 8192, 32768, 2, 8, 0.126, 1, 0, 0, 0, 0),
    ('fb-k5-f16', 4096, 32768, 2, 5, 0.126, 1, 0, 0, 0, 0),
    ('fb-k5-d3', 4096, 32768, 3, 5, 0.126, 0, 0, 0, 0, 0),
    # ---- G9 特殊数据分布 ----
    ('c6-k15-same', 4096, 8000, 2, 15, 0.126, 0, 0, 1, 0, 1),
    ('c6-k15-hot', 4096, 8000, 2, 15, 0.126, 0, 0, 0, 1, 1),
]

# ---- 容量台阶专项：按目标 Gs 反查一个 m（结果写进 CASES 字面量，先冻结再跑）----
LADDER = [
    (24, 1024, 3, 0, 'lad-gs24-kw'),
    (16, 1024, 3, 0, 'lad-gs16-kw'),
    (12, 640, 3, 0, 'lad-gs12-kw'),
    (8, 640, 3, 0, 'lad-gs8-kw'),
    (24, 8192, 8, 0, 'lad-gs24-ks'),
    (16, 8192, 8, 0, 'lad-gs16-ks'),
    (24, 16384, 16, 1, 'lad-gs24-f16'),
]
for (tg, n_, k_, f16_, nm_) in LADDER:
    hit_m = None
    for m_ in range(1024, 60001):   # kW/kS 两档的 m 下界都 >= 1024
        if grid_of(n_, m_, k_, 2, f16_)[0] == tg:
            hit_m = m_
            break
    if hit_m is None:
        raise SystemExit('ladder target Gs=%d (n=%d k=%d f16=%d) 找不到 m' % (tg, n_, k_, f16_))
    PLAN.append((nm_, n_, hit_m, 2, k_, 0.126, f16_, 0, 0, 0, 1))

CASES = []
for (nm, n, m, d, k, r, f16, ign, same, hot, want) in PLAN:
    gs, cp = grid_of(n, m, k, d, f16)
    hit = 1 if (gate_of(n, m, k, d, f16) and gs != 0) else 0
    if want and not hit:
        raise SystemExit('PRE-REG 冲突：%s 期望真进 CSR，但模型判进不去（gate=%d Gs=%d）'
                         % (nm, 1 if gate_of(n, m, k, d, f16) else 0, gs))
    if (not want) and hit:
        raise SystemExit('PRE-REG 冲突：%s 期望回退，但模型判进得去（Gs=%d）' % (nm, gs))
    if not hit:
        gs, cp = 0, 0            # 回退例：两个探针都必须是 0
    pt = part_of(m, k) if hit else 0
    CASES.append((nm, n, m, d, k, r, f16, ign, same, hot, hit, gs, cp, pt))

NH = sum(1 for c in CASES if c[10])
NF = len(CASES) - NH

# ---- 替换 CASES ----
i0 = src.index('CASES = [')
i1 = src.index(NL + ']' + NL, i0)
body = ['CASES = [']
body.append('    # [v2108] 期望值由 run_v2108_gate.py 在**运行前**算好并冻结成字面量（预登记）：')
body.append('    #   name, n, m, d, k, r, f16, ign, same, hot, hit, want_Gs, want_Cp, want_part(40 核最大值)')
for c in CASES:
    body.append("    ('%s', %d, %d, %d, %d, %.4f, %d, %d, %d, %d, %d, %d, %d, %d)," % c)
src = src[:i0] + NL.join(body) + src[i1:]

# ---- 基本锚点 ----
rep("PKG = 'v2104-combo-c3c6-csr'", "PKG = 'v2108-c6-csr-unlock'")
rep("OUTD = r'D:\\cann_gcc_2026_mfg\\build\\v2104_gate\\_out'", "OUTD = r'%s'" % OUTD)
rep('v2104_child.json', 'v2108_child.json')

# ---- 探针槽扩到 16..23 ----
rep('static thread_local long long g_pb[16] = {0};',
    NL.join(['static thread_local long long g_pb[16] = {0};',
             'static thread_local long long g_pb2[8] = {0};']))
rep('    if (id < 0 || id >= 16) { return; }',
    NL.join(['    if (id < 0) { return; }',
             '    if (id >= 16) { if (id < 24) { g_pb2[id - 16] += v; } return; }']))
rep('std::vector<long long> pbv(40 * 16, 0),',
    'std::vector<long long> pbv(40 * 16, 0), pbv2(40 * 8, 0),')
rep('                for (int i = 0; i < 16; ++i) { pbv[t * 16 + i] = g_pb[i]; }',
    NL.join(['                for (int i = 0; i < 16; ++i) { pbv[t * 16 + i] = g_pb[i]; }',
             '                for (int i = 0; i < 8; ++i) { pbv2[t * 8 + i] = g_pb2[i]; }']))
rep('        long long pb[16] = {0},',
    '        long long pb[16] = {0}, pb2[8] = {0},')
rep(NL.join(['            for (int i = 0; i < 24; ++i) {',
             '                pbu[i] += pbu_v[t * 24 + i];']),
    NL.join(['            for (int i = 0; i < 8; ++i) { pb2[i] += pbv2[t * 8 + i]; }',
             '            for (int i = 0; i < 24; ++i) {',
             '                pbu[i] += pbu_v[t * 24 + i];']))
rep('        std::printf(" | batch_qbn:");',
    NL.join(['        std::printf(" | v2108 aln_n=%lld aln_rem=%lld", pb2[4], pb2[5]);',
             '        std::printf(" | batch_qbn:");']))

# ---- python 侧：解析 aln ----
rep('        mus = re.search(' + "r'used_spOK",
    NL.join(["        mal = re.search(r'aln_n=(\\d+) aln_rem=(\\d+)', note[1])",
             '        if mal is not None:',
             '            ALN[name] = (int(mal.group(1)), int(mal.group(2)))',
             "        mus = re.search(" + "r'used_spOK"]))
rep('    PREFIX = {}; PART = {}; GS = {}; CP = {}',
    '    PREFIX = {}; PART = {}; GS = {}; CP = {}; ALN = {}')

rep('    for (name, n, m, d, k, r, f16, ign, same, hot, hit, _wgs, _wcp) in CASES:',
    '    for (name, n, m, d, k, r, f16, ign, same, hot, hit, _wgs, _wcp, _wpt) in CASES:')

# ---- 替换结算块（从 [v2102] c3 账 到 return）----
j0 = src.index("    print('  ================ [v2102]")
j1 = src.index('    return 0 if bad == 0 else 1', j0)
LEDGER = NL.join([
    '    print()',
    "    print('  ================ [v2108] c6 解锁逐用例账（B 列 = %s）================' % PKG)",
    '    _nh = _nmiss = _bad2 = 0',
    '    _rows = {}',
    '    _gsh = {}',
    '    _aln_n = _aln_bad = 0',
    '    for _c in CASES:',
    '        _nm, _n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht, _wgs, _wcp, _wpt = _c',
    '        _st = CSTAT.get(_nm, (-1, -1, False, -1, -1, -1, -1))',
    '        _ok, _nq, _eq, _pfx, _pt, _gs, _cp = _st',
    '        _want = 40 if _ht else 0',
    '        _gsx = (_gs // 40) if _ht else 0',
    '        _cpx = (_cp // 40) if _ht else 0',
    '        _al = ALN.get(_nm, (0, 0))',
    '        _cond = [_eq, (_ok == _want), (_nq == _m)]',
    '        if _ht:',
    "            _cond.append(_pfx in (40, 80))",
    '            _cond.append(_pt == _wpt)',
    '            _cond.append((_gsx == _wgs) and (_cpx == _wcp))',
    '            _nh += 1',
    '            _gsh[_wgs] = _gsh.get(_wgs, 0) + 1',
    '            _aln_n += _al[0]',
    '            _aln_bad += _al[1]',
    '            _cond.append((_al[0] > 0) and (_al[1] == 0))',
    '        else:',
    '            _cond.append(_pfx == 0)',
    '            _cond.append(_pt == 0)',
    '            _cond.append((_gs == 0) and (_cp == 0))',
    '            _cond.append(_al[0] == 0)',
    '            _nmiss += 1',
    '        _good = all(_cond)',
    '        if not _good:',
    '            _bad2 += 1',
    '        _rows[_nm] = [_n, _m, _d, _k, _r, _f16, _ig, _sm, _ho, _ht, _ok, _nq, _eq, _pfx, _pt,',
    '                      _gsx, _cpx, _wgs, _wcp, _wpt, _al[0], _al[1]]',
    "        print('  %s %-18s n=%-6d m=%-6d k=%-3d r=%-6.3g f16=%d ok=%2d/40 pfx=%2d part=%-4d(预%-4d)'",
    "              ' Gs/Cp=%2d/%-4d(预%2d/%-4d) aln=%d/bad=%d A==B:%s'",
    "              % ('PASS' if _good else 'FAIL', _nm, _n, _m, _k, _r, _f16, _ok, _pfx, _pt, _wpt,",
    '                 _gsx, _cpx, _wgs, _wcp, _al[0], _al[1], str(_eq)))',
    "    print('  小计：预登记进 CSR %d 例 / 一致回退 %d 例；32 B 对齐自检共 %d 次，非对齐 %d 次'",
    '          % (_nh, _nmiss, _aln_n, _aln_bad))',
    "    print('  Gs 档位分布：' + '  '.join('Gs=%d:%d 例' % (g, c) for (g, c) in sorted(_gsh.items(), reverse=True)))",
    '    bad += _bad2',
    '    if _nh != %d:' % NH,
    '        bad += 1',
    "        print('  FAIL：真进 CSR 的用例数 %d != 预登记 %d' % (_nh, " + str(NH) + '))',
    '    if _nmiss != %d:' % NF,
    '        bad += 1',
    "        print('  FAIL：一致回退的用例数 %d != 预登记 %d' % (_nmiss, " + str(NF) + '))',
    '    if _aln_bad != 0:',
    '        bad += 1',
    "        print('  FAIL：32 B 对齐自检报 %d 次非对齐访问' % _aln_bad)",
    '    if _aln_n <= 0:',
    '        bad += 1',
    "        print('  FAIL：32 B 对齐自检一次都没跑（探针没编进去？）')",
    '    for _need in (32, 24, 16, 12, 8):',
    '        if _need not in _gsh:',
    '            bad += 1',
    "            print('  FAIL：Gs=%d 档没有用例覆盖' % _need)",
    '    if bad == 0:',
    "        print('  RESULT: PASS   (%d 例：40 线程真同步 A/B 逐字节相同 + 命中/回退全对'",
    "              ' + Gs/Cp/part 全对 + 32 B 对齐 0 次违例)' % len(CASES))",
    '    else:',
    "        print('  RESULT: FAIL   (%d 处不通过)' % bad)",
    "    with open(os.path.join(OUTD, 'v2108_child.json'), 'w') as _f:",
    '        json.dump(_rows, _f, ensure_ascii=False, indent=1)',
]) + NL
src = src[:j0] + LEDGER + src[j1:]

with io.open(GEN, 'w', encoding='utf-8', newline=NL) as f:
    f.write(src)
print('generated %s  (%d B)  cases=%d (hit %d / fallback %d)' % (GEN, len(src), len(CASES), NH, NF))
if '--gen' in sys.argv:
    for c in CASES:
        print('    %-20s n=%-6d m=%-7d d=%d k=%-3d r=%-6.3f f16=%d ign=%d same=%d hot=%d | hit=%d Gs=%-2d Cp=%-4d part=%d' % c)
    sys.exit(0)
rc = subprocess.call([sys.executable, '-X', 'utf8', '-B', GEN]
                     + [a for a in sys.argv[1:] if a != '--gen'])
sys.exit(rc)
