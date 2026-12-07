# -*- coding: utf-8 -*-
"""probe_ub.py —— 给 c6 的**臂归属 + 每核向量指令条数**装一把尺子（只读 + 只计数）。

回答两问：
  ① c6 到底进哪条臂（UbDirect / Tile4Scan / GridScan）—— 臂入口计数 + 逐核位掩码；
  ② 该臂的**每核向量指令条数** V —— 两把尺子：`g_n_vec`（API 调用次数）
     与 `g_n_lane`（每条 op 实际铺的 lane 数 = repeat 口径）。
     `cycle/条 = t_µs × f_GHz × 1000 ÷ V`。

三处必须改的本地口径（否则读数被**夹具假象**污染）：
  (a) 驱动 `bn==40` 的 CSR 捷径拆掉 → 逐核顺序 `RadiusRunRange`（`Process` 在 `USE_CSR=0`
      时的真实路由），并逐核快照计数器（40 线程并发 + 非原子计数 = 数字无效）；
  (b) `drv.cpp` 的 `x`/`y` 来自 `std::vector<uint8_t>`（**只保证 16 B 对齐**），而
      `RadiusUbDirect` 门 `(a.x & 31) != 0`、`RadiusTile4Scan` 门 `(a.y & 31) != 0`
      ⇒ 臂归属会变成"分配地址抽奖"。这里拷进 64 B 对齐静态缓冲（真机 GM 张量恒对齐）；
  (c) shim 的 `g_n_vec` 等计数器已是原子（顺序跑数值不变，口径与 CSR 档一致）。

用法：python -X utf8 -B build/c6ub/probe_ub.py [<包名>]
"""
import io
import os
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))

import run_suite as RS      # noqa: E402
import laneprobe as LP      # noqa: E402

ab = RS.ab
OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
RS.OUTD = OUTD

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2571-yub'
BN = 40

# ---------------- 臂锚点（逐条 assert 唯一） ----------------
QC = '    const int64_t slots=a.m*a.k;'
UB = '    if constexpr (DD != 2 || FP16) { return false; } else {'
T4 = '        const int64_t NB = (int64_t)GrdChunk<DD>::NB;   // 2048'
GS = '    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);'
VG = '    const float   r2s = a.r2 * 1.01f + 1e-30f;'
NAMES = ('qc', 'ub', 't4', 'gs', 'vg')

DECL = LP.DECL4 + (
    '// [c6ub] 臂入口计数 / Σ请求 nq / Σ实际 nq / 逐核位掩码 / 逐核快照\n'
    'static long long g_arm_cnt[8] = {0,0,0,0,0,0,0,0};\n'
    'static long long g_arm_nq[8]  = {0,0,0,0,0,0,0,0};\n'
    'static long long g_bid_arm[64], g_bid_vec[64], g_bid_lane[64], g_bid_scal[64];\n'
    'static long long g_bid_getgm[64], g_bid_dcc[64], g_bid_bar[64], g_bid_nq[64];\n'
    'static long long g_bid_pq[64], g_bid_pnq = 0;\n'
    'static long long g_bid_live = 0, g_bid_cur = -1;\n'
    'static long long g_al[4] = {0,0,0,0};\n'
)

DUMP = LP.DUMP4 + (
    '\nnamespace { struct C6UbDump { ~C6UbDump() {\n'
    '    fprintf(stderr, "ALIGN x=%lld y=%lld o0=%lld o1=%lld\\n",\n'
    '        g_al[0], g_al[1], g_al[2], g_al[3]);\n'
    '    fprintf(stderr, "ARMQC qc=%lld ub=%lld t4=%lld gs=%lld vg=%lld\\n",\n'
    '        g_arm_cnt[0], g_arm_cnt[1], g_arm_cnt[2], g_arm_cnt[3], g_arm_cnt[4]);\n'
    '    fprintf(stderr, "ARMNQ qc=%lld ub=%lld t4=%lld gs=%lld vg=%lld\\n",\n'
    '        g_arm_nq[0], g_arm_nq[1], g_arm_nq[2], g_arm_nq[3], g_arm_nq[4]);\n'
    '    fprintf(stderr, "PNQ %lld\\n", g_bid_pnq);\n'
    '    for (int i = 0; i < 64; ++i) {\n'
    '        if (g_bid_nq[i] == 0) { continue; }\n'
    '        fprintf(stderr, "BID %d arm=%lld nq=%lld pq=%lld vec=%lld lane=%lld '
    'scal=%lld getgm=%lld dcc=%lld bar=%lld\\n", i,\n'
    '            g_bid_arm[i], g_bid_nq[i], g_bid_pq[i], g_bid_vec[i], g_bid_lane[i],\n'
    '            g_bid_scal[i], g_bid_getgm[i], g_bid_dcc[i], g_bid_bar[i]);\n'
    '    }\n'
    '} } g_c6ub_dump; }\n'
)


