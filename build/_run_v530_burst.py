# -*- coding: utf-8 -*-
"""v372 burst 写路径的**本地真跑**验证（这是它第一次被真正执行）。

为什么必须做：hostsim 只抽 [CORE-BEGIN]..[CORE-END] 且**不定义** RADIUS_HAVE_VEC
  ⇒ `RadiusRunBurst` 整段在本地**从不编译、从不运行** ⇒ 之前所有"本地全绿"对它零信息。
本脚本借 build/research/2dtile 的脚手架（同一份 shim2dt.h + drv.cpp）把它编译并跑起来。

判据（两列喂同一用例、同一 RadiusCoreArgs）：
  A 列 = v372 内核，**不定义** RADIUS_HAVE_VEC ⇒ 写端走 `RadiusPut` 逐槽标量（= 出厂路径）
  B 列 = v372 内核，**定义**   RADIUS_HAVE_VEC ⇒ 写端走 `RadiusRunBurst` 攒 UB + 两次 DataCopyPad
  A 与 B 的落盘必须**逐字节相同**；否则 burst 改写了语义 ⇒ 不许发（会 WA 掉 case 2，连带 case 3-8 无读数）。

另外 B 列再编一版带 stderr 探针的（只在内存 TU 里注入、**不改 ops/** 下的文件），
  用来证明"burst 真的被调用了"，否则 A==B 可能只是因为门控全 fail-closed（那就等于没测）。
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v530-allhit511', 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

GXX = ab.GXX
SHIM = ab.SHIM
DRV = ab.DRV
OUTD = os.path.join(HERE, 'research', '2dtile', '_burstout')
os.makedirs(OUTD, exist_ok=True)


def compose(vec, tag, probe=False):
    with io.open(SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    assert 'RadiusRunBurst' in core, 'CORE 段里没有 RadiusRunBurst？抽取失败'
    if probe:
        # 纯副作用注入：只在内存里，不改 ops/ 下的文件
        a1 = 'if (!a.seg) { return false; }'
        assert core.count(a1) == 1
        core = core.replace(a1, 'fprintf(stderr, "[PROBE] BURST_CALLED\\n"); ' + a1, 1)
        a2 = 'const int64_t ns = slot1 - slot0;'
        assert core.count(a2) == 1
        core = core.replace(a2, a2 + ' fprintf(stderr, "[PROBE] BURST_NS=%lld\\n", (long long)ns);', 1)
        a3 = '    return true;\n}'
        # RadiusRunBurst 末尾的 return true（紧跟 DataCopyPad 之后）
        idx = core.find('RadiusRunBurst')
        tail = core.rfind('    return true;')
        assert tail > idx
        core = core[:tail] + '    fprintf(stderr, "[PROBE] BURST_FLUSHED\\n");\n' + core[tail:]
    parts = [
        '// 自动生成，勿手改（build/_run_v372_burst.py）  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：不定义 RADIUS_HAVE_VEC（出厂标量写）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def main():
    print('== 编译两列（同一份 v372 内核，只差 RADIUS_HAVE_VEC）==')
    exA = compose(False, 'v372_noVec')
    exB = compose(True, 'v372_vec')
    exP = compose(True, 'v372_vec_probe', probe=True)

    R = 6.0   # 与 ab2dt.main() 同一个"稀疏命中"半径（≈3 命中/查询）
    cases = [
        # (名字, n, m, d, k, r, bx, by, dtype)
        ('seg-d2-bx2by2-n4097-k8', 4097, 40, 2, 8, R, 2, 2, 'f32'),
        ('seg-d2-bx3by2-n1025-k8', 1025, 40, 2, 8, R, 3, 2, 'f32'),
        ('seg-d3-bx2by2-n2049-k16', 2049, 24, 3, 16, R, 2, 2, 'f32'),
        ('seg-f16-bx2by2-n2049-k8', 2049, 40, 2, 8, R, 2, 2, 'f16'),
        ('seg-d2-bx2by2-k32', 4097, 40, 2, 32, R, 2, 2, 'f32'),
    ]
    bad = 0
    for (name, n, m, d, k, r, bx, by, dt) in cases:
        _nm, c = ab.case_of(name, n, m, d, k, r, bx=bx, by=by, seed=903, dtype=dt)
        oA = os.path.join(OUTD, '%s.A.txt' % name)
        oB = os.path.join(OUTD, '%s.B.txt' % name)
        oP = os.path.join(OUTD, '%s.P.txt' % name)
        for bn in (1, 40):
            rA, eA = ab.run(exA, c, oA, bn)
            rB, eB = ab.run(exB, c, oB, bn)
            rP, eP = ab.run(exP, c, oP, bn)
            if rA is None or rB is None or rP is None:
                print('  %-26s bn=%-3d 运行失败 A=%s B=%s P=%s' % (name, bn, eA, eB, eP))
                bad += 1
                continue
            same = (rA == rB)
            called = 'BURST_CALLED' in (eP or '')
            flushed = 'BURST_FLUSHED' in (eP or '')
            print('  %-26s bn=%-3d  A==B: %-5s   burst: called=%-5s flushed=%-5s  字节=%d'
                  % (name, bn, same, called, flushed, len(rA)))
            if not same:
                # 找第一处差异
                lim = min(len(rA), len(rB))
                p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
                print('      !! 首个差异 @ offset %d' % p)
                bad += 1
            if not (called and flushed):
                print('      !! burst 没真正跑（门控 fail-closed）⇒ 这一行不构成证据')
    print('')
    print('RESULT: %s   (%d 处不合格)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


sys.exit(main())
