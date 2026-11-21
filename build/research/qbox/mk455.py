"""v455: canonical KFC pattern -- SetSysWorkspaceForce(workspace) at kernel entry,
then GetUserWorkspace(workspace) for user data.

s0e  : plain 4 KB DataCopy from GetUserWorkspace(workspace)
full2: nd2nz -> LoadData -> Mmad -> Fixpipe, B operand in B1, same GM base
"""
import io, os

SRC = r'ops/radius/v450-aicuserws'
k = os.path.join(SRC, 'op_kernel', 'radius.cpp')
s = io.open(k, encoding='utf-8', errors='surrogateescape', newline='').read()

HEAD_MARK = '// AIC: \u53ea\u505a DMA + cube\uff0c\u65e0\u4efb\u4f55\u6807\u91cf GM \u8bbf\u95ee\n'
TAIL_MARK = '// AIV: Process() \u4e4b\u540e\u6570 0x10'
head, tail = s[:s.index(HEAD_MARK)], s[s.index(TAIL_MARK):]

CALL_OLD = '        radprobe::AicBody(GetUserWorkspace(workspace));\n'
CALL_NEW = '        radprobe::AicBody(GetUserWorkspace(workspace));\n'

ENTRY_OLD = '    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);\n'
ENTRY_NEW = ('    // [v455] KFC pattern: publish the system workspace base so that\n'
             '    //        GetUserWorkspace() == kfc_base + RESERVED_WORKSPACE is a real address.\n'
             '    SetSysWorkspaceForce(workspace);\n'
             '    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);\n')

BASE = '''__aicore__ inline void AicBody(GM_ADDR wsGm)
{
    if (GetBlockIdx() != 0) { return; }
    __gm__ float *wsF = reinterpret_cast<__gm__ float *>(wsGm);
'''

S0E = BASE + '''
    GlobalTensor<float> ga; ga.SetGlobalBuffer(wsF + (kWsA >> 2), 4096);
    LocalTensor<float> l1a(TPosition::A1, 0, 4096);
    DataCopy(l1a, ga, 1024);
    SetFlag<HardEvent::MTE2_MTE1>(0); WaitFlag<HardEvent::MTE2_MTE1>(0);
}
'''

FULL2 = BASE + '''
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

for name, body in (('s0e', S0E), ('full2', FULL2)):
    t = head + body + '\n' + tail
    assert t.count(CALL_OLD) == 1 and t.count(ENTRY_OLD) == 1, (name, t.count(CALL_OLD), t.count(ENTRY_OLD))
    t = t.replace(ENTRY_OLD, ENTRY_NEW)
    out = os.path.join(r'build', 'devlab', 'v455_%s.cpp' % name)
    io.open(out, 'w', encoding='utf-8', newline='\n').write(t)
    g = io.open(out, encoding='utf-8', newline='').read()
    print('%-24s %6d B braces %+d SetSys %d'
          % (out, len(g.encode('utf-8')), g.count('{') - g.count('}'),
             g.count('SetSysWorkspaceForce')))
