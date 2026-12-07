# -*- coding: utf-8 -*-
"""`v1509-cellrow` 的**执行级**插桩：X1a / X1b 到底真跑了几次、写进去多少槽、每核有没有掉队。

## 为什么必须插桩
`AGENTS §9 ⑳`：五道门全跑 `bn=1`，任何依赖"每核工作量 / 容量 / 分区"的新分支，门禁对它**零覆盖**；
现成反例两个（`v1231-idrow` 七门全绿但新向量写只真跑 2 条；`v1290-qtile8` 机制触发 **0 次**）。
lead 追加的硬要求：**`v809` 的教训是"机制对、门不开"** ⇒ 必须逐条回答"挂在哪道门、那道门在判题
c4/c5 上是真是假"，并且报三样：① 每核 `ok=0/1`；② `Σnq == m`；③ X1a/X1b 各真跑几次。

## 六行标记（只进临时 TU；输出与父包 `v940-c2vec` 逐字节对拍）
  `[C]` 每个 block 开头：`bid q0 q1`（`run_one` 的 `for bid` 里注入；这就是"每核"的分组依据）
  `[E]` 每个（packet × 查询）进距离算术之后：`used al nq first i count nh`
  `[A]` X1a 真的触发：`i count k`
  `[B]` X1b 真的触发：`i count wp n2 want room`（`count` 是**写完之后**的值 ⇒ 写之前 = `count-wp`）
  `[T]` 标量尾段入口：`i j0 nhUse count`（`j0` = 向量段让出的起点，`nhUse` = 尾段上界）
  `[S]` 慢路径收尾：`used al i count`（`count` 含本 packet）

## 两种模式
  `python -X utf8 -B build/cb01/usprep/cellrow_cov.py`      主模式：8 个判题形状档 + 字节对拍 + 三条校验
  `python -X utf8 -B build/cb01/usprep/cellrow_cov.py cal`  标定模式：扫 `r`，找"命中数/查询 ≈ 判题档"的 r

退出码 0 = 全部与父包逐字节相同 + 三条校验通过。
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
OUTD = os.path.join(HERE, '_cellrow_cov')
os.makedirs(OUTD, exist_ok=True)

PKG_NEW = 'v1509-cellrow'
PKG_PAR = 'v940-c2vec'
K_NEW = os.path.join(ROOT, 'ops', 'radius', PKG_NEW, 'op_kernel', 'radius.cpp')
K_PAR = os.path.join(ROOT, 'ops', 'radius', PKG_PAR, 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# ⚠️ `r` 的绝对值离不开 `half=400`：标定模式实测（n=61440/D=3/half=400）`r=20` ⇒ 命中/查询 30.3、
#    `nh` 均值 15.3 / max 53 / `nh>=4` 占 90.6% ⇒ **这才落在判题档（`h≈37`、`k=64`）附近**；
#    而预登记的三种密度里 `r=0.1/0.126` 在这套尺度下**几乎零命中**（命中/查询 0.0）⇒ 它们只证"稀疏端不退化"，
#    **机制覆盖必须看 `r=20` 那一档**。两列都跑，报告里分开写，不许混。
# name              n      m     d  k    r      dtype  ign
CASES = [
    # --- c5 判题档（n∈[57344,65536) ⇒ nc=40 ⇒ 每核 1 格；fp16 D=3 k=64）---
    ('c5like-judge',   61440, 5100, 3, 64, 20.000, 'f16', False),   # 命中/查询 ≈30 ⇒ nh>=4 占 90.6%
    ('c5like-r0100',   61440, 5100, 3, 64, 0.100, 'f16', False),    # 预登记密度①（稀疏端）
    ('c5like-r0126',   61440, 5100, 3, 64, 0.126, 'f16', False),    # 预登记密度②
    ('c5like-r2000',   61440, 5100, 3, 64, 2.000, 'f16', False),    # 预登记密度③
    # --- c4 判题档（n∈[16384,24576) ⇒ nc=80；fp32 D=2 k=64）---
    ('c4like-judge',   20000, 6000, 2, 64, 20.000, 'f32', False),   # D=2/半盒 ⇒ 同 `r` 更稠
    ('c4like-r0800',   20000, 6000, 2, 64, 8.000, 'f32', False),    # c4 的判题密度档（标定：nh 均值 ≈30）
    ('c4like-r1000',   20000, 6000, 2, 64, 10.000, 'f32', False),
    ('c4like-r0100',   20000, 6000, 2, 64, 0.100, 'f32', False),
    ('c4like-r0126',   20000, 6000, 2, 64, 0.126, 'f32', False),
    ('c4like-r2000',   20000, 6000, 2, 64, 2.000, 'f32', False),
    # --- 同判题密度下的 `ignore_same_index` 档（`ignSame` 剔除那条支路是本包改过的）---
    ('c4like-ign-judge', 20000, 6000, 2, 64, 20.000, 'f32', True),
    ('c5like-f16-d2k32', 61440, 5100, 2, 32, 20.000, 'f16', False),
]
# 标定档：c5 形（D=3, n=61440）与 c4 形（D=2, n=20000）各扫一串 r
CAL = [
    ('cal-c5-d3', 61440, 1500, 3, 64, rr, 'f16', False) for rr in
    (10.0, 20.0, 30.0, 43.0, 60.0, 90.0)
] + [
    ('cal-c4-d2', 20000, 1500, 2, 64, rr, 'f32', False) for rr in
    (4.0, 8.0, 14.0, 20.0, 30.0)
]
BN = 40

# ---- 内核侧锚点（都取自本包/父包原文；unique 由 assert 保证）----
A_E = ('        PipeBarrier<PIPE_ALL>();\n        PipeBarrier<PIPE_ALL>();\n')
P_E = ('        { std::fprintf(stderr, "[E] used=%ld al=%ld nq=%ld first=%ld i=%ld count=%ld nh=%ld\\n",\n'
       '            (long)used, (long)al, (long)nq, (long)first, (long)i, (long)count, (long)nh); }\n')
# X1a：`int j0 = 0;` 是本包新行，紧跟它就能读到 row0 的判定结果
A_A = ('        int j0 = 0;\n')
P_A = ('        { if (row0) { std::fprintf(stderr, "[A] i=%ld count=%ld k=%ld\\n",\n'
       '              (long)i, (long)count, (long)a.k); } }\n')
# X1b：`count += wp;` 之前即"写之前"，之后即"写之后"
A_B = ('                    count += wp;\n')
P_B = ('                    { std::fprintf(stderr, "[B] i=%ld count=%ld wp=%ld n2=%ld want=%ld room=%ld\\n",\n'
       '                        (long)i, (long)(count+wp), (long)wp, (long)n2, (long)want, (long)room); }\n')
# 标量尾段入口
A_T = ('        for (int j=j0; j<nhUse && count<a.k; ++j) {\n')
P_T = ('        { std::fprintf(stderr, "[T] i=%ld j0=%ld nhUse=%ld count=%ld\\n",\n'
       '            (long)i, (long)j0, (long)nhUse, (long)count); }\n')
# 慢路径收尾
A_S = ('        u.counts.SetValue(q,count);\n')
P_S = ('        { std::fprintf(stderr, "[S] used=%ld al=%ld i=%ld count=%ld\\n",\n'
       '            (long)used, (long)al, (long)i, (long)count); }\n')
# v809 快路径（父包 L1555 的门，判题形状下应恒 0）—— 用来解释"没进慢路径却有输出"的那些查询
A_F = ('                u.counts.SetValue(q, kk);\n')
P_F = ('                { std::fprintf(stderr, "[F] al=%ld i=%ld kk=%ld\\n",\n'
       '                    (long)al, (long)i, (long)kk); }\n')
# 驱动侧：每个 block 一行（分组 = 判题机的"每核"）
A_C = ('        if (a.q0 >= a.q1) { continue; }\n')
P_C = ('        { std::fprintf(stderr, "[C] bid=%ld q0=%ld q1=%ld\\n",\n'
       '            (long)bid, (long)a.q0, (long)a.q1); }\n')


def inject(core):
    for anc, tag in ((A_E, 'E'), (A_A, 'A'), (A_B, 'B'), (A_T, 'T'), (A_S, 'S'), (A_F, 'F')):
        assert core.count(anc) == 1, 'anchor %s count %d' % (tag, core.count(anc))
    core = core.replace(A_E, A_E + P_E)
    core = core.replace(A_A, A_A + P_A)
    core = core.replace(A_B, P_B + A_B)
    core = core.replace(A_T, P_T + A_T)
    core = core.replace(A_S, P_S + A_S)
    core = core.replace(A_F, P_F + A_F)
    return core


def compose(pkg, kern, inject_it, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    if '[C]' not in drv:
        assert drv.count(A_C) == 1, 'drv anchor C count %d' % drv.count(A_C)
        drv = drv.replace(A_C, A_C + P_C)
    core = ab.SIM.extract_core(kern)
    if inject_it:
        core = inject(core)
    parts = [
        '// 自动生成，勿手改（build/cb01/usprep/cellrow_cov.py）  %s  %s' % (pkg, tag),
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


def kv(ln, step):
    return {k: int(v) for k, v in (it.split('=') for it in ln[step:].split())}


def parse(err):
    ev = []
    for ln in (err or '').split('\n'):
        for tag in ('C', 'E', 'A', 'B', 'T', 'S', 'F'):
            if ln.startswith('[' + tag + '] '):
                ev.append((tag, kv(ln, 4)))
                break
    return ev


def pct(x, n):
    return '%.1f%%' % (100.0 * x / n) if n else '-'


def stats(name, n, m, d, k, r, dt, ign, exN, exP=None):
    """跑一个 case；exP 非 None 时同时做字节对拍。返回 (bad, 摘要 dict)。"""
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, half=400)
    oN = os.path.join(OUTD, '%s.%s.N.txt' % (PKG_NEW, name))
    rN, eN = ab.run(exN, c, oN, BN)
    if rN is None:
        print('  %-18s 运行失败 %r' % (name, (eN or '')[:80]))
        return 1, None
    verd = 'SKIP'
    if exP is not None:
        oP = os.path.join(OUTD, '%s.%s.P.txt' % (PKG_PAR, name))
        rP, eP = ab.run(exP, c, oP, BN)
        if rP is None:
            print('  %-18s 父包运行失败 %r' % (name, (eP or '')[:80]))
            return 1, None
        verd = ab.cmp_bytes(rN, rP)
    ev = parse(eN)
    nA = sum(1 for t, _ in ev if t == 'A')
    nB = sum(1 for t, _ in ev if t == 'B')
    nF = sum(1 for t, _ in ev if t == 'F')
    sum_wp = sum(it['wp'] for t, it in ev if t == 'B')
    fin = {}
    for t, it in ev:
        if t == 'S':
            fin[it['i']] = max(fin.get(it['i'], 0), it['count'])
    hit_slots = sum(fin.values())
    entered = sorted(fin)
    eh = [it for t, it in ev if t == 'E']
    nh_pos = [it for it in eh if it['nh'] > 0]
    nh = [it['nh'] for it in eh]
    nh_ge4 = sum(1 for x in nh if x >= 4)
    al_hist = {}
    for it in nh_pos:
        al_hist[it['count'] & 3] = al_hist.get(it['count'] & 3, 0) + 1
    # 每 cell 的 nq（同 first 的 [E] 行 nq 相同；多遍重扫会合并 ⇒ 只作参考量）
    cell_nq = {}
    for it in eh:
        cell_nq[it['first']] = it['nq']
    # 每 block（判题机每核）
    blk = []
    cur = None
    for t, it in ev:
        if t == 'C':
            cur = {'bid': it['bid'], 'lo': it['q0'], 'hi': it['q1'],
                   'nE': 0, 'nA': 0, 'nB': 0, 'wp': 0, 'qs': set()}
            blk.append(cur)
        elif cur is None:
            continue
        elif t == 'E':
            cur['nE'] += 1
            cur['qs'].add(it['i'])
        elif t == 'A':
            cur['nA'] += 1
        elif t == 'B':
            cur['nB'] += 1
            cur['wp'] += it['wp']
    okA = sum(1 for b in blk if b['nA'] > 0)
    okB = sum(1 for b in blk if b['nB'] > 0)
    okE = sum(1 for b in blk if b['nE'] > 0)
    # 未进插桩的查询行必须全 -1（驱动先写 `M*K` 个头标记，故丢掉第 1 个 token）
    ta = ab.toks(rN)
    if len(ta) == 2 * m * k + 1:
        ta = ta[1:]
    missing_bad = 0
    if len(ta) == 2 * m * k:
        ent = set(entered)
        for q in range(m):
            if q in ent:
                continue
            base = q * k * 2
            if any(ta[base + j] != '-1' for j in range(2 * k)):
                missing_bad += 1
    else:
        missing_bad = -1
    ok = (verd in ('OK', 'SKIP')) and (okE == len(blk)) and (0 <= missing_bad <= nF)
    print('  %-18s %-6s 进 Exact=%d/%d  block=%d  每核非空=%d/%d  okA(X1a)=%d/%d  okB(X1b)=%d/%d  快路径=%d'
          % (name, verd, len(entered), m, len(blk), okE, len(blk), okA, len(blk), okB, len(blk), nF))
    print('                     X1a=%-5d X1b=%-5d Σwp=%-6d 总命中槽=%-6d 兑现率=%s'
          % (nA, nB, sum_wp, hit_slots, pct(sum_wp, hit_slots)))
    print('                     packet=%-6d nh: 均值=%.2f max=%-3d >=4 的占%s | count&3 直方=%s'
          % (len(eh), (sum(nh) / float(len(nh))) if nh else 0.0, max(nh) if nh else 0,
             pct(nh_ge4, len(nh)),
             ','.join('%d:%d' % (a, al_hist[a]) for a in sorted(al_hist)) or '-'))
    print('                     Σ_cell_nq=%-6d m=%-6d（多遍重扫按 first 合并 ⇒ 只作参考）'
          ' 未插桩行非 -1 的=%d' % (sum(cell_nq.values()), m, missing_bad))
    return (0 if ok else 1), {'hits': hit_slots, 'nh_avg': (sum(nh) / float(len(nh))) if nh else 0.0,
                              'nh_max': max(nh) if nh else 0, 'nB': nB, 'sum_wp': sum_wp,
                              'ge4': nh_ge4, 'npk': len(eh)}


def main():
    print('== v1509-cellrow 机制触发插桩 · bn=%d（判题拓扑）==' % BN)
    exN = compose(PKG_NEW, K_NEW, True, 'new')
    exP = compose(PKG_PAR, K_PAR, False, 'par')
    print('  编译 OK（插桩只进临时 TU；字节对拍的另一侧是父包 ' + PKG_PAR + '）')
    bad = 0
    sel = [cs for cs in CASES if (len(sys.argv) < 3 or any(a in cs[0] for a in sys.argv[2:]))]
    for cs in sel:
        bad += stats(*cs, exN=exN, exP=exP)[0]
    print('')
    print('RESULT: %s   (%d 个用例异常 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(sel)))
    return 0 if bad == 0 else 1


def main_cal():
    print('== 命中密度标定（只跑本包，`half=400`，m=1500）==')
    exN = compose(PKG_NEW, K_NEW, True, 'new')
    for name, n, m, d, k, r, dt, ign in CAL:
        _b, s = stats(name + '-r%g' % r, n, m, d, k, r, dt, ign, exN=exN)
        if s:
            print('        ⇒ r=%-6g 命中/查询=%.1f  nh 均值=%.2f max=%-3d nh>=4 占%s X1b=%d'
                  % (r, s['hits'] / float(m), s['nh_avg'], s['nh_max'], pct(s['ge4'], s['npk']), s['nB']))
    return 0


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'main'
    sys.exit(main_cal() if mode == 'cal' else main())
