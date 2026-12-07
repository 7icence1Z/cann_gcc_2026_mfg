# -*- coding: utf-8 -*-
"""nqbug · `RadiusSmallDirect` 的「每核查询数 nq」上界判别实验（本地 g++，不碰 NPU）。

判题机事实（任务书）：
  `v2356-b8probe` 与 `v2335-us4-fma` 内核逐字节相同，只有 `op_host/radius.cpp` 多一行
  `if (cap > 8) { cap = 8; }` ⇒ c1 的 blockDim 19→8 ⇒ 每核查询数 nq 4→10 ⇒ **WA**（precision_ratio 0.87875）。

为什么既有门禁 (**34/34 PASS** / `build/v2202_suite/run_suite.py`) 抓不到：
  ① `build/research/2dtile/drv.cpp` L91 调 `RadiusRunRange<DD, FP16>(a)` —— 模板默认参数
     `SMALL_US = false`（kernel L3492）⇒ **`RadiusSmallDirect` 在本地从来没被实例化、没被执行过**；
  ② 就算改成 `SMALL_US = true`，原 34 例的 `bn` 只有 1 / 20 / 40：
     `m=75,bn=20 ⇒ nq<=4`、`m=75,bn=40 ⇒ nq<=2`、`bn=1 ⇒ nq=75`（被 L2341 `nq > 16` 直接拒，
     退回厚路径 ⇒ 结论仍然是「厚路径对拍厚路径」）⇒ **nq ∈ [5,16] 这一整段本地零覆盖**。

本脚本（新脚本，只读冻结文件、只在内存里改 TU 文本）：
  · 把驱动的 `RadiusRunRange<DD, FP16>` 改成 `RadiusRunRange<DD, FP16, true, false>`（= µs key）；
  · 用 `build/v2202_suite` 的同一套 TU 拼装 + 同一个 `tools/radius_ref.py` 朴素全量扫 golden；
  · 对**同一个用例**扫 `bn`，把 nq_max = ceil(m/bn) 从 4 一路推到 10，看 golden 对拍从哪一档开始红。

跑法：
  python -X utf8 -B build/nqbug_probe.py                      # 默认跑 v2335-us4-fma
  python -X utf8 -B build/nqbug_probe.py v2357-nqfix          # 修完后同一张表应变全绿
  python -X utf8 -B build/nqbug_probe.py --full               # 加扫 D=2 / f32 / k=8 / k=64 / n=1024
"""
import io
import os
import subprocess
import sys
import time
import zlib

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import run_suite as rs          # noqa: E402
ab = rs.ab

SUBS = [
    # drv.cpp 里只有这一处进 kernel（`RadiusGlobalCSR` 那处已被下面第二行关掉）
    ('RadiusRunRange<DD, FP16>(av[(size_t)bid]);',
     'RadiusRunRange<DD, FP16, true, false>(av[(size_t)bid]);'),
    ('const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});',
     'const bool r = false; (void)bar; (void)av[(size_t)bid];'),
]


