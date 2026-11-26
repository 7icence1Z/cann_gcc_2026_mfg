#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""[v170-hostwin] op_host/radius.cpp 的**语法级**自检。

为什么需要它：本机没有 CANN 工具链（无 acl/acl.h、无 gert 头），op_host 无法真编译；
而 op_host 一旦编译失败，整炮 8 格全 0。这里用一套"形状桩"把**语法、类型、自身的 API 用法**
过一遍 g++（桩不是真头文件，通过 ≠ 真机编译通过，但能抓掉拼写/类型/控制流的硬错）。

覆盖两态：
  A) 默认态（探针全关）—— 这是会一直射炮的形态
  B) 探针全开（RADIUS_CPU_PROBE=1 / RADIUS_PROBE_SPIN_US=500）—— 需要时才射
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
STUB = os.path.join(HERE, 'stub')

# 2026-11-25 参数化：原版把 PKG 硬编码成 v170-hostwin ⇒ 传任何包进来它都在检查 v170，
# 打出的 PASS 与参数无关（v1025-bdopt 被这个假 PASS 误导过一次）。
# 现在：不带参数 = 老行为（v170-hostwin）；带参数 = 按包名或路径逐个检查。
# 注意本脚本只过 `-fsyntax-only` + stub 头，**桩通过 ≠ 真机编译通过**。
DEFAULT_PKG = 'v170-hostwin'
PKG = os.path.join(ROOT, 'ops', 'radius', DEFAULT_PKG)   # 由 main() 覆盖
# B 态需要在**同样的相对路径**下编译（源文件里 include "../op_kernel/*.h"）⇒ 搭一棵影子树
SHADOW = os.path.join(HERE, 'gen', 'shadow')             # 由 main() 按包名分目录


def run(tag, src, extra=None):
    cmd = ['g++', '-fsyntax-only', '-std=c++17', '-Wall', '-Wextra',
           '-I', STUB, '-I', PKG]
    if extra:
        cmd += extra
    cmd.append(src)
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    ok = (p.returncode == 0)
    print('[%s] %s' % (tag, 'PASS' if ok else 'FAIL rc=%d' % p.returncode))
    if p.stderr.strip():
        lines = [ln for ln in p.stderr.splitlines() if 'warning:' in ln or 'error:' in ln]
        for ln in lines[:24]:
            print('    ' + ln.replace(ROOT + os.sep, ''))
        if len(lines) > 24:
            print('    ...（共 %d 行，只列前 24）' % len(lines))
    return ok


def check_one():
    global PKG, SHADOW
    src = os.path.join(PKG, 'op_host', 'radius.cpp')
    if not os.path.isfile(src):
        print('缺源文件 %s' % src)
        return False
    print('---- %s ----' % os.path.relpath(PKG, ROOT))
    text = open(src, encoding='utf-8').read()
    ok_a = run('A 默认态', src)

    on = text.replace('#define RADIUS_PROBE_SPIN_US 0', '#define RADIUS_PROBE_SPIN_US 500')
    on = on.replace('#define RADIUS_CPU_PROBE 0', '#define RADIUS_CPU_PROBE 1')
    if on == text:
        print('!! 开关行没找到，B 态检查跳过')
        return ok_a
    shadow_src = os.path.join(SHADOW, 'op_host', 'radius.cpp')
    # 影子树：把两份真头文件放到相对位置，让 "../op_kernel/xxx.h" 照常解析
    os.makedirs(os.path.join(SHADOW, 'op_kernel'), exist_ok=True)
    os.makedirs(os.path.join(SHADOW, 'op_host'), exist_ok=True)
    for h in ('radius_tiling.h', 'tiling_key_radius.h'):
        shutil.copyfile(os.path.join(PKG, 'op_kernel', h), os.path.join(SHADOW, 'op_kernel', h))
    with open(shadow_src, 'w', encoding='utf-8', newline='\n') as f:
        f.write(on)
    ok_b = run('B 探针全开', shadow_src)
    return ok_a and ok_b


def main():
    global PKG, SHADOW
    names = [a for a in sys.argv[1:] if not a.startswith('-')] or [DEFAULT_PKG]
    ok_all = True
    for name in names:
        if os.path.isdir(name):
            PKG = os.path.abspath(name)
        else:
            PKG = os.path.join(ROOT, 'ops', 'radius', name)
        SHADOW = os.path.join(HERE, 'gen', 'shadow', os.path.basename(PKG))
        ok_all = check_one() and ok_all

    print()
    print('HOST SYNTAX %s（桩不等于真头文件）' % ('PASS' if ok_all else 'FAIL'))
    return 0 if ok_all else 1


if __name__ == '__main__':
    sys.exit(main())
