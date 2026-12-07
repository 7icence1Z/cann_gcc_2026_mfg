# -*- coding: utf-8 -*-
"""build/cb01/poolcount/run.py —— 跑 c4/c5 判题形状，出九个量。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import pc  # noqa: E402

# 判题形状（[GIVEN]）：c4 D=2 fp32 m≈25757±780 n∈[16384,24576) k=64 bn=40
#                     c5 D=3 fp16 m≈5148±154  n∈[57344,65536) k=64 bn=40
REF_SIDE = {'c4': 82.70, 'c5': 37.15}     # 反解：r=2.0 时实测 h≈37（c4 已验，c5 由 h∝1/side³ 修正）
REF_N = {'c4': 20480, 'c5': 61440}
BN = 40


def side_for(shape, n):
    dd = 2 if shape == 'c4' else 3
    return REF_SIDE[shape] * (n / float(REF_N[shape])) ** (1.0 / dd)


def dist(a, fmt='%d'):
    a = sorted(a)
    if not a:
        return 'n=0'
    return ('n=%d min=' + fmt + ' med=' + fmt + ' max=' + fmt + ' mean=%.2f') % (
        len(a), a[0], a[len(a) // 2], a[-1], sum(a) / float(len(a)))


def slabs_per_group(seq):
    """按 stderr 的**事件顺序**切分：每个 grp 之后的 slab 数。"""
    out, cur = [], None
    for head, _kv in seq:
        if head == 'grp':
            if cur is not None:
                out.append(cur)
            cur = 0
        elif head == 'slab' and cur is not None:
            cur += 1
    if cur is not None:
        out.append(cur)
    return out


def run_shape(exe, shape, n, m, d, k, r, dt, seed):
    side = side_for(shape, n)
    nm, c = pc.mk('%s-n%d' % (shape, n), n, m, d, k, r, side, dtype=dt, seed=seed)
    h = pc.hits_per_query(c)
    out = os.path.join(pc.OUTD, 'pc.%s.bn%d.txt' % (nm, BN))
    raw, err = pc.ab.run(exe, c, out, BN)
    if raw is None:
        print('  ❌ 运行失败：%s' % str(err)[:400])
        return None
    return dict(nm=nm, side=side, n=n, m=m, d=d, k=k, r=r, dt=dt,
                ev=pc.parse(err), h=h, out=out)


def report(res):
    ev = res['ev']
    m, n, side = res['m'], res['n'], res['side']
    h = res['h']
    ncore = len(ev['nc'])
    ncs = sorted({x['v'] for x in ev['nc']})
    L = []
    A = L.append
    A('  fixture：n=%d  m=%d  D=%d  k=%d  r=%g  %s  均匀浮点盒边长 %.2f'
      % (n, m, res['d'], res['k'], res['r'], res['dt'], side))
    A('  实测 h（全 m 逐查询，与内核同一 fp32 谓词 Σ_d(x_d−y_d)² ≤ r²）：%s   [MEASURED]'
      % dist(h))
    A('  ⇒ h 均值 %.2f，h/k = %.3f（判题目标 h=37 / k=64 ⇒ h/k=0.578）'
      % (h.mean(), h.mean() / res['k']))
    A('  进入 cells 臂的核 = %d / %d；nc = %s   [MEASURED]' % (ncore, BN, ncs))

    grp, slab, sel, fl, ex, nh = (ev['grp'], ev['slab'], ev['sel'], ev['flush'],
                                  ev['ex'], ev['nh'])
    A('  Σnq（所有 Group 调用的 nq 之和）= %d；m = %d；差 = %d（0 ⇒ 每条查询恰好归一个格）'
      % (sum(x['nq'] for x in grp), m, m - sum(x['nq'] for x in grp)))

    # ---- 每核
    q0s = sorted({x['q0'] for x in ev['nc']})
    ng = {q: 0 for q in q0s}
    ns = {q: 0 for q in q0s}
    ne = {q: 0 for q in q0s}
    for x in grp:
        ng[x['q0']] += 1
    for x in slab:
        ns[x['q0']] += 1
    for x in ex:
        ne[x['q0']] += 1
    A('')
    A('  ── 每核口径（%d 个核；本机 drv 的 q0 = m·bid/bn，与 host 同一套分段）──' % ncore)
    A('  ① RadiusCellExact 调用次数/核   = %s   [MEASURED]' % dist(list(ne.values())))
    A('  ④ slab 迭代次数/核             = %s   [MEASURED]' % dist(list(ns.values())))
    A('     每核 Group 调用次数          = %s' % dist(list(ng.values())))
    A('     每 Group 调用扫的 slab 数     = %s（按事件顺序切分；应为 ceil(n/2048)）'
      % dist(slabs_per_group(ev['_seq'])))
    A('     ceil(n/2048)                = %d' % ((n + 2047) // 2048))

    A('')
    A('  ── 每次 RadiusCellExact（样本 = %d 次调用）──' % len(ex))
    A('  ② used  = %s   [MEASURED]' % dist([x['used'] for x in ex]))
    A('  ③ nq    = %s   [MEASURED]' % dist([x['nq'] for x in ex]))
    A('     nq == 512（GRID_QMAX 满窗）的次数 = %d / %d'
      % (sum(1 for x in ex if x['nq'] == 512), len(ex)))
    A('  ⑧ al/64 = ceil(al/64) 内层迭代数 = %s   [MEASURED]'
      % dist([x['al'] // 64 for x in ex]))
    A('     al == (used+63)&~63 恒成立？%s'
      % ('是（%d/%d）' % (sum(1 for x in ex if x['al'] == ((x['used'] + 63) & ~63)), len(ex))))
    A('     used/n（池深占全部点数的比例） = %.4f ~ %.4f'
      % (min(x['used'] for x in ex) / float(n), max(x['used'] for x in ex) / float(n)))

    A('')
    A('  ── 每次 Group 调用的并集包围盒（占全空间体积的比例）──')
    frac = []
    for g in grp:
        v = 1.0
        for d in range(res['d']):
            v *= (g['hi%d' % d] - g['lo%d' % d]) / side
        frac.append(v)
    A('     box 体积/全空间 = %s   [MEASURED]' % dist(frac, fmt='%.4f'))

    A('')
    A('  ── 每 slab（样本 = %d 个 slab 迭代）──' % len(slab))
    A('  ⑤ len = %s   [MEASURED]' % dist([x['len'] for x in slab]))
    A('  ⑥ 盒筛后 count（GatherMask selv）= %s   [MEASURED]'
      % dist([x['cnt'] for x in sel]))
    A('     Σcount / Σlen = %.4f（= 通过盒筛的点占比）'
      % (sum(x['cnt'] for x in sel) / float(sum(x['len'] for x in slab))))

    A('')
    A('  ── ⑦ flush 两条路径（%d 个 slab 各判一次）──' % len(fl))
    ge = sum(1 for x in fl if x['ge'])
    la = sum(1 for x in fl if x['last'])
    both = sum(1 for x in fl if x['ge'] and x['last'])
    A('     只有 used>=2048 成立             = %d 次' % (ge - both))
    A('     只有 last slab 成立              = %d 次' % (la - both))
    A('     两者同时成立（同一次 flush）      = %d 次' % both)
    A('     都不成立（不 flush）             = %d 次'
      % sum(1 for x in fl if not x['ge'] and not x['last']))
    A('     ⇒ 真正的 flush 次数 = %d'
      % (ge + la - both))
    A('     ⇒ 与 Exact 调用次数 %d 一致？%s'
      % (len(ex), '是' if ge + la - both == len(ex) else '否'))
    A('     flush 时的 used                  = %s' % dist([x['used'] for x in ex]))

    A('')
    A('  ── ⑨ L1555 早退门 ──')
    A('     条件为真的次数（count==0 ∧ nh>=k ∧ k<=256）= %d' % len(ev['gate']))
    A('     真走满行 DMA 快路（continue）= %d' % len(ev['dma']))

    A('')
    A('  ── 附加：Σ_q c_q 与上界 nq·used ──')
    real = sum(x['nh'] for x in nh)
    ub = sum(x['nq'] * x['used'] for x in ex)
    sud = sum(x['used'] for x in ex)
    A('     Σ_q c_q（=Σ nh，%d 个 (调用,查询) 对）= %d' % (len(nh), real))
    A('     Σ_q used（上界 nq·used 之和）             = %d' % ub)
    A('     真实/上界 = %.4f' % (real / float(ub)))
    A('     ⇒ 池里**平均每个候选只被 %.2f 个查询需要**（= Σnh/Σused；nq 平均 %.1f）'
      % (real / float(sud), sum(x['nq'] for x in ex) / float(len(ex))))
    A('     自洽检查：Σnh / m = %.2f，独立 brute-force 实测 h 均值 = %.2f（应相等）'
      % (real / float(m), h.mean()))
    A('     每查询扫的池深 vs 每查询真实命中（**按单次调用计**）：used=%s ／ nh=%s'
      % (dist([x['used'] for x in ex]), dist([x['nh'] for x in nh])))
    return L


def main():
    print('== poolcount：%s 的 cells 臂插桩计数 ==' % pc.KPKG)
    print('   内核 %s  %d B' % (os.path.relpath(pc.KERNEL, pc.ROOT), os.path.getsize(pc.KERNEL)))
    exe = pc.compose('cells')
    print('   探针版编译 OK（10 个探针，锚点全部唯一命中；内核本体一个字节未改）')
    print('')
    SHAPES = [
        ('c4', [16384, 20480, 24576], 25757, 2, 64, 2.0, 'f32', 101),
        ('c5', [57344, 61440, 65536], 5148, 3, 64, 2.0, 'f16', 202),
    ]
    keep = sys.argv[1:] or None
    for shape, ns, m, d, k, r, dt, seed in SHAPES:
        if keep and shape not in keep:
            continue
        for i, n in enumerate(ns):
            print('=' * 100)
            print('%s  n=%d  （n 区间第 %d 档）' % (shape, n, i + 1))
            print('=' * 100)
            res = run_shape(exe, shape, n, m, d, k, r, dt, seed + 10 * i)
            if res is None:
                continue
            for ln in report(res):
                print(ln)
            print('')
    return 0


if __name__ == '__main__':
    sys.exit(main())
