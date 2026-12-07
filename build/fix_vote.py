# -*- coding: utf-8 -*-
# [v2277 VOTE] 逐核 overflow 判据 -> 40 核一致投票（根因：V2202Sync 是真 40 线程屏障）
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
n0 = len(s.encode())


def rep(old, new, cnt=1):
    global s
    assert s.count(old) == cnt, (s.count(old), old[:80])
    s = s.replace(old, new, cnt)


# 1. 签名 + 钩子
rep('__aicore__ __attribute__((noinline)) bool RadiusFlatIdx2(const RadiusCoreArgs &a);   // [v2277] 前置声明',
    'template <typename SyncFn>\n'
    '__aicore__ __attribute__((noinline)) bool RadiusFlatIdx2(const RadiusCoreArgs &a, SyncFn syncAll);')
rep('        if (RadiusFlatIdx2(a)) { return true; }',
    '        if (RadiusFlatIdx2(a, syncAll)) { return true; }')
rep('__aicore__ __attribute__((noinline)) bool RadiusFlatIdx2(const RadiusCoreArgs &a) {',
    'template <typename SyncFn>\n'
    '__aicore__ __attribute__((noinline)) bool RadiusFlatIdx2(const RadiusCoreArgs &a, SyncFn syncAll) {')

# 2. 常数
rep('    const int32_t PP = 256;                      // 子格池宽（8 的倍数）\n'
    '    const int32_t NB = 8;                        // 一次并行查询数',
    '    const int32_t PP = 512;                      // 子格池宽（8 的倍数）\n'
    '    const int32_t NB = 4;                        // 一次并行查询数（NB*PP = 2048）')
rep('    const int32_t RCAP = 2048;', '    const int32_t RCAP = 1024;')
rep('    const float PSN = 1.0e30f;',
    '    const float PSN = 1.0e30f;\n'
    '    bool over = false;   // 逐核溢出标记：只置位，末尾 40 核投票，绝不单独 return false')

# 3. 逐核判据 -> 置位
rep('        if (nRes + cnt + 8 > RCAP) { return false; }',
    '        if (nRes + cnt + 8 > RCAP) { over = true; continue; }')
rep('        if (nqc + cnt + 8 > QCAP) { return false; }',
    '        if (nqc + cnt + 8 > QCAP) { over = true; continue; }')
rep('    if (nqc > QCAP) { return false; }\n'
    '    if (nRes > RCAP) { return false; }\n'
    '    if (nqc == 0) { return true; }\n',
    '    if (!over && nqc > 0)\n')
rep('        if (nqS > QCAP) { return false; }',
    '        if (nqS > QCAP) { over = true; continue; }')
rep('        if (nPool > PP) { return false; }',
    '        if (nPool > PP) { over = true; continue; }')
rep('                if (qi < 0 || qi >= (int32_t)m) { return false; }   // tripwire',
    '                if (qi < 0 || qi >= (int32_t)m) { over = true; continue; }   // tripwire')
rep('                if (qidx < 0 || qidx >= (int32_t)m) { return false; }   // tripwire',
    '                if (qidx < 0 || qidx >= (int32_t)m) { over = true; continue; }   // tripwire')

# 4. 池缓冲容量 512 -> 1024 + 让位
rep('    LocalTensor<int32_t> poolJ{TPosition::VECCALC, 30720, 512};\n'
    '    LocalTensor<float>   selY {TPosition::VECCALC, 32768, QCAP};\n'
    '    LocalTensor<float>   qLx  {TPosition::VECCALC, 36864, QCAP};\n'
    '    LocalTensor<float>   qLy  {TPosition::VECCALC, 40960, QCAP};',
    '    LocalTensor<int32_t> poolJ{TPosition::VECCALC, 30720, 1024};\n'
    '    LocalTensor<float>   selY {TPosition::VECCALC, 34816, QCAP};\n'
    '    LocalTensor<float>   qLx  {TPosition::VECCALC, 22528, QCAP};\n'
    '    LocalTensor<float>   qLy  {TPosition::VECCALC, 26624, QCAP};')
rep('    LocalTensor<float>   poolX{TPosition::VECCALC, 180736, 512};\n'
    '    LocalTensor<float>   poolY{TPosition::VECCALC, 182784, 512};\n'
    '    LocalTensor<float>   selX {TPosition::VECCALC, 184832, QCAP};',
    '    LocalTensor<float>   poolX{TPosition::VECCALC, 180736, 1024};\n'
    '    LocalTensor<float>   poolY{TPosition::VECCALC, 184832, 1024};\n'
    '    LocalTensor<float>   selX {TPosition::VECCALC, 163328, QCAP};')

# 5. 末尾 40 核投票
rep('#undef RADIUS_RGM\n    return true;\n}',
    '#undef RADIUS_RGM\n'
    '    // ===== [v2277 VOTE] 40 核一致退出 =====\n'
    '    //   老路注释的判据纪律：回退判据必须与核号无关，否则 40 线程屏障计数不齐 => 死锁。\n'
    '    //   o0[0..40) 是输出行 0 的头 40 槽，投票暂借；#A..#D 保证「保存->写旗->读旗->复原」\n'
    '    //   对所有核同序，复原值就是 P5 写的真值（#A 之后才读，非本核写的也不会被抢）。\n'
    '    LocalTensor<int64_t> sv = u.row32.ReinterpretCast<int64_t>();\n'
    '    syncAll();                                                            // #A P5 全写完\n'
    '    for (int32_t t = 0; t < 40; ++t) { sv.SetValue((uint32_t)t, gO0.GetValue((uint32_t)t)); }\n'
    '    gO0.SetValue((uint32_t)bidI, over ? (int64_t)1 : (int64_t)0);\n'
    '    PipeBarrier<PIPE_ALL>();\n'
    '    syncAll();                                                            // #B 旗子可见\n'
    '    int32_t all = 0;\n'
    '    for (int32_t t = 0; t < 40; ++t) { if (gO0.GetValue((uint32_t)t) != 0) { all = 1; } }\n'
    '    syncAll();                                                            // #C 都读完再复原\n'
    '    for (int32_t t = 0; t < 40; ++t) { gO0.SetValue((uint32_t)t, sv.GetValue((uint32_t)t)); }\n'
    '    PipeBarrier<PIPE_ALL>();\n'
    '    syncAll();                                                            // #D 复原完再交棒\n'
    '    if (all) { return false; }\n'
    '    return true;\n'
    '}')

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('written: %d -> %d B (delta %+d)' % (n0, len(s.encode()), len(s.encode()) - n0))
