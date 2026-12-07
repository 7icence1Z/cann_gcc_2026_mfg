# -*- coding: utf-8 -*-
"""v2295 机制探针：c6 真形状（k%8!=0）下，父包 vs 子包在 CSR 里走哪条排序路。

两个口径：
  A. 模拟器默认标定（shim 能排任意长度 ⇒ spNmax 很大 ⇒ 整池排序 spOK 恒成立）；
  B. **平台口径**：把 `spNmax` 夹到 256（父包注释 L5374「平台实测 DD==2 的 1024 腿不过 ⇒ spNmax = 256」
     的逐字事实）⇒ c6 的池长落在 (256,512) ⇒ 父包必然掉进 L5419 标量插入排序，
     子包（qsWant 放行 kW）应进 96-lane 向量排序臂 ⇒ 这是唯一能本地复现判题机机制的姿势。

判据：每一格 golden diff=0；口径 B 下子包 `qsarm` > 0 且 `sort32/mrg` > 0，父包 `qsarm == 0`。

用法：python -B build\\v2304_probe.py
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)

spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab
OUT = os.path.join(ROOT, 'build', 'v2304_probe_out')
os.makedirs(OUT, exist_ok=True)

PARENT = 'v2285-c3-c6-combo'
CHILD = 'v2304-c6-batchcast'

_RE_CAL = re.compile(r'(?m)^[ \t]*spNmax = RadiusSortCalib<DD>\(u, spPbase[^\n]*\n')
_ANCH = {}


def _cap_anchor(core):
    mt = _RE_CAL.search(core)
    assert mt, 'no calib anchor'
    anch = mt.group(0)
    ind = anch[:len(anch) - len(anch.lstrip(' '))]
    _ANCH['old'] = anch
    _ANCH['new'] = (anch
                    + ind + 'if (spNmax > 256) { spNmax = 256; }   // [probe] platform cap\n'
                    + ind + '__atomic_fetch_add(&g_v2295_cap, 1, __ATOMIC_RELAXED);\n')

EXTRA_DECL = ('static long long g_v2295_cap = 0;\n')

RE_SORT = re.compile(r'SORT sort32=(\d+) spairs=\d+ mrg=(\d+) mpairs=\d+ calib=(\d+) spcal=(\d+) '
                     r'spok=(\d+) poolg=(\d+) qsarm=(\d+) csrok=(\d+) csrno=(\d+)')

CASES = []
for k in (12, 17, 20, 30):
    for n in (4096, 6000, 8192):
        for m in (12288, 16128):
            for r, rt in ((0.126, 'sp'), (2.0, 'dn')):
                CASES.append(('p-k%d-n%d-m%d-%s' % (k, n, m, rt), n, m, k, r, 0))
CASES.append(('p-k12-n8192-m12288-ig', 8192, 12288, 12, 0.126, 1))
CASES.append(('p-k16-n8192-m12288-ctl', 8192, 12288, 16, 0.126, 0))   # k%8==0 对照组（应两包同路）
CASES.append(('p-k31-n4096-m12288', 4096, 12288, 31, 2.0, 0))


def build_exe(pkg, tag, cap256):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX %s' % old[:40]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    inj = []
    if cap256:
        _cap_anchor(core)
        inj.append((_ANCH['old'], _ANCH['new']))
    inj += list(rs.INJ)
    for old, new in inj:
        assert core.count(old) == 1, '%s/%s 命中 %d: %s' % (pkg, tag, core.count(old), old[:60])
        core = core.replace(old, new)
    parts = ['// 自动生成（build/v2304_probe.py） pkg=%s cap256=%d' % (pkg, cap256),
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', EXTRA_DECL, core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(OUT, '_tu_%s_%s.cpp' % (pkg, tag))
    exe = os.path.join(OUT, '_%s_%s.exe' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:12]) + '\n')
        raise SystemExit('编译失败 %s/%s' % (pkg, tag))
    return exe


def one(exe, name, n, m, k, r, ign):
    case = ab.case_of(name, n, m, 2, k, r, ign=bool(ign), dtype='f32',
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      nohit=False, same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(OUT, 'p40_%s.txt' % name)
    raw, err = ab.run(exe, case, out, 40, 0, 1, 0)
    if raw is None:
        return None, 'CRASH ' + (err or '')[-90:]
    ok, msg, det = rs.cmp_gold(raw, case)
    mt = RE_SORT.search(err or '')
    if not mt:
        return (ok, None), ('无 SORT 汇总行' if ok is True else (det or msg)[:60])
    v = [int(x) for x in mt.groups()]
    rec = dict(sort32=v[0], mrg=v[1], calib=v[2], spcal=v[3], spok=v[4], poolg=v[5],
               qsarm=v[6], csrok=v[7], csrno=v[8])
    return (ok, rec), ('' if ok is True else (det or msg)[:60])


def run_round(tag, cap256):
    ep = build_exe(PARENT, tag + 'p', cap256)
    ec = build_exe(CHILD, tag + 'c', cap256)
    print('=' * 132)
    print('口径 %s (%s)：%d 用例，bn=40' % (tag, 'spNmax 夹到 256（平台口径）' if cap256 else '模拟器默认标定', len(CASES)))
    print('%-24s %-5s | %-30s | %-30s | %s' % ('case', 'gold', '父 sort32/mrg/qsarm/spok', '子 sort32/mrg/qsarm/spok', '备注'))
    print('-' * 132)
    bad = 0
    qs_p = qs_c = 0
    for name, n, m, k, r, ign in CASES:
        (rp, e1), (rc, e2) = one(ep, name, n, m, k, r, ign), one(ec, name, n, m, k, r, ign)
        if rp is None or rc is None or (rp[0] is not True) or (rc[0] is not True):
            bad += 1
            print('%-24s BAD   %s' % (name, e1 or e2))
            continue
        (okp, ap), (okc, ac) = rp, rc
        if ac is None or ap is None:
            bad += 1
            print('%-24s BAD   %s' % (name, e1 or e2))
            continue
        if ac['qsarm'] > 0:
            qs_c += 1
        if ap['qsarm'] > 0:
            qs_p += 1
        note = []
        if ac['csrok'] != 40 or ap['csrok'] != 40:
            note.append('csrok 父%d/子%d' % (ap['csrok'], ac['csrok']))
        if k % 8 == 0 and (ac['sort32'] != ap['sort32'] or ac['mrg'] != ap['mrg']):
            note.append('k%%8==0 对照组路径变了!')
            bad += 1
        print('%-24s %-5s | %6d/%5d/%5d/%5d | %6d/%5d/%5d/%5d | %s' % (
            name, 'OK', ap['sort32'], ap['mrg'], ap['qsarm'], ap['spok'],
            ac['sort32'], ac['mrg'], ac['qsarm'], ac['spok'], ' '.join(note)))
    print('-' * 132)
    print('子包 qsarm>0 的格数 = %d/%d；父包 qsarm>0 的格数 = %d/%d；gold 失败 %d' % (qs_c, len(CASES), qs_p, len(CASES), bad))
    return bad


def main():
    bad = 0
    rounds = sys.argv[1:] or ['A', 'B']
    if 'A' in rounds:
        bad += run_round('A', False)
    if 'B' in rounds:
        bad += run_round('B', True)
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL(%d)' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
