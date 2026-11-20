# -*- coding: utf-8 -*-
"""v196-emeter / v197-mmeter 自检：用 io-case 直跑真 kernel 段，逐元素验证仪器输出与 matched 闭式。

  E1 v196 满填（r=1e30）：输出必须逐元素 = 构造式，matched 必须恰好 = C
  E2 v196 稀疏（r 小，空槽占一半）：**matched 仍必须 = C**  ← 这是"与填充率无关"的证明
  E3 v197：matched 必须 = F0 + Z（F0 = 查询 0 的命中槽数、Z = golden 空槽总数，全由参考数出）
  E4 by == 1：v196 / v197 与 v115 的输出必须**字节级相同**

踩过的坑：io 驱动里 c.B = bx，G_SEG=0 时 a.by = c.B ⇒ 不给 --bx 2 只给 --by 2，探针段不会跑。
"""
from __future__ import annotations
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import radius_ref as R  # noqa: E402

PY = sys.executable
OUT = ROOT / 'build' / 'shapemeter'
V115 = ROOT / 'ops' / 'radius' / 'v115-suffixlocal' / 'op_kernel' / 'radius.cpp'
V196 = ROOT / 'ops' / 'radius' / 'v196-shapemeter' / 'op_kernel' / 'radius.cpp'
V197 = ROOT / 'ops' / 'radius' / 'v197-mmeter' / 'op_kernel' / 'radius.cpp'
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


def run(cmd):
    return subprocess.run([str(c) for c in cmd], cwd=str(ROOT), capture_output=True,
                          text=True, encoding='utf-8', errors='replace')


def gen_case(path, **kw):
    cmd = [PY, 'tools/radius_ref.py', '--gen-case', path]
    for k, v in kw.items():
        cmd += ['--' + k.replace('_', '-'), str(v)]
    p = run(cmd)
    if p.returncode:
        log('gen-case 失败: %s\n%s' % (path, (p.stdout + p.stderr)[-800:]))
        raise SystemExit(1)


def kernel_out(case, kernel, outpath, bn=1):
    p = run([PY, 'tools/radius_hostsim.py', '--io-case', case, '--io-out', outpath,
             '--io-bn', bn, '--kernel', kernel])
    if p.returncode:
        log('kernel io 失败 (%s): %s' % (kernel.name, (p.stdout + p.stderr)[-1500:]))
        raise SystemExit(1)


def golden(case, outpath, cell='closed-none-global-scan'):
    p = run([PY, 'tools/radius_ref.py', '--golden', case, '--cell', cell, '--out', outpath])
    if p.returncode:
        log('golden 失败: %s' % ((p.stdout + p.stderr)[-800:],))
        raise SystemExit(1)


def c_of(m, k):
    E = m * k
    C = 40
    if C > E // 2:
        C = E // 2
    return E, C


def structural(got, m, k):
    """v196 构造式检查；返回不符槽数。"""
    E, C = c_of(m, k)
    bad = 0
    for s in range(E):
        i = s // k
        want = (i, -1) if s < C else (-3, -2)
        if (got[0][s], got[1][s]) != want:
            if bad < 3:
                log('   结构不符 s=%d (i=%d): got=(%d,%d) want=%s'
                    % (s, i, got[0][s], got[1][s], want))
            bad += 1
    return bad


def check_e1(tag, n, m, k, d=2, bx=2, by=2, r=1e30, seed=5):
    case = str(OUT / ('_case_%s.txt' % tag))
    gen_case(case, n=n, m=m, bx=bx, by=by, k=k, d=d, r=r, seed=seed)
    got_p = str(OUT / ('_got_%s.txt' % tag))
    ref_p = str(OUT / ('_ref_%s.txt' % tag))
    kernel_out(case, V196, got_p)
    golden(case, ref_p)
    got, ref = R.load_out(got_p), R.load_out(ref_p)
    E, C = c_of(m, k)
    matched = int((got == ref).sum())
    bad = structural(got, m, k)
    fills = int((ref[0] != -1).sum())
    ok = (bad == 0 and matched == C and E == 2 * C or (bad == 0 and matched == C))
    log('[%s] N=%d M=%d K=%d BX=%d BY=%d r=%g | E=%d C=%d | 金标填充 %d/%d | matched=%d | 结构不符 %d'
        % (tag, n, m, k, bx, by, r, E, C, fills, E, matched, bad))
    log('     ⇒ %s' % ('PASS（matched = C，与填充率无关）' if ok else 'FAIL'))
    return ok


