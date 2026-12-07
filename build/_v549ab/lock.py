# -*- coding: utf-8 -*-
"""DevLab 机器锁：`up/build/poll` 之前必须原子占锁，`poll` 出 SUCCESS/BUILD DONE 后释放。

    python -X utf8 -B build/_v549ab/lock.py acq [超时秒=600]     # 原子创建 build/.devlab_lock
    python -X utf8 -B build/_v549ab/lock.py rel                 # 释放
    python -X utf8 -B build/_v549ab/lock.py st                  # 看当前锁与持有者
占锁者写进文件内容（pid+time+who），便于别人判断是不是僵尸锁（>20 min 视为过期，可强拆）。
"""
import os
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
LOCK = ROOT / "build" / ".devlab_lock"
STALE = 1200
# ⚠️ 16:5x 教训：`who` 曾经在这里**硬编码成 "ubdeep"**，于是别的代理用这个脚本占锁也写成 `who=ubdeep`
# ⇒ 台账里根本分不出谁占的。现在一律取 `WR_WHO` / `DSH_AGENT` 环境变量，取不到就写 `unknown`。
WHO = os.environ.get("WR_WHO") or os.environ.get("DSH_AGENT") or "unknown"


def acq(timeout=600):
    t0 = time.time()
    while True:
        try:
            fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            os.write(fd, ("pid=%d at=%s who=%s op=%s\n"
                          % (os.getpid(), time.strftime("%H:%M:%S"), WHO,
                             " ".join(sys.argv[3:]) or "unspecified")).encode())
            os.close(fd)
            print("LOCK ok %s" % LOCK)
            return 0
        except FileExistsError:
            age = time.time() - LOCK.stat().st_mtime
            if age > STALE:
                print("LOCK 过期 %.0fs，强拆" % age)
                try:
                    LOCK.unlink()
                except OSError:
                    pass
                continue
            if time.time() - t0 > timeout:
                print("LOCK 等待超时 %ds，持有者：%r" % (timeout, LOCK.read_text(errors="replace").strip()))
                return 1
            time.sleep(3)


def rel():
    try:
        LOCK.unlink()
        print("LOCK released")
    except FileNotFoundError:
        print("LOCK 本来就没有")
    return 0


def st():
    if LOCK.exists():
        age = time.time() - LOCK.stat().st_mtime
        print("LOCK held %.0fs: %r" % (age, LOCK.read_text(errors="replace").strip()))
    else:
        print("LOCK free")
    return 0


if __name__ == "__main__":
    op = sys.argv[1] if len(sys.argv) > 1 else "st"
    if op == "acq":
        sys.exit(acq(int(sys.argv[2]) if len(sys.argv) > 2 else 600))
    if op == "rel":
        sys.exit(rel())
    sys.exit(st())
