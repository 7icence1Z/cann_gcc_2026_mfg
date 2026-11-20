# -*- coding: utf-8 -*-
"""用例 3-8 的"下一道墙"审计：造雷单用例 + 真实编译/仿真对拍。

只写 build/genaudit/ 下的文件（不改 ops/、不改 tools/）。

  * 用例落 build/genaudit/cases/*.txt，格式 = build/covermatrix/gen_matrix.py::write_case 的 7 行格式
    (`N M D K ign f32|f16` / r 的 float.hex() / `bx by` / px / py / x-hex / y-hex)，
    同一批文件既能被本脚本读，也能直接喂 build/covermatrix/run_matrix.py --cases-dir。
  * 参考 = tools/contract_oracle.py::oracle(c,'batch','global')，即题面 L489-L499/L527 逐字实现：
    闭合批窗 + 全局 j==i 剔除 + 扫描序 first-K + r<=0 无命中。
  * 被测 = 用 contract_oracle.py::gen_harness 把 kernel 的 [CORE-BEGIN] 之后原样抽出来，
    配 host 侧 tiling 的等价转写（DRIVER 逐字段照 op_host/radius.cpp:57-68 填），
    g++ 编译后按 bn ∈ {1,3,7,40} 跑，带"越界写 CANARY"与"漏写槽位 UNW"两个计数器，
    打印 OUT 全部 2E 个数 ⇒ Python 侧逐元素比。
  * 第二把尺子 = tools/radius_hostsim.py 的 ref_run + build/covermatrix/run_matrix.py 的 LOADER
    （= 官方 run_matrix 机制），直接吃同一批 .txt，逐元素 PASS/FAIL，用于 E 很大、OUT 打印不现实的用例。

用法:
  python build/genaudit/audit.py --gen           # 只造用例
  python build/genaudit/audit.py --run           # 造(缺则造)+编译+对拍+出表
  python build/genaudit/audit.py --run --hostsim # 额外用 hostsim ref_run 复核同一批 .txt
"""
import argparse
import importlib.util
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np                      # noqa: E402
import contract_oracle as ref           # noqa: E402

CASES = os.path.join(HERE, 'cases')
WORK = os.path.join(HERE, 'work')
K115 = os.path.join(ROOT, 'ops', 'radius', 'v115-suffixlocal', 'op_kernel', 'radius.cpp')
K198 = os.path.join(ROOT, 'ops', 'radius', 'v198-localj', 'op_kernel', 'radius.cpp')

# OUT 打印成本 = 2E 个数；超过这个值改用 hostsim 逐元素 PASS/FAIL（同样逐元素，只是不枚举）
OUT_CAP = 400000


# ---------------------------------------------------------------------------
# 用例定义
# ---------------------------------------------------------------------------
def lcg(seed):
    s = seed & 0x7FFFFFFF

    def nxt():
        nonlocal s
        s = (1103515245 * s + 12345) & 0x7FFFFFFF
        return s / float(0x7FFFFFFF)
    return nxt


def rand_pts(n, d, half, seed, nd=6):
    g = lcg(seed)
    return [tuple(round((g() * 2.0 - 1.0) * half, nd) for _ in range(d)) for _ in range(n)]


