# -*- coding: utf-8 -*-
"""共享门禁锁（v229 版）：pre_submit.py / cell_diff.py 会写固定路径
build/radius_io.exe + build/cell_diff/*，并发跑会串味（给出方向错误的假 PASS）。

用法：
    from _v229_lock import gate_lock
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
            os.write(fd, (str(os.getpid()) + ' v229pystart ' +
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
