# -*- coding: utf-8 -*-
"""三个隔离探针依次「编译 + 安装 + c4 fixture 实跑」，结果写进 build/_probe_int32.log。

用法: python -u -B build\\cloud24_probe_int32.py
判定: run.out 里出现 `RUN rc=507015` / `vec error` ⇒ 该 int32 向量运算真机不可用；
      `mismatches=0` 且无异常 ⇒ 可用。
"""
import pathlib
import shutil
import subprocess
import sys
import time

OPS = ["adds", "gather", "and"]
FIX = "6000 64 20000 2 ab24_c4_fp32_20000_6000_64_0.126 fp32"
LOG = pathlib.Path("build/_probe_int32.log")
ACCEL = pathlib.Path("2_roxy/cloud24_accel")


def say(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def sh(cmd, tag, timeout=1800):
    say(f"-> {tag}")
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    tail = (p.stdout or "").strip().splitlines()[-6:]
    for t in tail:
        say(f"   | {t[:200]}")
    if p.stderr.strip():
        say(f"   ! {p.stderr.strip().splitlines()[-1][:200]}")
    say(f"<- {tag} rc={p.returncode}")
    return p.returncode


def main():
    LOG.write_text("", encoding="utf-8")
    for op in OPS:
        pkg = f"v777-probe-{op}"
        src = pathlib.Path(f"ops/radius/{pkg}")
        dst = ACCEL / pkg
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
        say(f"=== {pkg} ===")
        rc = sh(f'python -X utf8 -B 2_roxy\\cloud24_accel\\compile.py {pkg}', f"compile {op}")
        if rc != 0:
            say(f"!! {pkg} 编译失败，跳过实跑")
            continue
        sh(f'python -X utf8 -B build\\cloud24_devrun.py {pkg} "{FIX}"', f"devrun {op}")
    say("ALL DONE")


if __name__ == "__main__":
    sys.exit(main())
