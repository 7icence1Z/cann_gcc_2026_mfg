# -*- coding: utf-8 -*-
"""构建 ops/radius/v2599-c4cellub：从 v2571-yub 整目录复制，只做「去注释」这一件无损事。

为什么：4 文件合计已 394711 B（限 386 KB = 395264 B），要塞进 ~18 KB 新内核，
必须先把注释腾出来。去注释**保留行数**（注释内容清空、行不删）⇒ 行号与父包逐行一一对应，
NOTES 里可以继续按父包行号引用（本仓行号口径坑很多，见 AGENTS §7）。
"""
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2571-yub')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2599-c4cellub')


def strip_line(line, state):
    """返回去注释后的行。state 是单元素 list，元素 'code'/'block'/'str'/'chr'。"""
    out = []
    i, L = 0, len(line)
    st = state[0]
    while i < L:
        c = line[i]
        if st == 'block':
            if c == '*' and i + 1 < L and line[i + 1] == '/':
                st = 'code'
                i += 2
            else:
                i += 1
            continue
        if st in ('str', 'chr'):
            q = '"' if st == 'str' else "'"
            out.append(c)
            if c == '\\' and i + 1 < L:
                out.append(line[i + 1])
                i += 2
                continue
            if c == q:
                st = 'code'
            i += 1
            continue
        # code
        if c == '/' and i + 1 < L and line[i + 1] == '/':
            if 'CORE-' in line[i:]:     # [CORE-BEGIN]/[CORE-END] 是 hostsim 的抽取标记，必须原样保留
                out.append(line[i:])
            break
        if c == '/' and i + 1 < L and line[i + 1] == '*':
            st = 'block'
            i += 2
            continue
        if c == '"':
            st = 'str'
            out.append(c)
            i += 1
            continue
        if c == "'":
            st = 'chr'
            out.append(c)
            i += 1
            continue
        out.append(c)
        i += 1
    state[0] = st
    return ''.join(out).rstrip()


def main():
    if os.path.isdir(DST):
        sys.stderr.write('目标已存在，先删: %s\n' % DST)
        return 1
    shutil.copytree(SRC, DST)
    tot_before = tot_after = 0
    for dirpath, _dn, fns in os.walk(DST):
        for fn in fns:
            p = os.path.join(dirpath, fn)
            b = open(p, 'rb').read()
            tot_before += len(b)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    src = io.open(kp, encoding='utf-8', newline='').read()
    assert '\r' not in src
    lines = src.split('\n')
    state = ['code']
    out = [strip_line(l, state) for l in lines]
    txt = '\n'.join(out)
    assert state[0] == 'code', '未闭合的块注释/字符串'
    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    # NOTES.md 也去注释没意义，保持原样
    n_b, n_a = 0, 0
    for dirpath, _dn, fns in os.walk(DST):
        for fn in fns:
            p = os.path.join(dirpath, fn)
            n_a += len(open(p, 'rb').read())
    four = 0
    for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
                'op_host/radius.cpp', 'op_kernel/radius.cpp'):
        sz = os.path.getsize(os.path.join(DST, rel))
        four += sz
        print('  %-28s %8d B' % (rel, sz))
    print('4 文件合计 (before strip) 394711 B -> (after strip) %d B  (limit 395264)' % four)
    print('整目录 %d -> %d B' % (tot_before, n_a))
    print('行数 %d -> %d' % (len(lines), len(txt.split('\n'))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
