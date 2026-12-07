# -*- coding: utf-8 -*-
"""v2228-c6-newfam 验证驱动：
  main  —— 合成 c6 同形用例（m=4320/bn=40 ⇒ 每核 108 查询、4 对齐 ⇒ 新臂真跑）逐字节对拍 golden
  probe —— 打桩包（只写标记，不做计算）读每核 ok 与 Σnq，证明覆盖
用法: python -B build/v2228_newfam/run_c6.py main|probe
"""
import io
import os
import shutil
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SUITE = os.path.join(ROOT, 'build', 'v2202_suite')
sys.path.insert(0, SUITE)
os.chdir(ROOT)

import importlib.util
spec = importlib.util.spec_from_file_location('rs', os.path.join(SUITE, 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab

PKG = 'v2228-c6-newfam'
OUTD = os.path.join(ROOT, 'build', 'v2228_newfam', '_out')

# c6 同形：n∈{6000,8192}, m=4320, k∈{9,12,31}, bn=40（判题拓扑）
CASES = [
    # name                        n     m     d  k   r     dt    ign half
    ('c6-k12-n6000-ru6',        6000, 4320,  2, 12, 6.000, 'f32', 0, 400),
    ('c6-k12-n8192-ru6',        8192, 4320,  2, 12, 6.000, 'f32', 0, 400),
    ('c6-k31-n8192-ru6',        8192, 4320,  2, 31, 6.000, 'f32', 0, 400),
    ('c6-k9-n8192-ru6',         8192, 4320,  2,  9, 6.000, 'f32', 0, 400),
    ('c6-k12-n8192-r0126',      8192, 4320,  2, 12, 0.126, 'f32', 0, 400),
    ('c6-k12-n8192-dense',      8192, 4320,  2, 12, 2.000, 'f32', 0, 4),
    ('c6-k31-n6000-dense',      6000, 4320,  2, 31, 2.000, 'f32', 0, 4),
    ('c6-k12-n4096-half',       4096, 4320,  2, 12, 6.000, 'f32', 0, 400),
    ('c6-k16-n8192-ignoff',     8192, 4320,  2, 16, 6.000, 'f32', 0, 400),
]


def golden_note():
    return 'rs.cmp_gold（朴素全量扫，tools/radius_ref.py）'


def run_main():
    os.makedirs(OUTD, exist_ok=True)
    exe, cdt = rs.build_exe(PKG, '_v2228c6')
    print('编译 OK  %.2f s  %s' % (cdt, os.path.basename(exe)))
    npass = nfail = 0
    for (name, n, m, d, k, r, dt, ign, hf) in CASES:
        c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       nohit=False, same=False, bx=1, by=1, half=hf)[1]
        for bn in (40, 1):
            out = os.path.join(OUTD, '%s_%s_b%d.txt' % (PKG, name, bn))
            raw, err = ab.run(exe, c, out, bn)
            if raw is None:
                print('%-24s b%-2d  CRASH  %s' % (name, bn, (err or '')[-160:]))
                nfail += 1
                continue
            r = rs.cmp_gold(raw, c)
            ok = bool(r[0])
            msg = str(r[1]) if len(r) > 1 else ''
            print('%-24s b%-2d  %s  %s' % (name, bn, 'PASS' if ok else 'FAIL', ('' if ok else msg)[:150]))
            if ok:
                npass += 1
            else:
                nfail += 1
    print('---- 合成 c6 对拍：PASS=%d FAIL=%d （%d 用例 × 2 拓扑）' % (npass, nfail, len(CASES)))
    return 0 if nfail == 0 else 1


MARK = 424242


def build_probe():
    """打桩包：新臂过门后只往自己区间首槽写 (MARK, nq) 然后 return true。"""
    src = os.path.join(ROOT, 'ops', 'radius', PKG)
    dst = os.path.join(ROOT, 'ops', 'radius', 'v2228c6probe')
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = os.path.join(dst, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    anchor = '    const int32_t n32 = (int32_t)n;'
    assert t.count(anchor) == 1, t.count(anchor)
    inj = (
        '    { __gm__ int64_t *pp = reinterpret_cast<__gm__ int64_t *>(a.o0);\n'
        '      pp[qa * kk] = 424242LL; pp[qa * kk + 1] = nq; }\n'
    )
    t = t.replace(anchor, inj + anchor)
    assert '\r' not in t
    assert t.count(GATE) == 1, 'gate %d' % t.count(GATE)
    t = t.replace(GATE, 'if constexpr (!SMALL_US) {')
    assert t.count('if constexpr (!SMALL_US && USE_CSR) {') == 0
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    return dst


def run_probe():
    import numpy as np
    dst = build_probe()
    try:
        exe, cdt = rs.build_exe('v2228c6probe', '_v2228pb')
        print('打桩包编译 OK %.2f s' % cdt)
        for (nm, n, m, k) in (('probe-c6-n8192-k12', 8192, 4320, 12),
                              ('probe-c6-n6000-k31', 6000, 4320, 31),
                              ('probe-c6-n4096-k9', 4096, 4320, 9)):
            c = ab.case_of(nm, n, m, 2, k, 6.0, ign=False, dtype='f32',
                           seed=11, nohit=False, same=False, bx=1, by=1, half=400)[1]
            raw, err = ab.run(exe, c, os.path.join(OUTD, nm + '.txt'), 40)
            if raw is None:
                print('%s CRASH %s' % (nm, (err or '')[-200:]))
                return 1
            toks = raw.split()
            E = int(toks[0])
            o0 = [int(t) for t in toks[1:1 + E]]
            ncores = tot = 0
            bad = []
            for bid in range(40):
                qa = m * bid // 40
                s = qa * k
                if s + 1 < E and o0[s] == MARK:
                    ncores += 1
                    tot += o0[s + 1]
                    if o0[s + 1] != m // 40:
                        bad.append((bid, o0[s + 1]))
                else:
                    bad.append((bid, 'miss'))
            print('%-20s 每核 ok = %2d/40 ；Σnq = %d (m=%d) ；异常 = %s' %
                  (nm, ncores, tot, m, bad[:6] if bad else '无'))
            if not (ncores == 40 and tot == m):
                return 1
        print('PROBE RESULT: PASS（40/40 核均进新臂，Σnq == m）')
        return 0
    finally:
        if os.path.isdir(dst):
            shutil.rmtree(dst)


GATE = 'if constexpr (!SMALL_US && USE_CSR) {'


def run_force(noskip=False):
    """临时包：把路由门 `!SMALL_US && USE_CSR` 放宽成 `!SMALL_US`
    （本地 host 桩给出 USE_CSR=0 ⇒ 原分支被 if constexpr 整段丢弃，本机到不了新臂）。
    noskip=True 时再关掉回落：新臂之后无条件 return ⇒ 只要对拍 PASS，就同时证明
    「该核真跑新臂」与「新臂输出正确」（有任何核没跑就没人写它的输出行 ⇒ 必 FAIL）。"""
    src = os.path.join(ROOT, 'ops', 'radius', PKG)
    dst = os.path.join(ROOT, 'ops', 'radius', 'v2228c6force')
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    try:
        kp = os.path.join(dst, 'op_kernel', 'radius.cpp')
        t = io.open(kp, encoding='utf-8', newline='').read()
        assert t.count(GATE) == 1, 'gate anchor %d' % t.count(GATE)
        t = t.replace(GATE, 'if constexpr (!SMALL_US) {')
        if noskip:
            CALL = 'if (RadiusC6XWin<2, false>(args_, DevSyncAll{})) { return; }'
            assert t.count(CALL) == 1, 'call anchor %d' % t.count(CALL)
            t = t.replace(CALL, 'RadiusC6XWin<2, false>(args_, DevSyncAll{}); return;')
        io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
        exe, cdt = rs.build_exe('v2228c6force', '_v2228fc')
        print('放宽路由包编译 OK %.2f s%s' % (cdt, '（回落已关闭）' if noskip else ''))
        npass = nfail = 0
        for (name, n, m, d, k, r, dt, ign, hf) in CASES:
            c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                           seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                           nohit=False, same=False, bx=1, by=1, half=hf)[1]
            for bn in (40, 1):
                out = os.path.join(OUTD, 'F_%s_%s_b%d.txt' % (PKG, name, bn))
                raw, err = ab.run(exe, c, out, bn)
                if raw is None:
                    print('%-24s b%-2d  CRASH  %s' % (name, bn, (err or '')[-160:]))
                    nfail += 1
                    continue
                rr = rs.cmp_gold(raw, c)
                ok = bool(rr[0])
                print('%-24s b%-2d  %s  %s' % (name, bn, 'PASS' if ok else 'FAIL',
                                               '' if ok else str(rr[1])[:110] + ' ' + str(rr[2])[:90]))
                npass += 1 if ok else 0
                nfail += 0 if ok else 1
        print('---- 放宽路由后合成 c6 对拍：PASS=%d FAIL=%d' % (npass, nfail))
        return 0 if nfail == 0 else 1
    finally:
        if os.path.isdir(dst):
            shutil.rmtree(dst)


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'main'
    fn = {'main': run_main, 'probe': run_probe, 'force': run_force,
          'noskip': lambda: run_force(True)}[mode]
    sys.exit(fn())
