# -*- coding: utf-8 -*-
"""v1606-halff16 的语义门禁（**只证语义，不是性能证据**）。

与 `_suite_vec.py` 的关系：同一个脚手架（`build/research/2dtile/ab2dt.py` + `shim2dt.h` + `drv.cpp`），
但本套件要三列（`_suite_vec.py` 只有两列），并且要抓 half 原生臂的**插桩计数**：

  A  = 同一份 v1606 内核，**不定义** RADIUS_HAVE_VEC ⇒ 逐查询标量链（出厂路径 = 判题 golden 的同式）
  B  = 同一份 v1606 内核，**定义** RADIUS_HAVE_VEC ⇒ 向量臂（half 原生 d2 + 宽门 + fp32 复核）
  R  = **基线 v940-c2vec** 的向量臂（用来证「v1606 与 v940 逐字节相同」）

判据（任一不满足即 FAIL）：
  ① A == B           —— 向量臂 ≡ 标量链（v1606 自己的 golden）
  ② B == R           —— v1606 ≡ v940（本包唯一变量之外的输出一个字节都不许动）
  ③ 同 `bn` 下 B==R 且 `[H16] cmp` 与 `bn` 无关 —— `hNative` 与核数无关（§9 ⑳ 的核无关性）
  ④ `[H16] cmp > 0`  —— 在 fp16∧域内用例里 half 原生臂**真的执行了**（不是"门全绿但机制 0 次"）
  ⑤ `[H16] cmp == 0` —— 在 fp32 用例、以及**域外 r=300 / r=200.0001 用例**里 half 臂**一律不介入**
                        （域外那条同时要求 B==A==R ⇒ 回退到 v940 老路且输出逐字节相同）

用法： python -B build\\cb01\\halfw\\suite_v1606.py [-v]
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
FRAG = os.path.join(HERE, 'shim_h166.h')             # 续写段（half 算术 / half CompareScalar / 计数）
PKG = 'v1606-halff16'
BASE = 'v940-c2vec'
KERN = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
KERN0 = os.path.join(ROOT, 'ops', 'radius', BASE, 'op_kernel', 'radius.cpp')
for p in (AB, SHIM, FRAG, KERN, KERN0):
    assert os.path.isfile(p), p

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_suite')
os.makedirs(OUTD, exist_ok=True)
# 共享用例路径会串味（AGENTS §8.3）⇒ 按 PID 分文件
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

VERBOSE = '-v' in sys.argv


def compose(kern, tag, vec, frag):
    """拼一个 TU。frag=True 时把 shim_h166.h 续写在冻结桩之后、`using namespace AscendC;` 之前。"""
    with io.open(SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kern)
    parts = [
        '// 自动生成，勿手改（build/cb01/halfw/suite_v1606.py）  %s  %s' % (tag, os.path.basename(kern)),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
    ]
    if frag:
        with io.open(FRAG, encoding='utf-8') as f:
            parts.append(f.read())
    parts += [
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s.exe' % tag)
    return exe


H16 = re.compile(r'\[H16\] add=(\d+) mul=(\d+) cmp=(\d+) lane=(\d+)')


def h16(err):
    m = H16.search(err or '')
    if not m:
        return None
    return tuple(int(x) for x in m.groups())


# 用例矩阵（形状按判题 8 格的真实路由反推，见 AGENTS §0.4）
#   fp16 ∧ 域内 ⇒ half 原生臂；fp32 ⇒ 老路；r 超 200 ⇒ 回退。
#   bx/by > 1 ⇒ a.seg（c8 是 bx==1 ∧ by>1；c2 是 bx>1）
CASES = [
    # name                     n      m    d  k    r        dt    ign   same  half bx by
    ('c3like-f16-d2-k64',     8193,  120,  2, 64,  2.0,    'f16', False, False, 4,  1, 1),
    ('c7like-f16-d3-k32',     4097,  120,  3, 32,  2.0,    'f16', False, False, 4,  1, 1),
    ('c8like-f16-d3-by4',     4097,  120,  3, 32,  2.0,    'f16', False, False, 4,  1, 4),
    ('f16-d2-sparse-r6',      4097,  100,  2,  8,  6.0,    'f16', False, False, 400, 1, 1),
    ('f16-d3-sparse-r6',      4097,  100,  3, 16,  6.0,    'f16', False, False, 400, 1, 1),
    ('f16-d3-tiny-r0126',     2049,   64,  3,  8,  0.126,  'f16', False, False, 400, 1, 1),
    ('f16-d2-self-ign',       1025,  1025, 2, 16,  6.0,    'f16', True,  True,  400, 1, 1),
    ('f16-d2-n2048-edge',     2048,   64,  2,  8,  2.0,    'f16', False, False, 4,  1, 1),
    ('f16-d2-n2049-tail',     2049,   64,  2,  8,  2.0,    'f16', False, False, 4,  1, 1),
    ('f32-d2-k8-nomix',       4097,  100,  2,  8,  6.0,    'f32', False, False, 400, 1, 1),
    ('f32-d3-k8-nomix',       4097,  100,  3,  8,  6.0,    'f32', False, False, 400, 1, 1),
    # 🔴 不赌数据的唯一证据：r=300 ⇒ r²=90000 > 40000 ⇒ 整条回退 v940 的 Cast 老路
    ('f16-d3-OUT-OF-DOMAIN',  4097,  100,  3,  8,  300.0,  'f16', False, False, 4,  1, 1),
    # 边界：r=200.0 ⇒ r² = 40000 == 门 ⇒ **仍走** half 臂（最宽带上界）
    ('f16-d2-r200-EDGE-IN',   2049,   64,  2,  8,  200.0,  'f16', False, False, 4,  1, 1),
    # 边界：r=200.0001 ⇒ r² > 40000 ⇒ 回退
    ('f16-d2-r200-EDGE-OUT',  2049,   64,  2,  8,  200.0001, 'f16', False, False, 4, 1, 1),
]

# ⚠️ 常设门禁 `build/_suite_vec.py` 对本包**结构性编不过**：它用的冻结 `shim2dt.h` 里
#    `Adds/Mul/Add` 是 `template<T>` 但 `half` 没有 `operator+/*`（真机有，桩里没有）
#    ⇒ 任何做 fp16 算术的内核在它那里都是编译错误，也就是说**常设门禁对 half 原生臂零覆盖**。
#    本套件就是它的等价超集：下面这 29 条与 `_suite_vec.py` **逐字同表、同 seed**（bn=1 同口径），
#    只是多两列（R=v940 基线）与插桩判据。`_suite_vec.py` 的失败要在 NOTES 里按此归因，不是本包 WA。
CASES_STANDING = [
    # name                 n      m    d  k   r     dtype  ign  same half
    ('n256-d2-k8',         256,   33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n257-d3-k32',        257,   97,  3, 32, 6.0,  'f32', False, False, 400),
    ('n1025-d2-k8',        1025,  33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n1025-d3-k8',        1025,  33,  3, 8,  6.0,  'f32', False, False, 400),
    ('n1025-d3-f16-k32',   1025,  97,  3, 32, 6.0,  'f16', False, False, 400),
    ('n2048-d2-k8',        2048,  33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n2049-d2-k16',       2049,  33,  2, 16, 6.0,  'f32', False, False, 400),
    ('n4097-d2-k8',        4097,  40,  2, 8,  6.0,  'f32', False, False, 400),
    ('n4097-d3-k8',        4097,  40,  3, 8,  6.0,  'f32', False, False, 400),
    ('n4097-d2-f16-k8',    4097,  40,  2, 8,  6.0,  'f16', False, False, 400),
    ('n4097-d3-k64',       4097,  40,  3, 64, 6.0,  'f32', False, False, 400),
    ('n16385-d2-k32',      16385, 33,  2, 32, 6.0,  'f32', False, False, 400),
    ('dense-d2-n4097',     4097,  33,  2, 8,  2.0,  'f32', False, False, 4),
    ('dense-d3-n1025',     1025,  97,  3, 8,  2.0,  'f32', False, False, 4),
    ('dense-f16-d2-n4097', 4097,  33,  2, 8,  2.0,  'f16', False, False, 4),
    ('fullk8-d2-n4097',    4097,  4097, 2, 8, 100.0, 'f32', False, True,  4),
    ('fullk64-d3-n1025',   1025,  1025, 3, 64, 100.0, 'f32', False, True,  4),
    ('r0-d2-n4097',        4097,  40,  2, 8,  0.0,  'f32', False, False, 400),
    ('r0-d3-n1025',        1025,  97,  3, 8,  0.0,  'f32', False, False, 400),
    ('ign-d2-n1025',       1025,  1025, 2, 16, 6.0, 'f32', True,  True,  400),
    ('ign-d3-n1025-f16',   1025,  1025, 3, 8,  6.0, 'f16', True,  True,  400),
    ('f16-d3-n4097-k32',   4097,  97,  3, 32, 6.0,  'f16', False, False, 400),
    ('f16-d2-n2049-k4',    2049,  33,  2, 4,  6.0,  'f16', False, False, 400),
    ('sparse-k64-d2-n2049',  2049, 33, 2, 64, 6.0,  'f32', False, False, 400),
    ('sparse-k128-d2-n2049', 2049, 33, 2, 128, 6.0, 'f32', False, False, 400),
    ('m75-k64-d2-n256',    256,  75, 2, 64, 6.0,  'f32', False, False, 400),
    ('m75-k128-d2-n256',   256,  75, 2, 128, 6.0, 'f32', False, False, 400),
    ('packmix-d2-n4097',   4097, 33, 2, 16, 6.0, 'f32', False, False, 200),
    ('packofl-d2-n4097',   4097, 33, 2, 16, 6.0, 'f32', False, False, 100),
]

# 需要扫核数的用例（§9 ⑳：判题拓扑 bn=40）+ 必须在 bn 上计数一致
BNSWEEP = ['c3like-f16-d2-k64', 'c7like-f16-d3-k32', 'c8like-f16-d3-by4']


def split_nq(m, bn):
    """drv.cpp L75-77 的分核式（hostsim 代理判题 blockDim=bn 的拓扑）：Σ(q1-q0) == m 恒成立。"""
    nq = []
    for b in range(bn):
        q0 = m * b // bn
        q1 = m * (b + 1) // bn
        nq.append(q1 - q0)
    return nq


def main():
    print('== v1606-halff16 语义门禁：A=标量链 / B=half 原生臂 / R=v940 基线 ==')
    print('   阶段一 = 常设 29 用例（与 _suite_vec.py 同表同 seed，bn=1 同口径）')
    print('   阶段二 = 本包 14 个靶向用例（判题形状代理 + 域外回退 + 门边界，bn=40）')
    exA = compose(KERN, PKG + '_A', False, False)
    exB = compose(KERN, PKG + '_B', True, True)
    exR = compose(KERN0, BASE + '_R', True, False)

    bad = 0
    seen = {}

    def run_list(cases, tag, default_bn):
        nonlocal bad
        print('\n---- %s ----' % tag)
        for t in cases:
            (name, n, m, d, k, r, dt, ign, same, half) = t[:10]
            bx = t[10] if len(t) > 10 else 1
            by = t[11] if len(t) > 11 else 1
            seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
            _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                                same=same, half=half, bx=bx, by=by)
            bns = [1, 40] if name in BNSWEEP else [default_bn]
            res = {}
            for bn in bns:
                oA = os.path.join(OUTD, '%s.%s.A.bn%d.txt' % (PKG, name, bn))
                oB = os.path.join(OUTD, '%s.%s.B.bn%d.txt' % (PKG, name, bn))
                oR = os.path.join(OUTD, '%s.%s.R.bn%d.txt' % (PKG, name, bn))
                rA, eA = ab.run(exA, c, oA, bn)
                rB, eB = ab.run(exB, c, oB, bn)
                rR, eR = ab.run(exR, c, oR, bn)
                if rA is None or rB is None or rR is None:
                    print('  %-24s bn=%-2d 运行失败 A=%s B=%s R=%s' % (name, bn, eA, eB, eR))
                    bad += 1
                    continue
                okAB = (rA == rB)    # ① 向量臂 ≡ 标量链
                okBR = (rB == rR)    # ② v1606 ≡ v940
                okAR = (rA == rR)
                hA, hB, hR = h16(eA), h16(eB), h16(eR)
                want_fire = (dt == 'f16') and (r <= 200.0)
                fired = (hB is not None) and (hB[2] > 0)
                ok_inst = (hB is not None) and (fired == want_fire)
                if hA is not None:
                    ok_inst = ok_inst and (hA[2] == 0) and (hA[0] == 0) and (hA[1] == 0)
                if hR is not None and hR[2] != 0:
                    ok_inst = False                  # v940 里不可能出现 half CompareScalar
                if ok_inst and fired:
                    # 每次 half CompareScalar 的 calCount 必须是 128 的倍数（官方 Compares.html：
                    #   count 要 256 B 对齐 ⇒ 半精 = 128 的倍数）⇒ Σlane 也必是 128 的倍数。
                    #   ⚠️ 不能写成 `lane % (128*cmp)`：尾块 al 只有 128（如 n=4097 ⇒ 块1 valid=1），
                    #   与满块 2048 混在一起时那个比式不成立，是**判据写错**，不是内核错。
                    if hB[3] % 128 != 0:
                        ok_inst = False
                    if not (128 <= hB[3] // max(1, hB[2]) <= 2048):
                        ok_inst = False
                got = (okAB and okBR and okAR and ok_inst)
                res[bn] = (okAB, okBR, okAR, hB)
                if not got:
                    bad += 1
                print('  %-24s bn=%-2d A==B:%-5s B==R:%-5s A==R:%-5s cmp=%-6s %s'
                      % (name, bn, okAB, okBR, okAR,
                         (hB[2] if hB else 'NA'), '' if got else '  <<< FAIL'))
            if len(res) > 1:      # ③ 核数无关性：cmp 计数必须与 bn 无关
                cs = [v[3][2] for v in res.values() if v[3]]
                if len(cs) == 2 and cs[0] != cs[1]:
                    print('  %-24s <<< FAIL  half 臂计数随核数变化: %s' % (name, res))
                    bad += 1
            seen.setdefault(m, name)

    run_list(CASES_STANDING, '阶段一：常设 29 用例（bn=1）', 1)
    run_list(CASES, '阶段二：本包靶向用例（bn=40）', 40)

    # §9 ⑳：bn=40 的分核账（Σnq == m 由分核式望远镜式保证，这里逐核打印 + 数值核验）
    print('\n== bn=40 分核账（drv.cpp L75-77：a.q0=m*b/bn, a.q1=m*(b+1)/bn）==')
    for m in sorted(seen):
        nq = split_nq(m, 40)
        nonempty = sum(1 for x in nq if x > 0)
        ok = (sum(nq) == m)
        print('  m=%-6d Σnq=%-6d %s  非空核=%d/40  nq=%s'
              % (m, sum(nq), 'OK' if ok else 'MISMATCH', nonempty,
                 (str(nq) if VERBOSE else '%d..%d' % (min(nq), max(nq)))))
        if not ok:
            bad += 1
    print('')
    print('RESULT: %s   (%d 处不一致)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


sys.exit(main())