def _arm_body(idx):
    return ('    __atomic_fetch_add(&g_arm_cnt[%d], 1, __ATOMIC_RELAXED);\n'
            '    __atomic_fetch_add(&g_arm_nq[%d], (long long)(qs1 - qs0), '
            '__ATOMIC_RELAXED);\n'
            '    g_bid_live |= (1LL << %d);' % (idx, idx, idx))


def patch_core():
    src = io.open(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'),
                  encoding='utf-8').read()
    inj = []
    for idx, (name, anchor) in enumerate(zip(NAMES, (QC, UB, T4, GS, VG))):
        assert src.count(anchor) == 1, 'arm %s anchor count=%d' % (name, src.count(anchor))
        inj.append((anchor, anchor + '\n' + _arm_body(idx)))
    ubq = ('    if (q1 <= q0) { return true; }\n'
           '    const int64_t nq = q1 - q0;')
    assert src.count(ubq) == 1, 'ub nq anchor count=%d' % src.count(ubq)
    inj.append((ubq, ubq + '\n    __atomic_fetch_add(&g_bid_pnq, (long long)nq,'
                             ' __ATOMIC_RELAXED);'))
    RS.INJ = list(RS.INJ) + inj
    RS.DECL = DECL


XY_OLD = ('    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n'
          '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());')
XY_NEW = ('    static std::vector<uint8_t> _xal, _yal;   // [c6ub] x/y 64 B 对齐（真机 GM 恒对齐）\n'
          '    _xal.assign(c.xbuf.size() + 64u, 0u); _yal.assign(c.ybuf.size() + 64u, 0u);\n'
          '    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(\n'
          '        (reinterpret_cast<uintptr_t>(_xal.data()) + 63u) & ~(uintptr_t)63u);\n'
          '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(\n'
          '        (reinterpret_cast<uintptr_t>(_yal.data()) + 63u) & ~(uintptr_t)63u);\n'
          '    for (size_t _xi = 0; _xi < c.xbuf.size(); ++_xi) { xp[_xi] = c.xbuf[_xi]; }\n'
          '    for (size_t _yi = 0; _yi < c.ybuf.size(); ++_yi) { yp[_yi] = c.ybuf[_yi]; }')

SEQ_OLD = ('        for (int64_t bid = 0; bid < bn; ++bid) { '
           'RadiusRunRange<DD, FP16>(av[(size_t)bid]); }')
