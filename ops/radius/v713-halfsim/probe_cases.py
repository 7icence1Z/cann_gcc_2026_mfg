"""Run the stock suite, then exercise the fp16 D3 branch in a temporary mirror."""
from pathlib import Path
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile

import numpy as np


PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parents[1]
NAME = 'v713-halfsim'


def cases():
    rng = np.random.default_rng(713)
    n = 61440
    x = rng.uniform(-1, 1, (n, 3)).astype(np.float16)
    y = rng.uniform(-.5, .5, (65, 3)).astype(np.float16)
    yield 'dense-m5100', x, np.tile(y, (79, 1))[:5100], .5, False, 40, True
    yield 'sparse-k64', x, y, .025, False, 1, True
    yield 'zero', x, y, 0., True, 1, False

    same = np.zeros((n, 3), np.float16)
    yield 'coincident', same, same[:65], .001, False, 1, True
    yield 'same-set-self', same[:2048], same[:2048], .001, True, 4, True
    yield 'coincident-self-large', same, same[:65], .001, True, 1, True

    # Exactly representable coordinates. A pure half predicate drops the first point.
    x = np.full((n + 1, 3), 400., np.float16)
    y = np.zeros((3, 3), np.float16)
    x[[0, 31, 32, 63, 2047, 2048, n]] = [1., 3/128, 3/128]
    x[[1, 2, 30, 33, 64, 2049]] = [1., 1/16, 0.]  # coarse hits, exact misses
    r = float(np.float32(1.0005491971969604))
    h = x[0] * x[0]
    assert (h[0] + h[1]) + h[2] > np.float16(np.float32(r) ** 2)
    yield 'rounding-boundary-tail', x, y, r, False, 1, True

    x[::1024] = [1., 0., 0.]
    yield 'inclusive-boundary', x, y, 1., False, 1, True
    x[:8, 0] = [0., 2**-24, 2**-14, -2**-24, 253., 254., 255., 65504.]
    x[:8, 1:] = 0.
    y[1, 0] = np.float16(2**-24)
    yield 'subnormal', x, y, 2**-24, False, 1, True
    yield 'fp32-radius-square-zero', x, y, 2**-80, False, 1, True
    yield 'upper-limit', x, y, 254., False, 1, True
    yield 'overflow-fallback', x, y, 256., False, 1, False


def diagnostic(ab, suite, flush=False):
    # Separate executable checks the actual restored mask, even beyond the first K.
    src = (suite / f'_tu_{NAME}_B.cpp').read_text(encoding='utf8')
    edits = [
        ('__aicore__ inline bool RadiusHalfMask(',
         'static long long visits713, candidates713, rejects713;\n'),
        ('    if (count == 0) { return true; }',
         '    ++visits713; candidates713 += count;\n'),
        ('            const uint32_t lane = src.GetValue', '            ++rejects713;\n'),
        ('                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);\n                if (!segGate)',
         '''                if (halfBlock) {
                    LocalTensor<uint32_t> words(TPosition::VECCALC, oMK, nvu/32);
                    for (uint32_t e=0; e<nvu; ++e) {
                        bool bit = (words.GetValue(e/32) >> (e%32)) & 1u;
                        bool hit = RadiusDist2<3,true>(a.x, nbase+e, yy0, yy1, yy2) <= a.r2;
                        if (bit != hit) { fprintf(stderr, "mask mismatch at %u", e); abort(); }
                    }
                }
'''),
        ('    fprintf(stderr, "ST3 ', '    fprintf(stderr, "HS713 %lld %lld %lld\\n", visits713, candidates713, rejects713);\n'),
    ]
    for anchor, addition in edits:
        assert src.count(anchor) == 1, anchor
        src = src.replace(anchor, addition + anchor)
    if flush:
        # Affect coarse half operands/results only. The scalar oracle stays exact.
        src = src.replace('ShimHalfToFloat(a.bits)', 'ShimHalfToFloat((a.bits & 0x7c00u) ? a.bits : a.bits & 0x8000u)')
        src = src.replace('ShimHalfToFloat(b.bits)', 'ShimHalfToFloat((b.bits & 0x7c00u) ? b.bits : b.bits & 0x8000u)')
        anchor = '__builtin_memcpy(&h.bits, &v, sizeof(v));'
        assert src.count(anchor) == 1
        src = src.replace(anchor, anchor + ' if (!(h.bits & 0x7c00u)) { h.bits &= 0x8000u; }')
    path = suite / ('flush.cpp' if flush else 'coverage.cpp')
    path.write_text(src, encoding='utf8')
    exe = path.with_suffix('.exe')
    subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', str(path), '-o', str(exe)], check=True)
    return exe


def main():
    with tempfile.TemporaryDirectory(prefix='radius_hs713_') as tmp:
        root = Path(tmp)
        for name in ('build/_suite_vec.py', 'build/research/2dtile/ab2dt.py',
                     'build/research/2dtile/shim2dt.h', 'build/research/2dtile/drv.cpp',
                     'tools/radius_ref.py', 'tools/radius_hostsim.py'):
            dest = root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, dest)
        shutil.copytree(PACKAGE, root / 'ops/radius' / NAME)
        subprocess.run([sys.executable, '-X', 'utf8', '-B', 'build/_suite_vec.py', NAME],
                       cwd=root, check=True)
        loc = root / 'build/research/2dtile'
        spec = importlib.util.spec_from_file_location('ab', loc / 'ab2dt.py')
        ab = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ab)
        suite = loc / '_suite'
        cov = diagnostic(ab, suite)
        ftz = diagnostic(ab, suite, flush=True)
        for name, x, y, r, ign, blocks, active in cases():
            case = ab.REF._mk_case(x, y, r, 64, [0, len(x)], [0, len(y)], ign, 'f16')
            ab.REF.dump_case(case, root / 'case.txt')
            outputs = []
            programs = [('A', suite / f'_{NAME}_A.exe'), ('B', suite / f'_{NAME}_B.exe'), ('C', cov)]
            for tag, exe in programs:
                out = root / f'{tag}.txt'
                run = subprocess.run([str(exe), str(root/'case.txt'), str(out), '1', str(blocks)],
                                     capture_output=True, text=True)
                if run.returncode:
                    raise RuntimeError(f'{name} {tag}: {run.stderr}')
                outputs.append(out.read_bytes())
            assert outputs[0] == outputs[1] == outputs[2], name
            if name in ('subnormal', 'fp32-radius-square-zero', 'rounding-boundary-tail'):
                out = root / 'flush.txt'
                subprocess.run([str(ftz), str(root/'case.txt'), str(out), '1', str(blocks)], check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                assert out.read_bytes() == outputs[0], name
            visits, candidates, rejected = map(int, re.search(r'HS713 (\d+) (\d+) (\d+)', run.stderr).groups())
            assert (visits > 0) == active, name
            if name == 'rounding-boundary-tail':
                assert rejected > 0
                first_row = np.fromstring(outputs[1].splitlines()[2], sep=' ', dtype=np.int64)[:64]
                assert first_row[:7].tolist() == [0, 31, 32, 63, 2047, 2048, len(x)-1]
                assert (first_row[7:] == -1).all()
            print(f'{name}: bytes equal; full-block visits={visits}, candidates={candidates}, rejected={rejected}', flush=True)


if __name__ == '__main__':
    main()
