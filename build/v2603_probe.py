# -*- coding: utf-8 -*-
"""v2603_probe —— `v2603-c6lean` 唯一机制变量的**执行计数 + 每核归属**诊断。

只在**本脚本生成的 TU** 里插桩，`ops/` 一字节不动。回答四件事（bn=40，判题拓扑）：

  ① `RadiusGridScan` 在 40 核上各被进入几次 ⇒ `ok=40 / fall=0`；
  ② `Σ nq` 是否等于 `m`（该臂负责全部查询行，没有核被别的臂抢走）；
  ③ 压实分支计数 `flat` / `seg`（本包只把 `kk<=32` 从 seg 挪到 flat ⇒ c6 档 seg 必须归零）；
  ④ 整 TU 的 UB 标量读写总数 `get/set`（shim 计数）—— 机制兑现的直接代理量：
     旧路每查询 16 次掩码字标量读，新路 0 次。

用法：
  python -X utf8 -B build/v2603_probe.py v2603-c6lean
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)

spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab
OUT = os.path.join(ROOT, 'build', 'v2603probe')
os.makedirs(OUT, exist_ok=True)

DECL = ('static long long g_ok[64];\n'
        'static long long g_flat = 0, g_seg = 0, g_nq = 0;\n')

A_OK = '    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096)'
A_OK_NEW = ('    __atomic_fetch_add(&g_ok[(int)(a.bid & 63)], 1, __ATOMIC_RELAXED);\n' + A_OK)
A_NQ = '        const int64_t nq = ((qs1 - qbase) < QM) ? (qs1 - qbase) : QM;'
A_NQ_NEW = A_NQ + '\n        __atomic_fetch_add(&g_nq, nq, __ATOMIC_RELAXED);'
A_FLAT = '                if (!segGate) {'
A_FLAT_NEW = '                if (!segGate) {\n                    __atomic_fetch_add(&g_flat, 1, __ATOMIC_RELAXED);'
A_SEG = '                } else {\n                    // ===== [v648'
A_SEG_NEW = ('                } else {\n'
             '                    __atomic_fetch_add(&g_seg, 1, __ATOMIC_RELAXED);\n'
             '                    // ===== [v648')

CASES = [
    ('c6-n2048-k32-m15232-r0.1-g10', 2048, 15232, 32, 0.1),
    ('c6-n2048-k32-m15232-r0.126-g10', 2048, 15232, 32, 0.126),
    ('c6-n2048-k32-m15232-r2.0-g10', 2048, 15232, 32, 2.0),
    ('c6-n2048-k32-m5120-r0.1-g10', 2048, 5120, 32, 0.1),
    ('c6b-n2048-k16-m15232-r0.1-g10', 2048, 15232, 16, 0.1),
    ('c4like-n16384-k64-m5120-r0.1-g10', 16384, 5120, 64, 0.1),
    ('c3like-n8192-k64-m5120-r0.1-f16', 8192, 5120, 64, 0.1, 'f16'),
    ('c3like-n8192-k64-m346-r0.1-f16', 8192, 346, 64, 0.1, 'f16'),
]


def build(pkg, tag):
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for anch, new in ((A_OK, A_OK_NEW), (A_NQ, A_NQ_NEW), (A_FLAT, A_FLAT_NEW), (A_SEG, A_SEG_NEW)):
        c = core.count(anch)
        if c != 1:
            print('[probe] 锚点命中 %d（应为 1）：%r' % (c, anch[:60]))
            return None
        core = core.replace(anch, new)
    fmt = ' '.join('ok%d=%%lld' % i for i in range(40))
    args = ',\n            '.join('g_ok[%d]' % i for i in range(40))
    line = ('    fprintf(stderr, "STAT flat=%lld seg=%lld nq=%lld | ' + fmt + '\\n",\n'
            '        g_flat, g_seg, g_nq,\n            ' + args + ');\n')
    dold = '} } g_v2202_dump; }'
    j = rs.DUMP.rindex(dold)
    dumpfull = rs.DUMP[:j] + line + rs.DUMP[j:]

    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new2 in rs.DRVFIX:
        assert drv.count(old) == 1
        drv = drv.replace(old, new2)
    parts = ['// v2603_probe %s' % pkg, '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             '#include <cstdio>\n' + rs.DECL + DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, rs.RUNTIME, drv + dumpfull]
    tu = os.path.join(OUT, '_tu_%s.cpp' % tag)
    exe = os.path.join(OUT, '_p_%s.exe' % tag)
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        print('\n'.join(errs[:12]))
        return None
    return exe


def run_one(exe, tag, name, n, m, k, r, dt=chr(102)+chr(51)+chr(50)):
    case = ab.case_of(name, n, m, 2, k, r, ign=False, dtype=dt,
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      nohit=False, same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(OUT, 'p_%s_%s.txt' % (tag, name))
    raw, err = ab.run(exe, case, out, 40, 0, 1, 0)
    if raw is None:
        print('%-36s CRASH %s' % (name, (err or '')[-120:]))
        return None
    ok, msg, det = rs.cmp_gold(raw, case)
    st = rs.parse_all(err)
    g = lambda key: int(st.get(key, 0) or 0)
    oks = [g('ok%d' % i) for i in range(40)]
    nok = sum(1 for v in oks if v > 0)
    # 整 TU 的 UB/GM 标量访问总数（shim 计数器，旧路每查询 16 次掩码字标量读）
    tot = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('STAT '):
            for kv in ln.split(' ', 1)[1].split(' | ')[0].split(' '):
                if '=' in kv:
                    kk2, vv = kv.split('=')
                    tot[kk2] = tot.get(kk2, 0) + int(vv)
    print('%-36s %-4s %-8s flat=%-6d seg=%-6d nq=%-6d get=%-9d set=%-8d' % (
        name, 'OK' if ok else 'BAD', '%d/%d' % (nok, 40 - nok), g('flat'), g('seg'), g('nq'),
        tot.get('get', 0), tot.get('set', 0)))
    if nok != 40:
        print('    per-core ok: %s' % ' '.join('%d:%d' % (i, oks[i]) for i in range(40) if oks[i] != 0))
    return dict(flat=g('flat'), seg=g('seg'), nq=g('nq'), nok=nok, get=tot.get('get', 0),
                set=tot.get('set', 0), ok=ok)


def main(argv):
    pkgs = argv[1:] or ['v2597-c3vec', 'v2603-c6lean']
    res = {}
    for pkg in pkgs:
        exe = build(pkg, pkg)
        if exe is None:
            return 3
        res[pkg] = {}
        for cs in CASES:
            res[pkg][cs[0]] = run_one(exe, pkg, *cs)
        print()
    if len(pkgs) == 2:
        a, b = pkgs
        print('%-36s %-22s %-22s %s' % ('case', a + ' (base)', b, 'delta'))
        for cs in CASES:
            name = cs[0]
            x, y = res[a].get(name), res[b].get(name)
            if not x or not y:
                continue
            print('%-36s get=%-9d set=%-8d get=%-9d set=%-8d  get %+7.1f%%  seg %d->%d' % (
                name, x['get'], x['set'], y['get'], y['set'],
                100.0 * (y['get'] - x['get']) / max(1, x['get']), x['seg'], y['seg']))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
