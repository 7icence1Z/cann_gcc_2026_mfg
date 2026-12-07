# -*- coding: utf-8 -*-
# =====================================================================
# [v1801 · PIVOT_1128 §3.1(a)] 分箱建表的 cycle 账 + 真实 op 计数
#
# 两件事，都是**可复算**的：
#   ① 用 CPU 桩把 c6 档的 `STAT vec/get/set/dc` 读出来 —— 这是"基线每查询真发了几条
#      向量 op / 几次标量访问"的唯一本机可读口径（shim 计数器，不是性能计时）。
#   ② 按两条价格律把"向量直方图建表"的成本算出来，并对 PIVOT 的 10K cycle/核 反证线
#      给出判据。两条律都在仓里被读数支持过，但**在 c6 的 `al` 上互相矛盾**，所以两条都报：
#        L-线性：`po(al) = max(73, 0.036·al)`      （OPLAW §2，c4/c5 拟合）
#        L-平底：`po(al) = 73` 恒定                （c6 实测 648 cycle/7 op ⇒ 73 支配）
#      判据：建表 > 10 000 cycle/核 ⇒ PIVOT §3.1 反证线命中 ⇒ 本方案判负。
#
# 用法：python -X utf8 -B build/v1801_bin_acct.py [bn]
# =====================================================================
import importlib.util
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ABX = _load(os.path.join(ROOT, 'build', 'v1801_c6lean_ab.py'), 'v1801_c6lean_ab')

FLOOR = 73.0        # 每条向量 op 的下限（cycle）
SLOPE = 0.036       # 每条 op 每条 lane 的价
KNEE = FLOOR / SLOPE  # 2027.8 = 两条读法的交点
LINE10K = 10000.0


def po(al, flat):
    if flat:
        return FLOOR
    return max(FLOOR, SLOPE * al)


def hist_cost(n, bins, flat, opcost_per_bin=2.0):
    """向量直方图：每箱一次 CompareScalar(n lane) + 一次 GatherMask。
       另加一次 bin-id 生成（6 op / n lane，每核一次）。"""
    al = ((n + 63) // 64) * 64
    build = bins * opcost_per_bin * po(al, flat) + 6.0 * po(al, flat)
    return build, al


def main():
    bn = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    lines = []

    def log(s=''):
        print(s)
        lines.append(s)

    log('=' * 96)
    log('[v1801 · PIVOT §3.1(a)] 分箱建表 cycle 账 —— bn=%d' % bn)
    log('=' * 96)

    # ---------- ① 真实 op 计数（CPU 桩计数器：只数条数，不计时） ----------
    log('')
    log('① 基线（v1791）在 c6 档每核真实发出的 op / 标量访问条数（shim 计数器）')
    log('   case                         n     m   vec/查询  get/查询  set/查询   dc/查询')
    exe = ABX.compose('acct_base', ABX.BASE, True, False)
    for nm, n, m, k, r, half, ign, seed in (
            ('c6-n4097-m1000-k16', 4097, 1000, 16, 3.5, 400, False, 1801),
            ('c6-n6000-m1000-k16', 6000, 1000, 16, 3.5, 400, False, 1803),
            ('c6-n8191-m1000-k16', 8191, 1000, 16, 3.5, 400, False, 1804),
    ):
        _nm, case = ABX.AB.case_of(nm, n, m, 2, k, r, ign=ign, seed=seed, half=half)
        out = os.path.join(ABX.OUTD, '_acct_%s.txt' % nm)
        raw, err = ABX.AB.run(exe, case, out, bn=bn)
        st = ABX.AB.parse_stat(err)
        if raw is None:
            log('   %-28s CRASH %s' % (nm, err[:60]))
            continue
        vec, get, st_ = st.get('vec', -1), st.get('get', -1), st.get('set', -1)
        dc = st.get('dc', -1)
        log('   %-28s %5d %5d %8.2f %9.2f %9.2f %9.2f'
            % (nm, n, m, vec / m, get / m, st_ / m, dc / m))

    # ---------- ② 建表账 ----------
    log('')
    log('② 向量直方图建表成本（每核一次；op 数 = 2×箱数 + 6）')
    log('   %-6s %-6s %-7s %-9s %-9s %-9s %s'
        % ('n', '箱数', 'op数', 'L-线性', 'L-平底', '交点al', '10K 判据'))
    for n in (4097, 6000, 8192):
        for bins in (16, 64, 256):
            bl, al = hist_cost(n, bins, False)
            bf, _ = hist_cost(n, bins, True)
            verdict = []
            if bl > LINE10K:
                verdict.append('线性判负')
            if bf > LINE10K:
                verdict.append('平底判负')
            log('   %-6d %-6d %-7d %-9.0f %-9.0f %-9.0f %s'
                % (n, bins, 2 * bins + 6, bl, bf, KNEE, ('/'.join(verdict) or '过线')))

    # ---------- ③ 每查询地板 ----------
    log('')
    log('③ 候选收窄后每查询的**地板**（PIVOT §1：c6 写预算只有 67 cycle/查询）')
    log('   必需 op：CompareScalar(候选) + GatherMask + 至少 1 条 bin-id/行基址 ⇒ ≥3 op')
    for nops in (3, 4, 5, 6, 7):
        fc = nops * FLOOR
        log('   %d 条 op ⇒ %4.0f cycle/查询 = %5.2f× 写预算(67) ⇒ 全核 %6.1f µs'
            % (nops, fc, fc / 67.0, fc * 43264.0 / 40.0 / 1.8e9 * 1e6 / 1.0))

    log('')
    log('④ 结论（算术，不是读数）')
    log('   箱数 64 @ n=4097：线性 %0.0f cycle/核（>10K 判负）、平底 %0.0f（贴线）'
        % (hist_cost(4097, 64, False)[0], hist_cost(4097, 64, True)[0]))
    log('   但**每查询地板 3×73 = 219 cycle**（= 132 µs 全核）已经高于 PIVOT 的 ≤100 µs 目标：')
    log('   ≤100 µs 要求 ≤ 67 cycle/查询 ⇒ 一条向量 op 都发不起（73 > 67）⇒ 结构不可达。')

    outl = os.path.join(ABX.OUTD, 'bin_acct.log')
    os.makedirs(ABX.OUTD, exist_ok=True)
    with io.open(outl, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