SEQ_NEW = ('        for (int64_t bid = 0; bid < bn; ++bid) {\n'
           '            if (bid >= 64) { break; }\n'
           '            const long long _v0 = g_n_vec,  _l0 = g_n_lane;\n'
           '            const long long _s0 = g_n_get + g_n_set;\n'
           '            const long long _g0 = g_n_get_gm;\n'
           '            const long long _d0 = g_n_dcc;\n'
           '            const long long _k0 = g_n_bar;\n'
           '            g_bid_cur = bid; g_bid_live = 0; g_bid_pnq = 0;\n'
           '            RadiusRunRange<DD, FP16>(av[(size_t)bid]);\n'
           '            g_bid_arm[(size_t)bid]   = g_bid_live;\n'
           '            g_bid_pq[(size_t)bid]    = g_bid_pnq;\n'
           '            g_bid_vec[(size_t)bid]   = g_n_vec - _v0;\n'
           '            g_bid_lane[(size_t)bid]  = g_n_lane - _l0;\n'
           '            g_bid_scal[(size_t)bid]  = (g_n_get + g_n_set) - _s0;\n'
           '            g_bid_getgm[(size_t)bid] = g_n_get_gm - _g0;\n'
           '            g_bid_dcc[(size_t)bid]   = g_n_dcc - _d0;\n'
           '            g_bid_bar[(size_t)bid]   = g_n_bar - _k0;\n'
           '            g_bid_nq[(size_t)bid]    = av[(size_t)bid].q1 - av[(size_t)bid].q0;\n'
           '        }\n'
           '        g_bid_cur = -1;\n'
           '        if (bn > 0) {\n'
           '            g_al[0] = (long long)((uintptr_t)av[0].x & 127u);\n'
           '            g_al[1] = (long long)((uintptr_t)av[0].y & 127u);\n'
           '            g_al[2] = (long long)((uintptr_t)av[0].o0 & 127u);\n'
           '            g_al[3] = (long long)((uintptr_t)av[0].o1 & 127u);\n'
           '        }')


def patch_driver():
    items = list(RS.DRVFIX)
    # (b) x/y 对齐：插在最前面（独立一行块，唯一）
    items.insert(0, (XY_OLD, XY_NEW))
    # (a) 关掉 CSR 捷径 + 顺序逐核快照
    hit = {'csr': 0, 'seq': 0}
    out = []
    for anchor, repl in items:
        if 'if (bn == 40 && !av[0].seg) {' in repl:
            repl = repl.replace('if (bn == 40 && !av[0].seg) {', 'if (false) {   // [c6ub]')
            hit['csr'] += 1
        if SEQ_OLD in repl:
            repl = repl.replace(SEQ_OLD, SEQ_NEW)
            hit['seq'] += 1
        out.append((anchor, repl))
    assert hit['csr'] == 1 and hit['seq'] == 1, hit
    RS.DRVFIX = out


def build_exe(sb, st):
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX anchor count=%d: %s' % (drv.count(old), old[:60])
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel',
                                            'radius.cpp'))
    for old, new in RS.INJ:
        assert core.count(old) == 1, 'INJ anchor count=%d: %s' % (core.count(old), old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c6ub/probe_ub.py)  pkg=%s' % PKG,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb, st,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv, DUMP,
    ]
    tu = os.path.join(OUTD, '_tu_c6ub_%s.cpp' % PKG)
    exe = os.path.join(OUTD, '_c6ub_%s.exe' % PKG)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print((r.stdout or '') + (r.stderr or '')[-6000:])
        raise SystemExit('compile failed')
    return exe


CASES = [
    ('n1960-k17-r6',  1960, 15232, 2, 17, 6.0),
    ('n1960-k17-r2',  1960, 15232, 2, 17, 2.0),
    ('n1960-k17-r12', 1960, 15232, 2, 17, 12.0),
    ('n1960-k31-r6',  1960, 15232, 2, 31, 6.0),
    ('n1960-k32-r6',  1960, 15232, 2, 32, 6.0),
    ('n1960-k8-r6',   1960, 15232, 2, 8, 6.0),
    ('n754-k17-r6',    754, 15232, 2, 17, 6.0),
    ('n754-k32-r6',    754, 15232, 2, 32, 6.0),
    ('n300-k17-r6',    300, 15232, 2, 17, 6.0),
    ('n8000-k17-r6',  8000, 15232, 2, 17, 6.0),
    ('n8000-k32-r6',  8000, 15232, 2, 32, 6.0),
]

T_US = {'v2571-yub': 188.368, 'v2568-c6inet': 185.391}
FREQS = (1.6, 1.8)


