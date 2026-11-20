#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""build/research/dmawrite/run_sim.py —— 两件本地验收的执行器

  ① sim.cpp        ：纯逻辑（拼块 / 32 B 取整 / 归属区间），独立 g++ 编译，不碰 kernel 源
  ② eqv_main.inc   ：等价性对拍，把 **v329 的 [CORE] 真代码** 抽出来 + 模拟 UB/DataCopy，
                     与逐槽标量路逐元素比对（含多核拼块）

用法：
  python -B build/research/dmawrite/run_sim.py
  python -B build/research/dmawrite/run_sim.py --kernel ops/radius/v329-dmawrite/op_kernel/radius.cpp

产物：sim.log / eqv.log（都写到本目录），退出码 0 = 两份都 PASS。
注意：源文件一律 newline='\\n' 落盘（Windows 上 Path.write_text 默认 CRLF）。
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import radius_hostsim as H          # noqa: E402  只借用 PRELUDE/HELPER/HALF_REF/extract_core

BUILD = HERE / '_build'
CXX = os.environ.get('CXX', 'g++')

# 控制台是 GBK 时，打印 '⇒' 这类字符会 UnicodeEncodeError；统一按 UTF-8 输出（且不因编码中断）。
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass


def run(cmd, out_path):
    print('$ ' + ' '.join(str(c) for c in cmd))
    r = subprocess.run([str(c) for c in cmd], cwd=str(HERE), capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    txt = (r.stdout or '') + (r.stderr or '')
    out_path.write_text(txt, encoding='utf-8', newline='\n')
    print(txt.rstrip())
    print('  -> %s (exit %d)' % (out_path.name, r.returncode))
    return r.returncode


def build_sim():
    print('=' * 78)
    print('① 纯逻辑验收 sim.cpp')
    print('=' * 78)
    rc = run([CXX, '-O2', '-std=c++17', '-o', 'sim.exe', 'sim.cpp'], HERE / 'sim_build.log')
    if rc != 0:
        return rc
    return run([str(HERE / 'sim.exe')], HERE / 'sim.log')


def build_eqv(kernel):
    print()
    print('=' * 78)
    print('② 等价性对拍 eqv（真 CORE 代码 + 模拟 UB/DataCopy）')
    print('=' * 78)
    core = H.extract_core(str(kernel))
    inc = (HERE / 'eqv_main.inc').read_text(encoding='utf-8')
    src = (H.PRELUDE + H.HELPER + H.HALF_REF + core +
           '\n// ==== 下面是 build/research/dmawrite/eqv_main.inc 的内容 ====\n' + inc)
    BUILD.mkdir(parents=True, exist_ok=True)
    full = BUILD / 'eqv_full.cpp'
    with open(full, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    print('装配 %s（%d 行，CORE 段 %d 字符）' % (full.name, src.count('\n') + 1, len(core)))
    rc = run([CXX, '-O2', '-std=c++17', '-o', 'eqv.exe', str(full)], HERE / 'eqv_build.log')
    if rc != 0:
        return rc
    return run([str(HERE / 'eqv.exe')], HERE / 'eqv.log')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kernel', default=str(ROOT / 'ops/radius/v329-dmawrite/op_kernel/radius.cpp'))
    ap.add_argument('--skip-sim', action='store_true')
    ap.add_argument('--skip-eqv', action='store_true')
    a = ap.parse_args()
    bad = 0
    if not a.skip_sim:
        bad |= 1 if build_sim() != 0 else 0
    if not a.skip_eqv:
        bad |= 2 if build_eqv(a.kernel) != 0 else 0
    print()
    print('总判定：%s' % ('PASS（sim 与 eqv 全绿）' if bad == 0 else 'FAIL（见上）'))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
