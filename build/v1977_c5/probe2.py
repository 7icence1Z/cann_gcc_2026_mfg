# -*- coding: utf-8 -*-
"""[v1977] 逐段向量 op 归因探针：`RadiusCellExactFast` 内部 vs 外部（Load/建表/装箱）。

只跑一个用例（默认 c5），只回答一个问题：
  `vec` 总数里，多少条在 `RadiusCellExactFast` 里、多少条在别处？
⇒ 决定"再往哪里挤"。

用法：python -X utf8 -B build/v1977_c5/probe2.py [case: c5|c4|d3f32]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1977-cells-t2-d3'
BN = 40
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
OUTD = os.path.join(HERE, '_pc')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_p2_%d.txt' % os.getpid())

CASES = {
    'c5':     ('c5-f16-d3-n61440-m5100', 61440, 5100, 3, 64, 6.0, 'f16', False, False),
    'c4':     ('c4-n16384-m6144-d2-k16', 16384, 6144, 2, 16, 6.0, 'f32', True, False),
    'd3f32':  ('c5-f32-d3-n20480-m6000', 20480, 6000, 3, 32, 6.0, 'f32', False, False),
}

ENTRY = '    int Tb = 4096 / (al > 0 ? al : 1);'
EXIT = '}\n\ntemplate<int DD, bool FP16>\n__aicore__ inline void RadiusCellGroup'


def main():
    key = sys.argv[1] if len(sys.argv) > 1 else 'c5'
    name, n, m, d, k, r, dt, ign, same = CASES[key]
    with io.open(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'),
                 encoding='utf-8', newline='') as f:
        t = f.read()
    # 入口标记（函数最前面一行）+ 出口标记（最后一个 DataCopyPad 之后）
    t = t.replace(ENTRY, '    if (1) { fprintf(stderr, "PH0 vec=%lld get=%lld nq=%d used=%d\\n",'
                         ' (long long)g_n_vec, (long long)g_n_get, nq, used); }\n' + ENTRY, 1)
    t = t.replace(EXIT, '    if (1) { fprintf(stderr, "PH1 vec=%lld get=%lld\\n",'
                        ' (long long)g_n_vec, (long long)g_n_get); }\n' + EXIT, 1)
    pth = os.path.join(OUTD, '_ker_probe2.cpp')
    with io.open(pth, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    core = ab.SIM.extract_core(pth)
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    tu = os.path.join(OUTD, '_tu_probe2.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(['// probe2  %s %s' % (PKG, key), ab.SIM.PRELUDE, ab.SIM.HELPER,
                           ab.SIM.HALF_REF, shim, 'using namespace AscendC;',
                           '#define RADIUS_HAVE_VEC 1', core, drv]))
    exe = os.path.join(OUTD, '_probe2.exe')
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    o = os.path.join(OUTD, 'probe2_%s.txt' % key)
    raw, err = ab.run(exe, ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt,
                                      seed=(zlib.crc32(name.encode()) & 0xFFFF) + 7,
                                      same=same, half=400)[1], o, BN)
    d_ = ab.parse_stat(err)
    p0 = [ln for ln in err.split('\n') if ln.startswith('PH0 ')]
    p1 = [ln for ln in err.split('\n') if ln.startswith('PH1 ')]
    print('用例 %s  bn=%d  STAT vec=%d get=%d' % (name, BN, d_.get('vec', 0), d_.get('get', 0)))
    print('ExactFast 调用 %d 次' % len(p0))
    assert len(p0) == len(p1), 'PH0 %d 条 / PH1 %d 条' % (len(p0), len(p1))

    def gv(ln, key_):
        for it in ln[4:].split():
            if it.startswith(key_ + '='):
                return int(it.split('=')[1])
        return 0
    tot_in = sum(gv(b, 'vec') - gv(a, 'vec') for a, b in zip(p0, p1))
    get_in = sum(gv(b, 'get') - gv(a, 'get') for a, b in zip(p0, p1))
    nq = sum(gv(a, 'nq') for a in p0)
    print('  内部 vec=%d get=%d  外部 vec=%d get=%d'
          % (tot_in, get_in, d_.get('vec', 0) - tot_in, d_.get('get', 0) - get_in))
    print('  Σnq=%d  ⇒ 每查询：内部 %.2f 条 vec / %.2f 次标量读；全核 %.2f 条 vec'
          % (nq, tot_in / float(nq), get_in / float(nq), d_.get('vec', 0) / float(nq)))
    return 0


sys.exit(main())
