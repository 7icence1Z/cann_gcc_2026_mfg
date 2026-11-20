"""唯一发炮入口：强制"相邻两次提交 >= 30 min"（用户 2026-11-17 过夜硬性要求），并留台账。

用法:
    python build/fire.py <变体目录> [--wait 300] [--tag xxx]

行为:
  1) 读 build/last_submit.txt（ISO 时间；不存在视为很久以前）
  2) 若 now < last + 30min + 20s 余量 ⇒ 就地 sleep 到点（打印等多久），绝不提前发
  3) 调 tools/cannjudge.py submit，日志 tee 到 build/shot_<tag>.log
  4) 提交成功后立刻把本次时间写回 build/last_submit.txt（**发炮前先写 ack 文件，
     避免 submit 崩了但时间戳没落地导致下一次提前发**）
  5) 把 时间/目录/结果尾部 追加到 ops/radius/SHOTS.md

设计要点：时间戳在**调用 submit 之前**写入并 fsync ⇒ 即使 submit 进程被杀，下一次也不会
因为"不知道发过"而提前发。宁可多等半小时，不可提前一次。
"""
import argparse
import datetime as dt
import io
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAMP = ROOT / "build" / "last_submit.txt"
SHOTS = ROOT / "ops" / "radius" / "SHOTS.md"
GAP_S = 30 * 60
MARGIN_S = 20


def now() -> dt.datetime:
    return dt.datetime.now().astimezone()


def read_last() -> dt.datetime | None:
    if not STAMP.exists():
        return None
    try:
        return dt.datetime.fromisoformat(io.open(STAMP, encoding="utf-8").read().strip())
    except Exception:
        return None


def write_stamp(when: dt.datetime) -> None:
    STAMP.parent.mkdir(parents=True, exist_ok=True)
    with io.open(STAMP, "w", encoding="utf-8", newline="\n") as f:
        f.write(when.isoformat(timespec="seconds") + "\n")
        f.flush()
        os.fsync(f.fileno())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("variant", help="变体目录，如 ops/radius/v110-vec")
    ap.add_argument("--wait", type=int, default=300, help="cannjudge 的 --wait 秒数")
    ap.add_argument("--tag", default=None, help="日志标签，默认取变体目录名")
    ap.add_argument("--dry-run", action="store_true", help="只打印时间账，不发")
    a = ap.parse_args()

    tag = a.tag or Path(a.variant).name
    last = read_last()
    t = now()
    if last is not None:
        earliest = last + dt.timedelta(seconds=GAP_S + MARGIN_S)
        if t < earliest:
            wait = int((earliest - t).total_seconds())
            print(f"[fire] last={last.isoformat(timespec='seconds')}  "
                  f"earliest={earliest.isoformat(timespec='seconds')}  sleep={wait}s", flush=True)
            time.sleep(wait)
            t = now()
        else:
            print(f"[fire] last={last.isoformat(timespec='seconds')}  gap="
                  f"{int((t - last).total_seconds())}s >= {GAP_S}s OK", flush=True)
    else:
        print("[fire] 无历史时间戳，视为首次", flush=True)

    print(f"[fire] now={t.isoformat(timespec='seconds')}  variant={a.variant}", flush=True)
    if a.dry_run:
        return 0

    # 先落时间戳（宁可保守），再发炮
    write_stamp(t)
    log = ROOT / "build" / f"shot_{tag}.log"
    cmd = [sys.executable, str(ROOT / "tools" / "cannjudge.py"), "submit",
           "--problem", "6af1ca066bd0f9be379a6c84", "--dir", a.variant, "--wait", str(a.wait)]
    print("[fire] " + " ".join(cmd), flush=True)
    with io.open(log, "w", encoding="utf-8", newline="\n") as f:
        p = subprocess.run(cmd, cwd=str(ROOT), stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        f.write(p.stdout or "")
        f.flush()
    tail = "\n".join((p.stdout or "").splitlines()[-6:])
    print("[fire] rc=", p.returncode, flush=True)
    print(tail, flush=True)

    SHOTS.parent.mkdir(parents=True, exist_ok=True)
    header = not SHOTS.exists()
    with io.open(SHOTS, "a", encoding="utf-8", newline="\n") as f:
        if header:
            f.write("# 发炮台账（相邻间隔 >= 30 min，过夜硬性）\n\n")
            f.write("| 时间(+08:00) | 变体 | rc | 结果尾部 |\n|---|---|---|---|\n")
        flat = tail.replace("|", "\\|").replace("\n", " / ")
        f.write(f"| {t.isoformat(timespec='seconds')} | `{a.variant}` | {p.returncode} | {flat} |\n")
    return p.returncode


if __name__ == "__main__":
    sys.exit(main())
