# -*- coding: utf-8 -*-
"""v348 = v347 的**单变量**回退：把两条稠密路的块宽压回 `NB = 2048`（第 147 炮 `507035` 的嫌疑面）。

依据（lead 05:10 给的读数 + r1 审计的 `[存疑]` 行）：
  v332（第 140/144 炮 8/8 Pass）块宽 NB = 2048 ⇒ `Gather` 字节偏移上限 `(2048-1)*DD*4`
        = 16376 B (DD=2) / **24564 B** (DD=3)  ← 真机已证包线
  v340（第 147 炮 `ACL error 507035`）NB = 4864 / 3840 ⇒ 38904 B / **46068 B**  ← 超包线
  本包（v347 原样）fp16 稠密 GrdChunkH NB = 4096/2944 ⇒ 32760 / 35316 B  ← 也超
                        继承 fp32 GrdChunk  NB = 4864/3840 ⇒ 38904 / 46068 B ← 也超
⇒ 单变量 = 两条路的 NB 全部置 2048，其余一个字符不动（探针、掩码、位序、落写、块序全同）。
"""
import hashlib
import io
import sys

P = 'ops/radius/v348-densefp16nb2048/op_kernel/radius.cpp'
REPS = [
    ('    enum { NB = (DD == 3) ? 3840 : 4864 };   // 73.8% / 75.8%\n',
     '    enum { NB = 2048 };                            '
     '// [v348] 第 147 炮 507035 ⇒ 块宽回退到 v332 已证值；偏移上限 16376/24564 B\n', 1, 'fp32-NB'),
    ('    enum { NB = (DD == 3) ? 2944 : 4096 };   // UB 68.3% / 71.2%\n',
     '    enum { NB = 2048 };                            '
     '// [v348] 同上一处：fp16 稠密路的块宽也压回 2048（32 B = 16 half ⇒ 仍整除）\n', 1, 'fp16-NB'),
]


def main():
    s = io.open(P, encoding='utf-8', newline='').read()
    print('before md5 %s  %d B' % (hashlib.md5(s.encode('utf-8')).hexdigest().upper(),
                                   len(s.encode('utf-8'))))
    for old, new, want, tag in REPS:
        n = s.count(old)
        if n != want:
            print('  !! %s 锚点 %d 次（期望 %d）' % (tag, n, want))
            return 1
        s = s.replace(old, new)
        print('  ok  %s' % tag)
    s = s.replace('\r\n', '\n')
    with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    b = s.encode('utf-8')
    print('after  md5 %s  %d B  crlf %d  lines %d' % (hashlib.md5(b).hexdigest().upper(),
                                                      len(b), s.count('\r\n'), s.count('\n')))
    for tag, pat in (('GrdChunkH NB', 'enum { NB = 2048; }'), ('旧值残留', '4864'),
                     ('旧值残留2', '4096; }'), ('2944', '2944; }')):
        print('  %-14s %d' % (tag, s.count(pat)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
