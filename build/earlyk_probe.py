# -*- coding: utf-8 -*-
# =====================================================================
# [earlyk] 「凑满 K 就停」早退的 Step-0 探针（只读、不建包、不碰被测包）
#
# 用法：
#   python -X utf8 -B build/earlyk_probe.py                # 全部
#   python -X utf8 -B build/earlyk_probe.py --struct       # 只做 §A 结构核对
#   python -X utf8 -B build/earlyk_probe.py --model        # 只做 §B/§C 模型账
#   python -X utf8 -B build/earlyk_probe.py --json         # 机器可读
#
# 这个脚本回答派工书的两个 Step-0 数（**能在本机回答的部分**）：
#   §A  `RadiusSmallDirect` 扫点扫几趟、`NB` 多大、有没有"中途停"的位置  —— 读源码裁定的硬事实。
#   §B  判题 c1 的每查询命中数 h 在哪个区间、K 在第几个点凑满、早退能省下几成 lane  —— 只能用仓内已有
#       读数 + 闭式分布算，**本机没有判题 golden，拿不到真 h**（§B.3 明写）。
#   §C  省下来的那几成落在哪个价目桶里、够不够预登记的赢线  —— 逐项标注 rung。
#
# 纪律：本脚本不写任何 `ops/radius/**`，不编译、不跑 NPU。所有"判题"字样都是**推演**，不是实测。
# =====================================================================
import argparse
import io
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
KERN = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma', 'op_kernel', 'radius.cpp')
FUNC0, FUNC1 = 2302, 2917            # `bool RadiusSmallDirect(...)` 的区间（闭开：2302..2916）

# ---------------------------------------------------------------- §A 结构事实
# (键, 子串, 判读)  —— 子串必须逐字在 kernel 里出现一次；行号由脚本现算，不手抄。
NEEDLES = [
    ('NB', 'constexpr uint32_t NB = 2048u;',
     '`NB = 2048`：**点块的上限常量**，不是"每次搬 2048 点"的循环界。'),
    ('NBB', 'constexpr uint32_t NBB = 4096u;',
     '`NBB = 4096`：批缓冲 `d2/tt` 的 float 容量 = `Tb * as`。'),
    ('nvu', 'const uint32_t nvu = (uint32_t)n;',
     '`nvu = n`：**一次覆盖全部 n 个点**的 lane 数（c1 ⇒ 2048）。'),
    ('al', 'const uint32_t al  = (nvu + 63u) & ~63u;',
     '`al = ceil64(n)`：c1 ⇒ 2048 ⇒ 点维 = **一条 2048-lane 向量 op**。'),
    ('as', 'const uint32_t as  = (al + 255u) & ~255u;',
     '`as = ceil256(al)`：c1 ⇒ 2048（= 一条查询占的批内宽度）。'),
    ('Tb', 'const int32_t Tb = ((int32_t)(NBB / as) > 4) ? 4 : (int32_t)(NBB / as);',
     '`Tb = min(4, 4096/as)`：c1 ⇒ **2 条查询一批**。批内循环是**查询维**，不是点维。'),
    ('arith_d2', 'for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }',
     '`Adds(..., al)`：一次 **al 个 lane** = 全部点。**没有 `for (point)` 循环。**'),
    ('mul', 'Mul(d2, d2, d2, (uint32_t)tl);',
     '`tl = rem*as`：一条 `Mul` 同时算 rem 条查询 × 全部点。'),
    ('cmp', 'CompareScalar(mk8, d2, a.r2, CMPMODE::LE, (uint32_t)tl);',
     '`CompareScalar` 也是**整批一次、tl 个 lane**（c1 ⇒ 4096 bit）。'),
    ('gather', 'GatherMask(tmpf[t * asw].template ReinterpretCast<int32_t>(),',
     '《每查询一次》`GatherMask(..., nvu, ...)`：扫 nvu = 2048 个 lane 的掩码。'),
    ('selv_never', 'uint64_t selv = 0;                       //',
     '`selv` 只是 GatherMask 的引用左值（两处）；注释明写**永不读** ⇒ 现行机身**不读计数**，截断靠定长拷贝。'),
    ('kk8i', 'const int32_t kk8i = (int32_t)kk8;',
     '`kk8i` 是**常量**（= kk8），不是 `min(hits,kk8)` ⇒ 截断由**定长拷贝**做的。'),
    ('trunc', 'Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i);',
     '截断所有者 = 这条 `Adds` 的定长 `kk8i` 拷贝（+ 上面的 `Duplicate(-1,kk8i)` 预填）。'),
    ('prefill', 'Duplicate(tmpf[t * asw], -1.0f, kk8i);',
     '空槽 `-1` 由预填提供；`GatherMask` 压实 `h` 个，`Adds` 只取前 `kk8i` ⇒ first-K 保序。'),
]

