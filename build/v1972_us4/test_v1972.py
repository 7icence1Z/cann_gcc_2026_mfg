# -*- coding: utf-8 -*-
"""`ops/radius/v1972-us4-turbo` 的本地对拍（**只证语义，不证时间**）。

## 它在证什么

本包给判题 µs 四格加了一条**门口快路**（`RadiusSmallDirect` / `RadiusSmallDirectSeg`）：
在 `radius()` 入口把 tiling 的 12 个标量读成局部变量，直接调臂函数并 `return`，
**不走** `KernelRadius` 构造 / `SetTiling` / `Process()` 的接缝计算。

常设五道门（`_suite_vec` / `_suite_cells` / `_suite_seg` / `v1032_pc` / `_prefire_check`）
**一条都编不到那段代码**（它在 [CORE-END] 之后，`extract_core` 切不到），所以本脚本改用
`build/v1972_us4/drv_us.cpp`（`RadiusRunRange<DD,FP16,true>` + 可直接调臂的 `arm` 模式）：

    A 列 = 包体原样、**不定义** `RADIUS_HAVE_VEC` ⇒ 走 `SMALL_US = true` 的原路（标量链 / 老向量臂）
    B 列 = 同一份包体、定义 `RADIUS_HAVE_VEC` + `arm=1` ⇒ 逐核**直接**调臂函数

判据三条，缺一不算过：
  ① **逐核 `hit == 1`**（`ARM bins == ARM hit`）—— 概率性分支不能只看"输出对"，
     任何一个核 decline 都是"那一格收益归零"（AGENTS §9 第 20 条）；
  ② A 与 B 的输出**逐 token 全等**（输出是 int64 ⇒ 逐 token = 逐字节）；
  ③ 两侧 canary（`out` 前后各 64 个 424242）都没被踩。

## 覆盖

判题 µs 四格的形状（`bn = 20` 是判题拓扑，另加 `bn = 40` 防"每核工作量"型退化）：
`c1`(D3/f32/!seg) `c2`(D2/f32/bx>1) `c7`(D3/f16) `c8`(D2/f16/bx=1∧by>1)；
再叠：`n % 64 != 0`（父包 `pf` 投毒 bug 的判据）、`n = 65 / 130`（极小 n）、
`k = 24 / 30`（`k % 8 != 0` ⇒ 逐查询裁剪写）、`k = 64`（`kk8 == kk` 容量分支）、
`m = 800`（`nq = 40` ⇒ 容量闸松开的对象）、`out` 基址 32 B 但不 64 B 对齐（`ooff=4`）、
`by > bx`（标量链"钳到末批"）、空批（`px` 相邻相等 + 末批 `px[bx] == n`）、
`ignore_same_index`（旋转坐标下的自剔除车道 `(qi-rb+n)%n`）。

用法: python -X utf8 -B build/v1972_us4/test_v1972.py
退出码 0 = 全绿。
"""
import importlib.util
import io
import os
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
DRV = os.path.join(HERE, 'drv_us.cpp')
PKG = 'v1972-us4-turbo'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_out')
CASE = os.path.join(OUTD, '_case.txt')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

assert os.path.isfile(KERNEL), KERNEL
assert os.path.isfile(DRV), DRV
os.makedirs(OUTD, exist_ok=True)


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, encoding='utf-8') as f:
        drv = f.read()
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/v1972_us4/test_v1972.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：不定义 RADIUS_HAVE_VEC ⇒ 原路（标量链 / 老向量臂）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    t0 = time.time()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %-6s %5.1f s  (%d 行 TU)' % (tag, time.time() - t0, len(parts[-1].split('\n'))))
    return exe


