# -*- coding: utf-8 -*-
"""[v228] 门禁跑一次（拿锁 build/.gate.lock，跑完删锁）。

    锁协议（任务书要求）：os.open(LOCK, os.O_CREAT|os.O_EXCL|os.O_WRONLY)，
    失败 sleep(3) 重试；跑完 os.unlink。

    命令固定为：
      python tools/pre_submit.py ops/radius/v228-ycand --base ops/radius/v218-wrapscan

    预期：S1/S2/S3 PASS；S4/S6 **FAIL**——因为 tools/radius_ref.py 里没有
    "候选池 = y" 这一格（本包不改 ref）。原始输出逐字写 build/_v228_03_gate.log。
"""
import io
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, 'build', '.gate.lock')
LOG = os.path.join(ROOT, 'build', '_v228_03_gate.log')
CMD = [sys.executable, 'tools/pre_submit.py', 'ops/radius/v228-ycand',
       '--base', 'ops/radius/v218-wrapscan']


def acquire():
    waited = 0
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, (time.strftime('%Y-%m-%d %H:%M:%S') + ' v228\n').encode())
            os.close(fd)
            return waited
        except FileExistsError:
            time.sleep(3)
            waited += 3
            if waited > 1800:
                raise SystemExit('等锁超过 1800 s，放弃（别人占用 %s）' % LOCK)


def main():
    waited = acquire()
    print('拿到锁 %s（等了 %d s）' % (LOCK, waited))
    try:
        env = dict(os.environ)
        env['PYTHONIOENCODING'] = 'utf-8'
        t0 = time.time()
        p = subprocess.run(CMD, cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', env=env)
        dt = time.time() - t0
        text = (p.stdout or '')
        if p.stderr:
            text += '\n[stderr]\n' + p.stderr
        head = '$ %s\n' % ' '.join(['python'] + CMD[1:])
        text = head + text
        text += '\n[exit] %d   [elapsed] %.1f s\n' % (p.returncode, dt)
        assert '\r' not in text
        with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text)
        print(text, end='')
        print('WROTE', LOG)
        return p.returncode
    finally:
        try:
            os.unlink(LOCK)
            print('已释放锁')
        except OSError as e:
            print('释放锁失败: %r' % e)


if __name__ == '__main__':
    sys.exit(main())