def build_exe_us(pkg, tag=''):
    """与 `build/fma5_probe.py::build_exe_us` 同源：SMALL_US=1 的 µs TU（无计数插桩）。"""
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点不唯一: %s' % old[:60]
        drv = drv.replace(old, new)
    for old, new in SUBS:
        assert drv.count(old) >= 1, 'µs TU 改写锚点不存在: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in rs.INJ:
        assert core.count(old) == 1, '插桩锚点命中 %d 次: %s' % (core.count(old), old[:70])
        core = core.replace(old, new)
    parts = [
        '// 自动生成（build/nqbug_probe.py, µs key = SMALL_US 1）  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        rs.DECL,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        rs.SHIMBASE + rs.SHIMTXT if isinstance(rs.SHIMBASE, str) else rs.SHIMBASE,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        rs.RUNTIME,
        drv + rs.DUMP,
    ]
    tu = os.path.join(rs.OUTD, '_tu_%s_nqbug%s.cpp' % (pkg, tag))
    exe = os.path.join(rs.OUTD, '_%s_nqbug%s.exe' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败（nqbug）: %s' % pkg)
    return exe, dt


# 判题 c1 的精确形状（`build/fma5_probe.py` L98 的同一组数：m=75 / k=32 / n=2048 / D=3 / fp16 / r=2.08 / 单批）
#   n=2048 恰在 `RadiusSmallDirect` 入口闸 `n > 2048` 的上边沿，k=32 ⇒ kk8==kk（fastW 支）。
C1 = ('c1-real', 2048, 75, 3, 32, 2.08, 'f16', 0, False, 400, 1, 1)
# 变体（--full）：只改一个旋钮，用来定位"哪一维与 nq 相乘后越界"
FULL = [
    C1,
    ('c1-d3k32-f32',  2048, 75, 3, 32, 2.08, 'f32', 0, False, 400, 1, 1),
    ('c1-d2k32-f32',  2048, 75, 2, 32, 2.08, 'f32', 0, False, 400, 1, 1),
    ('c1-d2k32-f16',  2048, 75, 2, 32, 2.08, 'f16', 0, False, 400, 1, 1),
    ('c1-d3k8-f32',   2048, 75, 3,  8, 2.08, 'f32', 0, False, 400, 1, 1),
    ('c1-d3k64-f32',  2048, 75, 3, 64, 2.08, 'f32', 0, False, 400, 1, 1),
    ('c1-n1024-d3k32', 1024, 75, 3, 32, 2.08, 'f32', 0, False, 400, 1, 1),
    ('c1-neg-d3k32',  2048, 75, 3, 32, 0.0, 'f32', 0, False, 400, 1, 1),
    ('c1-ign-d3k32',  2048, 96, 3, 32, 2.08, 'f32', 1, False, 400, 1, 1),
]
# nq_max = ceil(m/bn)：m=75 ⇒ 19→4、15→5、13→6、11→7、10→8、9→9、8→10
BNS = [20, 19, 15, 13, 11, 10, 9, 8]


def nq_of(m, bn):
    """每核查询数（drv.cpp L75-76 的 `q0 = M*bid/bn`、`q1 = M*(bid+1)/bn` 同式）。"""
    return max((m * (b + 1)) // bn - (m * b) // bn for b in range(bn))


def run_spec(exe, spec, bn):
    name, n, m, d, k, r, dt, ign, same, hf, bx, by = spec
    c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                   seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                   nohit=False, same=same, bx=bx, by=by, half=hf)[1]
    out = os.path.join(rs.OUTD, '%s_%s_b%d.txt' % ('nqbug', name, bn))
    t0 = time.monotonic()
    raw, err = ab.run(exe, c, out, bn)
    rd = time.monotonic() - t0
    if raw is None:
        return 'CRASH', (err or '')[-160:], rd
    ok, msg, det = rs.cmp_gold(raw, c)
    return ('PASS' if ok else 'FAIL'), (det if not ok else ''), rd


def main(argv):
    pkg = 'v2335-us4-fma'
    full = '--full' in argv
    for a in argv[1:]:
        if not a.startswith('-'):
            pkg = a
    os.makedirs(rs.OUTD, exist_ok=True)
    exe, cdt = build_exe_us(pkg)
    print('=' * 108)
    print('[nqbug] pkg=%s  SMALL_US=1  TU 编译 %.2f s' % (pkg, cdt))
    print('  golden: tools/radius_ref.py closed-attr-global-scan（朴素全量扫）；bn 只改"每核查询数"，语义不变')
    print('  nq 的上界来源：L2340-2343 `nq > 16`（kk8==kk 支）/ `tot8 > 1024`（kk8!=kk 支）')
    print('=' * 108)
    specs = FULL if full else [C1]
    bad_any = 0
    for spec in specs:
        name, n, m = spec[0], spec[1], spec[2]
        print('--- %s  n=%d m=%d d=%d k=%d %s%s' % (
            name, n, m, spec[3], spec[4], spec[6], '  ignSame' if spec[7] else ''))
        print('    %-4s %-6s %-6s %-6s %s' % ('bn', 'nq_max', '结果', 'ms', '首个差异'))
        for bn in BNS:
            st, det, rd = run_spec(exe, spec, bn)
            if st != 'PASS':
                bad_any += 1
            print('    b%-3d %-6d %-6s %-6.0f %s' % (bn, nq_of(m, bn), st, rd * 1e3, det[:110]))
    print('-' * 108)
    if bad_any:
        print('RESULT: %d 个 (用例,bn) 与 golden 不符 ⇒ 本地复现成功（nq 上界是真实的结构约束）' % bad_any)
        return 0
    print('RESULT: 全绿 ⇒ 本地复现不出（这张表对该 bug 零覆盖）')
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