def build_defs():
    D = []

    def add(cls, c, hostsim_only=False):
        D.append((cls, c['name'], c, hostsim_only))

    # ---- A. D=3（单批，隔离维度） ----------------------------------------
    add('D3', ref.case(
        'A_d3_mix', 3, 4, 1.5, 0, [0, 6], [0, 3],
        [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (2, 2, 2), (0.5, 0.5, 0.5)],
        [(0, 0, 0), (2, 2, 2), (5, 5, 5)],
        note='D=3：q0 命中 5 个但 K=4 ⇒ 按扫描序取前 4；q1 只中 j=4；q2 全空'))
    add('D3', ref.case(
        'A_d3_neg', 3, 3, 1.0, 0, [0, 4], [0, 2],
        [(-1, -1, -1), (-1, -1, 0), (0, -1, -1), (1, 1, 1)],
        [(-1, -1, 0), (1, 1, 0)],
        note='D=3 负坐标 + 贴边 d2=1'))

    # ---- B. fp16 ---------------------------------------------------------
    add('FP16', ref.case(
        'B_f16_d2', 2, 3, 1.0, 0, [0, 4], [0, 2],
        [(0, 0), (1, 0), (0, 1), (3, 3)], [(0, 0), (0.5, 0.5)], fp16=1,
        note='fp16 + D=2'))
    add('FP16', ref.case(
        'B_f16_d3', 3, 4, 1.0, 0, [0, 4], [0, 1],
        [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)], [(0, 0, 0)], fp16=1,
        note='fp16 + D=3，4 点全在 d2<=1'))
    add('FP16', ref.case(
        'B_f16_scale', 2, 2, 1.0, 0, [0, 3], [0, 2],
        [(-1024, 0.5), (1024, 0.5), (2048, 0)], [(-1024, 0.5), (0, 0)], fp16=1,
        note='fp16 大幅值/负号/0.5：验 16 位解码'))

    # ---- C. K ∈ {64,128,256}（饱和：候选 ≫ K） ---------------------------
    for kk, m_, n_ in ((64, 8, 150), (128, 8, 200), (256, 8, 300)):
        add('KBIG', ref.case('C_k%d_sat' % kk, 2, kk, 1e9, 0, [0, n_], [0, m_],
                             rand_pts(n_, 2, 1.0, 1000 + kk), rand_pts(m_, 2, 1.0, 2000 + kk),
                             note='K=%d、r=1e9 全命中 ⇒ 每查询恰好填满 %d 槽' % (kk, kk)))

    # ---- D. r 极值 -------------------------------------------------------
    add('REXT', ref.case(
        'D_r0_dup', 2, 4, 0.0, 0, [0, 4], [0, 2],
        [(0, 0), (1, 0), (5, 5), (2, 2)], [(0, 0), (1, 0)],
        note='r=0 且有完全重合点：题面 L527 要求整段 (-1,-1)'))
    add('REXT', ref.case(
        'D_r0_dup_ign', 2, 4, 0.0, 1, [0, 4], [0, 2],
        [(0, 0), (1, 0), (5, 5), (2, 2)], [(0, 0), (1, 0)],
        note='r=0 + ign=1 + 重合点'))
    add('REXT', ref.case(
        'D_r_tiny_empty', 2, 4, 1e-30, 0, [0, 3], [0, 2],
        [(0, 0), (1, 0), (2, 0)], [(9, 9), (10, 10)],
        note='r=1e-30 且无重合点 ⇒ 两边都应全空'))
    add('REXT', ref.case(
        'D_r_tiny_dup', 2, 2, 1e-30, 0, [0, 2], [0, 1],
        [(0, 0), (1, 0)], [(0, 0)],
        note='r=1e-30 + 重合点：题面 d2<=r*r 命中，host 的 fp32 r*r 下溢成 0 则漏'))
    add('REXT', ref.case(
        'D_r_small', 2, 3, 1e-3, 0, [0, 3], [0, 1],
        [(0, 0), (0.0001, 0), (1, 0)], [(0, 0)],
        note='r=1e-3：d2=1e-8 命中、1.0 不命中'))
    add('REXT', ref.case(
        'D_r_huge', 2, 6, 1e9, 0, [0, 5], [0, 2],
        [(0, 0), (1e3, 0), (0, 1e3), (-1e3, 0), (1e3, 1e3)],
        [(0, 0), (1e6, 1e6)],
        note='r=1e9 全命中'))

    # ---- E. 空 x batch（首/中/尾），bx=by=3 ------------------------------
    xE = [(0, 0), (0.5, 0), (1, 0), (100, 100), (100.5, 100), (101, 100)]
    yE = [(0, 0), (0.5, 0), (100, 100), (100.5, 100), (200, 200), (200.5, 200)]
    add('EMPTYB', ref.case('E_empty_first', 2, 4, 1.5, 0, [0, 0, 3, 6], [0, 2, 4, 6], xE, yE,
                           note='px=[0,0,3,6]：x 第 0 批为空'))
    add('EMPTYB', ref.case('E_empty_mid', 2, 4, 1.5, 0, [0, 3, 3, 6], [0, 2, 4, 6], xE, yE,
                           note='px=[0,3,3,6]：x 第 1 批为空'))
    add('EMPTYB', ref.case('E_empty_tail', 2, 4, 1.5, 0, [0, 3, 6, 6], [0, 2, 4, 6], xE, yE,
                           note='px=[0,3,6,6]：x 末批为空（右端=N，后缀窗也退化成空）'))
    add('EMPTYB', ref.case('E_y_empty_mid', 2, 4, 1.5, 0, [0, 3, 6], [0, 2, 2, 6], xE, yE,
                           note='py=[0,2,2,6]：y 中间批为空（bx=2,by=3）'))

    # ---- F. ign=1 且 px != py 且 x/y 同一份数据 -------------------------
    xF = [(0, 0), (0.5, 0), (1, 0), (1.5, 0), (2, 0), (2.5, 0)]
    add('IGN_LOCAL', ref.case(
        'F_ign_pxne_py', 2, 4, 2.0, 1, [0, 4, 6], [0, 2, 6], xF, xF,
        note='px=[0,4,6] != py=[0,2,6]：批 1 的自配对是全局 j=i，'
             '而 (j-4)==(i-2) 剔掉的是 j=4/5'))
    add('IGN_LOCAL', ref.case(
        'F_ign_pxeq_py', 2, 4, 2.0, 1, [0, 4, 6], [0, 4, 6], xF, xF, same_xy=True,
        note='px==py 对照：批内号剔除与全局剔除等价'))
    add('IGN_LOCAL', ref.case(
        'F_ign_bx1', 2, 4, 2.0, 1, [0, 6], [0, 6], xF, xF, same_xy=True,
        note='bx=by=1 对照：seg=false ⇒ 剔除退化成全局 j==i'))

    # ---- G. M/N = 1 -----------------------------------------------------
    add('M1N1', ref.case('G_m1', 2, 4, 1e9, 0, [0, 64], [0, 1],
                         rand_pts(64, 2, 1.0, 77), [(0.25, -0.5)],
                         note='M=1,N=64：host 把 blockDim 压到 1'))
    add('M1N1', ref.case('G_n1', 2, 4, 1e9, 0, [0, 1], [0, 8],
                         [(0.5, 0.5)], rand_pts(8, 2, 1.0, 88),
                         note='N=1,M=8：每个查询只有一个候选'))
    add('M1N1', ref.case('G_m1n1', 2, 4, 1e9, 0, [0, 1], [0, 1],
                         [(0, 0)], [(0, 0)], note='M=N=1'))

    # ---- H. N ≫ M / M ≫ N -----------------------------------------------
    add('NSHAPE', ref.case('H_n_gt_m', 2, 4, 1e9, 0, [0, 2000], [0, 3],
                           rand_pts(2000, 2, 1.0, 31), rand_pts(3, 2, 1.0, 32),
                           note='N=2000 ≫ M=3'))
    add('NSHAPE', ref.case('H_m_gt_n', 2, 4, 1e9, 0, [0, 3], [0, 2000],
                           rand_pts(3, 2, 1.0, 33), rand_pts(2000, 2, 1.0, 34),
                           note='M=2000 ≫ N=3'))

    # ---- I. M*K 贴近 4e6 ------------------------------------------------
    add('BOUND', ref.case('I_k256_e32k', 2, 256, 1e9, 0, [0, 125], [0, 125],
                          rand_pts(125, 2, 1.0, 41), rand_pts(125, 2, 1.0, 42),
                          note='K=256 + M=125 ⇒ E=32000，元素级可枚举'))
    add('BOUND', ref.case('I_mk4e6', 2, 256, 1e9, 0, [0, 2000], [0, 15625],
                          rand_pts(2000, 2, 1.0, 43), rand_pts(15625, 2, 1.0, 44),
                          note='M=15625 × K=256 = 4,000,000 = 题面上界；E 太大只用 hostsim 逐元素'),
        hostsim_only=True)
    return D


