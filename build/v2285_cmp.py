# -*- coding: utf-8 -*-
"""把 v2278 / v2281 / v2285 三个包跑同一套 34 用例，逐例对比 sort32/mrg/calib/spOK/poolG/csr 计数。
用途：证明 v2285 = v2278 ∪ v2281 时，**两边各自关心的用例计数与各自父包逐格相同**（合并未扰动）。
只读三个既有包 + 写 build/v2285_deep/suite_<pkg>.utf8.log。
"""
import io, os, re, subprocess, sys

ROOT = r'D:\cann_gcc_2026_mfg'
OUT = os.path.join(ROOT, 'build', 'v2285_deep')
PKGS = ['v2278-c6-rowdirect', 'v2281-c3-runsort', 'v2285-c3-c6-combo']
RUN = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
RE = re.compile(r'^(\S+)\s+b(\d+)\s+(PASS|FAIL)\s+(\S+)\s+sort32=(\d+)\s+mrg=(\d+)\s+calib=(\d+)\s+'
                r'spOK=(\d+)\s+poolG=(\d+)\s+csr=(\d+)')


def run(pkg):
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    for att in range(4):
        p = subprocess.run([sys.executable, '-X', 'utf8', '-B', RUN, pkg],
                           capture_output=True, text=True, encoding='utf-8', errors='replace',
                           cwd=ROOT, env=env)
        if p.returncode == 0:
            break
        if 'WinError 2' not in (p.stderr or '') and 'FileNotFoundError' not in (p.stderr or ''):
            break
        print('  重试 %d (%s)' % (att + 1, pkg))
    log = (p.stdout or '') + (p.stderr or '')
    with io.open(os.path.join(OUT, 'suite_%s.utf8.log' % pkg), 'w', encoding='utf-8', newline='\n') as f:
        f.write(log)
    rows = {}
    for l in log.split('\n'):
        m = RE.match(l.strip())
        if m:
            rows[(m.group(1), int(m.group(2)))] = tuple(int(m.group(i)) for i in (5, 6, 7, 8, 9, 10)) + (m.group(3),)
    ok = log.count('RESULT: PASS') and '34/34 PASS' in log
    return p.returncode, rows, bool(ok)


def main():
    data = {}
    for pkg in PKGS:
        rc, rows, ok = run(pkg)
        data[pkg] = rows
        print('%-22s rc=%d cases=%d 34/34=%s' % (pkg, rc, len(rows), ok))
    a, b, c = data[PKGS[0]], data[PKGS[1]], data[PKGS[2]]
    keys = sorted(set(a) | set(b) | set(c))
    print('\n%-28s %-6s | %-26s %-26s %-26s | 结论' % ('case', 'bn', PKGS[0], PKGS[1], PKGS[2]))
    bad = 0
    for k in keys:
        va, vb, vc = a.get(k), b.get(k), c.get(k)
        if vc is None:
            print('  MISSING in v2285:', k)
            bad += 1
            continue
        cols = []
        for who, v in ((PKGS[0], va), (PKGS[1], vb)):
            if v is None:
                cols.append('(无此例)')
                continue
            same = (v[:6] == vc[:6])
            cols.append('%s%s' % ('=' if same else '≠', '' if same else str(v[:6])))
        note = []
        if va is not None and va[:6] != vc[:6]:
            note.append('diff-vs-2278')
        if vb is not None and vb[:6] != vc[:6]:
            note.append('diff-vs-2281')
        if note:
            bad += 1
        print('%-28s b%-5s | %-26s %-26s %-26s | %s' % (
            k[0], k[1], cols[0][:26], cols[1][:26], str(vc[:6])[:26], ' '.join(note) or 'ok'))
    print('\n差异例数 = %d' % bad)


if __name__ == '__main__':
    main()
