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
PKG = os.path.join(ROOT, 'ops', 'radius', 'v170-hostwin')
SRC = os.path.join(PKG, 'op_host', 'radius.cpp')
STUB = os.path.join(HERE, 'stub')
# B 态需要在**同样的相对路径**下编译（源文件里 include "../op_kernel/*.h"）⇒ 搭一棵影子树
SHADOW = os.path.join(HERE, 'gen', 'shadow')
SHADOW_SRC = os.path.join(SHADOW, 'op_host', 'radius.cpp')


def run(tag, src, extra=None):
    cmd = ['g++', '-fsyntax-only', '-std=c++17', '-Wall', '-Wextra',
           '-I', STUB, '-I', os.path.join(ROOT, 'ops', 'radius', 'v170-hostwin')]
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


def main():
    if not os.path.isfile(SRC):
        print('缺源文件', SRC)
        return 1
    text = open(SRC, encoding='utf-8').read()
    ok_a = run('A 默认态', SRC)

    on = text.replace('#define RADIUS_PROBE_SPIN_US 0', '#define RADIUS_PROBE_SPIN_US 500')
    on = on.replace('#define RADIUS_CPU_PROBE 0', '#define RADIUS_CPU_PROBE 1')
    if on == text:
        print('!! 开关行没找到，B 态检查跳过')
        return 0 if ok_a else 1
    # 影子树：把两份真头文件放到相对位置，让 "../op_kernel/xxx.h" 照常解析
    os.makedirs(os.path.join(SHADOW, 'op_kernel'), exist_ok=True)
    os.makedirs(os.path.join(SHADOW, 'op_host'), exist_ok=True)
    for h in ('radius_tiling.h', 'tiling_key_radius.h'):
        shutil.copyfile(os.path.join(PKG, 'op_kernel', h), os.path.join(SHADOW, 'op_kernel', h))
    with open(SHADOW_SRC, 'w', encoding='utf-8', newline='\n') as f:
        f.write(on)
    ok_b = run('B 探针全开', SHADOW_SRC)

    print()
    if ok_a and ok_b:
        print('HOST SYNTAX PASS（两态都过；注意：桩不等于真头文件）')
        return 0
    print('HOST SYNTAX FAIL')
    return 1


if __name__ == '__main__':
    sys.exit(main())
