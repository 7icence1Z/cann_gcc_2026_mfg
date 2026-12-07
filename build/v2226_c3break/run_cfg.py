"""用三道刀的总闸做 bisect：python -B build/v2226_c3break/run_cfg.py PACKV CIDMOV HISTSCAN

逐个组合跑 `build/v2202_suite/run_suite.py v2226-c3-break`，只回显与 c3 相关的用例行 + 总判。
跑完自动把三个开关恢复成 111。
"""
import io
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
K = os.path.join(ROOT, 'ops', 'radius', 'v2226-c3-break', 'op_kernel', 'radius.cpp')
FORCE = os.path.join(ROOT, 'ops', 'radius', 'v2226-c3-break', 'NOTES.md')


def set_flags(a, b, c):
    s = io.open(K, encoding='utf-8', newline='').read()
    for name, v in (('V2226_PACKV', a), ('V2226_CIDMOV', b), ('V2226_HISTSCAN', c)):
        s, n = re.subn(r'(static constexpr int %s\s*=\s*)\d+' % name, r'\g<1>%d' % v, s)
        assert n == 1, (name, n)
    io.open(K, 'w', encoding='utf-8', newline='').write(s)
    return '%d%d%d' % (a, b, c)


def main():
    a, b, c = (int(x) for x in sys.argv[1:4])
    tag = set_flags(a, b, c)
    print('### flags PACKV/CIDMOV/HISTSCAN = %s' % tag)
    p = subprocess.run([sys.executable, '-B', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'),
                        'v2226-c3-break'], cwd=ROOT, capture_output=True)
    out = p.stdout.decode('utf-8', 'replace')
    for ln in out.split('\n'):
        if re.search(r'csr-c|csr-k16|RESULT|用例 |DIFF', ln):
            print(ln.rstrip())
    set_flags(1, 1, 1)
    return 0


if __name__ == '__main__':
    sys.exit(main())
