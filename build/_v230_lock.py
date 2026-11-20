# -*- coding: utf-8 -*-
"""[v230] 共享门禁锁：pre_submit.py / cell_diff.py 会写固定路径
build/radius_io.exe + build/cell_diff/*，并发跑会串味（给出方向错误的假 PASS / 假 0 差）。

用法：
    from _v230_lock import gate_lock
    with gate_lock():
        subprocess.run([... pre_submit.py ...])
"""
import contextlib
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOCK = os.path.join(HERE, '.gate.lock')


@contextlib.contextmanager
def gate_lock(timeout=3600):
    t0 = time.time()
    waited = 0.0
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, (str(os.getpid()) + ' v230wrapexcl ' +
                          time.strftime('%H:%M:%S')).encode())
            os.close(fd)
            break
        except FileExistsError:
            if time.time() - t0 > timeout:
                raise RuntimeError('gate lock timeout: %s' % LOCK)
            waited += 3.0
            time.sleep(3)
    try:
        yield waited
    finally:
        try:
            os.unlink(LOCK)
        except FileNotFoundError:
            pass
