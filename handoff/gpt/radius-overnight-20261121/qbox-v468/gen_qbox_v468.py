"""Emit 2x2 or 4x4 QBox candidate from exactly the pinned v468 kernel blob."""
import argparse
import hashlib
from pathlib import Path

SHA = '6216dbfb94d91964057a60887b8b6f6e1fbfaa69'
HERE = Path(__file__).resolve().parent

SIGNATURE = """__aicore__ inline void RadiusQBoxScanOne(
    const RadiusCoreArgs &a, RadiusGridSink &sk,
    LocalTensor<float> &qy0, LocalTensor<float> &qy1,
    LocalTensor<uint32_t> &qct, LocalTensor<uint32_t> &qfl,
    LocalTensor<float> &d2, LocalTensor<float> &tt, LocalTensor<int32_t> &sel,
    LocalTensor<uint8_t> &mk8, LocalTensor<float> &c0, LocalTensor<float> &c1,
    LocalTensor<int32_t> &index,
    int64_t q, int64_t qbase, int64_t nbase, uint32_t nvu, uint32_t al,
    int64_t kk, int64_t &remain, int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
"""
QSTART = '            // ---- 逐查询：一次稠密向量扫描 + 位压缩 + 压缩下标（零标量复核）----\n'
QOPEN = """            for (int64_t q = 0; q < nq; ++q) {
                if (qfl.GetValue((uint32_t)q) != 0u) { continue; }
"""
QCLOSE = """                if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }
            }
"""
TILESTART = """        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {
"""
SETUP = """#if !NRC_GM_PLANE
        RadiusQBoxBins qbox;
        const uint32_t qboxBytes = (uint32_t)(NB * 4);
        bool qboxReady = false;
        if (DD == 2 && !FP16) {
            // Only genuine single batches, >=128 queries per owner strip
            // and the unchanged 2048-point (K>=64) GridScan route.
            if (!a.seg && a.bx == 1 && a.by == 1 && a.m * a.k != 2400 &&
                nq >= 128 && canScan && kk >= 64 &&
                a.r2 > 0.0f && a.r2 <= 0x1p100f &&
                wEnd + 4u*qboxBytes <= 188u * 1024u) {
                qboxReady = qbox.Build(qy0, qy1, nq);
            }
        }
#endif
"""


def replace_one(s, old, new):
    if s.count(old) != 1:
        raise ValueError('missing or ambiguous splice: ' + old[:80])
    return s.replace(old, new)


def derive_one(grid):
    start = grid.index(QSTART + QOPEN) + len(QSTART + QOPEN)
    end = grid.index(QCLOSE, start) + QCLOSE.index('\n            }')
    code = grid[start:end]
    for line in ('                const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;\n',
                 '''                if (DD == 3) {
                    Adds(tt, c2, -yy2, al);
                    Mul(tt, tt, tt, al);
                    Add(d2, d2, tt, al);
                }
'''):
        code = replace_one(code, line, '')
    code = replace_one(code, 'GatherMask(sel, ix.ReinterpretCast<int32_t>(),', 'GatherMask(sel, index,')
    code = replace_one(code, '(int32_t)(DD * 4)', '(int32_t)8')
    code = replace_one(code, 'if (nh > (int64_t)NB) { nh = (int64_t)NB; }', 'if (nh > (int64_t)nvu) { nh = (int64_t)nvu; }')
    # Historical baseline comments aren't necessary in the generated clone.
    return SIGNATURE + '\n'.join(line[12:] for line in code.splitlines()
                                   if not line.lstrip().startswith('//')) + '\n}\n'


def generate(raw, side):
    if hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() != SHA:
        raise ValueError('v468 Git blob mismatch')
    if side not in (2, 4):
        raise ValueError('side must be 2 or 4')
    s = raw.decode('utf-8')
    left = s.index('// [v361] `FP16` 是编译期常量：块载入')
    right = s.index('#endif  // RADIUS_HAVE_VEC', left)
    grid = s[left:right]
    prefix = f'#define RADIUS_QBOX_SIDE {side}\n#if !NRC_GM_PLANE\n' + (
        HERE/'qbox_core.inc').read_text(encoding='utf-8') + derive_one(grid) + '#endif\n\n'
    grid = replace_one(grid, TILESTART, SETUP + TILESTART)
    guard = '''#if !NRC_GM_PLANE
            if (!qboxReady)
#endif
'''
    grid = replace_one(grid, QSTART + QOPEN, (HERE/'qbox_tile.inc').read_text(encoding='utf-8') +
                       QSTART + guard + QOPEN)
    return s[:left] + prefix + grid + '#undef RADIUS_QBOX_SIDE\n\n' + s[right:]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('kernel', type=Path)
    ap.add_argument('side', type=int, choices=(2, 4))
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    args.output.write_bytes(generate(args.kernel.read_bytes(), args.side).encode('utf-8'))


if __name__ == '__main__':
    main()
