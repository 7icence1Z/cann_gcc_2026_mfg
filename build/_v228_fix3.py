# -*- coding: utf-8 -*-
"""把 NOTES §4.5 的 C 组块换成 `build/_v228_05_edge.log` 的**逐字**原文
（两包各九条，不再手工对齐空白）。"""
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, 'build', '_v228_05_edge.log')
NOTES = os.path.join(ROOT, 'ops', 'radius', 'v228-ycand', 'NOTES.md')


def section(lines, name):
    start = None
    for i, ln in enumerate(lines):
        if ln.startswith('==== kernel = ' + name + ' '):
            start = i
            break
    assert start is not None, name
    for j in range(start, len(lines)):
        if lines[j].startswith('EDGE RESULT:'):
            return lines[start:j + 1]
    raise AssertionError('no result line for ' + name)


def main():
    raw = io.open(LOG, 'r', encoding='utf-8').read()
    assert '\r' not in raw
    lines = raw.split('\n')
    v228 = section(lines, 'v228')
    v218 = section(lines, 'v218')
    assert 'EDGE RESULT: PASS' in v228[-1] and 'EDGE RESULT: PASS' in v218[-1]

    new = ('C1) v228（本包）九条退化/边界，逐字：\n\n'
           '```\n' + '\n'.join(v228) + '\n```\n\n'
           'C2) 同一个探针跑 v218（底座）九条，逐字 —— 证明探针**能**分辨这两包，不是"恒 OK"：\n\n'
           '```\n' + '\n'.join(v218) + '\n```\n\n')

    notes = io.open(NOTES, 'r', encoding='utf-8').read()
    a = notes.index('```\n[v228] kernel md5 = 2FE6')
    b = notes.index('要点：')
    out = notes[:a] + new + notes[b:]
    assert '\r' not in out
    ctrl = sorted({ord(c) for c in out if ord(c) < 0x20 and c not in '\n\t'})
    assert not ctrl, ctrl
    io.open(NOTES, 'w', encoding='utf-8', newline='\n').write(out)
    print('C 组已换成逐字原文：v228 %d 行 / v218 %d 行；NOTES = %d B'
          % (len(v228), len(v218), len(out.encode('utf-8'))))


if __name__ == '__main__':
    main()
