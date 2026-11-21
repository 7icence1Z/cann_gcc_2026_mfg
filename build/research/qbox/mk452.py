import io, os, shutil

SRC = r'ops/radius/v450-aicuserws'
k = os.path.join(SRC, 'op_kernel', 'radius.cpp')
s = io.open(k, encoding='utf-8', errors='surrogateescape', newline='').read()

HEAD_MARK = '// AIC: \u53ea\u505a DMA + cube\uff0c\u65e0\u4efb\u4f55\u6807\u91cf GM \u8bbf\u95ee\n'
TAIL_MARK = '// AIV: Process() \u4e4b\u540e\u6570 0x10'
i0 = s.index(HEAD_MARK)
i1 = s.index(TAIL_MARK)
head, tail = s[:i0], s[i1:]

PRE = '''// AIC: stage ladder. Each stage adds exactly one class of operation, so the first
// stage that faults names the culprit. All GM traffic goes through GetUserWorkspace().
__aicore__ inline void AicBody(GM_ADDR wsGm)
{
    if (GetBlockIdx() != 0) { return; }
    __gm__ float *wsF = reinterpret_cast<__gm__ float *>(wsGm);
'''

S1 = PRE + '''
    GlobalTensor<float> ga; ga.SetGlobalBuffer(wsF + (kWsA >> 2));
    LocalTensor<float> l1a(TPosition::A1, 0, 4096);
    GmToL1(l1a, ga, kTile, kKK, kKK);                       // [s1] GM -> L1 (A)
    SetFlag<HardEvent::MTE2_MTE1>(0); WaitFlag<HardEvent::MTE2_MTE1>(0);
}
'''

S2 = PRE + '''
    GlobalTensor<float> ga; ga.SetGlobalBuffer(wsF + (kWsA >> 2));
    GlobalTensor<float> gb; gb.SetGlobalBuffer(wsF + (kWsB >> 2));
    LocalTensor<float> l1a(TPosition::A1, 0, 4096);
    LocalTensor<float> l1b(TPosition::B1, 0, 4096);         // [s2] B lives in B1, not A1+64KB
    GmToL1(l1a, ga, kTile, kKK, kKK);                       // [s1] GM -> L1 (A)
    GmToL1(l1b, gb, kKK, kTile, kTile);                     // [s2] GM -> L1 (B)
    SetFlag<HardEvent::MTE2_MTE1>(0); WaitFlag<HardEvent::MTE2_MTE1>(0);
}
'''

S3 = PRE + '''
    GlobalTensor<float> ga; ga.SetGlobalBuffer(wsF + (kWsA >> 2));
    GlobalTensor<float> gb; gb.SetGlobalBuffer(wsF + (kWsB >> 2));
    LocalTensor<float> l1a(TPosition::A1, 0, 4096);
    LocalTensor<float> l1b(TPosition::B1, 0, 4096);
    LocalTensor<float> l0a(TPosition::A2, 0, 4096);
    LocalTensor<float> l0b(TPosition::B2, 0, 4096);
    LocalTensor<float> l0c(TPosition::CO1, 0, 4096);

    GmToL1(l1a, ga, kTile, kKK, kKK);
    GmToL1(l1b, gb, kKK, kTile, kTile);
    SetFlag<HardEvent::MTE2_MTE1>(0); WaitFlag<HardEvent::MTE2_MTE1>(0);
    L1ToL0A(l0a, l1a, kTile, kKK);                          // [s3] L1 -> L0A
    L1ToL0B(l0b, l1b, kKK, kTile);                          // [s3] L1 -> L0B (transpose)
    SetFlag<HardEvent::MTE1_M>(0); WaitFlag<HardEvent::MTE1_M>(0);
    PipeBarrier<PIPE_M>();
    SetHF32Mode(HF32Mode::DISABLE);
    MmadParams mp; mp.m = kTile; mp.n = kTile; mp.k = kKK; mp.cmatrixInitVal = true;
    Mmad(l0c, l0a, l0b, mp);                                // [s3] cube matmul
    SetFlag<HardEvent::M_FIX>(0); WaitFlag<HardEvent::M_FIX>(0);
    PipeBarrier<PIPE_ALL>();
}
'''

for name, body in (('s1', S1), ('s2', S2), ('s3', S3)):
    out = os.path.join(r'build', 'devlab', 'v452_%s.cpp' % name)
    io.open(out, 'w', encoding='utf-8', newline='\n').write(head + body + '\n' + tail)
    t = io.open(out, encoding='utf-8', newline='').read()
    print('%-24s %6d B  braces %+d  Fixpipe %d  AicBody %d'
          % (out, len(t.encode('utf-8')), t.count('{') - t.count('}'),
             t.count('Fixpipe<int8_t'), t.count('inline void AicBody')))
