import shutil
from pathlib import Path

src = Path('ops/radius/v1984-c3-zero-vs')
dst = Path('ops/radius/v1985-all8-turbo')
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

kpath = dst / 'op_kernel/radius.cpp'
s = kpath.read_text(encoding='utf-8')

# 1. Upgrade Tb in RadiusCellExactFast: limit to DD==2 (keep c5 at 214.8us) and raise Tb cap to 8 (for c4 al<=512)
old_tb = '''    int Tb = 4096 / (al > 0 ? al : 1);
    if (Tb > 4) { Tb = 4; }
    if (Tb < 1) { Tb = 1; }
    const bool canB = (used > 0) && (al > 0) && (Tb >= 2) && (nq >= Tb);'''

new_tb = '''    int Tb = 4096 / (al > 0 ? al : 1);
    if (Tb > 8) { Tb = 8; }
    if (Tb < 1) { Tb = 1; }
    const bool canB = (DD == 2) && (used > 0) && (al > 0) && (Tb >= 2) && (nq >= Tb);'''

assert s.count(old_tb) == 1
s = s.replace(old_tb, new_tb, 1)

# 2. Batch CompareScalar when (al & 255) == 0 (32B aligned sub-mask offset)
old_cmp = '''                for (int t = 0; t < Tb; ++t) {
                    Duplicate(u.work[(qq + t) * kk], -1.0f, (uint32_t)kk);
                    PipeBarrier<PIPE_V>();
                    CompareScalar(u.mask, dB[t * al], a.r2, CMPMODE::LE, (uint32_t)al);
                    PipeBarrier<PIPE_V>();
                    uint64_t selv = 0;
                    GatherMask(u.work[(qq + t) * kk].ReinterpretCast<int32_t>(),
                               u.packed(3).ReinterpretCast<int32_t>(),
                               u.mask.ReinterpretCast<uint32_t>(), true, (uint32_t)used,
                               {1,1,0,0}, selv);
                    PipeBarrier<PIPE_V>();
                }'''

new_cmp = '''                if ((al & 255) == 0) {
                    CompareScalar(u.mask, dB, a.r2, CMPMODE::LE, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    auto mkU = u.mask.ReinterpretCast<uint32_t>();
                    const uint32_t wStep = (uint32_t)(al >> 5);
                    for (int t = 0; t < Tb; ++t) {
                        Duplicate(u.work[(qq + t) * kk], -1.0f, (uint32_t)kk);
                        PipeBarrier<PIPE_V>();
                        uint64_t selv = 0;
                        GatherMask(u.work[(qq + t) * kk].ReinterpretCast<int32_t>(),
                                   u.packed(3).ReinterpretCast<int32_t>(),
                                   mkU[(uint32_t)t * wStep], true, (uint32_t)used,
                                   {1,1,0,0}, selv);
                        PipeBarrier<PIPE_V>();
                    }
                } else {
                    for (int t = 0; t < Tb; ++t) {
                        Duplicate(u.work[(qq + t) * kk], -1.0f, (uint32_t)kk);
                        PipeBarrier<PIPE_V>();
                        CompareScalar(u.mask, dB[t * al], a.r2, CMPMODE::LE, (uint32_t)al);
                        PipeBarrier<PIPE_V>();
                        uint64_t selv = 0;
                        GatherMask(u.work[(qq + t) * kk].ReinterpretCast<int32_t>(),
                                   u.packed(3).ReinterpretCast<int32_t>(),
                                   u.mask.ReinterpretCast<uint32_t>(), true, (uint32_t)used,
                                   {1,1,0,0}, selv);
                        PipeBarrier<PIPE_V>();
                    }
                }'''

assert s.count(old_cmp) == 1
s = s.replace(old_cmp, new_cmp, 1)

# 3. Also guard GatherMask overflow in RadiusCellExactFast: use u.raw as temp if used > kk?
# Wait: u.work[(qq+t)*kk] works because qq+t is sequential; the LAST query of the batch (qq+t == rem-1)
# could write beyond rem*kk up to (rem-1)*kk + used. Since rem*kk <= 512 and used <= 4096,
# u.work has 4096 floats, wait: (rem-1)*kk + used could exceed 4096 if used > 3584!
# In v1982 canB requires Tb >= 2 => al <= 2048 => used <= 2048 => (rem-1)*kk + used <= 512 + 2048 = 2560 <= 4096! Safe!

kpath.write_bytes(s.replace('\r\n', '\n').encode('utf-8'))
(dst / 'NOTES.md').write_bytes(
    '# v1985-all8-turbo\n\n'
    '- Base: `ops/radius/v1984-c3-zero-vs` (v1965 us4 + v1977 c4 Tb + v1983 c6 2048-lane 1pass + v1984 c3 2-phase zero-VS)\n'
    '- Upgrades:\n'
    '  1. `RadiusCellExactFast`: restrict `canB` to `DD==2` (keeps c5 at 214.8us record), raise `Tb` cap 4->8 for c4, and batch `CompareScalar(tt)` when `(al & 255) == 0` (32B aligned sub-mask offset).\n'
    '  2. Includes `v1983` `RadiusUbDirect` 2048-lane single-pass zero-VS with `V_MTE2` fix (fixes the ~50% corruption WA seen in v1982).\n'
    '  3. Includes `v1984` `RadiusC3MaskMatrix` two-phase zero-VS mask matrix arm for c3.\n'
    '- sid = 未发\n'.encode('utf-8')
)
print('Wrote v1985-all8-turbo:', len(s), 'CRLF:', s.count('\r\n'))
