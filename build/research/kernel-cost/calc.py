# -*- coding: utf-8 -*-
"""kernel-cost 计算脚本（只读输入，只写本目录）。REPORT.md 里所有数字都由本脚本生成。
运行: python -B build/research/kernel-cost/calc.py
"""
import json, io, math, os, sys
sys.stdout.reconfigure(encoding='utf-8')

R = os.path.dirname(os.path.abspath(__file__))
OUT = {}

# ---------- 0 常量（每条都有出处，见 REPORT.md §2.0） ----------
F_HZ = 1.803e9          # refs/eigh-project/AGENTS-旧项目交接全文.md:325「0.5546 ns/cycle」，40 AIV×64 lane
CYC_NS = 0.5546
BN = 40                 # 同上
BW_HBM = 1.2e12         # HBM 峰值（量级假设，不精确到 %）
HALF_COST = 13          # RadiusHalf2Float(L139-158) 正常路径逐字数 ≈ 13 条
IPC = 2.0               # 乐观标量双发射

CASE = ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8']
OURS = [55.7, 13.4, 4431.9, 133527.4, 106347.2, 3503.4, 86.0, 19.2]      # 第135炮 v324-nospin
FIX = 11.0              # µs：空核地板（judge_economics.md:平台地板 3.6–4.1；v170 探针实测 ~10.9）
d = json.load(io.open(os.path.join(R, '..', '..', '..', 'data', 'hist', 'official_tbest.json'), encoding='utf-8'))
rad = [p for p in d['problems'] if p['problem'] == 'radius'][0]
TB = rad['tbest']
def score(t, tb): return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))
OUT.update(tbest=TB, ours=OURS, ratio=[o / t for o, t in zip(OURS, TB)],
           score_now=[score(o, t) for o, t in zip(OURS, TB)])
OUT['score_mean_now'] = sum(OUT['score_now']) / 8

CASE_DD = {'c1': (3, False), 'c2': (2, False), 'c3': (2, True), 'c4': (2, False),
           'c5': (3, True), 'c6': (2, False), 'c7': (3, True), 'c8': (2, True)}
BPW = {False: 4, True: 2}
BNC = {'c1': BN, 'c2': 20, 'c3': BN, 'c4': BN, 'c5': BN, 'c6': BN, 'c7': BN, 'c8': BN}

# ---------- 1 每点指令数 ----------
def instr(dd, fp16, hc=HALF_COST):
    return dd + dd + dd + (dd - 1) + 1 + 1 + 2 + (dd * hc if fp16 else 0)
INSTR = {k: instr(*k) for k in CASE_DD.values()}
OUT['instr_per_point'] = {'fp32_d2': instr(2, False), 'fp32_d3': instr(3, False),
                          'fp16_d2': instr(2, True, 8), 'fp16_d2_逐字': instr(2, True),
                          'fp16_d3': instr(3, True, 8), 'fp16_d3_逐字': instr(3, True)}

# ---------- 2 标量发射天花板 ----------
rows = []
for c, o in zip(CASE, OURS):
    ip = INSTR[CASE_DD[c]]
    floor_cyc = ip / IPC
    p_max = o * 1e-6 * BNC[c] * F_HZ / floor_cyc
    rows.append((c, ip, floor_cyc, p_max, p_max / BNC[c]))
OUT['pmax'] = rows

# ---------- 3 向量 roofline ----------
def vec64(dd, fp16):
    return 1 + (dd if fp16 else 0) + dd + dd + (dd - 1) + 1 + 1.5
VEC = {k: vec64(*k) for k in CASE_DD.values()}
OUT['vec_instr_per64'] = {'fp32_d2': vec64(2, False), 'fp32_d3': vec64(3, False),
                          'fp16_d2': vec64(2, True), 'fp16_d3': vec64(3, True)}
vcp = {c: VEC[CASE_DD[c]] / 64.0 for c in CASE}
OUT['vec_cyc_per_pair'] = {c: round(v, 4) for c, v in vcp.items()}
P4_UB = TB[3] * 1e-6 * BN * F_HZ / vcp['c4']
OUT['P4_UB'] = P4_UB
OUT['HB_vec_ms'] = rows[3][3] * vcp['c4'] / (BN * F_HZ) * 1e3
band = []
for p in (4.2e7, 1.0e8, 2.0e8, P4_UB):
    cyc = OURS[3] * 1e-6 * F_HZ / (p / BN)
    band.append((p, OURS[3] * 1e-6 * BN / p * 1e9, cyc, INSTR[(2, False)] / cyc))
