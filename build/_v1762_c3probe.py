# -*- coding: utf-8 -*-
"""v1762-c3-nb4k-wslot 的 c3 类似 shape 取证（bn=40 = 判题拓扑）。

做三件事（全部只读 ops/radius/，不写任何包）：
  1. 用 2dtile 的整文件编译 + 伪 UB + 伪向量 API，把 `v940-c2vec` 与
     `v1762-c3-nb4k-wslot` 各编一列，跑同一批用例 ⇒ 输出**逐 token**比对。
     主用例 = c3 类似 shape（D=2, f16, n=20480, m=1792, k=64, bn=40）。
  2. 在**临时 TU** 里插桩（不改包）：统计 `NB` 取值、`wOK`、`ubEnd`、`WSLOT`、
     `isC3Nb4k` 命中数、Σnq ⇒ 证明 c3 档真的取到 NB=4096 且 wOK=true。
  3. 闸边界/退化：`(qs1-qs0)*k` 扫 2112 / 3264 / 3328 / 4096 / 4160（门开/关 +
     `wOK` 帧内/帧外），以及 bn=1、bn=40 两种核数。

用法: python -X utf8 -B build/_v1762_c3probe.py
退出码 0 = 全部输出逐字节相同且插桩读数符合预期。
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
SIM = ab.SIM

OUTD = os.path.join(HERE, '_v1762probe')
os.makedirs(OUTD, exist_ok=True)

ANCHOR = 'const bool wOK = (wEnd <= (188u * 1024u));'
PROBE_DECL = '''
static long long g_p_nb4096 = 0, g_p_wok1 = 0, g_p_hit = 0, g_p_calls = 0;
static long long g_p_nq = 0, g_p_ub = -1, g_p_wl_min = -1, g_p_wl_max = -1;
struct ProbeDump {
    ~ProbeDump() {
        fprintf(stderr, "PROBE calls=%lld NB4096=%lld wOK=%lld c3hit=%lld SUMnq=%lld ubEnd=%lld WSLOT=%lld..%lld\\n",
                g_p_calls, g_p_nb4096, g_p_wok1, g_p_hit, g_p_nq,
                g_p_ub, g_p_wl_min, g_p_wl_max);
    }
};
static ProbeDump g_p_dump;
'''


def core_with_probe(kernel, with_hit):
    core = SIM.extract_core(kernel)
    assert core.count(ANCHOR) == 1, (kernel, core.count(ANCHOR))
    ins = [
        'g_p_calls++;',
        'g_p_nq += (long long)(qs1 - qs0);',
        'g_p_nb4096 += (NB == 4096) ? 1 : 0;',
        'g_p_wok1 += wOK ? 1 : 0;',
        'g_p_ub = (long long)ubEnd;',
        'g_p_wl_min = (g_p_wl_min < 0 || (long long)WSLOT < g_p_wl_min) ? (long long)WSLOT : g_p_wl_min;',
        'g_p_wl_max = ((long long)WSLOT > g_p_wl_max) ? (long long)WSLOT : g_p_wl_max;',
    ]
    if with_hit:
        ins.append('g_p_hit += isC3Nb4k ? 1 : 0;')
    return core.replace(ANCHOR, ANCHOR + '\n    ' + ' '.join(ins))


def build(pkg, tag, probe=False):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    core = core_with_probe(kernel, probe and pkg != 'v940-c2vec') if probe else SIM.extract_core(kernel)
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [
        '// 自动生成，勿手改（build/_v1762_c3probe.py） %s %s' % (pkg, tag),
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
    ]
    if probe:
        parts.append(PROBE_DECL)
    parts += [core, drv]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    print('  编译 OK: %s_%s.exe' % (pkg, tag))
    return exe


def parse_probe(err):
    d = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('PROBE '):
            for it in ln[len('PROBE '):].split():
                k, v = it.split('=')
                if '..' in v:
                    lo, hi = v.split('..')
                    d[k + '_lo'], d[k + '_hi'] = int(lo), int(hi)
                else:
                    d[k] = int(v)
    return d


def main():
    ok = True
    # name, n, m, k, dtype, bn, 门是否应开
    SCN = [
        ('c3like-bn40',       20480, 1792, 64, 'f16', 40, True),
        ('c3like-bn1',        20480, 1792, 64, 'f16', 1,  False),
        ('bigm-bn40',         2048,  8192, 64, 'f16', 40, False),
        ('bn1-m33',           4097,  33,   64, 'f16', 1,  True),
        ('bn1-m51-burstEdge', 4097,  51,   64, 'f16', 1,  True),
        ('bn1-m52-wokOff',    4097,  52,   64, 'f16', 1,  True),
        ('bn1-m64-gateEdge',  4097,  64,   64, 'f16', 1,  True),
        ('bn1-m65-gateOff',   4097,  65,   64, 'f16', 1,  False),
    ]
    exes = {}
    for pkg in ('v940-c2vec', 'v1762-c3-nb4k-wslot'):
        exes[(pkg, 'plain')] = build(pkg, 'plain', probe=False)
        exes[(pkg, 'probe')] = build(pkg, 'probe', probe=True)

    print('%-19s %5s %6s %4s %3s  %-6s %-8s %-9s %s'
          % ('用例', 'n', 'm', 'k', 'bn', '输出', 'NB4096', 'wOK', 'ubEnd/WSLOT'))
    for name, n, m, k, dtype, bn, want_on in SCN:
        _cn, case = ab.case_of(name, n, m, 2, k, 6.0, dtype=dtype, seed=1762)
        rows = {}
        for pkg in ('v940-c2vec', 'v1762-c3-nb4k-wslot'):
            plain, _ = ab.run(exes[(pkg, 'plain')], case,
                              os.path.join(OUTD, '_out_%s_%s_plain.txt' % (pkg, name)), bn=bn)
            probed, perr = ab.run(exes[(pkg, 'probe')], case,
                                  os.path.join(OUTD, '_out_%s_%s_probe.txt' % (pkg, name)), bn=bn)
            rows[pkg] = (plain, probed, parse_probe(perr))
            if ab.cmp_bytes(plain, probed) != 'OK':
                print('  !! 插桩改变了输出: %s %s %s' % (pkg, name, ab.cmp_bytes(plain, probed)))
                ok = False
        verdict = ab.cmp_bytes(rows['v940-c2vec'][0], rows['v1762-c3-nb4k-wslot'][0])
        pb, pv = rows['v940-c2vec'][2], rows['v1762-c3-nb4k-wslot'][2]
        # 该用例的 perCore = ceil-ish；用 Σnq/calls 反推，再核对 WSLOT
        per = (pv['SUMnq'] + pv['calls'] - 1) // pv['calls'] if pv.get('calls') else 0
        wok_exp = (int(per * k <= 3264) if want_on else 1)   # 门关时攒批缓冲回到 4096 槽 ⇒ 恒放得下
        print('%-19s %5d %6d %4d %3d  %-6s %-8s %-9s ub=%d WSLOT=%d..%d'
              % (name, n, m, k, bn, verdict,
                 '%d/%d' % (pv.get('c3hit', -1), pv.get('calls', -1)),
                 '%d/%d (exp %d)' % (pv.get('wOK', -1), pv.get('calls', -1), pv.get('calls', 0) * wok_exp),
                 pv.get('ubEnd', -1), pv.get('WSLOT_lo', -1), pv.get('WSLOT_hi', -1)))
        if verdict != 'OK':
            ok = False
            continue
        # 判据 1：门命中数与期望一致（每核独立判定 ⇒ 期望"全开"或"全关"）
        exp_hit = pv['calls'] if want_on else 0
        if pv.get('c3hit') != exp_hit or pv.get('NB4096') != exp_hit:
            print('  !! %s: 门命中 %s != 期望 %d' % (name, pv.get('c3hit'), exp_hit))
            ok = False
        # 判据 2：wOK 与预算帧一致（UB 剩余 1 为 139 968 B ⇒ WSLOT <= 3264 才放得下）
        if pv.get('wOK') != pv['calls'] * wok_exp:
            print('  !! %s: wOK=%s != 期望 %d' % (name, pv.get('wOK'), pv['calls'] * wok_exp))
            ok = False
        # 判据 3：门未开时 UB 布局必须与基线**逐字节相同**（零干扰）
        if not want_on and pv.get('ubEnd') != pb.get('ubEnd'):
            print('  !! %s: 门关时 ubEnd %s != 基线 %s' % (name, pv.get('ubEnd'), pb.get('ubEnd')))
            ok = False
        # 判据 4：门开时 WSLOT = 每核槽数（64 取整）
        if want_on and pv.get('WSLOT_hi', 0) != ((per * k + 63) // 64 * 64):
            print('  !! %s: WSLOT=%s != ceil(per*k/64)*64=%d'
                  % (name, pv.get('WSLOT_hi'), ((per * k + 63) // 64) * 64))
            ok = False

    print('RESULT: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
