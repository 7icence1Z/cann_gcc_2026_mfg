# -*- coding: utf-8 -*-
"""v2218 三段差分对拍：证明「父包不动」+「新臂 ≡ 父包标量链」+「新臂真的跑了」。

为什么需要：`_suite_vec.py` 与本仓 hostsim 都**进不到**新臂——
  ① `_suite_vec.py` 的 29 条用例全是 `bx=by=1`（该脚本 L79 自己写明），
     而新臂的门要求 `seg`（`bx>1 ∨ by>1`）⇒ 零覆盖；
  ② 新臂的派发点在 `[CORE-END]` **之后**的薄入口里，而 hostsim / 2dtile 驱动调的是
     `RadiusRunRange`（`[CORE-END]` 之前）⇒ 谁也到不了；
  ③ v2202 血统在 `_suite_vec.py` 的 B 列**根本编不过**（shim2dt.h 没有 `MrgSort`），
     父包同样编不过 ⇒ 那道常设门禁对本血统已失效（本脚本开头会复验这一点）。

本脚本因此**不改任何已存在文件**，只在拼装出的 TU 文本里注入两行：
  `a.mink = V2218_AB_MINK;`（扮演 host 的 `tiling->mink`）
  以及把驱动里的 `RadiusRunRange<DD, FP16>(a);` 换成**忠实镜像薄入口**的
  「先试 v2218 臂、未兑现再走父包原路」。
三段对拍（同一批用例、同一批点云，逐 token 比 int64 输出）：
  P  = 父包 v2202，B 列（`RADIUS_HAVE_VEC` 定义，probe/bhead 按真实 host 下发的值）
  N0 = 新包 v2218，同一 TU，`V2218_AB_MINK=0` ⇒ 必须**逐字节等于 P**（证明补丁在关时完全惰性）
  N1 = 新包 v2218，同一 TU，`V2218_AB_MINK=1` ⇒ 必须**逐字节等于 N0**（证明新臂 ≡ 父包链）
另加 `ARM` 计数：N1 在门内用例上必须 > 0（证明不是零证据），在门外用例上必须 = 0。

用法：python -B build/v2218_ab.py
退出码 0 = 全绿。
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_suite')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_v2218ab_%d.txt' % os.getpid())

PAR = 'v2202-c5-cidfold'
NEW = 'v2218-c2c8-minkernel'
KER = {p: os.path.join(ROOT, 'ops', 'radius', p, 'op_kernel', 'radius.cpp') for p in (PAR, NEW)}

A_QBLK = '        a.qblk = qblk;'
A_CALL = '        RadiusRunRange<DD, FP16>(a);'
INJ_ARM = '''        bool hitM = false;
        if (a.mink != 0) {
            if (FP16) { hitM = RadiusMinC2C8<DD, true>(a, a.q0, a.q1); }
            else      { hitM = RadiusMinC2C8<DD, false>(a, a.q0, a.q1); }
        }
        if (hitM) { fprintf(stderr, "ARM 1\\n"); } else { RadiusRunRange<DD, FP16>(a); }'''


def compose(pkg, vec, inject, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    if inject:
        assert drv.count(A_QBLK) == 1, 'drv.cpp 的 qblk 锚点不唯一，拒绝注入'
        assert drv.count(A_CALL) == 1, 'drv.cpp 的 RadiusRunRange 锚点不唯一，拒绝注入'
        drv = drv.replace(A_QBLK, A_QBLK + '\n        a.mink = V2218_AB_MINK;   // [v2218-ab] 扮演 host 的 minkOn')
        drv = drv.replace(A_CALL, INJ_ARM)
    core = ab.SIM.extract_core(KER[pkg])
    assert 'RadiusRunRange' in core, '切出来的 core 段不对'
    with io.open(os.path.join(HERE, 'v2218_shim_ext.h'), encoding='utf-8') as f:
        ext = f.read()
    parts = [
        '// 自动生成，勿手改（build/v2218_ab.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        ext,
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    key = '%s_%s_m%d' % (pkg, tag, inject)   # ⚠️ 必须带 inject：否则 mink=0/1 会互相覆盖同一个 exe
    tu = os.path.join(OUTD, '_tu_v2218ab_%s.cpp' % key)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_v2218ab_%s.exe' % key)
    cmd = [ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu]
    if inject:
        cmd.insert(-1, '-DV2218_AB_MINK=%d' % inject)
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    print('  编译 OK: %s %s' % (pkg, tag))
    return exe


# name, n, m, d, k, r, ign, dtype, bx, by, half, bn(mode)
#   bn mode: 'B4' = min(4, m)（判题拓扑口径）；整数 = 直给
CASES = [
    # ---- 门内：fp32 ∧ bx>1 ⇒ c2 形态（probe = 三区序） ----
    ('c2-n64-m8-k1-bx2',       64,   8, 2,  1, 6.0, False, 'f32', 2, 1,   4, 'B4'),
    ('c2-n200-m12-k8-bx3',    200,  12, 2,  8, 2.0, False, 'f32', 3, 1, 400, 'B4'),
    ('c2-n512-m32-k5-bx4-by2', 512,  32, 2,  5, 2.0, True,  'f32', 4, 2, 400, 'B4'),
    ('c2-n1023-m64-k3-bx2',  1023,  64, 2,  3, 6.0, False, 'f32', 2, 1,   4, 'B4'),
    ('c2-n1024-m128-k8-bx4', 1024, 128, 2,  8, 1.0, False, 'f32', 4, 1, 400, 'B4'),
    ('c2-n7-m4-k2-bx2',         7,   4, 2,  2, 0.5, False, 'f32', 2, 1, 400, 'B4'),
    ('c2-n200-m1-k1-bx2',     200,   1, 2,  1, 2.0, False, 'f32', 2, 1, 400, 'B4'),
    # ---- 门内：fp16 ∧ bx==1 ∧ by>1 ⇒ c8 形态（bhead = 批窗先行） ----
    ('c8-n200-m12-k8-by3',    200,  12, 2,  8, 2.0, False, 'f16', 1, 3, 400, 'B4'),
    ('c8-n512-m32-k4-by4',    512,  32, 2,  4, 6.0, True,  'f16', 1, 4,   4, 'B4'),
    ('c8-n1024-m128-k8-by2', 1024, 128, 2,  8, 1.0, False, 'f16', 1, 2, 400, 'B4'),
    # ---- 门内但 m > 128：host 门不开（本脚本强行开）⇒ 只考 kernel 侧容量闸 ----
    ('X-m130-k8-bn4',         200, 130, 2,  8, 2.0, False, 'f32', 2, 1, 400, 'B4'),
    # ---- 门外：新臂必须**一次都不兑现**（ARM 计数 = 0），且输出仍与父包逐字节相同 ----
    ('X-k32-gt8',             200,  12, 2, 32, 2.0, False, 'f32', 2, 1, 400, 'B4'),
    ('X-n4097-gt1024',       4097,  12, 2,  1, 2.0, False, 'f32', 2, 1, 400, 'B4'),
    ('X-notseg-bxby1',        200,  32, 2,  2, 2.0, False, 'f32', 1, 1, 400, 'B4'),
    ('X-d3',                  200,  12, 3,  2, 2.0, False, 'f32', 2, 1, 400, 'B4'),
    ('X-nsl-over-288-bn2',    200, 128, 2,  8, 2.0, False, 'f32', 2, 1, 400, 2),
]


def run_one(exe, tag, cs, bn, f16, outsuffix):
    path = os.path.join(OUTD, '%s.%s.txt' % (tag, outsuffix))
    raw, err = ab.run(exe, cs, path, bn=bn, qblk=0, probe=0 if f16 else 1,
                      bhead=1 if f16 else 0)
    narm = sum(1 for ln in (err or '').split('\n') if ln.strip() == 'ARM 1')
    if err and ('STUB-REACHED' in err):
        raise SystemExit('shim 桩被调用（CSR 路径进了）：%s %s' % (tag, err))
    return raw, narm


def main():
    print('== v2218 三段差分：父包 vs 新包(mink=0) vs 新包(mink=1) ==')
    print('   （probe/bhead 一律按真实 host 由 dtype 推出的值：fp32 ⇒ probe=1，fp16 ⇒ bhead=1）')
    exP = compose(PAR, True, 0, 'B')
    exPA = compose(PAR, False, 0, 'A')
    exN0 = compose(NEW, True, 0, 'B')
    exN1 = compose(NEW, True, 1, 'B')
    exNA = compose(NEW, False, 0, 'A')
    bad = 0
    narm_tot = 0
    prediv = []
    for spec in CASES:
        name, n, m, d, k, r, ign, dt, bx, by, half, bnm = spec
        f16 = (dt == 'f16')
        bn = min(4, m) if bnm == 'B4' else int(bnm)
        tag, cs = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=7, bx=bx, by=by,
                             half=half)
        pa, _ = run_one(exPA, 'PA', cs, bn, f16, name)
        p, _ = run_one(exP, 'P', cs, bn, f16, name)
        n0, _ = run_one(exN0, 'N0', cs, bn, f16, name)
        n1, a1 = run_one(exN1, 'N1', cs, bn, f16, name)
        na, _ = run_one(exNA, 'NA', cs, bn, f16, name)
        d01 = ab.cmp_bytes(p, n0)
        d11 = ab.cmp_bytes(n0, n1)
        dAA = ab.cmp_bytes(pa, na)
        dAB = ab.cmp_bytes(pa, p)
        if dAB != 'OK':
            prediv.append(name)
        gate = name.startswith(('c2-', 'c8-', 'X-m130'))
        armok = (a1 > 0) if gate else (a1 == 0)
        narm_tot += a1
        rowok = (d01 == 'OK') and (d11 == 'OK') and (dAA == 'OK') and armok
        if not rowok:
            bad += 1
        print('  %-26s bn=%-2d P=N0:%-4s N0=N1:%-4s P_A=N_A:%-4s 父包A/B:%-9s ARM=%d %s %s'
              % (name, bn, d01, d11, dAA, dAB, a1, ('门内' if gate else '门外'),
                 'OK' if rowok else 'FAIL'))
    print('')
    print('  ARM 兑现总数 = %d（新臂真的跑了才算数）' % narm_tot)
    if prediv:
        print('  ⚠️ 父包自身 A/B 列不一致（与 v2218 无关，父包既有现象）: %s' % ', '.join(prediv))
    print('RESULT: %s   (%d 条不一致 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