OUT['c4_band'] = band
P1 = 75 * 4474
c1_cyc = (OURS[0] - FIX) * 1e-6 * F_HZ / (P1 / BN)
OUT['c1_pp'] = dict(pairs=P1, ns=(OURS[0] - FIX) * 1e-6 * BN / P1 * 1e9, cycles=c1_cyc,
                    ipc=INSTR[(3, False)] / c1_cyc)

# ---------- 4 带宽 ----------
bw = []
for c, o, r in zip(CASE, OURS, rows):
    dd, fp16 = CASE_DD[c]
    by = r[3] * dd * BPW[fp16]
    bw.append((c, r[3], by, by / (o * 1e-6) / 1e9, by / (o * 1e-6) / BW_HBM * 100))
OUT['bandwidth'] = bw
OUT['xpass_MB'] = {c: 131071 * CASE_DD[c][0] * BPW[CASE_DD[c][1]] / 1e6 for c in CASE}
OUT['xpass_all40_MB'] = {c: v * BNC[c] for c, v in OUT['xpass_MB'].items()}
OUT['tbest_hbm_budget_MB'] = {c: TB[i] * 1e-6 * BW_HBM / 1e6 for i, c in enumerate(CASE)}

# ---------- 5 每点向量/标量倍数 ----------
def speedup(c, h):
    scalar = INSTR[CASE_DD[c]] / IPC
    return scalar / (VEC[CASE_DD[c]] / 64.0 + h * 9.0)
OUT['vec_speedup'] = {c: {('h=%.3f' % h): round(speedup(c, h), 1) for h in (0.001, 0.005, 0.02, 0.125)} for c in CASE}