# ---------------------------------------------------------------------------
# 写盘 / 读盘
# ---------------------------------------------------------------------------
def encode_xy(pts, is16):
    flat = [v for p in pts for v in p]
    if not flat:
        return '-'
    fmt = '<%de' if is16 else '<%df'
    return struct.pack(fmt % len(flat), *flat).hex()


def decode_xy(h, D, is16, npt):
    if h == '-':
        return [[] for _ in range(npt)]
    fmt = '<%de' if is16 else '<%df'
    w = 4 if is16 else 8
    v = list(struct.unpack(fmt % (len(h) // w), bytes.fromhex(h)))
    assert len(v) == npt * D, 'flat 长度 %d != %d*%d' % (len(v), npt, D)
    return [v[t * D:(t + 1) * D] for t in range(npt)]


def write_case(path, c):
    is16 = bool(c['fp16'])
    px, py = c['px'], c['py']
    lines = [
        '%d %d %d %d %d %s' % (int(px[-1]), int(py[-1]), c['D'], c['K'], c['ign'],
                               'f16' if is16 else 'f32'),
        float(c['r']).hex(),
        '%d %d' % (len(px) - 1, len(py) - 1),
        ' '.join(str(v) for v in px) + ' ',
        ' '.join(str(v) for v in py) + ' ',
        encode_xy(c['x'], is16),
        encode_xy(c['y'], is16),
    ]
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def load_case(path, name):
    with open(path, 'r', encoding='utf-8') as f:
        t = f.read().split()
    N, M, D, K, ign = (int(t[i]) for i in range(5))
    fp16 = 1 if t[5] == 'f16' else 0
    r = float.fromhex(t[6])
    bx, by = int(t[7]), int(t[8])
    q = 9
    px = [int(v) for v in t[q:q + bx + 1]]
    q += bx + 1
    py = [int(v) for v in t[q:q + by + 1]]
    q += by + 1
    x = decode_xy(t[q], D, fp16, N)
    y = decode_xy(t[q + 1], D, fp16, M)
    assert (N, M) == (px[-1], py[-1])
    return dict(name=name, D=D, K=K, r=r, ign=ign, fp16=fp16, px=px, py=py,
                x=x, y=y, same_xy=False, contracts=[], note=name, groups=[])


def do_gen():
    os.makedirs(CASES, exist_ok=True)
    defs = build_defs()
    idx = ['# file\tclass\tname\tN\tM\tD\tK\tign\tdtype\tr\tbx\tby']
    for cls, name, c, hs_only in defs:
        if c['fp16']:
            for p in c['x'] + c['y']:
                for v in p:
                    assert float(np.float16(v)) == float(v), '%s: %r 非 fp16 精确' % (name, v)
        write_case(os.path.join(CASES, name + '.txt'), c)
        idx.append('\t'.join([name + '.txt', cls, name, str(c['px'][-1]), str(c['py'][-1]),
                              str(c['D']), str(c['K']), str(c['ign']),
                              'f16' if c['fp16'] else 'f32', repr(c['r']),
                              str(len(c['px']) - 1), str(len(c['py']) - 1)]))
    with open(os.path.join(CASES, 'index.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(idx) + '\n')


# ---------------------------------------------------------------------------
# 尺子 1：contract_oracle 生成的对拍主机（OUT 全枚举）
# ---------------------------------------------------------------------------
def oracle_compare(kernel, tag, defs):
    sel = [(cls, n, c) for cls, n, c, hs in defs if not hs]
    cases = [load_case(os.path.join(CASES, n + '.txt'), n) for _, n, _ in sel]
    cls_of = {n: cls for cls, n, _ in sel}
    wd = os.path.join(WORK, tag)
    os.makedirs(wd, exist_ok=True)
    path = ref.gen_harness(cases, os.path.abspath(kernel), wd)
    txt = ref.build_and_run(path, wd)
    sc = [l for l in txt.splitlines() if l.startswith('SELFCHECK')]
    if not sc or 'CAN=1 UNW=7' not in sc[0]:
        raise SystemExit('哨兵自检失败: %r' % (sc[:1],))
    got = ref.parse_out(txt)
    rows = {}
    for idx, c in enumerate(cases):
        E = int(c['py'][-1]) * c['K']
        want = ref.oracle(c, 'batch', 'global')
        rec = got[(idx, 1)]
        g = np.array(rec['out'], dtype=np.int64)
        diff = int(np.count_nonzero(g != want)) if E else 0
        models = ref.model_table(c) if int(c['py'][-1]) * int(c['px'][-1]) <= 4000 else {}
        matched = ['%s+%s' % k for k, v in models.items() if np.array_equal(v, g)]
        bn_ok = all(got[(idx, bn)]['out'] == rec['out'] for bn in (1, 3, 7, 40))
        rows[c['name']] = dict(cls=cls_of[c['name']], name=c['name'], D=c['D'], K=c['K'],
                               M=int(c['py'][-1]), N=int(c['px'][-1]),
                               bx=len(c['px']) - 1, by=len(c['py']) - 1, r=c['r'],
                               ign=c['ign'], fp16=c['fp16'], E=E, diff=diff,
                               first=ref.first_diff(want, g) if (E and diff) else -1,
                               CAN=rec['CAN'], UNW=rec['UNW'], bn_ok=bn_ok,
                               models=matched, got=g.tolist(), ref='oracle')
    return cases, rows


# ---------------------------------------------------------------------------
# 尺子 2：hostsim ref_run + run_matrix 的 LOADER（E 太大时用它，逐元素但不枚举）
# ---------------------------------------------------------------------------
def load_run_matrix():
    spec = importlib.util.spec_from_file_location(
        'rm', os.path.join(ROOT, 'build', 'covermatrix', 'run_matrix.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


POL = {'spec': 0, 'suffixlocal': 16, 'localj': 12}


def hostsim_build(rm, hs, kernel, pol, wd):
    os.makedirs(wd, exist_ok=True)
    src = rm.build_src(hs, kernel, 1, POL[pol], '456', '(a.bx > 1)')
    cpp = os.path.join(wd, 'h_%s.cpp' % pol)
    exe = os.path.join(wd, 'h_%s.exe' % pol)
    with open(cpp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    import subprocess
    p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-o', exe, cpp],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('hostsim 编译失败 (%s/%s):\n%s' % (kernel, pol, (p.stderr or '')[:4000]))
    return exe


def hostsim_run(exe, listfile):
    import subprocess
    p = subprocess.run([exe, listfile], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    o = (p.stdout or '') + (p.stderr or '')
    per = {}
    for line in o.splitlines():
        if line.startswith('PASS   '):
            per[os.path.basename(line[7:].strip()).replace('.txt', '')] = 'PASS'
        elif line.startswith('FAIL['):
            nm = line.split('FAIL[', 1)[1].split(']', 1)[0]
            per.setdefault(os.path.basename(nm).replace('.txt', ''), 'FAIL')
            per[os.path.basename(nm).replace('.txt', '') + '#detail'] = line
    for line in o.splitlines():
        if line.startswith('LOADFAIL'):
            per.setdefault('LOADFAIL', []).append(line)
        if 'SUMMARY' in line:
            per['summary'] = line.strip()
    return per


def hostsim_compare(rm, hs, kernels, defs, policies=('spec', 'suffixlocal')):
    names = [n for _, n, _, _ in defs]
    lst = os.path.join(WORK, 'all.list')
    os.makedirs(WORK, exist_ok=True)
    with open(lst, 'w', encoding='utf-8', newline='\n') as f:
        for n in names:
            f.write(os.path.join(CASES, n + '.txt').replace('\\', '/') + '\n')
    out = {}
    for tag, kern in kernels:
        for pol in policies:
            exe = hostsim_build(rm, hs, kern, pol, os.path.join(WORK, 'hs_%s' % tag))
            per = hostsim_run(exe, lst)
            out['%s/%s' % (tag, pol)] = per
    return out


# ---------------------------------------------------------------------------
def dump_repro(c):
    def fmt(pts):
        return '[' + ','.join('(' + ','.join(repr(v) for v in p) + ')' for p in pts) + ']'
    return ('D=%d K=%d r=%r ign=%d fp16=%d\npx=%s\npy=%s\nx=%s\ny=%s'
            % (c['D'], c['K'], c['r'], c['ign'], c['fp16'], c['px'], c['py'],
               fmt(c['x']), fmt(c['y'])))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--gen', action='store_true')
    ap.add_argument('--run', action='store_true')
    ap.add_argument('--hostsim', action='store_true')
    ap.add_argument('--json', default=os.path.join(HERE, 'results.json'))
    a = ap.parse_args()
    if not (a.gen or a.run or a.hostsim):
        a.gen = a.run = True

    do_gen()
    defs = build_defs()
    print('生成 %d 条用例 -> %s' % (len(defs), os.path.relpath(CASES, ROOT)))
    if a.gen and not (a.run or a.hostsim):
        return 0

    out = {'cases': {}, 'oracle': {}, 'hostsim': {}}
    for cls, name, c, hs in defs:
        out['cases'][name] = dict(cls=cls, D=c['D'], K=c['K'], M=int(c['py'][-1]),
                                  N=int(c['px'][-1]), bx=len(c['px']) - 1,
                                  by=len(c['py']) - 1, r=c['r'], ign=c['ign'],
                                  fp16=c['fp16'], hostsim_only=hs)

    allrows = {}
    for tag, kern in (('v115', K115), ('v198', K198)):
        print('\n===== 尺子1 contract_oracle 逐元素：%s =====' % os.path.relpath(kern, ROOT))
        cases, rows = oracle_compare(kern, tag, defs)
        out['oracle'][tag] = {k: {kk: vv for kk, vv in v.items() if kk != 'got'}
                              for k, v in rows.items()}
        allrows[tag] = (cases, rows)
        for n, r in rows.items():
            print('  %-11s %-16s M%-6d N%-6d D%d K%-4d r=%-9s ign%d f16=%d E=%-7d '
                  'diff=%-4d CAN=%d UNW=%d bn=%s %s'
                  % (r['cls'], r['name'], r['M'], r['N'], r['D'], r['K'], r['r'],
                     r['ign'], r['fp16'], r['E'], r['diff'], r['CAN'], r['UNW'],
                     'ok' if r['bn_ok'] else 'BAD',
                     ('模型=' + ','.join(r['models'])) if r['models'] else ''))
        bad = {n: r for n, r in rows.items() if r['diff'] or r['CAN'] or r['UNW']}
        print('  -> %d/%d 条与 numpy 字面参考有差' % (len(bad), len(rows)))
        for n, r in bad.items():
            print('     ! %-16s 差 %-5d 元素  模型=%s  首差槽=%d'
                  % (n, r['diff'], ','.join(r['models']) or '无（8 模型皆不等）', r['first']))
        if bad:
            worst = min(bad.values(), key=lambda x: x['E'])
            c = [c for c in cases if c['name'] == worst['name']][0]
            print('\n  --- 最小反例 %s 的完整输入 ---' % worst['name'])
            print(dump_repro(c))
            out['repro'] = dump_repro(c)
            out['repro_name'] = worst['name']

    # v115 vs v198：只差 row1 坐标系
    print('\n===== v115 vs v198（v198 只把 5 处 row1 的 j 改成 j-xb）=====')
    c115, r115 = allrows['v115']
    _, r198 = allrows['v198']
    d = []
    for n in r115:
        a_, b_ = r115[n]['got'], r198[n]['got']
        k = sum(1 for p, q in zip(a_, b_) if p != q)
        if k:
            d.append((n, k, r115[n]['E']))
    print('  有差的用例 %d 条：%s' % (len(d), ', '.join('%s(%d/%d元素)' % x for x in d)))
    out['v115_vs_v198'] = d
    for n, k, E in d:
        print('     %-16s 差 %d 元素 / E=%d  (bx=%s)' % (n, k, E, r115[n]['bx']))

    # 尺子 2
    if a.hostsim:
        rm = load_run_matrix()
        hs = rm.load_hostsim()
        print('\n===== 尺子2 hostsim ref_run 逐元素 PASS/FAIL（%d 条 .txt，bn∈{1,3,7,40}）====='
              % len(defs))
        hres = hostsim_compare(rm, hs, (('v115', K115), ('v198', K198)), defs)
        out['hostsim'] = hres
        for key, per in hres.items():
            fails = [n for n, v in per.items() if v == 'FAIL' and '#' not in n]
            print('  %-22s %s  失败: %s'
                  % (key, per.get('summary', '(无 SUMMARY)'),
                     ', '.join(sorted(fails)) if fails else '无'))
            if 'LOADFAIL' in per:
                for l in per['LOADFAIL'][:3]:
                    print('     ' + l[:200])

    # 按类别汇总
    print('\n===== 分类汇总（v115 vs numpy 字面参考）=====')
    rows = allrows['v115'][1]
    agg = {}
    for n, r in rows.items():
        g = agg.setdefault(r['cls'], dict(cases=0, maxdiff=0, bad=0, names=[]))
        g['cases'] += 1
        g['names'].append(n)
        g['maxdiff'] = max(g['maxdiff'], r['diff'])
        g['bad'] += 1 if (r['diff'] or r['CAN'] or r['UNW']) else 0
    for cls in ('D3', 'FP16', 'KBIG', 'REXT', 'EMPTYB', 'IGN_LOCAL', 'M1N1', 'NSHAPE', 'BOUND'):
        if cls not in agg:
            continue
        g = agg[cls]
        hs_extra = [n for n in g['names'] if n not in rows]
        print('  %-10s 用例%d  <=%d 差  失败%d   %s'
              % (cls, g['cases'], g['maxdiff'], g['bad'], ','.join(g['names'])))
    out['agg'] = agg

    with open(a.json, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print('\njson -> %s' % os.path.relpath(a.json, ROOT))
    return 0


if __name__ == '__main__':
    sys.exit(main())
