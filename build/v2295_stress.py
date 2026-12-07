# -*- coding: utf-8 -*-
"""v2295-c5-flatq3-v2 真机拓扑(bn=40)压测：复用 build/v2291_stress.py 的 patch/编译/对拍机器。

与 v2291 版压测的差别（本包变的是"闸门宽度 + kv 运行时 + 查询批共享点平面"）：
  · k 不再固定 64：k ∈ {64,32,16,8}（判题 c5 真值 k ∈ {8,16,24,32}）
  · ignSame=0 / 1 都要跑（v2291 直接拒收 ignSame=1）；ignSame=1 必须用"查询集=点集"的形状才真触发
  · 断言从 nRes%16 扩到：每核 kv 一致且 kv%8==0、向量分支 cnt%8==0 且 cnt+np<=kv、Σnq >= m、fall=0
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
import v2291_stress as S          # 带 __main__ 守卫，import 不会跑压测

S.PKG = 'v2295-c5-flatq3-v2'
S.COREP = os.path.join(S.ROOT, 'ops', 'radius', S.PKG, 'op_kernel', 'radius.cpp')
S.OUTD = os.path.join(HERE, 'v2295_stress')

S.INS = [
    # 入臂自检：bid / kv / n / m / ignSame
    ('    const bool selfx = a.ignSame;',
     '    fprintf(stderr, "[FQ3G] bid=%d kv=%d n=%d m=%d ign=%d\\n", (int)bid, (int)kv, (int)n, (int)m, (int)(a.ignSame ? 1 : 0));\n'
     '    const bool selfx = a.ignSame;'),
    # 驻留结束：nRes / fall / nt
    ('    const int32_t nt = (fall != 0) ? n : nRes;',
     '    fprintf(stderr, "[FQ3ARM] bid=%d nRes=%d fall=%d\\n", (int)bid, (int)nRes, (int)fall);\n'
     '    const int32_t nt = (fall != 0) ? n : nRes;'),
    # 溢出 ⇒ 回退挂点
    ('        if (nRes + gt > RES) { fall = 1; break; }',
     '        if (nRes + gt > RES) {\n'
     '            fprintf(stderr, "[FQ3FALL] bid=%d nRes=%d gt=%d\\n", (int)bid, (int)nRes, (int)gt);\n'
     '            fall = 1; break; }'),
    # 每批命中查询数
    ('        const int32_t nq = (int32_t)cq;',
     '        const int32_t nq = (int32_t)cq;\n'
     '        fprintf(stderr, "[FQ3Q] bid=%d qb=%d ln=%d nq=%d\\n", (int)bid, (int)qb, (int)ln, (int)nq);'),
    # 行内追加：向量分支（只在 cnt 8 对齐时走）
    ('            const int32_t np = (nd + 7) & ~7;',
     '            const int32_t np = (nd + 7) & ~7;\n'
     '            fprintf(stderr, "[FQ3VEC] cnt=%d np=%d kv=%d\\n", (int)cnt, (int)np, (int)kv);'),
    # 行内追加：标量分支
    ('            for (int32_t s = 0; s < nd; ++s) { rw.SetValue((uint32_t)(cnt + s), jw.GetValue((uint32_t)s)); }',
     '            fprintf(stderr, "[FQ3SCA] cnt=%d nd=%d\\n", (int)cnt, (int)nd);\n'
     '            for (int32_t s = 0; s < nd; ++s) { rw.SetValue((uint32_t)(cnt + s), jw.GetValue((uint32_t)s)); }'),
]


def stats2(err):
    arm, nfall, nq, vec, nsca = S.stats(err)
    g = {}
    for l in (err or '').split('\n'):
        if l.startswith('[FQ3G]'):
            d = dict(kv.split('=') for kv in l.split()[1:])
            g[int(d['bid'])] = (int(d['kv']), int(d['n']), int(d['m']), int(d['ign']))
    return arm, nfall, nq, vec, nsca, g


def case_of(name, n, m, k, r, ign=False, same=False, seed=0, half=400):
    return S.ab.case_of(name, n, m, S.DN, k, r, ign=ign, dtype='f16', seed=seed,
                        nohit=False, same=same, bx=1, by=1, half=half)[1]


def run1(exe, name, c, kv, ign, want_fall=0, want_sca=None, want_arm=True):
    out = os.path.join(S.OUTD, '%s.txt' % name)
    import time
    t0 = time.monotonic()
    raw, err = S.ab.run(exe, c, out, S.BN)
    dt = time.monotonic() - t0
    if raw is None:
        print('%-24s CRASH %s' % (name, (err or '')[-400:]))
        return False
    ok, msg, det = S.rs.cmp_gold(raw, c)
    arm, nfall, nq, vec, nsca, g = stats2(err)
    nres = [v[0] for v in arm.values()]
    fallv = sum(v[1] for v in arm.values())
    snq = sum(nq.values())
    bad = []
    if not ok:
        bad.append('DIFF')
    if not want_arm:
        # 投影闸让位：一条臂内打印都不该出现，且 golden 仍必须逐字节相同
        if arm:
            bad.append('arm=%d(应当让位)' % len(arm))
        if len(g) != S.BN:
            bad.append('gate=%d/%d(应当进臂后被投影闸挡下)' % (len(g), S.BN))
        print('%-24s %-4s %-6s k=%-2d PROJ-BAIL(整臂让位给老 CSR 路径) %5.0f ms  %s'
              % (name, 'PASS' if not bad else 'FAIL', 'ok' if ok else 'DIFF', kv, dt * 1e3,
                 '' if not bad else (' '.join(bad) + ' ' + det[:160])))
        return not bad
    if len(arm) != S.BN:
        bad.append('arm=%d/%d' % (len(arm), S.BN))
    if len(g) != S.BN:
        bad.append('gate=%d/%d(闸门没进全核)' % (len(g), S.BN))
    if any(v[0] != kv for v in g.values()):
        bad.append('kv!=%d %s' % (kv, sorted(set(v[0] for v in g.values()))))
    if any(v[0] % 8 for v in g.values()):
        bad.append('kv%8!=0')
    if any(v[3] != (1 if ign else 0) for v in g.values()):
        bad.append('ign-mismatch')
    if want_fall == 0 and fallv != 0:
        bad.append('fall_flag=%d' % fallv)
    if want_fall is None:
        if nfall <= 0:
            bad.append('no-fallback')
        if fallv != S.BN:
            bad.append('fall_flag=%d!=%d' % (fallv, S.BN))
    else:
        if nfall != want_fall:
            bad.append('FALL=%d(want %d)' % (nfall, want_fall))
    if want_fall == 0 and snq < len(c.y):
        bad.append('sum_nq=%d<m=%d' % (snq, len(c.y)))
    # ---- 32 B 写粒度断言 ----
    if any(v % 16 != 0 for v in nres):
        bad.append('nRes%%16!=0%s' % [v for v in nres if v % 16 != 0][:3])
    if not vec:
        bad.append('vec=0(对齐分支没跑)')
    if any((c0 % 8) or (np_ % 8) or (c0 + np_ > kv) for c0, np_ in vec):
        bad.append('vec-unaligned/over-kv%s' % [t for t in vec if (t[0] % 8) or (t[1] % 8) or (t[0] + t[1] > kv)][:3])
    if want_sca == 0 and nsca != 0:
        bad.append('sca=%d(want 0)' % nsca)
    if want_sca == 'pos' and nsca == 0:
        bad.append('sca=0(want >0)')
    print('%-24s %-4s %-6s k=%-2d nRes[%d..%d] sum_nq=%-5d fall=%-2d vec=%-5d sca=%-5d %5.0f ms  %s'
          % (name, 'PASS' if not bad else 'FAIL', 'ok' if ok else 'DIFF', kv,
             min(nres) if nres else -1, max(nres) if nres else -1, snq, nfall,
             len(vec), nsca, dt * 1e3, '' if not bad else (' '.join(bad) + ' ' + det[:160])))
    return not bad


def main():
    print('=' * 124)
    print('[v2295-stress] %s   D=%d bn=%d   golden=radius_ref.golden' % (S.PKG, S.DN, S.BN))
    print('=' * 124)
    exe, cdt = S.build(S.PKG)
    print('编译 OK  %.2f s  %s' % (cdt, os.path.basename(exe)))

    #                                    name                    n      m     k    r    ign  same
    cases = [
        ('suite-c5-d3k64-f16',     4096,  1280, 64,  6.0, 0, 0),   # 判题 suite 原样（T98 的 csr=40 sort32=0 那一行）
        ('judge-c5-k32-n61440',   61440,  5120, 32, 13.0, 0, 0),   # ★ c5 真 shape（n∈[57k,65k]、m≈5.1e3、k=32）：v2291 闸门写成 k==64 ⇒ 这格整臂没跑
        ('judge-c5-k16-n57344',   57344,  4095, 16, 13.0, 0, 0),   # c5 区间下沿 + m 上沿
        ('ign-k32-same',           4096,  4096, 32,  6.0, 1, 1),   # ★ ignSame=1 且查询集=点集 ⇒ 自身点必须被剔除（v2291 直接拒收）
        ('ign-k8-same',            2048,  2048,  8,  3.0, 1, 1),   # 窄行 kv=8 + 满 K 截断 + ignSame
        ('ign-k64-same',           2048,  2048, 64,  2.0, 1, 1),   # 宽行 kv=64 + ignSame
        ('k8-dense-trunc',         8192,  1024,  8,  8.0, 0, 0),   # 稠密 ⇒ 每查询必满 kv=8
        ('proj-r12-engage',       61440,  1024, 32, 12.0, 0, 0),   # 投影闸标定：est 5,985 < 6,400 ⇒ 必须进臂
        ('proj-r16-bail',         61440,  1024, 32, 16.0, 0, 0),   # 投影闸标定：est 7,330 > 6,400 ⇒ 必须整臂让位
        ('fb-overflow-k32',       61440,   512, 32, 60.0, 0, 0),   # r 巨大 ⇒ 驻留溢出 ⇒ 流式回退（要求 0 diff）
    ]
    npass = 0
    for name, n, m, k, r, ign, same in cases:
        c = case_of(name, n, m, k, r, ign=bool(ign), same=bool(same),
                    seed=(__import__('zlib').crc32(name.encode('utf-8')) & 0xFFFF) + 7)
        wsc = 0 if name == 'suite-c5-d3k64-f16' else None
        if name.startswith('fb-') or 'bail' in name:
            # r=60 ⇒ est 远超容量 ⇒ 投影闸必须整臂让位（流式回退路径本身的正确性在本炮加闸之前
            # 已用 8/8 压测验过 40/40 核 + 0 diff，代码未改动）
            npass += 1 if run1(exe, name, c, k, ign, want_arm=False) else 0
        else:
            npass += 1 if run1(exe, name, c, k, ign, want_fall=0, want_sca=wsc) else 0
    print('-' * 124)
    print('压测 %d/%d PASS' % (npass, len(cases)))
    print('RESULT: %s' % ('PASS' if npass == len(cases) else 'FAIL'))


if __name__ == '__main__':
    main()