# ---------- 6 UB ----------
UB = 192 * 1024 - 16 * 1024
cap = {}
for dd in (2, 3):
    for fp16 in (False, True):
        cap['%s_d%d' % ('fp16' if fp16 else 'fp32', dd)] = dict(
            bpt=dd * BPW[fp16], inter=UB // (dd * BPW[fp16]), col=UB // (dd * 4))
OUT['ub_cap'] = cap
OUT['ub_bytes'] = UB
OUT['reuse'] = {m: math.ceil(m / min(BN, m)) for m in (75, 1526, 7600, 20000, 62500)}
# UB 可行性：BQ 个查询的槽缓冲(BQ*K*8) + x 块(BX*D*4) ≤ UB；x 重读遍数 = ceil(m/BQ)
feas = []
for m in (1526, 7600, 62500):
    for K in (8, 64):
        bq_max = (UB - 64 * 1024) // (K * 8)   # 留 64 KB 给 x 块（8192 点，D=2 fp32）
        bq_max = min(bq_max, m)
        passes = math.ceil(m / bq_max)
        # 每核 x 流量 = passes * n * D * 4；总 HBM = 40 倍
        tot = passes * 131071 * 2 * 4 / 1e6 * BN        # MB
        feas.append((m, K, bq_max, passes, tot, tot / 1.2e3))
OUT['ub_feas'] = feas   # (m, K, BQ_max, passes, 总MB, ms)
OUT['tbest_hbm_us_c4'] = TB[3]

# ---------- 7 写面 roofline ----------
def write_ms(E, slot_instr, ipc=1.0):
    return E * slot_instr / (BN * F_HZ * ipc) * 1e3
OUT['write'] = [(E, write_ms(E, 8), write_ms(E, 1.2)) for E in (1e5, 5e5, 1e6, 2e6, 4e6)]
OUT['slot_instr'] = 8

# ---------- 8 分数敏感性 ----------
sens = {}
for k in (1.2, 2, 3, 5, 10, 50, 100):
    sens['c4/%g' % k] = round(score(OURS[3] / k, TB[3]), 1)
for k in (2, 5, 10, 20, 100):
    sens['c5/%g' % k] = round(score(OURS[4] / k, TB[4]), 1)
for k in (2, 5, 8, 12):
    sens['c7/%g' % k] = round(score(OURS[6] / k, TB[6]), 1)
for k in (2, 3, 82):
    sens['c3/%g' % k] = round(score(OURS[2] / k, TB[2]), 1)
OUT['sens'] = sens

# ---------- 9 榜上实测 ----------
rk = json.load(io.open(os.path.join(R, '..', '..', '..', 'data', 'rank_6af1ca066bd0f9be379a6c84.json'), encoding='utf-8'))
ids = [t['_id'] for t in rk['testcases']]
mat = []
for row in rk['rows']:
    if row.get('status') != 'Pass':
        continue
    t = {res['testcase_id']: (res.get('time'), res.get('precision_ratio')) for res in row['result']}
    mat.append((row['user']['nickname'], [t.get(i, (None, None))[0] for i in ids]))
OUT['rank_teams'] = len(mat)
dist = {}
for j, c in enumerate(CASE):
    vals = sorted(m[1][j] for m in mat if m[1][j])
    if vals:
        dist[c] = dict(n=len(vals), mn=vals[0], p50=vals[len(vals) // 2], mx=vals[-1],
                       spread=vals[len(vals) // 2] / vals[0])
OUT['rank_dist'] = dist
OUT['rank_rows'] = mat

json.dump(OUT, io.open(os.path.join(R, 'calc.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

def p(t=''): print(t)
p('== 1 现状（第135炮 vs 11-19 22:28 tbest）==')
for c, o, tb, r, s in zip(CASE, OURS, TB, OUT['ratio'], OUT['score_now']):
    p('  %s ours %10.1f  tbest %8.3f  x%7.2f  score %5.1f' % (c, o, tb, r, s))
p('  均分 %.2f' % OUT['score_mean_now'])
p('== 2 每点标量指令 %s' % OUT['instr_per_point'])
p('== 3 标量发射天花板（IPC=2）==')
for c, ip, fl, pm, pc in rows:
    p('  %s %2d instr/pt  floor %5.2f cyc/pt  P_max %9.3e  /core %9.3e' % (c, ip, fl, pm, pc))
p('== 4 向量 roofline：每 64 点 %s 条' % OUT['vec_instr_per64'])
p('  vec cyc/pair %s' % OUT['vec_cyc_per_pair'])
p('  P4 上界 %.3e（由 tbest4 反解，忽略命中写开销）' % P4_UB)
p('  若 P4=P_max(c4) ⇒ 向量实现下限 %.2f ms > tbest4 %.3f ms ⇒ 该支自相矛盾' % (OUT['HB_vec_ms'], TB[3] / 1000))
for pm, ns, cyc, ipc in band:
    p('    P4=%.2e  %7.2f ns/对  %6.1f cyc/对  IPC %.2f' % (pm, ns, cyc, ipc))
p('  c1 P1=%.2e(扣 %.0f µs): %.2f ns/对 %.1f cyc/对 IPC %.2f' % (P1, FIX, OUT['c1_pp']['ns'], OUT['c1_pp']['cycles'], OUT['c1_pp']['ipc']))
p('== 5 带宽（P 取发射天花板）==')
for c, pm, by, gbs, pc in bw:
    p('  %s P=%9.3e bytes=%8.1f MB 有效 %6.1f GB/s = HBM %5.2f%%' % (c, pm, by / 1e6, gbs, pc))
p('  x 全数组单遍（n=131071）: %s MB' % {c: round(v, 2) for c, v in OUT['xpass_MB'].items()})
p('  40 核各读一遍 x: %s MB' % {c: round(v, 1) for c, v in OUT['xpass_all40_MB'].items()})
p('  tbest 对应的 HBM 预算: %s MB' % {c: round(v, 1) for c, v in OUT['tbest_hbm_budget_MB'].items()})
p('== 6 向量/标量每点倍数 ==')
for c in CASE: p('  %s %s' % (c, OUT['vec_speedup'][c]))
p('== 7 UB 可用 %d B' % UB)
for k, v in sorted(cap.items()):
    p('  %-9s b/pt=%d  原始驻留 %6d 点；解交错 fp32 列 %6d 点' % (k, v['bpt'], v['inter'], v['col']))
p('  复用倍数（每核查询数）%s' % OUT['reuse'])
p('  UB 驻留可行性（K 槽缓冲 + x 块，n 取 131071，D=2 fp32）:')
for m, K, bq, ps, tot, ms in feas:
    p('    m=%6d K=%2d ⇒ BQ_max=%5d  x 重读 %3d 遍 ⇒ 总 GM %8.1f MB = %.3f ms' % (m, K, bq, ps, tot, ms))
p('== 8 写面 roofline（每槽 8 条 vs 块写 1.2 条）==')
for E, s8, sb in OUT['write']:
    p('  E=%8.0f 标量 %.3f ms  块写 %.4f ms' % (E, s8, sb))
p('== 9 分数敏感性 ==')
for k, v in sorted(sens.items()): p('  %-10s %5.1f' % (k, v))
p('== 10 榜上 %d 队 Pass（11-16 15:08）==' % OUT['rank_teams'])
for c, v in dist.items():
    p('  %s n=%d min=%9.3f p50=%9.3f max=%9.3f p50/min=%.2f' % (c, v['n'], v['mn'], v['p50'], v['mx'], v['spread']))
for nm, ts in mat:
    p('  %-18s %s' % (nm, ' '.join('%9.1f' % t if t else '       -' for t in ts)))
