# -*- coding: utf-8 -*-
"""[v226] 共享门禁锁：pre_submit.py / cell_diff.py 自己会写固定路径
    build/radius_io.exe 与 build/cell_diff/case%02d.txt（无内容签名、并发会串味，
    AGENTS.md §8.3 的症状恰恰是"和基线一模一样"⇒ 假 PASS）。

    用法：
        from _v226_lock import gate_lock
        with gate_lock():
            subprocess.run([...tools/pre_submit.py...])

    互斥实现 = O_CREAT|O_EXCL 建 build/.gate.lock；锁内写 pid + 标签 + 时间。
    拿锁后跑完由 contextmanager 在 finally 里 unlink（异常也释放）。
"""
import contextlib
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, 'build', '.gate.lock')


@contextlib.contextmanager
def gate_lock(timeout=1800, tag='v226px'):
    t0 = time.time()
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, (str(os.getpid()) + ' ' + tag + ' ' +
                          time.strftime('%H:%M:%S')).encode())
            os.close(fd)
            break
        except FileExistsError:
            if time.time() - t0 > timeout:
                raise RuntimeError('gate lock timeout: %s' % LOCK)
            time.sleep(3)
    try:
        yield LOCK
    finally:
        try:
            os.unlink(LOCK)
        except FileNotFoundError:
            pass


if __name__ == '__main__':
    with gate_lock() as p:
        print('lock ok:', p)
        time.sleep(0.2)
    print('lock released')