# ---------------------------------------------------------------- §B 密度
# 判题 c1 的 h 在仓内的**全部**独立读数（每个都带出处；互相不一致，见报告 §B.3）。
H_EVIDENCE = [
    ('v2068-us4-fast/NOTES.md L74', 45, 90,
     '「命中数 `selv` 可达 `nvu`（判题 c1 是 **45~90**，`nvu = 448`）而 `kk8 = 32`」'),
    ('FACTS.md L5663', None, None,
     '四格在 `r∈{0.1,0.126,2.0}` 上 `min(命中,k)` 均值 **30.1~32.0 ⇒ k=32 顶满**'),
    ('派工书 [GIVEN]', 59.6, 59.6,
     'c1 命中率 2.91% × n=2048 = 59.6（与 45~90 相容）'),
    ('派工书 新假设', 205, 410,
     '「判题数据命中率 10~20%」× 2048（**该数的出处是 c4/c5 的 cells 臂**，见报告 §B.3）'),
]

# c1 的价目桶（来源：派工书 us4-floor 分解 + FACTS §62.15 的 1109 cycle 逐项表）
BUCKET = [
    ('arith', 1.51, 'D=3 八条算术 op（派工书；= FACTS §62.15 的 730 cyc 里 8/10 ⇒ 1.50）'),
    ('compare', 0.19, '`CompareScalar`（1109 表的 10 op 之一 ⇒ 730/10 = 73 cyc/查询 ⇒ 0.049 µs/查询）'),
    ('gather', 0.19, '`GatherMask`（同上；每查询一次）'),
    ('prep', 0.69, '造表 + 点 DMA + 解交错（派工书）'),
    ('write', 0.65, '标量写回 / 落盘（派工书）'),
    ('base', 4.24, '入口 + 启动（派工书；⚠ 与 `t0(19)≈4.7~5.0` 打架，见报告 §C.1）'),
]

CLK_GHZ = 1.5      # AGENTS 假设值，未证


def struct_report():
    txt = io.open(KERN, encoding='utf-8').read()
    lines = txt.split('\n')
    out = []
    ok = True
    for key, needle, note in NEEDLES:
        n = txt.count(needle)
        ln = None
        if n >= 1:
            pos = [m.start() for m in re.finditer(re.escape(needle), txt)]
            lns = [txt[:q].count('\n') + 1 for q in pos]
            ln = lns[0]
            inrange = all(FUNC0 <= x < FUNC1 for x in lns)
            if not inrange:
                ok = False
        else:
            inrange = False
            ok = False
        out.append(dict(key=key, needle=needle, count=n, line=ln,
                        in_func=bool(inrange), note=note))
    # 点维循环是否存在：函数体内 `for (... < n ...)` / `st < a.n` 之类
    body_lines = lines[FUNC0 - 1:FUNC1 - 1]
    loops = []
    for i, s in enumerate(body_lines, FUNC0):
        if 'for (' in s or 'for(' in s:
            if re.search(r'<\s*(?:a\.n|nvu8?|ntab|n)\b', s):
                loops.append((i, s.strip()[:110]))
    return dict(ok=ok, needles=out, loops=loops,
                func=(FUNC0, FUNC1), kernel=os.path.relpath(KERN, ROOT),
                bytes=len(txt.encode('utf-8')))


def model_report():
    """给定 h，算 K 在第几个点凑满、早退省几成 lane、以及每批(Tb=2)的停点。"""
    n = 2048
    K = 32
    rows = []
    for tag, lo, hi, src in H_EVIDENCE:
        if lo is None:
            rows.append(dict(tag=tag, lo=None, hi=None, stop_lo=None, stop_hi=None,
                             save_lo=None, save_hi=None, src=src))
            continue
        # 均匀散布 ⇒ 第 K 个命中位次 ≈ n*K/h（超几何均值）；批内取 max(2 条) ⇒ 停点右移。
        stop_lo = min(n, n * K / hi)      # h 越大停得越早
        stop_hi = min(n, n * K / lo)
        # 批内 2 条查询取**最晚**那条：用两条的期望极大值近似（均匀位次 ⇒ 0.5+0.5=1 倍到 1.5 倍区间取中点 1.25）
        e1 = n * K / ((lo + hi) / 2.0)
        e2 = min(n, e1 + 0.56 * (n * K / ((lo + hi) / 2.0)) * (1.0 - K / ((lo + hi) / 2.0)) ** 0.5)
        rows.append(dict(tag=tag, lo=lo, hi=hi,
                         stop_lo=round(stop_lo, 1), stop_hi=round(stop_hi, 1),
                         save_lo=round(1 - stop_hi / n, 3), save_hi=round(1 - stop_lo / n, 3),
                         stop_batch=round(e2, 0), save_batch=round(1 - e2 / n, 3),
                         src=src))
    # P(h < K)：h 若为 Binomial(n,p)，p 由 h/n 定
    from math import erf, sqrt
    probs = []
    for tag, lo, hi, src in H_EVIDENCE:
        if lo is None or lo >= K:
            probs.append(dict(tag=tag, p=None, pshort=None))
            continue
        p = lo / n
        mu, sd = n * p, (n * p * (1 - p)) ** 0.5
        z = (K - 0.5 - mu) / sd
        pshort = 0.5 * (1 + erf(z / sqrt(2)))
        probs.append(dict(tag=tag, p=round(p, 5), pshort=p_short_tag(pshort)))
    return dict(n=n, K=K, rows=rows, probs=probs, clk=CLK_GHZ)


