# -*- coding: utf-8 -*-
"""`v1210-c6row` 的 **c6 判题形状 × bn=40 的 rowOK 触发计数**（新建脚本，不是常设门禁）。

回答 lead 的三个数（AGENTS §9 ⑳ 要求的形态）：
  ① 每核 `nq` + `Σnq == m` 校验（`bn=40`，判题拓扑；门禁全是 `bn=1`，对这类分支零覆盖）；
  ② `rowOK` 在每个 chunk 上是否为真（**逐核计数**）；
  ③ `rowOK` 为真之后，运行期 `nhx >= 8` 门让多少个查询真的走进 m4 向量写
     ⇒ 「m4 向量写 / 标量退回(0<nhx<8) / 零命中」三分类 + `hist(nh)` + `hist(nhx)`。

⚠️ `nh` 是**单个 chunk 内**的命中数，不是每查询总数（`nhx = min(nh, k-cntq)`，`cntq` 跨 chunk 累加）。
   ⇒ c6（`n<8192`, `NB=512` ⇒ ≥8 chunk）上 h≈12/查询 ⇒ 每 chunk ≈1 命中 ⇒ 这条路的死活
   由 **每 chunk 命中数**决定，不由 h 决定。本脚本用 `r` 扫描把这条界线量出来。

用法: python -X utf8 -B build/c6x2_pc.py [包名] [m] [n] [k] [bn]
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

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if len(argv) > 0 else 'v1210-c6row'
M = int(argv[1]) if len(argv) > 1 else 52028
N = int(argv[2]) if len(argv) > 2 else 6000
K = int(argv[3]) if len(argv) > 3 else 16
BN = int(argv[4]) if len(argv) > 4 else 40
RUNS = tuple(float(x) for x in argv[5].split(',')) if len(argv) > 5 else (0.6, 1.2, 2.0, 4.0, 8.0)
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL
OUTD = os.path.join(HERE, 'cb01', 'c6x2', '_attempt')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PFX = '[C6X2]'
A_ROWOK = '&& (a.k > 0) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u);'
A_NHX = '                            const int64_t nhx = (nh < (kk - cntq)) ? nh : (kk - cntq);'

P_ROWOK = (A_ROWOK + '\n'
           '            { std::fprintf(stderr, "' + PFX + ' chunk core=%ld rok=%d segGate=%d seg=%d'
           ' ign=%d k=%ld ntab=%u nb=%ld nq=%ld qs0=%ld qs1=%ld bs=%d burst=%d\\n",'
           ' (long)qs0, (int)rowOK, (int)segGate, (int)a.seg, (int)a.ignSame,'
           ' (long)a.k, (unsigned)ntab, (long)NB, (long)nq, (long)qs0, (long)qs1,'
           ' (int)bs, (int)sk.burst); }')
P_NHX = (A_NHX + '\n'
         '                            { if (rowOK) { std::fprintf(stderr, "' + PFX + ' q'
         ' nh=%ld nhx=%ld\\n", (long)nh, (long)nhx); } }')

DRV_PAD_OLD = ('    const int64_t PAD = 64;\n'
               '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);')
DRV_PAD_NEW = ('    int64_t PAD = 64;\n'
               '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);\n'
               '    while ((((unsigned long long)(std::uintptr_t)(big.data() + PAD)) & 31u) != 0u)'
               ' { ++PAD; }')


def instrument(core):
    for name, anchor, repl in (('rowOK', A_ROWOK, P_ROWOK), ('nhx', A_NHX, P_NHX)):
        n = core.count(anchor)
        if n != 1:
            raise SystemExit('探针锚点 `%s` 命中 %d 次（应为 1）⇒ 内核结构变了，拒绝出报告。'
                             % (name, n))
        core = core.replace(anchor, repl)
    return core


def compose():
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    if drv.count(DRV_PAD_OLD) != 1:
        raise SystemExit('驱动的 PAD 那两行变了，32 B 对齐补丁对不上：请核对 drv.cpp。')
    drv = drv.replace(DRV_PAD_OLD, DRV_PAD_NEW)          # 判题机 o0 恒 512 B 对齐的代用
    core = instrument(ab.SIM.extract_core(KERNEL))
    parts = ['// 自动生成，勿手改（build/c6x2_pc.py）  %s  c6 形状 bn=%d' % (PKG, BN),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % PKG)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_c6.exe' % PKG)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('探针版编译失败')
    return exe


def parse(err):
    """顺序解析：`chunk` 行带 `core`(=qs0)，其后紧跟该核本 chunk 的 `q` 行 ⇒ 按顺序归属即可。"""
    chunks, qs, cur = [], [], None
    for ln in (err or '').split('\n'):
        ln = ln.strip()
        if not ln.startswith(PFX):
            continue
        d = {}
        for it in ln[len(PFX):].strip().split():
            if '=' not in it:
                continue
            k, v = it.split('=', 1)
            d[k] = int(v)
        if 'nhx' in d:
            d['core'] = cur
            qs.append(d)
        else:
            cur = d['core']
            chunks.append(d)
    return chunks, qs


def hist(vals, edges):
    out, lo = [], 0
    for e in edges:
        out.append('[%d,%d):%d' % (lo, e, sum(1 for v in vals if lo <= v < e)))
        lo = e
    out.append('[%d,+inf):%d' % (lo, sum(1 for v in vals if v >= lo)))
    return ' '.join(out)


def blocker(ch):
    if not (ch['bs'] and ch['burst']):
        return 'burst(bs&burst)'
    if ch['seg']:
        return 'seg'
    if ch['ign']:
        return 'ignSame'
    if ch['segGate']:
        return 'segGate'
    if not (ch['k'] > 0 and ch['k'] <= 256 and ch['k'] % 4 == 0):
        return 'k'
    if ch['ntab'] < 8:
        return 'ntab'
    return ''


def main():
    exe = compose()
    print('== c6 形状 × bn=%d · %s · m=%d n=%d k=%d D=2 fp32 ==' % (BN, PKG, M, N, K))
    for ign in (0, 1):
        for r in RUNS:
            nm = 'c6-m%d-n%d-k%d-r%.1f-ign%d' % (M, N, K, r, ign)
            seed = 20261125 + int(r * 10) + ign
            if ign and M != N:
                continue
            _nm, c = ab.case_of(nm, N, M, 2, K, r, ign=bool(ign), dtype='f32', seed=seed,
                                same=bool(ign), half=400)
            out = os.path.join(OUTD, '%s.%s.txt' % (PKG, nm))
            _raw, err = ab.run(exe, c, out, BN)
            chunks, qs = parse(err)
            if not chunks:
                print('\n  --- %-32s 未进 RadiusGridScan（路由没到这条臂）' % nm)
                continue
            cores = []
            for ch in chunks:
                if ch['core'] not in cores:
                    cores.append(ch['core'])
            nq_by_core = {}
            for ch in chunks:
                nq_by_core[ch['core']] = ch['nq']
            sum_nq = sum(nq_by_core.values())
            rok_ch = sum(1 for ch in chunks if ch['rok'])
            nrok_core = 0
            for b in cores:
                cc = [ch for ch in chunks if ch['core'] == b]
                if cc and all(ch['rok'] for ch in cc):
                    nrok_core += 1
            vec = sum(1 for q in qs if q['nhx'] >= 8)
            fb = sum(1 for q in qs if 0 < q['nhx'] < 8)
            zero = sum(1 for q in qs if q['nhx'] <= 0)
            per = {}
            for q in qs:
                b = per.setdefault(q['core'], [0, 0, 0])
                b[0 if q['nhx'] >= 8 else (1 if q['nhx'] > 0 else 2)] += 1
            print('\n  --- %s ---' % nm)
            print('  首 chunk: %s' % chunks[0])
            tally = {}
            for ch in chunks:
                k2 = blocker(ch) or 'PASS'
                tally[k2] = tally.get(k2, 0) + 1
            print('  门挡分布: ' + ' '.join('%s:%d' % (k2, v) for k2, v in
                                          sorted(tally.items(), key=lambda kv: -kv[1])))
            print('  Σnq = %d  (m=%d) %s ; 核数 %d' %
                  (sum_nq, M, 'OK' if sum_nq == M else '**FAIL 差值 %d**' % (M - sum_nq),
                   len(cores)))
            print('  rowOK：全 chunk 为真的核 %d / %d；chunk %d / %d' %
                  (nrok_core, len(cores), rok_ch, len(chunks)))
            print('  进 rowOK 的查询 %d：m4 向量写(nhx>=8) %d / 退回(0<nhx<8) %d / 零命中 %d' %
                  (len(qs), vec, fb, zero))
            print('  hist(nh)  = %s' % hist([q['nh'] for q in qs], (1, 2, 4, 8, 16, 32, 64)))
            print('  hist(nhx) = %s' % hist([q['nhx'] for q in qs], (1, 2, 4, 8, 16)))
            ks = sorted(per)
            print('  每核 vec/退回/零（前 8）: ' +
                  ' '.join('%d:%d/%d/%d' % (b, per[b][0], per[b][1], per[b][2]) for b in ks[:8]))
            print('  每核 nq（前 8 / 后 2）: ' +
                  ' '.join('%d:%d' % (b, nq_by_core[b]) for b in (ks[:8] + ks[-2:])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
