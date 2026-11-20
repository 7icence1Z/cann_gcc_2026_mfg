# -*- coding: utf-8 -*-
"""_migrate.py — 把 handoff/ 重整成 ours/（我们自己的）+ gpt/（对方唯一可写区）。

只做搬移与清空，不改内容；文档内容随后单独重写。
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))          # = handoff/
OURS = os.path.join(ROOT, 'ours')
GPT = os.path.join(ROOT, 'gpt')
PKG = os.path.join(ROOT, 'gpt-radius-research-20261120', 'package')
OLD_OUT = os.path.join(ROOT, 'radius-gpt')
ARCH = os.path.join(OURS, '_archive')


def log(*a):
    print(*a)


def mv(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst):
        raise SystemExit('目标已存在: %s' % dst)
    shutil.move(src, dst)
    log('  mv %s -> %s' % (os.path.relpath(src, ROOT), os.path.relpath(dst, ROOT)))


def main():
    if not os.path.isdir(PKG):
        raise SystemExit('找不到 %s' % PKG)
    for d in (OURS, GPT, ARCH):
        os.makedirs(d, exist_ok=True)

    log('[1] package -> ours/')
    for name in sorted(os.listdir(PKG)):
        mv(os.path.join(PKG, name), os.path.join(OURS, name))

    log('[2] _live -> ours/_live')
    if os.path.isdir(os.path.join(ROOT, '_live')):
        mv(os.path.join(ROOT, '_live'), os.path.join(OURS, '_live'))

    log('[3] 旧交付物 -> ours/_archive')
    if os.path.isdir(OLD_OUT):
        for name in sorted(os.listdir(OLD_OUT)):
            dst = os.path.join(GPT, 'PROMPT_给GPT.md') if name.startswith('PROMPT') else \
                  os.path.join(ARCH, name)
            mv(os.path.join(OLD_OUT, name), dst)
    for name in ('_mk_pkg.py', '_pack.py', '_fetch.log'):
        p = os.path.join(ROOT, name)
        if os.path.isfile(p):
            mv(p, os.path.join(ARCH, name))

    log('[4] 清空临时物')
    for name in ('_t',):
        p = os.path.join(ROOT, name)
        if os.path.isdir(p):
            shutil.rmtree(p)
            log('  rm %s/' % name)
    for name in ('gpt-radius-research-20261120', 'radius-gpt'):
        p = os.path.join(ROOT, name)
        if os.path.isdir(p):
            for r, ds, fs in os.walk(p):
                if fs:
                    raise SystemExit('非空，未清: %s' % r)
            shutil.rmtree(p)
            log('  rm %s/' % name)

    log('[5] gpt/ 骨架')
    for sub in ('tools', 'report', 'patches', 'scratch'):
        os.makedirs(os.path.join(GPT, sub), exist_ok=True)
        log('  mk gpt/%s' % sub)

    log('')
    log('done. handoff/ 顶层: %s' % sorted(os.listdir(ROOT)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
