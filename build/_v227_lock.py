# -*- coding: utf-8 -*-
"""共享门禁锁（纪律 8.3：pre_submit.py / cell_diff.py 会写固定路径的共享缓存，
并发跑会给出方向错误的假 PASS / 假 0 差）。

用法：
    from _v227_lock import gate_lock
    with gate_lock():
        subprocess.run([... pre_submit.py ...])
"""
import contextlib
import os
import time

LOCK = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.gate.lock')


@contextlib.contextmanager
def gate_lock(timeout=2400):
    t0 = time.time()
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, (str(os.getpid()) + ' v227pxk ' +
                          time.strftime('%H:%M:%S')).encode())
            os.close(fd)
            break
        except FileExistsError:
            if time.time() - t0 > timeout:
                raise RuntimeError('gate lock timeout: %s' % LOCK)
            time.sleep(3)
    try:
        yield
    finally:
        try:
            os.unlink(LOCK)
        except FileNotFoundError:
            pass
