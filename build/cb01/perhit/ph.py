# -*- coding: utf-8 -*-
"""build/cb01/perhit/ph.py —— 「每命中索引解析」的**执行次数**实测（只计数，不改 ops/）。

复用 `build/cb01/poolcount/pc.py` 的 12 个探针（读入，不改它），只换输出目录到 perhit/_ph。
关键量（全部来自事件流，不靠推断）：
  * `nit`    —— `RadiusCellExact` L1603 命中循环的**真实迭代数** = `ids.GetValue(j)` 的
                **实际调用次数**（循环第一句就是那次读；`continue` 不会跳过多读）。
                每查询的 Σnit 就是本任务要找的「每命中读取次数」。
  * `gate`/`dma` —— L1555 快路门（`count==0 ∧ nh>=k ∧ k<=256`）进几次 / 真 `continue` 几次。
  * `nh`     —— 每次 (Exact, 查询) 的包内真实命中数 ⇒ 每查询调用次数、空包次数。
  * `ex`/`slab`/`sel`/`flush`/`size`/`grp`/`nc` —— 结构自洽校验（Σnq==m、Σnh/m == 独立暴力 h）。

用法：
    python -B build\\cb01\\perhit\\ph.py c4-20480
    python -B build\\cb01\\perhit\\ph.py all
"""
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'cb01', 'poolcount'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import pc  # noqa: E402  （只读复用：12 个探针 + fixture + 编译/运行）

pc.OUTD = os.path.join(HERE, '_ph')
os.makedirs(pc.OUTD, exist_ok=True)
BN = 40

# 判题形状 [GIVEN]：c4 D=2 f32 m≈25757 k=64 bn=40；c5 D=3 f16 m≈5148 k=64 bn=40
#   n 分箱：c4 [16384,24576)、c5 [57344,65536)。
#   fixture 用 poolcount 的自造均匀云：靠盒边长反解出 h（c4 已验 h≈37；**这是自造密度，不是判题密度**）。
CASES = {
    'c4-16384': ('c4', 16384, 25757, 2, 64, 2.0, 'f32', 101),
    'c4-20480': ('c4', 20480, 25757, 2, 64, 2.0, 'f32', 111),
    'c4-24576': ('c4', 24576, 25757, 2, 64, 2.0, 'f32', 121),
    'c5-57344': ('c5', 57344, 5148, 3, 64, 2.0, 'f16', 202),
    'c5-61440': ('c5', 61440, 5148, 3, 64, 2.0, 'f16', 212),
    'c5-65536': ('c5', 65536, 5148, 3, 64, 2.0, 'f16', 222),
}
# 与 poolcount/run.py 完全同一套边长反解（保证「同一 fixture」可比）
REF_SIDE = {'c4': 82.70, 'c5': 37.15}
REF_N = {'c4': 20480, 'c5': 61440}


def side_for(shape, n):
    dd = 2 if shape == 'c4' else 3
    return REF_SIDE[shape] * (n / float(REF_N[shape])) ** (1.0 / dd)


