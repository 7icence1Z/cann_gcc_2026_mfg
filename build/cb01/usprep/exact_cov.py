# -*- coding: utf-8 -*-
"""`RadiusCellExact` 的**执行级**插桩（新建脚本，只写 `build/cb01/usprep/`；`ops/` 一字节不碰）。

## 为什么要测，而不是算
`build/cb01/usprep/EXACT.md` 要给 `RadiusCellExact` 的 `1 566 cycle/查询` 逐项归账，
而每一项的乘数都是**执行期才定**的量：

  * **packet 数 `P`** —— `RadiusCellExact` 只在 `used >= u.packet(2048) || 末 slab` 时被调（父包 L1677）；
  * **`al = (used+63)&~63`** —— 决定 8 条向量算术的 lane 数（c5 实测出现过 `al = 2176 > 2048`，经 lead 转述）；
  * **`nh`** —— 单 packet 内命中数，决定内层标量循环长度；
  * **`count`** —— **跨 packet 累积**（`u.counts[q]`），它决定 L1533 短路与 L1555 快路径是否成立。

这四件在本地静态算不出（点数分布、盒切分都是运行期量），只能插桩读。
`AGENTS §9 ⑳`：`bn` 必须是**判题拓扑 40**（`bn=1` 时 40 核塌成 1 核，`nOwn`/格数/`used` 全变）。

## 三行标记（只进临时 TU，输出与父包 `v940-c2vec` 逐字节对拍）
  `[E]` 在每个（packet × 查询）**进距离算术之后**打一行：`used al nq i count nh`
  `[F]` 快路径（L1555，v809）真的走了：`used i`
  `[S]` 慢路径收尾（L1610）：`used i count`（`count` 是**含本 packet** 的累积值）

`P` 与每 packet 的 `nh` 由 `[E]` 按 `i` 分组数出来；`[E]` 里没有的 `i` ⇒ 该查询在该 packet 被 L1533 短路（`count==k`）。

用法: python -X utf8 -B build/cb01/usprep/exact_cov.py
退出码 0 = 全部与父包逐字节相同、且每核都真的进过 `RadiusCellExact`。
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, '_exact_cov')
os.makedirs(OUTD, exist_ok=True)

PKG_NEW = 'v1507-cellins'   # 它自己的 `RadiusCellExact` 与父包逐字节相同（本单不碰它，只读）
PKG_PAR = 'v940-c2vec'
K_NEW = os.path.join(ROOT, 'ops', 'radius', PKG_NEW, 'op_kernel', 'radius.cpp')
K_PAR = os.path.join(ROOT, 'ops', 'radius', PKG_PAR, 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# name                n      m     d  k    r     dtype
CASES = [
    # c5 判题形状档：n∈[57344,65536) ⇒ nc=40 ⇒ 每核 1 格；h=37 < k=64 ⇒ 快路径应恒不成立
    ('c5like-f16-d3',   61440,  5100, 3, 64, 6.0,   'f16'),
    ('c5like-f16-d2',   61440,  5100, 2, 32, 6.0,   'f16'),
    # 稠密档：r ×10 ⇒ 单 packet 内命中 ≥ k ⇒ 快路径（v809）第一次真的能成立
    ('c5like-dense',    61440,  5100, 3, 64, 60.0,  'f16'),
    # `k=256` 档：快路径门 `k<=256` 的边界值
    ('c5like-k256',     61440,  5100, 3, 256, 60.0, 'f16'),
    # c4 判题形状档：n∈[16384,24576) ⇒ nc=80 ⇒ 每核 2 格
    ('c4like-f32',      20000,  6000, 2, 64, 6.0,   'f32'),
    ('c4like-d3-f32',   20000,  6000, 3, 32, 6.0,   'f32'),
]
BN = 40

# 唯一性由 assert 保证；三处都取自 v940 原文
A_E = ('        PipeBarrier<PIPE_ALL>();\n        PipeBarrier<PIPE_ALL>();\n')
P_E = ('        { std::fprintf(stderr, "[E] used=%ld al=%ld nq=%ld first=%ld i=%ld count=%ld nh=%ld\\n",\n'
       '            (long)used, (long)al, (long)nq, (long)first, (long)i, (long)count, (long)nh); }\n')
A_F = ('                u.counts.SetValue(q, kk);\n')
P_F = ('                { std::fprintf(stderr, "[F] used=%ld al=%ld i=%ld\\n",\n'
       '                    (long)used, (long)al, (long)i); }\n')
A_S = ('        u.counts.SetValue(q,count);\n')
P_S = ('        { std::fprintf(stderr, "[S] used=%ld al=%ld i=%ld count=%ld\\n",\n'
       '            (long)used, (long)al, (long)i, (long)count); }\n')


def inject(core):
    for anc, tag in ((A_E, 'E'), (A_F, 'F'), (A_S, 'S')):
        assert core.count(anc) == 1, 'anchor %s count %d' % (tag, core.count(anc))
    core = core.replace(A_E, A_E + P_E)
    core = core.replace(A_F, P_F + A_F)
    core = core.replace(A_S, P_S + A_S)
    return core


def compose(pkg, kern, inject_it, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kern)
    if inject_it:
        core = inject(core)
    parts = [
        '// 自动生成，勿手改（build/cb01/usprep/exact_cov.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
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


def parse(err):
    ev, fs, sv = [], [], []
    for ln in (err or '').split('\n'):
        if ln.startswith('[E] '):
            ev.append({k: int(v) for k, v in (it.split('=') for it in ln[4:].split())})
        elif ln.startswith('[F] '):
            fs.append({k: int(v) for k, v in (it.split('=') for it in ln[4:].split())})
        elif ln.startswith('[S] '):
            sv.append({k: int(v) for k, v in (it.split('=') for it in ln[4:].split())})
    return ev, fs, sv


def pct(x, n):
    return '%.1f%%' % (100.0 * x / n) if n else '-'


def main():
    print('== RadiusCellExact 执行级插桩 · bn=%d（判题拓扑） ==' % BN)
    exN = compose(PKG_NEW, K_NEW, True, 'new')
    exP = compose(PKG_PAR, K_PAR, False, 'par')
    print('  编译 OK（插桩只进临时 TU）')
    bad = 0
    for name, n, m, d, k, r, dt in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed, half=400)
        oN = os.path.join(OUTD, '%s.%s.N.txt' % (PKG_NEW, name))
        oP = os.path.join(OUTD, '%s.%s.P.txt' % (PKG_PAR, name))
        rN, eN = ab.run(exN, c, oN, BN)
        rP, eP = ab.run(exP, c, oP, BN)
        if rN is None or rP is None:
            print('  %-14s 运行失败 new=%r par=%r' % (name, (eN or '')[:60], (eP or '')[:60]))
            bad += 1
            continue
        verd = ab.cmp_bytes(rN, rP)
        ev, fs, sv = parse(eN)
        # ---- 每查询的 packet 序列（按 i 分组，保持出现顺序） ----
        per_i = {}
        for it in ev:
            per_i.setdefault(it['i'], []).append(it)
        P_hist = {}
        for i, lst in per_i.items():
            P_hist[len(lst)] = P_hist.get(len(lst), 0) + 1
        # ---- al 分布 ----
        al_hist = {}
        for it in ev:
            al_hist[it['al']] = al_hist.get(it['al'], 0) + 1
        al_all = sorted(al_hist)
        # ---- nh 分布 ----
        nh = [it['nh'] for it in ev]
        nh_eq0 = sum(1 for x in nh if x == 0)
        nh_ge_k = sum(1 for x in nh if x >= k)
        nh_max = max(nh) if nh else 0
        nh_avg = (sum(nh) / float(len(nh))) if nh else 0.0
        # ---- 每查询累计命中（取该 i 最后一次 [S] 的 count，或 [F] 视为 k） ----
        fin = {}
        for it in sv:
            fin[it['i']] = max(fin.get(it['i'], 0), it['count'])
        for it in fs:
            fin[it['i']] = k
        hits = list(fin.values())
        hits_avg = (sum(hits) / float(len(hits))) if hits else 0.0
        n_full = sum(1 for x in hits if x >= k)
        used_vals = sorted({it['used'] for it in ev})
        nq_vals = sorted({it['nq'] for it in ev})
        # 按 `first` 分组：一次 `RadiusCellGroup` 调用 = 一个 `first`；组内 `[E]` 行数 = nq × 包数
        by_first = {}
        for it in ev:
            by_first.setdefault(it['first'], set()).add(it['used'])
        n_call = len(by_first)
        n_pk = sorted(len(s) for s in by_first.values())
        ok = (verd == 'OK') and (len(ev) > 0) and (len(fs) + len(sv) > 0)
        if not ok:
            bad += 1
        print('  %-14s %-6s 查询数(有命中记录)=%-5d  [E] 行=%-6d  [F] 快路径=%-5d  [S] 慢路径=%-6d'
              % (name, verd, len(per_i), len(ev), len(fs), len(sv)))
        print('                 packet 数分布=%s   al 集合=%s（%d 种）'
              % (','.join('%d包:%d' % kv for kv in sorted(P_hist.items())),
                 ','.join('%d×%d' % (a, al_hist[a]) for a in al_all), len(al_all)))
        print('                 used 范围=[%d,%d]  nq 集合=%s  Group 调用数=%-4d 每调用包数=%s'
              % (used_vals[0], used_vals[-1], nq_vals, n_call, sorted(set(n_pk))))
        print('                 nh: 均值=%.1f  max=%-4d  =0 的占%s  >=k 的占%s'
              % (nh_avg, nh_max, pct(nh_eq0, len(nh)), pct(nh_ge_k, len(nh))))
        print('                 每查询累计命中: 均值=%.1f  填满(k)=%d/%d=%s'
              % (hits_avg, n_full, len(hits), pct(n_full, len(hits))))
    print('')
    print('RESULT: %s   (%d 个用例异常 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
