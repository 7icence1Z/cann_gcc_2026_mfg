# -*- coding: utf-8 -*-
"""c6k32_make：生成 `v2388-c6k32/op_kernel/radius.cpp`（字节级替换，不碰换行）。

唯一变量：`!spOK` 臂里逐查询的 V→S 排空 ⇒ 改成批内一次（`kk <= 32` 专项路径）。
用法：python -X utf8 -B build/c6k32_make.py
"""
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma', 'op_kernel', 'radius.cpp')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2388-c6k32', 'op_kernel', 'radius.cpp')

A1 = (
    '                    } else {\n'
    '                    for (int32_t tq = 0; tq < nb; ++tq) {\n'
    '                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
    '                    uint64_t nh = 0;\n')

B1 = (
    '                    } else {\n'
    '                    // ===== [v2388 · C6K32] `kk <= 32` 专项：批内**一次** V→S 排空 =====\n'
    '                    //   父包 `!spOK` 臂是「逐查询 GatherMask → 紧跟 PipeBarrier<PIPE_ALL>()」，\n'
    '                    //   ⇒ **每条查询一次全流水排空**（c6 本地实测 15232 次 / 380 次每核）。\n'
    '                    //   c6 的每查询总价 ≈ 875 cycle（333265 cycle/核 ÷ 381 查询/核），而向量\n'
    '                    //   原语只有 3.55 条/查询；v2389-c4nosp 判题实测「vec −35.5% ⇒ −1.2%」\n'
    '                    //   ⇒ 指令条数在边际上几乎不要钱，**要减的是每查询一次的那个排空**。\n'
    '                    //   做法与 v2091 在 spOK 臂（判题 8/8 Pass 在跑）**逐字同构**：\n'
    '                    //     nb 条查询的 GatherMask 先一次发完，落点 `u.hits[tq*as)`；\n'
    '                    //     整批一次 PIPE_ALL 让 `nhv[]` 全部可见；再逐查询做标量插入。\n'
    '                    //   门槛全是**批内不变量**：kk>32 ⇒ k32=false ⇒ c4(k=64)/fp16/D=3/\n'
    '                    //   useHalo/qsArm 六类形状走原路径，指令序列逐字节不变。\n'
    '                    //   槽宽用 `as`（= al，`(tq*as)/32` 与掩码字索引同构）；`nb*as <= pcap`\n'
    '                    //   保证不越 `u.hits`。多缓冲期 `u.hits` 只当 int32 存储用，`!kW` 的\n'
    '                    //   批尾 Cast 会整段覆写 `row64()`（= u.hits 的 int64 视图）⇒ 不冲突。\n'
    '                    const bool k32 = (!qsArm) && (DD == 2) && (!FP16) && ((int32_t)kk <= 32) &&\n'
    '                                     (nb <= 16) && ((al & 31) == 0) &&\n'
    '                                     ((int64_t)nb * (int64_t)as <= (int64_t)RadiusCsrUB<DD>::pcap);\n'
    '                    uint64_t nhv[16];\n'
    '                    if (k32) {\n'
    '                        for (int32_t tq = 0; tq < nb; ++tq) {\n'
    '                            GatherMask(u.hits[(uint32_t)(tq * as)],\n'
    '                                       u.ppj.template ReinterpretCast<int32_t>(),\n'
    '                                       u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],\n'
    '                                       true, al, {1, 1, 0, 0}, nhv[tq]);\n'
    '                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }\n'
    '                        }\n'
    '                        PipeBarrier<PIPE_ALL>();          // 整个批 **一次** V→S\n'
    '                    }\n'
    '                    for (int32_t tq = 0; tq < nb; ++tq) {\n'
    '                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
    '                    uint64_t nh = k32 ? nhv[tq] : 0;\n')

A2 = (
    '                    if (qsArm) {\n'
    '                        Duplicate(u.hits.template ReinterpretCast<float>(), -1.0f, 96u);\n'
    '                        PipeBarrier<PIPE_V>();\n'
    '                    }\n'
    '                    GatherMask(u.hits, u.ppj.template ReinterpretCast<int32_t>(),\n'
    '                               u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],\n'
    '                               true, al, {1, 1, 0, 0}, nh);\n'
    '                    PipeBarrier<PIPE_ALL>();\n')

B2 = (
    '                    if (!k32) {                          // k32：本查询的掩码已在上面一次发完\n'
    '                    if (qsArm) {\n'
    '                        Duplicate(u.hits.template ReinterpretCast<float>(), -1.0f, 96u);\n'
    '                        PipeBarrier<PIPE_V>();\n'
    '                    }\n'
    '                    GatherMask(u.hits, u.ppj.template ReinterpretCast<int32_t>(),\n'
    '                               u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],\n'
    '                               true, al, {1, 1, 0, 0}, nh);\n'
    '                    PipeBarrier<PIPE_ALL>();\n'
    '                    }\n')

A3 = (
    '                    LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];\n'
    '                    const int32_t nhx = (int32_t)nh;\n')

B3 = (
    '                    LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];\n'
    '                    // k32：本查询的命中已在 u.hits[tq*as)（批内一次 V→S 已可见）；\n'
    '                    // 否则仍在本查询刚压实出的 u.hits[0)。两者都是 int32 槽，读取语义相同。\n'
    '                    LocalTensor<int32_t> hsrc = u.hits[(uint32_t)(k32 ? (tq * as) : 0)];\n'
    '                    const int32_t nhx = (int32_t)nh;\n')

A4 = 'u.hits.GetValue((uint32_t)t)'
B4 = 'hsrc.GetValue((uint32_t)t)'

PATCH = [(A1, B1, 'A1 批内一次 V→S 的骨架'),
         (A2, B2, 'A2 逐查询 GatherMask 包进 !k32'),
         (A3, B3, 'A3 hsrc 取址'),
         (A4, B4, 'A4 标量插入读源')]


def main():
    b = open(SRC, 'rb').read()
    print('src  %d B  md5 %s' % (len(b), hashlib.md5(b).hexdigest()))
    t = b.decode('utf-8')
    for old, new, tag in PATCH:
        n = t.count(old)
        assert n == 1, '%s 命中 %d 次' % (tag, n)
        t = t.replace(old, new)
        print('  %-26s +%d B' % (tag, len(new.encode('utf-8')) - len(old.encode('utf-8'))))
    out = t.encode('utf-8')
    open(DST, 'wb').write(out)
    chk = open(DST, 'rb').read()
    assert chk == out
    print('dst  %d B  md5 %s  CRLF=%d  BOM=%s  U+FFFD=%d'
          % (len(chk), hashlib.md5(chk).hexdigest(), chk.count(b'\r\n'),
             chk[:3] == b'\xef\xbb\xbf', chk.decode('utf-8').count('\ufffd')))
    assert chk.count(b'\r\n') == 0 and chk[:3] != b'\xef\xbb\xbf'
    assert '\ufffd' not in chk.decode('utf-8')
    bad = [c for c in chk.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, bad[:5]
    tot = 0
    for r, d, fs in os.walk(os.path.dirname(os.path.dirname(DST))):
        for f in fs:
            tot += os.path.getsize(os.path.join(r, f))
    print('四文件合计 %d B (< 390000) %s' % (tot, 'OK' if tot < 390000 else 'FAIL'))


if __name__ == '__main__':
    main()
