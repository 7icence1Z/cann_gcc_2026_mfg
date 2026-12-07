# -*- coding: utf-8 -*-
"""[v2307] 合包：把 v2304-c6-batchcast 相对 v2285 的两块改动（v2303 kW 启发门 + v2304 整批 Cast）
搬到 v2302-flat-idx-dynnb 的血统上（该血统**没有 kDir**，故 rowWB 去掉 !kDir、rws 只作用于 kW 两臂）。

只改代码 + 极短注释；每处 anchor 断言 count==1。"""
import io
import os
import shutil
import sys

BASE = 'ops/radius/v2302-flat-idx-dynnb'
DST = 'ops/radius/v2307-c4c6-combo'

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(BASE, DST)
P = os.path.join(DST, 'op_kernel/radius.cpp')
raw = io.open(P, 'rb').read()
assert b'\r\n' not in raw
assert raw[:3] != b'\xef\xbb\xbf'
t = raw.decode('utf-8')
n0 = len(raw)

REPL = []

REPL.append(('R1-spOK',
    '            bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && '
    '(al64 <= (int32_t)RadiusCsrUB<DD>::nmax));\n',
    '            // [v2303] kW 档(c6)放开"点太少"启发门: c6 每格 real~36..72 常 <64 => 旧门结构性关闭\n'
    '            bool spOK = useHalo ? true : ((qn >= 2) && (real >= (kW ? 16 : 64)) && '
    '(al64 <= (int32_t)RadiusCsrUB<DD>::nmax));\n'))

REPL.append(('R2-qsWant',
    '            const bool qsWant = (qn < 8) && (al64 >= 512) && (!a.ignSame) && (!useHalo);\n',
    '            // [v2303] kW 档另放开逐查询 96-lane 排序两道意向门(qn p50=11..15, al64 只有 64/128)\n'
    '            const bool qsWant = (kW || ((qn < 8) && (al64 >= 512))) && (!a.ignSame) && (!useHalo);\n'))

REPL.append(('R3-rowWB',
    '                if (rowBo < 1) { rowBo = 1; }\n'
    '                LocalTensor<float> dB = u.dd;\n',
    '                if (rowBo < 1) { rowBo = 1; }\n'
    '                // [v2304] 行槽宽 kk8->as(整批一次 Cast): u.row32 只有 2048 int32 => nb*as<=2048\n'
    '                //   rst<=as 是硬条件(阶段 5 按 rst*4 B 读一行); 只开 kW/!FP16/as<=256 三档\n'
    '                const bool rowWB = kW && (!FP16) && spOK && (as > 0) && (as <= 256) && (rst <= as);\n'
    '                int32_t rowCap = rowWB ? ((int32_t)(2048 / as)) : 64;\n'
    '                if (rowCap < 1) { rowCap = 1; }\n'
    '                if (rowCap > 32) { rowCap = 32; }\n'
    '                bool rowW = false;\n'
    '                LocalTensor<float> dB = u.dd;\n'))

REPL.append(('R4-rowCap',
    '                    if (nb > rowBo) { nb = rowBo; }\n'
    '                    if (nb < 1) { nb = 1; }\n',
    '                    if (nb > rowBo) { nb = rowBo; }\n'
    '                    if (nb > rowCap) { nb = rowCap; }\n'
    '                    if (nb < 1) { nb = 1; }\n'
    '                    rowW = rowWB;\n'))

REPL.append(('R5-batchcast',
    '                        for (int32_t tq = 0; tq < nb; ++tq) {\n'
    '                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
    '                            LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];\n'
    '                            const int32_t nhx = (int32_t)nhv[tq];\n'
    '                            const int32_t cnt = (nhx < (int32_t)kk) ? nhx : (int32_t)kk;\n'
    '                            const int32_t nc8 = (cnt + 7) & ~7;\n'
    '                            if (nc8 > 0) {\n'
    '                                Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);\n'
    '                            }\n'
    '                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;\n'
    '                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }\n'
    '                        }\n',
    '                        // [v2304] rowW 档: 一条 Cast(w lane) 铺满整批, 行槽宽=as; u.dd 已 Duplicate(-1.0f,w)\n'
    '                        //   => [nc8,as) 恒为 -1, 与旧写法"只 Cast nc8, 其余交垫存区周期掩码丢弃"逐位等价\n'
    '                        if (rowW) {\n'
    '                            Cast(u.row32, u.dd, RoundMode::CAST_NONE, (uint32_t)w);\n'
    '                            PipeBarrier<PIPE_V>();\n'
    '                        }\n'
    '                        for (int32_t tq = 0; tq < nb; ++tq) {\n'
    '                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
    '                            const int32_t nhx = (int32_t)nhv[tq];\n'
    '                            const int32_t cnt = (nhx < (int32_t)kk) ? nhx : (int32_t)kk;\n'
    '                            if (!rowW) {\n'
    '                                LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];\n'
    '                                const int32_t nc8 = (cnt + 7) & ~7;\n'
    '                                if (nc8 > 0) {\n'
    '                                    Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);\n'
    '                                }\n'
    '                            }\n'
    '                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;\n'
    '                            if ((!rowW) && (tq + 1 < nb)) { PipeBarrier<PIPE_V>(); }\n'
    '                        }\n'))

REPL.append(('R6-rws',
    '                    PipeBarrier<PIPE_ALL>();          // S 写 `rw` / V 写 `row32` -> 读\n'
    '                    if (!kW) {\n',
    '                    PipeBarrier<PIPE_ALL>();          // S 写 `rw` / V 写 `row32` -> 读\n'
    '                    const int32_t rws = rowW ? as : kk8;   // [v2304] 行槽宽\n'
    '                    if (!kW) {\n'))

REPL.append(('R7-rowscal',
    '                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * kk8, kk);\n',
    '                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * rws, kk);\n'))

REPL.append(('R8-datacopypad',
    '                            DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],\n',
    '                            DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * rws)],\n'))

for tag, old, new in REPL:
    c = t.count(old)
    print('%-16s count=%d' % (tag, c))
    if c != 1:
        print('  !!! anchor 不唯一/不存在，中止')
        sys.exit(1)
    t = t.replace(old, new)

out = t.encode('utf-8')
assert b'\r\n' not in out
io.open(P, 'wb').write(out)
print('kernel %d B -> %d B (+%d)' % (n0, len(out), len(out) - n0))
