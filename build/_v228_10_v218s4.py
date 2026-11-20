# -*- coding: utf-8 -*-
"""对照读数：同一驱动下 v218 自己的 S4 分歧数（用 v218 当 --pack、v228 当 --base 只是为了让 S3 有东西比；
S4 与 --base 无关）。仍走 build/.gate.lock。"""
import io
import os
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, 'build', '.gate.lock')
LOG = os.path.join(ROOT, 'build', '_v228_10_v218_s4.log')


def main():
    waited = 0
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            break
        except FileExistsError:
            time.sleep(3)
            waited += 3
    try:
        cmd = ['python', 'tools/pre_submit.py', 'ops/radius/v218-wrapscan',
               '--base', 'ops/radius/v228-ycand']
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        out = (p.stdout or '') + (p.stderr or '')
        lines = ['$ ' + ' '.join(cmd), '（等锁 %d s）' % waited, out.rstrip(),
                 '[exit] %d' % p.returncode]
        text = '\n'.join(lines) + '\n'
        assert '\r' not in text
        io.open(LOG, 'w', encoding='utf-8', newline='\n').write(text)
        for ln in out.split('\n'):
            if '[S3]' in ln or '[S4]' in ln or '[S6]' in ln or 'RESULT' in ln:
                print(ln.strip())
    finally:
        os.unlink(LOCK)


if __name__ == '__main__':
    main()