def p_short_tag(x):
    if x < 1e-6:
        return '<1e-6'
    return round(x, 6)


def cost_report(save):
    tot = sum(v for _, v, _ in BUCKET)
    savable = sum(v for k, v, _ in BUCKET if k in ('arith', 'gather'))
    out = dict(total=round(tot, 3), savable=round(savable, 3))
    out['rows'] = [dict(k=k, v=v, share=round(100 * v / tot, 1), src=s) for k, v, s in BUCKET]
    for s in save:
        out['save_at_%d' % round(100 * s)] = dict(
            saved=round(s * savable, 3), c1=round(tot - s * savable, 3))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--struct', action='store_true')
    ap.add_argument('--model', action='store_true')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    do_all = not (a.struct or a.model)
    res = {}
    if do_all or a.struct:
        res['struct'] = struct_report()
    if do_all or a.model:
        res['model'] = model_report()
        saves = [r['save_batch'] for r in res['model']['rows'] if r.get('save_batch')]
        res['cost'] = cost_report(sorted(set(saves)))
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if res.get('struct', {}).get('ok', True) else 1

    if 'struct' in res:
        s = res['struct']
        print('=== §A 结构核对（逐字子串 + 行号现算）===')
        print('kernel: %s  %d B  func=[%d,%d)' % (s['kernel'], s['bytes'], s['func'][0], s['func'][1]))
        for r in s['needles']:
            flag = 'OK ' if (r['count'] == 1 and r['in_func']) else 'BAD'
            print(' %s L%-5s %-10s %s' % (flag, r['line'], r['key'], r['note']))
        print(' \u51fd\u6570\u4f53\u5185\u4e0a\u754c\u63d0\u5230 n/nvu/ntab \u7684 for \u5faa\u73af\uff08\u9010\u4e2a\u5217\u51fa\uff09:')
        for ln_, src_ in s['loops']:
            print('   L%-5d %s' % (ln_, src_))
        print(' §A 判读: %s' % ('PASS' if s['ok'] else 'FAIL'))
    if 'model' in res:
        m = res['model']
        print('\n=== §B h 的仓内读数 → 停点 / 早退能省几成 lane（n=%d K=%d）===' % (m['n'], m['K']))
        print(' %-26s %-9s %-15s %-13s %s' % ('来源', 'h 区间', '第 K 个命中的点位次', '省下 lane', '批(Tb=2)停点/省'))
        for r in m['rows']:
            if r['lo'] is None:
                print(' %-26s %-9s %-15s %-13s %s' % (r['tag'], '—', '—', '—', '（无 h 区间）'))
            else:
                print(' %-26s %-9s %8.0f~%-7.0f %5.1f%%~%-6.1f%% %3.0f / %.1f%%' % (
                    r['tag'], '%g~%g' % (r['lo'], r['hi']), r['stop_lo'], r['stop_hi'],
                    100 * r['save_lo'], 100 * r['save_hi'], r['stop_batch'], 100 * r['save_batch']))
        print(' P(h<K)（Binomial 近似，K=%d）:' % m['K'])
        for r in m['probs']:
            if r['p'] is None:
                print('   %-26s  h_min>=K ⇒ 0' % r['tag'])
            else:
                print('   %-26s  p=%.5f  P(h<K)=%s' % (r['tag'], r['p'], r['pshort']))
    if 'cost' in res:
        c = res['cost']
        print('\n=== §C 价目桶（c1 = %.3f µs）===' % c['total'])
        for r in c['rows']:
            print('  %-8s %.2f µs  %5.1f%%   %s' % (r['k'], r['v'], r['share'], r['src']))
        print('  可被早退触及（arith+compare+gather）= %.2f µs；其余 %.2f µs **结构上不动**' % (
            c['savable'], c['total'] - c['savable']))
        for k in sorted(x for x in c if x.startswith('save_at_')):
            d = c[k]
            print('   省 %s%% ⇒ c1 ≈ %.2f µs（预登记赢线 6.60 / 死线 7.05）' % (
                k[len('save_at_'):], d['c1']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
