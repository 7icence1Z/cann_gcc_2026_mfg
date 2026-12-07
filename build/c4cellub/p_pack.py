"""halo 打包改用「偏移 0 gather + 8 对齐 Adds 落位」：GatherMask 的 dst 偏移在本地/真机都不可靠。"""
import io

P = 'build/c4cellub/snippet_ub2d.hpp'
L = io.open(P, encoding='utf-8', newline='').read().split('\n')

i = [k for k, x in enumerate(L) if 'if (nx + bulk + 8 > RADIUS_CUB_W) { break; }' in x]
assert len(i) == 1, i
i = i[0]
assert L[i + 1].strip() == 'if (bulk > 0) {', L[i + 1]
d = 0
for k in range(i + 1, len(L)):
    d += L[k].count('{') - L[k].count('}')
    if d == 0:
        j = k
        break
assert 'lastJ = st + bulk - 1;' in L[j - 1], L[j - 1]

body = '''            if (bulk > 0) {
                RadiusCubDeint(u, a.x, st, bulk);
                Adds(u.rmf, u.rmp, (float)(int32_t)st, (uint32_t)bulk);
                PipeBarrier<PIPE_V>();
                RadiusCubRect(u, bulk, lo0, hi0, lo1, hi1);
                uint64_t rsv = 0;
                GatherMask(u.gf.template ReinterpretCast<int32_t>(),
                           u.p0.template ReinterpretCast<int32_t>(),
                           u.msk.template ReinterpretCast<uint32_t>(), true, (uint32_t)bulk,
                           {1, 1, 0, 0}, rsv);
                PipeBarrier<PIPE_V>();
                const int32_t c = (int32_t)rsv;
                if (c > 0) {
                    const int32_t c8 = (c + 7) & ~7;
                    GatherMask(u.t1.template ReinterpretCast<int32_t>(),
                               u.p1.template ReinterpretCast<int32_t>(),
                               u.msk.template ReinterpretCast<uint32_t>(), true, (uint32_t)bulk,
                               {1, 1, 0, 0}, rsv);
                    PipeBarrier<PIPE_V>();
                    GatherMask(u.t2.template ReinterpretCast<int32_t>(),
                               u.rmf.template ReinterpretCast<int32_t>(),
                               u.msk.template ReinterpretCast<uint32_t>(), true, (uint32_t)bulk,
                               {1, 1, 0, 0}, rsv);
                    PipeBarrier<PIPE_V>();
                    Adds(u.xh0[(uint32_t)nx], u.gf, 0.0f, c8);
                    PipeBarrier<PIPE_V>();
                    Adds(u.xh1[(uint32_t)nx], u.t1, 0.0f, c8);
                    PipeBarrier<PIPE_V>();
                    Adds(u.xhj[(uint32_t)nx], u.t2, 0.0f, c8);
                    PipeBarrier<PIPE_V>();
                    for (int32_t e = c; e < c8; ++e) {
                        u.xh1.SetValue((uint32_t)(nx + e), RADIUS_CUB_BIG);
                    }
                    if (c8 != c) { PipeBarrier<PIPE_ALL>(); }
                    nx += c8;
                }
                lastJ = st + bulk - 1;
            }'''

L[i + 1:j + 1] = body.split('\n')
io.open(P, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
print('halo pack rewritten at lines', i + 2, '-', j + 1)