def dist(a, fmt='%.2f'):
    a = sorted(float(x) for x in a)
    if not a:
        return 'n=0'
    return ('n=%d min=' + fmt + ' med=' + fmt + ' max=' + fmt + ' mean=' + fmt) % (
        len(a), a[0], a[len(a) // 2], a[-1], sum(a) / float(len(a)))


def one(exe, key):
    shape, n, m, d, k, r, dt, seed = CASES[key]
    side = side_for(shape, n)
    nm, c = pc.mk('%s-n%d' % (shape, n), n, m, d, k, r, side, dtype=dt, seed=seed)
    h = pc.hits_per_query(c)
    out = os.path.join(pc.OUTD, 'ph.%s.bn%d.txt' % (nm, BN))
    raw, err = pc.ab.run(exe, c, out, BN)
    if raw is None:
        print('  ❌ 运行失败：%s' % str(err)[:500])
        return None
    with io.open(os.path.join(pc.OUTD, '%s.err.txt' % key), 'w', encoding='utf-8', newline='\n') as f:
        f.write(err or '')
    ev = pc.parse(err)
    grp, ex, nh, nit = ev['grp'], ev['ex'], ev['nh'], ev['nit']
    ncore = len(ev['nc'])
    res = dict(key=key, shape=shape, n=n, m=m, d=d, k=k, r=r, dt=dt, side=side,
               ncore=ncore, nc=sorted({x['v'] for x in ev['nc']}),
               sum_nq=sum(x['nq'] for x in grp),
               h_mean=float(h.mean()), h_med=float(sorted(h)[len(h) // 2]), h_max=int(h.max()),
               h_zero=int((h == 0).sum()),
               n_ex=len(ex), n_nh=len(nh), n_nit=len(nit),
               calls_per_q=len(ex) / float(m),
               sum_used=sum(x['used'] for x in ex),
               sum_al=sum(x['al'] for x in ex),
               sum_nh=sum(x['nh'] for x in nh),
               sum_nit=sum(x['nit'] for x in nit),
               gate=len(ev['gate']), dma=len(ev['dma']),
               nit0=sum(1 for x in nit if x['nit'] == 0),
               nh0=sum(1 for x in nh if x['nh'] == 0),
               early=sum(1 for x in nit if x['cnt'] >= k),
               sum_size=sum(x['v'] for x in ev['size']),
               sum_slabs=len(ev['slab']),
               sum_flush=len(ev['flush']),
               )
    # 每查询口径
    ne = max(1, res['n_ex'])
    per_q = dict(
        nit_per_q=res['sum_nit'] / float(m),
        nh_per_q=res['sum_nh'] / float(m),
        ex_per_q=res['n_ex'] / float(m),
        nhpos_per_q=(res['n_nh'] - res['nh0']) / float(m),   # 有命中的 (Exact,查询) 对/查询
        used_per_q=res['sum_used'] / float(m),
        al_per_q=res['sum_al'] / float(m),
        rows_per_q=res['sum_size'] / float(max(1, res['sum_nq'])),
        nq_per_call=res['sum_nq'] / float(ne),
        pairs_per_call=res['n_nh'] / float(ne),
        used_per_call=res['sum_used'] / float(ne),
        al_per_call=res['sum_al'] / float(ne),
        nh_per_pair=res['sum_nh'] / float(max(1, res['n_nh'])),
        nit_per_pair=res['sum_nit'] / float(max(1, res['n_nit'])),
        nit_per_call=res['sum_nit'] / float(ne),
    )
    res.update(per_q)
    return res


def main():
    keys = sys.argv[1:]
    if not keys or keys == ['all']:
        keys = list(CASES)
    print('== perhit：cells 臂「每命中索引解析」执行次数实测（内核 %s，%d B，一个字节未改）=='
          % (os.path.relpath(pc.KERNEL, pc.ROOT), os.path.getsize(pc.KERNEL)))
    exe = pc.compose('perhit')
    print('   探针版编译 OK\n')
    allr = []
    for key in keys:
        if key not in CASES:
            print('跳过未知用例 %s' % key)
            continue
        print('=' * 96)
        print('%s' % key)
        print('=' * 96)
        res = one(exe, key)
        if res is None:
            continue
        allr.append(res)
        print('  fixture n=%d m=%d D=%d k=%d r=%g %s 盒边长 %.2f；进 cells 臂核 %d/%d，nc=%s'
              % (res['n'], res['m'], res['d'], res['k'], res['r'], res['dt'],
                 res['side'], res['ncore'], BN, res['nc']))
        print('  独立暴力 h（全 m，与内核同一 fp32 谓词）：mean=%.2f med=%.0f max=%d  h==0 的查询=%d'
              % (res['h_mean'], res['h_med'], res['h_max'], res['h_zero']))
        print('  自洽：Σnq=%d vs m=%d（差 %d）   Σnh/m=%.2f（应 == 暴力 h）  Σnit/m=%.2f'
              % (res['sum_nq'], res['m'], res['m'] - res['sum_nq'],
                 res['nh_per_q'], res['nit_per_q']))
        print('  ── 本题的主角（一次一次数出来的）──')
        print('  [L1603] ids.GetValue 每查询      = %.2f 次（= Σnit/m；%d 个 (Exact,查询) 对上的迭代总数 %d）'
              % (res['nit_per_q'], res['n_nit'], res['sum_nit']))
        print('  [L1555] 快路门为真               = %d 次；真走整行 DMA（continue）= %d 次'
              % (res['gate'], res['dma']))
        print('  [L1603] 提前收手（count>=k）     = %d / %d 个 (Exact,查询) 对' % (res['early'], res['n_nit']))
        print('  Exact 调用/查询 = %.4f（总 %d 次）；每调用 nq=%.1f；(调用,查询) 对/调用 = %.1f'
              % (res['ex_per_q'], res['n_ex'], res['nq_per_call'], res['pairs_per_call']))
        print('  其中有命中的调用/查询 = %.2f；nh==0 的 (调用,查询) 对 = %d / %d；每对均值 nh=%.2f nit=%.2f'
              % (res['nhpos_per_q'], res['nh0'], res['n_nh'], res['nh_per_pair'], res['nit_per_pair']))
        print('  每调用 used=%.0f al=%.0f；slab 迭代/核 = %.1f；PC_FL 事件总数（=slab 迭代）= %d'
              % (res['used_per_call'], res['al_per_call'],
                 res['sum_slabs'] / float(res['ncore']), res['sum_flush']))
        print('  RadiusCellRows 填行读/查询 = %.2f 次（Σsize/Σnq，每格每核重算 ⇒ 与 nq 无关）'
              % res['rows_per_q'])
    if allr:
        with io.open(os.path.join(HERE, '_ph', 'ph.json'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(allr, ensure_ascii=False, indent=1))
        print('\n结果已写 build/cb01/perhit/_ph/ph.json')
    return 0


if __name__ == '__main__':
    sys.exit(main())
