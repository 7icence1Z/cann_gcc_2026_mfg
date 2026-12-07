# -*- coding: utf-8 -*-
"""v2271 c3「Chunk-Outer + Query-Tile」臂 · 判题机拓扑 bn=40 对拍 + 仪器读数。

## 为什么必须另建（不是常设门禁，别写进台账）

`build/v2202_suite/run_suite.py`（34 用例）里 c3 的 fixture 是**稀疏**的（`h ≪ 64`），
新臂的 16 点样本密度门 `h_est >= 256` 直接把它挡回基线 ⇒ 34/34 PASS **只证明"没退化"，
不证明新臂跑过**（AGENTS §9 第 ⑳ 条：旧路自比旧路）。本脚本造**稠密** case 把臂真正压进去：

  1. `ok=1` 的核数 == 40（稠密档）／== 0（应回退档）—— 判决一致性；
  2. `Σ nq == m` —— 查询切片不漏不重；
  3. **A == B 逐字节** —— A 列 = 同源去掉钩子（= 血统 v2265 基线），B 列 = 挂臂；
  4. `hEst` 实测值 —— 记录门的实际位置，供真机对照。

## 本地脚手架（**不进包、不上传**）

- 驱动只调 `RadiusRunRange<DD,FP16>(a)`（不走 `Process`）⇒ 钩子必须注入那个重载；
- 钩子里的 `RadiusC3RawScan` 需要前向声明（臂定义在文件后部）；
- hostsim 的 `o0` 来自 `std::vector`（16 B 对齐）⇒ 包里两道 32 B 对齐门在本地**必然**不过，
  与 v2264 同因 ⇒ 本地删掉这两行（hostsim 没有对齐语义，包里的门与平台行为不变）。

用法: python -X utf8 -B build/v2271_gate.py [包名] [bn]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v2271-c3-rawscan'
BN = int(argv[1]) if len(argv) > 1 else 40
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'v2271_gate')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

SORT_STUBS = r'''
// ---- 本机脚手架：冻结 shim 缺这三个排序原语（v2xxx 谱系通病，基线同样复现）----
namespace AscendC {
template <typename... A> inline void Sort32(A&&...) {}
template <typename T, bool V = false, typename... A> inline void MrgSort(A&&...) {}
template <typename T> struct MrgSortSrcList {
    template <typename... A> explicit MrgSortSrcList(A&&...) {}
};
}
#define MTE2_S MTE2_V
'''

HOOK = r'''
    {   // ===== [本机脚手架] v2271 臂入口 + 仪器（不进包、不上传）=====
        const bool _ok = RadiusC3RawScan<DD, FP16>(a);
        float _h = -1.0f;
        {
            float xmn = 3.402823466e38f, xmx = -3.402823466e38f;
            float ymn = 3.402823466e38f, ymx = -3.402823466e38f;
            for (int _t = 0; _t < 16; ++_t) {
                float _p0 = 0.0f, _p1 = 0.0f, _p2 = 0.0f;
                RadiusLoadPoint<DD, FP16>(a.x, (int64_t)_t, _p0, _p1, _p2);
                if (_p0 < xmn) { xmn = _p0; }
                if (_p0 > xmx) { xmx = _p0; }
                if (_p1 < ymn) { ymn = _p1; }
                if (_p1 > ymx) { ymx = _p1; }
            }
            const float _dx = xmx - xmn, _dy = ymx - ymn;
            if (_dx > 0.0f && _dy > 0.0f) {
                _h = (float)(int32_t)a.n * 3.14159265358979f * a.r * a.r / (_dx * _dy);
            }
        }
        std::fprintf(stderr, "[v2271] bid=%d/%d ok=%d nq=%lld hEst=%.1f\n",
                     (int)a.bid, (int)a.bn, _ok ? 1 : 0,
                     (long long)(a.m * (a.bid + 1) / a.bn - a.m * a.bid / a.bn),
                     (double)_h);
        if (_ok) { return; }
    }
'''

# (名字, n, m, d, k, r, dtype, ignSame, same_ranges, half, 期望: 'in'/'out')
def build_cases():
    dense = (40, 12.0)     # hEst ≈ 1157
    cs = [
        ('dense-h1157-n16385-m512', 16385, 512, 2, 64, 12.0, 'f16', 0, False, 40, 'in'),
        ('dense-h4628-n16385-m512', 16385, 512, 2, 64, 24.0, 'f16', 0, False, 40, 'in'),
        ('edge-h289-n16385-m512', 16385, 512, 2, 64, 6.0, 'f16', 0, False, 40, 'in'),
        ('dense-m1500-n16385', 16385, 1500, 2, 64, 12.0, 'f16', 0, False, 40, 'in'),
        ('tail-n16392', 16392, 512, 2, 64, 12.0, 'f16', 0, False, 40, 'in'),
        ('tail-n16385+1-odd', 16386, 63, 2, 64, 12.0, 'f16', 0, False, 40, 'in'),
        ('ignsame-n8192-m8192', 8192, 8192, 2, 64, 12.0, 'f16', 1, True, 10, 'in'),
        ('sparse-h2.9', 16385, 512, 2, 64, 6.0, 'f16', 0, False, 400, 'out'),
        ('r0', 16385, 512, 2, 64, 0.0, 'f16', 0, False, 40, 'out'),
        ('k32', 16385, 512, 2, 32, 12.0, 'f16', 0, False, 40, 'out'),
        ('d3-f16', 16385, 512, 3, 64, 12.0, 'f16', 0, False, 40, 'out'),
        ('d2-f32', 16385, 512, 2, 64, 12.0, 'f32', 0, False, 40, 'out'),
        # 密度三档（half=40 ⇒ h = 16385·pi·r^2/6400；hEst 实测约 4.3x h）
        ('hsp-h37-n16385', 16385, 512, 2, 64, 2.15, 'f16', 0, False, 40, 'out'),
        ('hsp-h64-n16385', 16385, 512, 2, 64, 2.83, 'f16', 0, False, 40, 'in'),
        ('hsp-h300-n16385', 16385, 512, 2, 64, 6.10, 'f16', 0, False, 40, 'in'),
    ]
    return cs


def compose(tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    anchor = '        RadiusRunRange<DD, FP16>(a);'
    assert anchor in drv, 'drv.cpp 的调用行变了'
    drv = drv.replace(anchor, '        a.bn = bn; a.bid = bid;\n' + anchor)
    core = ab.SIM.extract_core(KERNEL)
    if os.environ.get('V2271_NOGATE') == '1':
        _g = 'if (!(hEst >= (float)(int32_t)(4 * (int32_t)U::KK))) { return false; }'
        assert _g in core, _g
        core = core.replace(_g, 'if (false) { return false; }')
    if os.environ.get('V2271_DBG') == '1':
        _anc = '                int32_t c = (int32_t)rc;'
        assert _anc in core, _anc
        _ins = (
            '                if (t == 0 && st == 0) {\n'
            '                    std::fprintf(stderr, "[dbg] st=%d rc=%d al=%d len=%d mkw0=%08x dd=",\n'
            '                        (int)st, (int)rc, (int)al, (int)len,'
            ' (unsigned)RadiusMutable(mkv).GetValue(0));\n'
            '                    for (int z = 0; z < 8; ++z) {'
            ' std::fprintf(stderr, " %g", (double)(float)RadiusMutable(dd).GetValue((uint32_t)z)); }\n'
            '                    std::fprintf(stderr, " sel=");\n'
            '                    for (int z = 0; z < 8; ++z) {'
            ' std::fprintf(stderr, " %g", (double)(float)RadiusMutable(sel).GetValue((uint32_t)z)); }\n'
            '                    std::fprintf(stderr, "\\n");\n'
            '                }\n')
        core = core.replace(_anc, _ins + _anc)
    if os.environ.get('V2271_NO_DEINT') == '1':   # 二分：关掉向量解交错，改走标量补点
        for _a, _b in (('const int32_t bulk = len & ~15;', 'const int32_t bulk = 0;'),
                       ('const int32_t qbulk = nq & ~15;', 'const int32_t qbulk = 0;')):
            assert _a in core, _a
            core = core.replace(_a, _b)

    fwd = ('template <int DD, bool FP16> __attribute__((noinline)) '
           'bool RadiusC3RawScan(const RadiusCoreArgs &a);\n\n')
    a_sig = ('template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>\n'
             '__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {')
    a_fwd = ('    RadiusRunRange<DD, FP16, SMALL_US, USE_CSR>(a, a.q0, a.q1, 0, 0x7FFFFFFFFFFFFFFFLL,'
             ' 0, 0x7FFFFFFFFFFFFFFFLL);\n')
    assert core.count(a_sig) == 1, 'RadiusRunRange(a) 签名变了'
    assert core.count(a_fwd) == 1, 'RadiusRunRange(a) 转发行变了'
    if tag == 'B':
        core = core.replace(a_sig, fwd + a_sig)
        core = core.replace(a_fwd, HOOK + a_fwd)
    # hostsim 的 o0/o1 只 16 B 对齐 ⇒ 本地去掉这两道门（包里保留）
    for name, txt in (('o0', '    if ((((uint64_t)(uintptr_t)a.o0) & 31u) != 0u) { return false; }\n'),
                      ('o1', '    if ((((uint64_t)(uintptr_t)a.o1) & 31u) != 0u) { return false; }\n')):
        if txt in core:
            core = core.replace(txt, '    // [本机] 32 B 对齐门（hostsim 无对齐语义）\n')
        else:
            print('  ⚠️ 对齐门 %s 文本没命中（本地未删，臂会全回退）' % name)
    parts = [
        '// 自动生成，勿手改（build/v2271_gate.py）  %s  %s  bn=%d' % (PKG, tag, BN),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#include <cstdio>',
        shim, SORT_STUBS, 'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-DFPGATE_LAND', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tu)
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


def parse_rows(err):
    rows = []
    for ln in (err or '').split('\n'):
        ln = ln.strip()
        if not ln.startswith('[v2271]'):
            continue
        d = {}
        for it in ln[len('[v2271]'):].split():
            if '=' in it:
                k, v = it.split('=', 1)
                try:
                    d[k] = int(v)
                except ValueError:
                    try:
                        d[k] = float(v)
                    except ValueError:
                        d[k] = v
        rows.append(d)
    return rows


def main():
    cas = build_cases()
    print('== v2271 c3 原始扫描臂 · 判题机拓扑 bn=%d · %s （%d 用例 × 2 列）=='
          % (BN, PKG, len(cas)))
    exA = compose('A')
    exB = compose('B')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half, want) in cas:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
        oA = os.path.join(OUTD, '%s.%s.%d.A.txt' % (PKG, name, BN))
        oB = os.path.join(OUTD, '%s.%s.%d.B.txt' % (PKG, name, BN))
        rA, eA = ab.run(exA, c, oA, BN)
        rB, eB = ab.run(exB, c, oB, BN)
        if rA is None or rB is None:
            print('  %-28s 运行失败 A=%s B=%s' % (name, (eA or '')[:60], (eB or '')[:60]))
            bad += 1
            continue
        rows = parse_rows(eB)
        okN = sum(1 for x in rows if x.get('ok'))
        sumnq = sum(x.get('nq', 0) for x in rows)
        hs = [x.get('hEst', -1.0) for x in rows]
        hEst = max(hs) if hs else -1.0
        chk = []
        eq = (rA == rB)
        if not eq:
            bad += 1
            chk.append('A!=B@%d' % next((t for t in range(min(len(rA), len(rB))) if rA[t] != rB[t]),
                                        min(len(rA), len(rB))))
        want_ok = BN if want == 'in' else 0
        if okN != want_ok:
            bad += 1
            chk.append('进臂 %d/%d 核（应 %d）' % (okN, BN, want_ok))
        if want == 'in' and sumnq != m:
            bad += 1
            chk.append('Σnq=%d != m=%d' % (sumnq, m))
        print('  %-28s %-4s 进臂=%2d Σnq=%-5d hEst=%-9.1f %s'
              % (name, 'OK' if eq else 'DIFF', okN, sumnq, hEst, ' '.join(chk)))
    print('')
    print('RESULT: %s   (%d 项不合格 / 共 %d 用例)' % ('PASS' if bad == 0 else 'FAIL', bad, len(cas)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
