"""v454: raw `workspace` (not GetUserWorkspace) + ws=1MiB host.

s0c : plain 3-arg DataCopy from the raw workspace pointer  -> is the pointer DMA-able at all?
s0d : same GM base, but via Nd2NzParams (GmToL1)           -> is our nd2nz descriptor legal?
full: the whole chain (nd2nz -> LoadData -> Mmad -> Fixpipe), B operand moved to B1.
"""
import io, os

SRC = r'ops/radius/v450-aicuserws'
k = os.path.join(SRC, 'op_kernel', 'radius.cpp')
s = io.open(k, encoding='utf-8', errors='surrogateescape', newline='').read()

HEAD_MARK = '// AIC: \u53ea\u505a DMA + cube\uff0c\u65e0\u4efb\u4f55\u6807\u91cf GM \u8bbf\u95ee\n'
TAIL_MARK = '// AIV: Process() \u4e4b\u540e\u6570 0x10'
head, tail = s[:s.index(HEAD_MARK)], s[s.index(TAIL_MARK):]

CALL_OLD = '        radprobe::AicBody(GetUserWorkspace(workspace));\n'
CALL_NEW = '        radprobe::AicBody(workspace);   // raw workspace argument, ws=1MiB from tiling\n'

BASE = '''__aicore__ inline void AicBody(GM_ADDR wsGm)
{
    if (GetBlockIdx() != 0) { return; }
    __gm__ float *wsF = reinterpret_cast<__gm__ float *>(wsGm);
'''

S0C = BASE + '''
    GlobalTensor<float> ga; ga.SetGlobalBuffer(wsF + (kWsA >> 2), 4096);
    LocalTensor<float> l1a(TPosition::A1, 0, 4096);
    DataCopy(l1a, ga, 1024);
    SetFlag<HardEvent::MTE2_MTE1>(0); WaitFlag<HardEvent::MTE2_MTE1>(0);
}
'''

S0D = BASE + '''
    GlobalTensor<float> ga; ga.SetGlobalBuffer(wsF + (kWsA >> 2), 4096);
    LocalTensor<float> l1a(TPosition::A1, 0, 4096);
    GmToL1(l1a, ga, kTile, kKK, kKK);
    SetFlag<HardEvent::MTE2_MTE1>(0); WaitFlag<HardEvent::MTE2_MTE1>(0);
}
'''

FULL = BASE + '''
    GlobalTensor<float> ga; ga.SetGlobalBuffer(wsF + (kWsA >> 2), 4096);
    GlobalTensor<float> gb; gb.SetGlobalBuffer(wsF + (kWsB >> 2), 4096);

    LocalTensor<float> l1a(TPosition::A1, 0, 4096);
    LocalTensor<float> l1b(TPosition::B1, 0, 4096);
    LocalTensor<float> l0a(TPosition::A2, 0, 4096);
    LocalTensor<float> l0b(TPosition::B2, 0, 4096);
    LocalTensor<float> l0c(TPosition::CO1, 0, 4096);

    GmToL1(l1a, ga, kTile, kKK, kKK);
    GmToL1(l1b, gb, kKK, kTile, kTile);
    SetFlag<HardEvent::MTE2_MTE1>(0); WaitFlag<HardEvent::MTE2_MTE1>(0);
    L1ToL0A(l0a, l1a, kTile, kKK);
    L1ToL0B(l0b, l1b, kKK, kTile);
    SetFlag<HardEvent::MTE1_M>(0); WaitFlag<HardEvent::MTE1_M>(0);
    PipeBarrier<PIPE_M>();
    SetHF32Mode(HF32Mode::DISABLE);

    MmadParams mp; mp.m = kTile; mp.n = kTile; mp.k = kKK; mp.cmatrixInitVal = true;
    Mmad(l0c, l0a, l0b, mp);
    SetFlag<HardEvent::M_FIX>(0); WaitFlag<HardEvent::M_FIX>(0);
    PipeBarrier<PIPE_ALL>();

    FixpipeParamsV220 fp;
    fp.nSize = kTile; fp.mSize = kTile; fp.srcStride = kTile; fp.dstStride = kTile;
    fp.ndNum = 1; fp.srcNdStride = 0; fp.dstNdStride = 0;
    fp.quantPre = QuantMode_t::QF322B8_PRE;
    fp.deqScalar = 0x3F800000ull;

    GlobalTensor<int8_t> gq;
    gq.SetGlobalBuffer(reinterpret_cast<__gm__ int8_t *>(wsGm) + kWsI8, 4096);
    Fixpipe<int8_t, float, CFG_ROW_MAJOR>(gq, l0c, fp);
    PipeBarrier<PIPE_ALL>();
}
'''

for name, body in (('s0c', S0C), ('s0d', S0D), ('full', FULL)):
    t = head + body + '\n' + tail
    if t.count(CALL_OLD) != 1:
        print('CALL MARKER count', t.count(CALL_OLD), 'for', name)
        raise SystemExit(1)
    t = t.replace(CALL_OLD, CALL_NEW)
    out = os.path.join(r'build', 'devlab', 'v454_%s.cpp' % name)
    io.open(out, 'w', encoding='utf-8', newline='\n').write(t)
    g = io.open(out, encoding='utf-8', newline='').read()
    print('%-24s %6d B braces %+d AicBody %d raw-call %d'
          % (out, len(g.encode('utf-8')), g.count('{') - g.count('}'),
             g.count('inline void AicBody'), g.count('AicBody(workspace)')))