def check_e3(tag, n, m, k, d=2, bx=2, by=2, r=1e30, seed=5):
    case = str(OUT / ('_case_%s.txt' % tag))
    gen_case(case, n=n, m=m, bx=bx, by=by, k=k, d=d, r=r, seed=seed)
    got_p = str(OUT / ('_got_%s.txt' % tag))
    ref_p = str(OUT / ('_ref_%s.txt' % tag))
    kernel_out(case, V197, got_p)
    golden(case, ref_p)
    got, ref = R.load_out(got_p), R.load_out(ref_p)
    E = m * k
    matched = int((got == ref).sum())
    f0 = int((ref[0][:k] != -1).sum())          # 查询 0 的命中槽数
    z = int((ref[0] == -1).sum())               # golden 空槽总数
    want = f0 + z
    bad = 0
    for s in range(E):
        if (got[0][s], got[1][s]) != (0, -1):
            bad += 1
    log('[%s] M=%d K=%d r=%g | E=%d | 填充 %d/%d | F0=%d Z=%d | matched=%d vs F0+Z=%d | 构造不符 %d'
        % (tag, m, k, r, E, E - z, E, f0, z, matched, want, bad))
    ok = (bad == 0 and matched == want)
    log('     ⇒ %s' % ('PASS（matched = F0 + Z）' if ok else 'FAIL'))
    return ok


def check_byte_identity(tag, n, m, k, d=2):
    case = str(OUT / ('_case_%s.txt' % tag))
    gen_case(case, n=n, m=m, bx=1, by=1, k=k, d=d, r=1e30, seed=3)
    outs = {}
    for name, ker in (('v115', V115), ('v196', V196), ('v197', V197)):
        p = str(OUT / ('_by1_%s_%s.txt' % (tag, name)))
        kernel_out(case, ker, p)
        outs[name] = Path(p).read_bytes()
    same196 = outs['v115'] == outs['v196']
    same197 = outs['v115'] == outs['v197']
    log('[%s] BY=1 BX=1 M=%d K=%d | v115 %d B | v196 %s | v197 %s'
        % (tag, m, k, len(outs['v115']),
           '字节级相同' if same196 else '**不同**', '字节级相同' if same197 else '**不同**'))
    return same196 and same197


def main():
    log('=' * 78)
    log('v196-emeter / v197-mmeter 自检（独立 numpy 参考 + io-case 直跑 kernel 段，不经 hostsim 内置参考）')
    for tag, ker in (('v115', V115), ('v196', V196), ('v197', V197)):
        import hashlib
        log('  %s md5 = %s' % (tag, hashlib.md5(ker.read_bytes()).hexdigest()))
    res = []
    log('\n--- E1 v196 满填：matched 必须恰好 = C（C = min(40, E/2)）---')
    res.append(check_e1('e1a', 200, 20, 8))
    res.append(check_e1('e1b', 200, 5, 32))
    res.append(check_e1('e1c', 200, 75, 32))
    res.append(check_e1('e1d', 200, 40, 4))
    res.append(check_e1('e1e', 200, 4, 40, bx=3, by=3))
    res.append(check_e1('e1f', 200, 2, 80))
    log('\n--- E2 v196 稀疏：matched 仍必须 = C（空槽占一半）---')
    res.append(check_e1('e2a', 400, 5, 32, r=0.15, seed=7))
    res.append(check_e1('e2b', 400, 4, 40, r=0.10, seed=7))
    res.append(check_e1('e2c', 400, 20, 8, r=0.12, seed=7))
    log('\n--- E3 v197：matched 必须 = F0 + Z ---')
    res.append(check_e3('m3a', 200, 5, 32))
    res.append(check_e3('m3b', 200, 4, 40))
    res.append(check_e3('m3c', 200, 20, 8))
    res.append(check_e3('m3d', 400, 5, 32, r=0.15, seed=7))
    res.append(check_e3('m3e', 400, 4, 40, r=0.10, seed=7))
    log('\n--- E4 by == 1：与 v115 逐位相同 ---')
    res.append(check_byte_identity('b1a', 200, 20, 8))
    res.append(check_byte_identity('b1b', 200, 5, 32))
    res.append(check_byte_identity('b1c', 200, 75, 32))
    log('\nRESULT: %s' % ('全部 PASS' if all(res) else '有 FAIL（%d/%d）' % (res.count(False), len(res))))
    (OUT / '_verify_eruler.txt').write_text('\n'.join(LOG) + '\n', encoding='utf-8')
    return 0 if all(res) else 1


if __name__ == '__main__':
    raise SystemExit(main())
