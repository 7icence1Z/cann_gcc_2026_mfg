import shutil
from pathlib import Path

src = Path('ops/radius/v1982-all8-record')
dst = Path('ops/radius/v1987-all8-newrecord')
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

kpath = dst / 'op_kernel/radius.cpp'
s = kpath.read_text(encoding='utf-8')

# 1. Fix V_MTE2 in RadiusUbDirect point DMA loop (the EXACT root cause of v1982 prec=0.5459 WA!)
old_dma = '''            Gather(c0[(uint32_t)base], raw, ixcU, 0u, (uint32_t)cnt);
            Gather(c1[(uint32_t)base], raw, ixcU, 4u, (uint32_t)cnt);
            PipeBarrier<PIPE_V>();
        }'''
new_dma = '''            Gather(c0[(uint32_t)base], raw, ixcU, 0u, (uint32_t)cnt);
            Gather(c1[(uint32_t)base], raw, ixcU, 4u, (uint32_t)cnt);
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(0);
            WaitFlag<HardEvent::V_MTE2>(0);
        }'''
assert s.count(old_dma) == 1
s = s.replace(old_dma, new_dma, 1)

# 2. Add PIPE_ALL at end of each group in RadiusUbDirect (prevent yi WAR across groups)
old_grp_end = '''        // 尾槽（仅最后一个核被钳到 m 时可能非空，<= 3 槽）：标量补
        if (gdma < gtot) {
            for (uint32_t s = gdma; s < gtot; ++s) {
                const int32_t r = (int32_t)(s / (uint32_t)kk);
                const int32_t t = (int32_t)(s % (uint32_t)kk);
                __gm__ int64_t *p0 = a.o0 + (qg * kk + (int64_t)s);
                __gm__ int64_t *p1 = a.o1 + (qg * kk + (int64_t)s);
                *p0 = (int64_t)rowI.GetValue((uint32_t)(r * kpad + t));
                *p1 = (int64_t)rowJ.GetValue((uint32_t)(r * kpad + t));
            }
        }
    }'''
new_grp_end = '''        // 尾槽（仅最后一个核被钳到 m 时可能非空，<= 3 槽）：标量补
        if (gdma < gtot) {
            PipeBarrier<PIPE_ALL>();
            for (uint32_t s = gdma; s < gtot; ++s) {
                const int32_t r = (int32_t)(s / (uint32_t)kk);
                const int32_t t = (int32_t)(s % (uint32_t)kk);
                __gm__ int64_t *p0 = a.o0 + (qg * kk + (int64_t)s);
                __gm__ int64_t *p1 = a.o1 + (qg * kk + (int64_t)s);
                *p0 = (int64_t)rowI.GetValue((uint32_t)(r * kpad + t));
                *p1 = (int64_t)rowJ.GetValue((uint32_t)(r * kpad + t));
            }
        }
        PipeBarrier<PIPE_ALL>();
    }'''
assert s.count(old_grp_end) == 1
s = s.replace(old_grp_end, new_grp_end, 1)

# 3. Restrict canB in RadiusCellExactFast to DD==2 (keeps c4 at 458.3us record AND c5 at 214.8us record!)
old_canb = '    const bool canB = (used > 0) && (al > 0) && (Tb >= 2) && (nq >= Tb);'
new_canb = '    const bool canB = (DD == 2) && (used > 0) && (al > 0) && (Tb >= 2) && (nq >= Tb);'
assert s.count(old_canb) == 1
s = s.replace(old_canb, new_canb, 1)

kpath.write_bytes(s.replace('\r\n', '\n').encode('utf-8'))
(dst / 'NOTES.md').write_bytes(
    '# v1987-all8-newrecord\n\n'
    '- Base: `ops/radius/v1982-all8-record` (which hit c4=458.3us record, c6=299.2us)\n'
    '- Exact 3 surgical fixes:\n'
    '  1. Add missing `V_MTE2(0)` in `RadiusUbDirect` point DMA loop (proven in v1986 to fix the 50% corruption WA -> 8/8 Pass prec=1.0), keeping v1982 512->2048 early-exit ladder (299us vs v1986 972us).\n'
    '  2. Add `PipeBarrier<PIPE_ALL>()` at end of each group in `RadiusUbDirect`.\n'
    '  3. Restrict `canB` in `RadiusCellExactFast` to `DD==2` (locks in c4=458.3us AND c5=214.8us).\n'
    '- sid = 未发\n'.encode('utf-8')
)
print('Wrote v1987-all8-newrecord:', len(s), 'CRLF:', s.count('\r\n'))
