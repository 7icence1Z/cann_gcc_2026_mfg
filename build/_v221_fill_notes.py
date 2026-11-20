# -*- coding: utf-8 -*-
"""把门禁输出逐字嵌进 NOTES.md §4 的占位行（LF-only 写入 + 自检）。

用法: python build/_v221_fill_notes.py build/_v221_gate_final.log
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTES = os.path.join(ROOT, 'ops', 'radius', 'v221-wrapsorted', 'NOTES.md')
PH = '@@GATE_OUTPUT_PLACEHOLDER@@'


def main():
    log = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'build', '_v221_gate_final.log')
    raw = open(log, 'rb').read()
    assert b'\r\n' not in raw, '%s 有 CRLF' % log
    gate = raw.decode('utf-8').strip('\n')
    data = open(NOTES, 'rb').read()
    assert b'\r\n' not in data, 'NOTES.md 有 CRLF'
    text = data.decode('utf-8')
    assert text.count(PH) == 1, 'placeholder count = %d' % text.count(PH)
    new = text.replace(PH, gate)
    with io.open(NOTES, 'w', encoding='utf-8', newline='\n') as f:
        f.write(new)
    back = open(NOTES, 'rb').read()
    assert b'\r\n' not in back and b'\r' not in back, 'CRLF after write'
    t2 = back.decode('utf-8')
    ctrl = [c for c in t2 if ord(c) < 0x20 and c not in '\n\t']
    assert not ctrl, 'control chars: %r' % ctrl[:8]
    assert 'RESULT: PASS 可以提交' in t2
    print('NOTES.md bytes=%d lines=%d crlf=0 ctrl=0' % (len(back), len(t2.splitlines())))
    return 0


if __name__ == '__main__':
    sys.exit(main())
