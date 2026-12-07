"""临时探针 v9：斜坡填充后立刻 dump rmp 指纹并 return，隔离 UB 布局/斜坡问题。"""
import io
import sys

P = 'build/c4cellub/snippet_ub2d.hpp'
L = io.open(P, encoding='utf-8', newline='').read().split('\n')

while True:
    s = [k for k, x in enumerate(L) if '// DBGPROBE' in x]
    if not s:
        break
    s = s[0]
    d = 0
    e = None
    for k in range(s, len(L)):
        d += L[k].count('{') - L[k].count('}')
        if d == 0:
            e = k
            break
    assert e is not None
    del L[s:e + 1]

if 'rm' in sys.argv:
    io.open(P, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
    print('probe removed')
    sys.exit(0)

i = [k for k, x in enumerate(L) if ('bbox' in x and '//' in x)]
assert len(i) >= 1, i
i = i[0] - 2  # 插到斜坡块之后、bbox 注释之前
blk = r'''        {   // DBGPROBE
            int32_t dbg_pb[16];
            dbg_pb[0] = (int32_t)u.rmp.GetValue(0);
            dbg_pb[1] = (int32_t)u.rmp.GetValue(1);
            dbg_pb[2] = (int32_t)u.rmp.GetValue(7);
            dbg_pb[3] = (int32_t)u.rmp.GetValue(8);
            dbg_pb[4] = (int32_t)u.rmp.GetValue(9);
            dbg_pb[5] = (int32_t)u.rmp.GetValue(1023);
            dbg_pb[6] = (int32_t)u.rmp.GetValue(1024);
            dbg_pb[7] = (int32_t)u.rmp.GetValue(2047);
            dbg_pb[8] = (int32_t)u.xh0.GetValue(0);
            dbg_pb[9] = (int32_t)u.p0.GetValue(0);
            dbg_pb[10] = (int32_t)u.rmf.GetValue(0);
            dbg_pb[11] = (int32_t)u.gf.GetValue(0);
            dbg_pb[12] = (int32_t)u.dmk.GetValue(0);
            dbg_pb[13] = (int32_t)u.dmk.GetValue(RADIUS_CUB_MWI);
            dbg_pb[14] = (int32_t)u.hi.GetValue(0);
            dbg_pb[15] = (int32_t)u.r32.GetValue(0);
            for (int32_t t = 0; t < 16; ++t) { u.r32.SetValue((uint32_t)t, dbg_pb[t]); }
            PipeBarrier<PIPE_ALL>();
            Cast(u.r64, u.r32, RoundMode::CAST_NONE, 16);
            PipeBarrier<PIPE_ALL>();
            GlobalTensor<int64_t> d0;
            d0.SetGlobalBuffer(a.o0 + (int64_t)a.bid * a.k);
            DataCopyPad(d0, u.r64, {1, 128u, 0, 0, 0});
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
            PipeBarrier<PIPE_ALL>();
            return true;
        }'''
L[i + 1:i + 1] = blk.split('\n')
io.open(P, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
print('probe inserted after line', i + 1)
