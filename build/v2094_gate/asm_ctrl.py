#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""对照实验：证明 asm_c4 的汇编比对**真的能看见入口函数（`radius<>`）的改动**。

做法：拿父包 v2072 复制一份到 build/v2094_gate/_ctrl/，只在入口的 fallback tiling 建表里
把 `tiling_data.qblk = tvQblk;` 改成 `tiling_data.qblk = tvQblk + 1u;`（一个 token 级改动，
位置与 L2b 同一段代码），然后跑 c4 组的汇编比对。

预期：**必须不同**。若仍然逐字相同 ⇒ 该仪器对入口改动是盲的，不能用来给 c4 下结论。
"""
import io
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import importlib.util


def _load(p, n):
    spec = importlib.util.spec_from_file_location(n, p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ASM = _load(os.path.join(HERE, 'asm_c4.py'), 'asm_c4')
ROOT = ASM.ROOT
CTRL = os.path.join(HERE, '_ctrl')
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo')


def main():
    if os.path.isdir(CTRL):
        shutil.rmtree(CTRL)
    shutil.copytree(SRC, CTRL)
    kp = os.path.join(CTRL, 'op_kernel', 'radius.cpp')
    t = io.open(kp, 'r', encoding='utf-8', newline='').read()
    old = 'tiling_data.qblk       = tvQblk;'
    assert t.count(old) == 1, '锚点不唯一'
    t = t.replace(old, 'tiling_data.qblk       = tvQblk + 1u;')
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)

    ASM.PKG = {'child': CTRL, 'parent': SRC}
    others = [k for k in ASM.INSTS if k != 'c4']
    for k in others:
        ASM.INSTS.pop(k)
    print('=== 对照：父包 vs 父包+入口一处 `+1u`（应"不同"；若"相同"则仪器盲） ===')
    rc = ASM.main()
    print('')
    print('对照结论：%s' % ('仪器对入口改动敏感 ✓' if rc != 0 else '仪器对入口改动**盲** ❌'))
    return 0 if rc != 0 else 1


if __name__ == '__main__':
    sys.exit(main())
