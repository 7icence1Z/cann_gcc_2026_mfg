# -*- coding: utf-8 -*-
"""[v228] 把 build/_v228_03_gate.log 里的门禁原文注入 NOTES.md 的 @@GATE_OUTPUT_HERE@@。

只保留 pre_submit.py 自己的输出（从 `$ python tools/pre_submit.py ...` 到 `[exit] ...`），
锁提示（"拿到锁 ..."）不进去 —— 那是驱动脚本自己的话。
写盘前断言：占位符恰好 1 个、LF-only、无 0x00-0x1F 控制字符（除 \n \t）。
"""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, 'build', '_v228_03_gate.log')
NOTES = os.path.join(ROOT, 'ops', 'radius', 'v228-ycand', 'NOTES.md')
MARK = '@@GATE_OUTPUT_HERE@@'


def main():
    raw = io.open(LOG, 'r', encoding='utf-8').read()
    assert '\r' not in raw, '门禁日志本身含 CR'
    lines = raw.split('\n')
    keep = []
    started = False
    for ln in lines:
        if ln.startswith('$ python tools/pre_submit.py'):
            started = True
        if not started:
            continue
        keep.append(ln)
        if ln.startswith('[exit]'):
            break
    assert keep, '日志里没找到 pre_submit 输出'
    block = '\n'.join(keep).rstrip('\n')
    assert 'RESULT:' in block, '缺 RESULT 行'
    assert block.count('@@') == 0

    notes = io.open(NOTES, 'r', encoding='utf-8').read()
    n = notes.count(MARK)
    assert n == 1, '占位符出现 %d 次（期望 1）' % n
    out = notes.replace(MARK, block)

    # 体检
    bad_cr = out.count('\r')
    ctrl = sorted({ord(c) for c in out if ord(c) < 0x20 and c not in '\n\t'})
    assert bad_cr == 0, 'CR = %d' % bad_cr
    assert not ctrl, '控制字符: %s' % ctrl
    io.open(NOTES, 'w', encoding='utf-8', newline='\n').write(out)

    data = open(NOTES, 'rb').read()
    print('注入 %d 行门禁原文' % len(keep))
    print('NOTES.md  %d B  md5 %s  CR=%d  ctrl=%s  行数=%d'
          % (len(data), hashlib.md5(data).hexdigest().upper(),
             data.count(b'\r\n'), ctrl, out.count('\n')))


if __name__ == '__main__':
    main()
