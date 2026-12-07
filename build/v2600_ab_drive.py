# -*- coding: utf-8 -*-
"""Drive remote c6bench.sh chunks sequentially (foreground per chunk, no 504/no overlap)."""
import subprocess
import sys
import io

CLI = [sys.executable, '-X', 'utf8', '-B', 'build/devlab9502.py', 'run']
LOG = 'build/v2600_ab_rounds.log'


def call(cmd, timeout):
    p = subprocess.run(CLI + [cmd, str(timeout)], capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def main(mode, rd, total, step):
    with io.open(LOG, 'a', encoding='utf-8', newline='\n') as f:
        f.write('=== mode=%s rd=%s total=%s step=%s\n' % (mode, rd, total, step))
        for st in range(0, total, step):
            rc, out = call('bash /workspace/run_9502/c6bench.sh %s %s %d %d' % (mode, rd, st, step), 240)
            lines = [l for l in out.split('\n') if l.startswith('RD')]
            for l in lines:
                f.write(l + '\n')
                print(l)
            f.write('-- chunk st=%d rc=%d lines=%d out=%s\n' % (st, rc, len(lines), out.strip()[-160:]))
            f.flush()
            if rc != 0:
                print('CHUNK FAIL st=%d rc=%d %s' % (st, rc, out[-400:]))
    print('DRIVE DONE %s rd=%s' % (mode, rd))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