def run(exe, case, out, arm, bn, ooff=0, qblk=0):
    ab.REF.dump_case(case, CASE)
    p = subprocess.run([exe, CASE, out, str(arm), str(bn), str(ooff), str(qblk)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = (p.stderr or '').strip()
    if p.returncode != 0:
        return None, err
    with io.open(out, 'rb') as f:
        return f.read(), err


def stat(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 ', 'ARM '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=')
                        d[k] = int(v)
    return d


# name, n, m, d, k, r, dtype, ign, bx, by, half, same, bns, ooff, px(可选覆盖)
CASES = [
    ('c1-f32-d3-n1024-k32',      1024,  75, 3, 32, 6.0, 'f32', False, 1, 1, 400, False, (20, 40), 0, None),
    ('c1-f32-d3-n1000-k32',      1000,  75, 3, 32, 6.0, 'f32', False, 1, 1, 400, False, (20,),     0, None),
    ('c7-f16-d3-n1024-k32',      1024,  75, 3, 32, 6.0, 'f16', False, 1, 1, 400, False, (20, 40), 0, None),
    ('c7-f16-d3-n130-k32',        130,  75, 3, 32, 6.0, 'f16', False, 1, 1, 400, False, (20,),     0, None),
    ('c1-f32-d3-n2048-k64-dense', 2048, 75, 3, 64, 2.0, 'f32', False, 1, 1,   4, False, (20,),     0, None),
    ('c2-f32-d2-bx4-k24',        1024, 200, 2, 24, 6.0, 'f32', False, 4, 2, 400, False, (20, 40), 0, None),
    ('c2-f32-d2-bx8-k30-n777',    777, 240, 2, 30, 6.0, 'f32', False, 8, 3, 400, False, (20, 40), 4, None),
    ('c8-f16-d2-bx1-by4-k24',    1024, 300, 2, 24, 6.0, 'f16', False, 1, 4, 400, False, (20, 40), 0, None),
    ('seg-f16-d2-ign-bx4by4',     800, 800, 2, 24, 6.0, 'f16', True,  4, 4, 400, True,  (20,),     0, None),
    ('seg-f32-d2-empty-bx5by5',  1024, 160, 2, 24, 6.0, 'f32', False, 5, 5, 400, False, (20,),     0,
     [0, 0, 512, 512, 1024, 1024]),
]


def main():
    t_all = time.time()
    print('=' * 96)
    print('v1972-us4-turbo 门口快路对拍：A = 原路(SMALL_US) vs B = 臂函数直调（逐核 hit 必为 1）')
    print('=' * 96)
    d = io.open(KERNEL, 'rb').read()
    import hashlib
    print('  kernel %-46s %6d B  md5 %s  CRLF %d'
          % (os.path.relpath(KERNEL, ROOT).replace('\\', '/'), len(d),
             hashlib.md5(d).hexdigest(), d.count(b'\r\n')))
    print('  shim   %s' % os.path.relpath(ab.SHIM, ROOT).replace('\\', '/'))
    print('  drv    %s' % os.path.relpath(DRV, ROOT).replace('\\', '/'))
    exA = compose(False, 'A')
    exB = compose(True, 'B')

    bad = 0
    nrun = 0
    for (name, n, m, dd, k, r, dt, ign, bx, by, half, same, bns, ooff, px) in CASES:
        seed = 1000 + (abs(hash(name)) % 1000)
        seed = 1000 + sum((i + 1) * ord(ch) for i, ch in enumerate(name)) % 1000
        if px is None:
            _nm, c = ab.case_of(name, n, m, dd, k, r, ign=ign, dtype=dt, seed=seed,
                                same=same, bx=bx, by=by, half=half)
        else:
            rng = ab.np.random.default_rng(seed)
            gx = ab.cloud(rng, n, dd, half)
            gy = gx.copy() if same else ab.cloud(rng, m, dd, half)
            py = [int(round(m * i / by)) for i in range(by + 1)]
            c = ab.REF._mk_case(gx, gy, r, k, list(px), py, ignore_same=ign, dtype=dt)
        for bn in bns:
            nrun += 1
            oA = os.path.join(OUTD, '%s.bn%d.%s.A.txt' % (name, bn, 'x'))
            oB = os.path.join(OUTD, '%s.bn%d.B.txt' % (name, bn))
            rA, eA = run(exA, c, oA, 0, bn, ooff)
            rB, eB = run(exB, c, oB, 1, bn, ooff)
            sA, sB = stat(eA), stat(eB)
            why = []
            if rA is None or rB is None:
                why.append('RUNFAIL A=%s B=%s' % (eA[-300:], eB[-300:]))
            if 'bins' not in sB or sB.get('bins', 0) == 0:
                why.append('ARM 未报 bins')
            elif sB.get('hit') != sB.get('bins'):
                why.append('ARM %d/%d 核未进臂' % (sB.get('hit', -1), sB.get('bins', -1)))
            #   AGENTS §9 第 20 条：判题拓扑下必须给出"每核 ok 计数 + Σnq == m"。
            #   这里 `hit/bins` 就是逐核 ok 计数，`nq` 是本进程所有核的 (q1-q0) 之和。
            if sB.get('nq', -1) != m:
                why.append('Σnq=%d != m=%d' % (sB.get('nq', -1), m))
            if rA is not None and rB is not None:
                ta = rA.split()
                tb = rB.split()
                if len(ta) != len(tb):
                    why.append('LEN %d/%d' % (len(ta), len(tb)))
                elif ta != tb:
                    i0 = next(t for t in range(len(ta)) if ta[t] != tb[t])
                    why.append('DIFF 首个 @tok %d  A=%s B=%s'
                               % (i0, ta[i0].decode(), tb[i0].decode()))
            ok = not why
            if not ok:
                bad += 1
            print('  %-28s bn=%-3d %-6s A==B:%-5s %-28s dcA=%-6d dcB=%-5d arm=%s/%s'
                  % (name, bn, 'seg' if (bx > 1 or by > 1) else '1bt',
                     ok, '; '.join(why), sA.get('dc', -1), sB.get('dc', -1),
                     sB.get('hit', -1), sB.get('bins', -1)))
    print('')
    print('RESULT: %s   (%d 个 (用例,bn) 组合不一致 / 共 %d；总耗时 %.1f s)'
          % ('PASS' if bad == 0 else 'FAIL', bad, nrun, time.time() - t_all))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
