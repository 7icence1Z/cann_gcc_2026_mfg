# -*- coding: utf-8 -*-
"""建 v2391-msbody：把 c4 的「每批距离+压实+写回」整块短路，但保留 cell 建表与池 DataCopyPad。

与 v2390-msfloor 组成两级阶梯：
  v2390 = 只跑「cell 循环之前」的工作（prep）
  v2391 = prep + cell 建表 + 池 DMA（= 每批的 4 次 DataCopyPad）
  Δ(v2391 − v2390) = cell 建表 + 池 DMA
  基线 − v2391     = 距离块 + GatherMask 压实 + 排序 + 命中取出 + 行写回

唯一改动：`while (q < qm)` 循环体第一条语句的门（把 q 推到 qm 后 continue）。
只对判题 c4 的 shape 生效（n>=16384 ∧ m>=4096 ∧ DD==2 ∧ !FP16 ∧ k>=64）。
"""
import io
import hashlib
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2391-msbody')

FILES = [
    r'op_kernel\radius.cpp',
    r'op_host\radius.cpp',
    r'op_kernel\radius_tiling.h',
    r'op_kernel\tiling_key_radius.h',
]

# 插在 L5136 `while (q < qm) {` 之后
ANCHOR_NO = 5136
ANCHOR = '                while (q < qm) {'

GATE = [
    u'                    // [v2391-msbody 仪器] 只保留 cell 建表 + 池 DMA，短路每批的距离/压实/写回；',
    u'                    //   把 q 推到 qm 后 continue（while 退化为一次性），不会死循环。',
    u'                    //   门与 v2390-msfloor 逐字同源：只圈判题 c4 的 shape（n>=16384 ∧ m>=4096）。',
    u'                    if (DD == 2 && !FP16 && !kW && (a.k >= 64) && (a.n >= 16384) && (a.m >= 4096)) {',
    u'                        q = qm;',
    u'                        continue;',
    u'                    }',
]


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)

    p = os.path.join(DST, 'op_kernel', 'radius.cpp')
    raw = io.open(p, 'rb').read()
    assert b'\r' not in raw, '源文件有 CR'
    t = raw.decode('utf-8')
    L = t.split('\n')

    assert L[ANCHOR_NO - 1] == ANCHOR, repr(L[ANCHOR_NO - 1][:80])
    assert sum(1 for s in L if 'q = qm;' in s) == 0, '门已存在'

    new = L[:ANCHOR_NO] + GATE + L[ANCHOR_NO:]
    t2 = '\n'.join(new)
    b = t2.encode('utf-8')
    io.open(p, 'wb').write(b)

    print('kernel: %d -> %d B  (+%d)' % (len(raw), len(b), len(b) - len(raw)))
    ok = True
    for rel in FILES:
        bb = io.open(os.path.join(DST, rel), 'rb').read()
        tt = bb.decode('utf-8')
        crlf, fffd = tt.count('\r\n'), tt.count(u'\ufffd')
        ctrl = sum(1 for c in tt if ord(c) < 32 and c not in '\n\t')
        print('  %-30s %8d B  md5 %s  CRLF=%d FFFD=%d ctrl=%d'
              % (rel, len(bb), md5(bb), crlf, fffd, ctrl))
        if crlf or fffd or ctrl:
            ok = False
    tot = sum(os.path.getsize(os.path.join(DST, r)) for r in FILES)
    print('  四文件合计 %d B  (上限 399360)  %s' % (tot, 'OK' if tot < 399360 else 'OVER'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
