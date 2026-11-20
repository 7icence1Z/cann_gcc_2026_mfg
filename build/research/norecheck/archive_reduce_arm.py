# -*- coding: utf-8 -*-
"""把 v336 里「WholeReduceMax 索引 + 指示向量」那一臂原文抽出来存档（NOTES §候选 的依据）。

用法: python -B build/research/norecheck/archive_reduce_arm.py
输出: build/research/norecheck/candidate_reduce_arm.cpp.txt  (UTF-8 + LF)
"""
import io
import hashlib

SRC = r'ops/radius/v336-norecheck/op_kernel/radius.cpp'
DST = r'build/research/norecheck/candidate_reduce_arm.cpp.txt'
BEGIN = '// ================= [v336] 零标量复核的 fp32 !seg 向量扫描 ================='
END = '// ===== [v328] fp16 版向量门控扫描 ====='


def main():
    raw = io.open(SRC, 'rb').read()
    txt = raw.decode('utf-8')
    i = txt.index(BEGIN)
    j = txt.index(END)
    body = txt[i:j]
    head = ('// [只读存档] v336 被 GatherMask 取代的「指示向量 + WholeReduceSum/Max」设计原文。\n'
            '// 源: %s (md5 %s, 抽出区间字节 %d..%d)\n'
            '// 取代理由见 ops/radius/v336-norecheck/NOTES.md §候选。\n'
            '// 注意: 本文件**不是**提交面的一部分（不在 ops/ 下），只是设计记录。\n\n'
            % (SRC, hashlib.md5(raw).hexdigest().upper(), len(txt[:i].encode('utf-8')),
               len(txt[:j].encode('utf-8'))))
    out = (head + body).replace('\r\n', '\n')
    io.open(DST, 'wb').write(out.encode('utf-8'))
    b = io.open(DST, 'rb').read()
    print('wrote %s  bytes=%d lines=%d crlf=%d'
          % (DST, len(b), b.count(b'\n'), b.count(b'\r\n')))


main()
