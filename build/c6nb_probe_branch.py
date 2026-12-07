# -*- coding: utf-8 -*-
"""分支活跃性探针（v690 / v691）：把一个 c6 形状的用例编译执行，打印桩计数器。

为什么需要（AGENTS §8.5 / 交接纪律第 5 条）：`_suite_vec` 的 A==B 只证语义，
**不能证明"我改的那条分支真的跑了"** —— 逐字节相同可能是"分支一次没进"。
本脚本借 `build/research/2dtile` 的同一套脚手架（ab2dt / shim2dt / drv.cpp），
只多打印驱动写在 stderr 的 STAT / ST2 计数器：
    `gath` = Gather 调用次数（= 2 x 块访问次数，DD=2）  ⇒ NB 512->1024 应近似减半
    `vec`  = 向量指令条数                              ⇒ 半块拆分应上升（2x CompareScalar/GatherMask）
    `set`  = 标量 UB 写次数（含字节偏移表造表）
    `gmsk` = GatherMask 调用次数（v691 的半块路径 = 2 x 块访问次数）

⚠️ 计数器只描述**桩里的行为等价物**，不是真机性能，也不能当性能证据。
用法： python -X utf8 -B build\\c6nb_probe_branch.py v648-finegate v690-nb1024c6 v691-halfblk256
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

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'c6nb_probe')     # 自己的目录：`build/<名字>/` 属允许区；
#   ⚠️ 不要写 `build/research/2dtile/_suite/` —— 那是门禁 `_suite_vec.py` 的共享草稿目录，
#      里面已有被 BASE 快照收录的旧产物，覆盖它们会让 `check_scope.py --check` 记成「被修改 ⇒ FAIL」
#      （21:37 那次快照就是在我和几个并发子代理跑到一半时拍的，见 NOTES / 回复）。
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# c6 档（DD=2 / fp32 / k<64）的两格；n 跨 1 / 5 个 512 块，k 取 16（<64）
CASES = [
    ('n2049-d2-k16', 2049, 33, 2, 16, 6.0),
    ('n16385-d2-k32', 16385, 33, 2, 32, 6.0),
    ('dense-d2-n4097', 4097, 33, 2, 8, 2.0),
]
KEYS = ('gath', 'vec', 'set', 'bar', 'dc')


def compose(pkg, vec, tag):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/c6nb_probe_branch.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    return exe


def stats(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=')
                        d[k] = v
    return d


def main():
    pkgs = [a for a in sys.argv[1:] if not a.startswith('-')]
    if not pkgs:
        pkgs = ['v648-finegate', 'v690-nb1024c6', 'v691-halfblk256']
    exes = {p: compose(p, True, 'B') for p in pkgs}
    # ---- 半块边界的定点覆盖：n = 768 / 769 / 812 令**尾块**的 valid = 256 / 257 / 300 ----
    #   （29 用例套件里所有 d2 用例的尾块都是 valid=1 ⇒ 尾块恰好落在 256 边界上的情形没被覆盖）
    #   先加这一轮：包自己的 A 列（标量链）vs B 列（向量臂），逐字节。
    EDGE = [
        ('edge-n768-tail256', 768, 33, 2, 8, 6.0),
        ('edge-n769-tail257', 769, 33, 2, 8, 6.0),
        ('edge-n812-tail300', 812, 33, 2, 8, 6.0),
        ('edge-n1330-tail306', 1330, 33, 2, 16, 6.0),
    ]
    print('---- 半块边界定点用例（A 列标量链 vs B 列向量臂，同一包内逐字节）----')
    bad = 0
    for p in pkgs:
        exeA = compose(p, False, 'A')
        for (name, n, m, d, k2, r) in EDGE:
            seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
            _nm, c = ab.case_of(name, n, m, d, k2, r, ign=False, dtype='f32', seed=seed,
                                same=False, half=400)
            rA, eA = ab.run(exeA, c, os.path.join(OUTD, '%s.%s.A.txt' % (p, name)), 1)
            rB, eB = ab.run(exes[p], c, os.path.join(OUTD, '%s.%s.B.txt' % (p, name)), 1)
            ok = (rA is not None and rB is not None and rA == rB)
            if not ok:
                bad += 1
            print('  %-18s %-22s A==B: %s' % (p, name, ok))
    print('  EDGE RESULT: %s (%d 个不一致 / 共 %d)' %
          ('PASS' if bad == 0 else 'FAIL', bad, len(EDGE) * len(pkgs)))
    print('')
    for (name, n, m, d, k, r) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32', seed=seed,
                            same=False, half=400)
        print('== %s  (n=%d m=%d D=%d k=%d r=%.1f, 仅 B 列/向量臂) ==' % (name, n, m, d, k, r))
        base = None
        basebytes = None
        for p in pkgs:
            o = os.path.join(OUTD, '%s.%s.B.txt' % (p, name))
            rB, eB = ab.run(exes[p], c, o, 1)
            st = stats(eB)
            if rB is None:
                print('  %-18s 运行失败 %s' % (p, eB[:120]))
                continue
            line = '  %-18s ' % p + ' '.join('%s=%s' % (k2, st.get(k2, '-')) for k2 in KEYS)
            if base is not None:
                # 跨包**落盘字节**对拍：`_suite_vec` 只证包内 A==B，不证"包与包逐字节相同"
                same = 'B列落盘 == 首个包' if rB == basebytes else 'B列落盘 **与首个包不同**'
                line += '   | %s' % same
                extra = []
                for k2 in KEYS:
                    try:
                        a, b = int(base.get(k2)), int(st.get(k2))
                        if a > 0:
                            extra.append('%s %+.1f%%' % (k2, 100.0 * (b - a) / a))
                    except (TypeError, ValueError):
                        pass
                line += '   | vs 首个包: ' + ', '.join(extra)
            else:
                base = st
                basebytes = rB
            print(line)
        print('')


main()
