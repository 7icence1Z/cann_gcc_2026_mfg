# -*- coding: utf-8 -*-
"""build/_v225_lock.py —— 共享门禁锁（lead 2026-11-18 下发的强制纪律）。

`tools/pre_submit.py` 与 `tools/cell_diff.py` **自己**会写固定路径：
  build/radius_io.exe
  build/cell_diff/case%02d.txt
这两个是**共享缓存、不含内容签名**的夹具。并发跑（我这边 + 另外 2 个建包 agent）
会让其中一个进程读到另一个进程刚写下的 exe/用例文件，读数的症状恰恰是
"和基线一模一样 / 0 差 / PASS"——**方向错误的假绿**（本仓纪律 8.3）。

⇒ 规则：**每次调用 pre_submit.py / cell_diff.py 之前必须拿锁，跑完释放**。
   自己的 A/B 亲测不走锁（它用私有 BUILD 目录 `build/_v225_io/<tag>/`，不碰共享 exe）。

用法：
    import sys, os
    sys.path.insert(0, os.path.join(ROOT, 'build'))
    from _v225_lock import gate_lock
    with gate_lock():
        subprocess.run([sys.executable, 'tools/cell_diff.py', ...])
"""
import contextlib
import os
import time

LOCK = os.path.join('build', '.gate.lock')
OWNER = 'v225lt'


@contextlib.contextmanager
def gate_lock(timeout=1800):
    """互斥锁：抢到才往下走，跑完（含异常）一定释放。timeout 秒后放弃并报错。"""
    t0 = time.time()
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, (str(os.getpid()) + ' ' + OWNER + ' '
                           + time.strftime('%H:%M:%S')).encode())
            os.close(fd)
            break
        except FileExistsError:
            if time.time() - t0 > timeout:
                raise RuntimeError('gate lock timeout（%s 被占用 > %ds）' % (LOCK, timeout))
            time.sleep(3)
    try:
        yield
    finally:
        try:
            os.unlink(LOCK)
        except FileNotFoundError:
            pass


def holder():
    """读一下当前锁的持有者（排障用，不参与判定）。"""
    try:
        with open(LOCK, 'r', encoding='utf-8', errors='replace') as f:
            return f.read().strip()
    except OSError:
        return None