def main():
    sb, st = LP.patch_shim()
    for nm in ('g_n_vec', 'g_n_get', 'g_n_set', 'g_n_get_gm', 'g_n_dcc', 'g_n_bar',
               'g_n_gath', 'g_n_sf', 'g_n_wait'):
        pat = '++%s;' % nm
        sb = sb.replace(pat, '{ __atomic_fetch_add(&%s, 1LL, __ATOMIC_RELAXED); }' % nm)
        st = st.replace(pat, '{ __atomic_fetch_add(&%s, 1LL, __ATOMIC_RELAXED); }' % nm)
    patch_core()
    patch_driver()
    exe = build_exe(sb, st)
    print('=' * 118)
    print('[c6ub] pkg=%s  bn=%d  臂掩码位 1=qc 2=ub 4=t4 8=gs 16=vg   t=%.3f µs（判题 c6 实测）'
          % (PKG, BN, T_US.get(PKG, float('nan'))))
    hdr = ('%-15s %-5s %-3s %-4s %-6s %-9s %-10s %-10s %-9s' %
           ('case', 'n', 'k', 'res', 'arm', 'V/核', 'lane/核', 'lane/V', 'cyc/条@1.6'))
    print(hdr)
    res = []
    for name, n, m, d, k, r in CASES:
        case = ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)
        c = case[1]
        out = os.path.join(OUTD, '%s_%s_b%d_c6ub.txt' % (PKG, name, BN))
        raw, err = ab.run(exe, c, out, BN)
        if raw is None:
            print('%-15s %-5d %-3d CRASH %s' % (name, n, k, (err or '')[-150:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        txt = err or ''
        g = {}
        for ln in txt.split('\n'):
            for pre in ('LANE ', 'ALIGN ', 'ARMQC ', 'ARMNQ '):
                if ln.startswith(pre):
                    toks = ln[len(pre):].split()
                    if pre == 'LANE ':
                        for t in toks:
                            kv = t.split('=')
                            if len(kv) == 2:
                                g[kv[0]] = int(kv[1])
                    else:
                        g[pre.strip()] = ln[len(pre):].strip()
        bids = []
        for ln in txt.split('\n'):
            if not ln.startswith('BID '):
                continue
            kv = dict(t.split('=', 1) for t in ln.split()[2:] if '=' in t)
            bids.append({k2: int(v2) for k2, v2 in kv.items()})
        nb = len(bids)
        vec = sum(b['vec'] for b in bids)
        lane = sum(b['lane'] for b in bids)
        nqs = sum(b['nq'] for b in bids)
        pqs = sum(b['pq'] for b in bids)
        arm_mask = 0
        for b in bids:
            arm_mask |= b['arm']
        vpc = vec / float(nb) if nb else 0.0
        lpc = lane / float(nb) if nb else 0.0
        cyc = T_US.get(PKG, 0.0) * FREQS[0] * 1000.0 / vpc if vpc else 0.0
        res.append((name, n, k, vec, lane, nb, nqs, pqs, vpc, lpc, cyc, ok))
        print('%-15s %-5d %-3d %-4s %-6d %-9.1f %-10.0f %-10.2f %-9.1f' %
              (name, n, k, ('OK' if ok else 'FAIL'), arm_mask, vpc, lpc,
               (lpc / vpc if vpc else 0.0), cyc))
    print('-' * 118)
    print('ALIGN/ARMQC/ARMNQ/PNQ 原文：')
    print(txt[:0] + '\n'.join(l for l in (err or '').split('\n')
                              if l.startswith(('ALIGN', 'ARMQC', 'ARMNQ', 'PNQ'))))
    print('-' * 118)
    print('两把尺子 × 两个频率：')
    for (name, n, k, vec, lane, nb, nqs, pqs, vpc, lpc, cyc, ok) in res:
        line = '%-15s vec=%6d/核 lane=%7.0f/核  Σnq=%d Σpq=%d' % (name, vec, lpc, nqs, pqs)
        for f in FREQS:
            line += '  %.1f cyc/条@%.1fGHz(%.1f cyc/repeat)' % (
                T_US[PKG] * f * 1000.0 / vpc, f,
                T_US[PKG] * f * 1000.0 / (vpc * (lpc / vpc) / 64.0))
        print(line)


if __name__ == '__main__':
    main()
