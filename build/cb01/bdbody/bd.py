#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v1420-bdbody 的插桩读数（新建脚本，不是常设门禁）。

**只读 ops/、只写 build/cb01/bdbody/**：不往 `ops/` 写一个字节，临时 TU/driver 落在本目录。

## 它回答什么

1. `RadiusBestBlockDim` 对四个 µs 格 + 一批边界 m 的 `B*`/`ceil`/clamp 实算值；
2. 新 `B` 下**每核 `(qs0, qs1)` 全表**、`Σnq == m`、`ok` 计数、逐核命中数，以及旧 `B=20` 对照；
3. 同一份内核在 `bn ∈ {B新, 20, 1}` 上输出**逐字节相同**（本包只改 host 分发 ⇒ 输出必须一位不差）；
4. 探针（自建 driver 副本，`build/research/2dtile/drv.cpp` 的逐字副本 + 一行 fprintf）把 driver
   **实际下发**的 `q0/q1` 打出来，与 (2) 的算术表互相印证；顺带报**每核命中数**（"核真的干活了"）；
   —— 注意：模拟器的分段就是 `q0 = m*bid/bn`（与 host/内核快路同式），所以它逐字覆盖本包唯一改动的项。
5. 「能否变红」：把 `kBodyUsPerQuery` 换成 `0.86f` 的**副本**（交付包不动），`B` 必须回到 20 附近。

## 用法
    python -X utf8 -B build/cb01/bdbody/bd.py            # 全部
    python -X utf8 -B build/cb01/bdbody/bd.py --quick    # 跳过 bn=1 的复跑
退出码 0 = 报告生成成功（这是读数报告，不判 PASS/FAIL）。
"""
import importlib.util
import io
import math
import os
import re
import shutil
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1420-bdbody'
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_run')
QUICK = '--quick' in sys.argv

# 判题机 AIV 核数（AGENTS.md §0.4：ms 三格 blockDim=40 ⇒ num_cores_aiv=40）。
# 本机模拟器没有拓扑，故「min(核数, m)」这一层用常数复现。
JUDGE_AIV = 40

os.makedirs(OUTD, exist_ok=True)
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PFX = 'BDBODY'
# 必须是 host 里原封不动的那一行；阈值一旦被改，本脚本必须失败而不是静默复用旧口径。
WIDE_LINE = 'const bool wide_axis = (n >= 8192) || ((m > 0) && (m * k >= 65536));'

DRV_OLD = ('        a.q0 = c.M * bid / bn;\n'
           '        a.q1 = c.M * (bid + 1) / bn;\n'
           '        if (a.q0 >= a.q1) { continue; }\n')
DRV_NEW = (
    '        a.q0 = c.M * bid / bn;\n'
    '        a.q1 = c.M * (bid + 1) / bn;\n'
    '        if (a.q0 >= a.q1) {\n'
    '            std::fprintf(stderr, "BDBODY bid=%ld bn=%ld m=%ld q0=%ld q1=%ld nq=0 ok=0 h0=0 h1=0\\n",\n'
    '                         (long)bid, (long)bn, (long)c.M, (long)a.q0, (long)a.q1);\n'
    '            continue;\n'
    '        }\n')
DRV_CALL = '        RadiusRunRange<DD, FP16>(a);\n'
DRV_CALL_NEW = DRV_CALL + (
    '        {\n'
    '            int64_t h0 = 0, h1 = 0;\n'
    '            for (int64_t q = a.q0; q < a.q1; ++q) {\n'
    '                if (big[(size_t)(PAD + q * c.K)] != -1) { ++h0; }\n'
    '                if (big[(size_t)(PAD + E + q * c.K)] != -1) { ++h1; }\n'
    '            }\n'
    '            std::fprintf(stderr, "BDBODY bid=%ld bn=%ld m=%ld q0=%ld q1=%ld nq=%ld ok=1 h0=%ld h1=%ld\\n",\n'
    '                         (long)bid, (long)bn, (long)c.M, (long)a.q0, (long)a.q1,\n'
    '                         (long)(a.q1 - a.q0), (long)h0, (long)h1);\n'
    '        }\n')


# ---------------------------------------------------------------- host 常量
def parse_host(path):
    t = io.open(path, encoding='utf-8').read()
    if WIDE_LINE not in t:
        raise SystemExit('host 里找不到 wide_axis 原句，拒绝出报告（口径已变）')
    def f(name):
        m = re.search(r'static constexpr float\s+%s\s*=\s*([0-9.]+)f\s*;' % name, t)
        if not m:
            raise SystemExit('host 里找不到常量 %s' % name)
        return float(m.group(1))
    def i(name):
        m = re.search(r'static constexpr int32_t\s+%s\s*=\s*([0-9]+)\s*;' % name, t)
        if not m:
            raise SystemExit('host 里找不到常量 %s' % name)
        return int(m.group(1))
    return {'body': f('kBodyUsPerQuery'), 'tax': f('kBlockTaxUsPerBlock'),
            'capmax': i('kCapMax'), 'text': t}


def bstar(m, body, tax):
    return math.sqrt(m * body / tax) if m > 0 else 0.0


def cap_of(m, body, tax, capmax):
    """host `RadiusBestBlockDim` 的逐字复现（m<=0 ⇒ capmax）。"""
    if m <= 0:
        return capmax
    b = int(math.ceil(bstar(m, body, tax)))
    return max(1, min(capmax, b))


def blockdim_of(n, m, k, body, tax, capmax):
    """host L112-152 的逐字复现：先 min(核数, m)，再按 wide_axis 取 cap，最后 min。"""
    bd = JUDGE_AIV
    if 0 < m < bd:
        bd = m
    wide = (n >= 8192) or (m > 0 and m * k >= 65536)
    cap = bd if wide else cap_of(m, body, tax, capmax)
    if cap < bd:
        bd = cap
    if bd < 1:
        bd = 1
    return bd, wide, cap


def t_model(B, m, prep, body, tax):
    """t = t0(B) + prep + ceil(m/B)·body，t0(B) = 3.466 + tax·B。"""
    return 3.466 + tax * B + prep + int(math.ceil(m / float(B))) * body


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))


def partition(m, bn):
    return [(m * b // bn, m * (b + 1) // bn) for b in range(bn)]


# ---------------------------------------------------------------- 编译
def make_drv():
    src = io.open(os.path.join(ROOT, 'build', 'research', '2dtile', 'drv.cpp'),
                  encoding='utf-8').read()
    if src.count(DRV_OLD) != 1 or src.count(DRV_CALL) != 1:
        raise SystemExit('driver 锚点命中数不对（%d / %d），拒绝出报告'
                         % (src.count(DRV_OLD), src.count(DRV_CALL)))
    out = src.replace(DRV_OLD, DRV_NEW).replace(DRV_CALL, DRV_CALL_NEW)
    p = os.path.join(OUTD, 'drv_probe.cpp')
    io.open(p, 'w', encoding='utf-8', newline='\n').write(out)
    return p


def compose(tag, drv_path):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    drv = io.open(drv_path, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)   # 内核 CORE 段原样，一个字节不动
    parts = ['// 自动生成，勿手改（build/cb01/bdbody/bd.py）  %s  %s' % (PKG, tag),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim, 'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


# ---------------------------------------------------------------- 用例
# (名字, n, m, D, k, dtype, bx, by) —— 判题 c1/c2/c7/c8 的形状（AGENTS.md §0.3）
SHAPES = [
    ('c1', 448, 75, 3, 32, 'f32', 1, 1),
    ('c2', 448, 20, 2, 32, 'f32', 3, 2),
    ('c7', 448, 75, 3, 32, 'f16', 1, 1),
    ('c8', 448, 20, 2, 32, 'f16', 1, 2),
]
RS = [0.0, 0.1, 0.126, 2.0]
IGNS = [0, 1]


def run_case(exe, nm, n, m, d, k, r, dt, ign, bx, by, half, bn):
    seed = ((zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7) & 0xFFFF
    _nm, c = ab.case_of(nm, n, m, d, k, r, ign=bool(ign), dtype=dt, seed=seed,
                        same=False, half=half, bx=bx, by=by)
    out = os.path.join(OUTD, 'out.%s.%s.bn%d.txt' % (PKG, nm, bn))
    raw, err = ab.run(exe, c, out, bn)
    return raw, err


def parse_probe(err):
    rows = []
    for ln in (err or '').split('\n'):
        ln = ln.strip()
        if not ln.startswith(PFX):
            continue
        kv = {}
        for it in ln[len(PFX):].split():
            if '=' in it:
                kk, vv = it.split('=', 1)
                try:
                    kv[kk] = int(vv)
                except ValueError:
                    pass
        if 'bid' in kv:
            rows.append(kv)
    rows.sort(key=lambda d: d['bid'])
    return rows


def cpp_crosscheck(H):
    """把 host 的常量段 + `RadiusBestBlockDim` 函数**原文**抽出来（不是手抄），单独编译，
    对其输出与 Python 复现逐值比对。这是"Python 复现没走样"的唯一硬证据。"""
    txt = H['text']
    i0 = txt.index('static constexpr float kBlockTaxUsPerBlock')
    i1 = txt.index('static int32_t RadiusBestBlockDim')
    j0 = txt.index('{', txt.index('int32_t RadiusBestBlockDim(int64_t m)'))
    depth = 0
    j1 = -1
    for i in range(j0, len(txt)):
        if txt[i] == '{':
            depth += 1
        elif txt[i] == '}':
            depth -= 1
            if depth == 0:
                j1 = i + 1
                break
    if j1 < 0:
        raise SystemExit('抽不到 RadiusBestBlockDim 函数体')
    consts, fn = txt[i0:i1], txt[i1:j1]
    MS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 13, 20, 33, 40, 41, 74, 75, 100,
          512, 1000, 5100, 6144, 20000, 65535, 65536, 1000000]
    results = {}
    cpat = re.compile(r'(kBodyUsPerQuery = )[0-9.]+f;')
    for tag, body in (('def', H['body']), ('860', 0.86)):
        src_consts = consts
        if abs(body - H['body']) > 1e-9:
            # 只替换**生成的 C++ 源文本**里的常数（交付包一个字不动）
            if len(cpat.findall(src_consts)) != 1:
                raise SystemExit('C++ 交叉验证里常数替换命中 %d 次'
                                 % len(cpat.findall(src_consts)))
            src_consts = cpat.sub(r'\g<1>%sf;' % ('%g' % body), src_consts)
        src = ('#include <cmath>\n#include <cstdint>\n#include <cstdio>\n'
               + src_consts + fn + '''
int main() {
    const int64_t ms[] = {%s};
    for (int i = 0; i < (int)(sizeof(ms) / sizeof(ms[0])); ++i) {
        std::printf("%%lld %%d\\n", (long long)ms[i], (int)RadiusBestBlockDim(ms[i]));
    }
    return 0;
}
''' % ', '.join('%dLL' % m for m in MS))
        p = os.path.join(OUTD, '_cx_%s.cpp' % tag)
        io.open(p, 'w', encoding='utf-8', newline='\n').write(src)
        exe = os.path.join(OUTD, '_cx_%s.exe' % tag)
        r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, p],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode != 0:
            sys.stderr.write((r.stdout or '') + (r.stderr or ''))
            raise SystemExit('C++ 交叉验证编译失败: %s' % tag)
        out = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8').stdout
        got = {}
        for ln in out.strip().split('\n'):
            a, b = ln.split()
            got[int(a)] = int(b)
        results[tag] = got
    bad, n = [], 0
    for tag, body in (('def', H['body']), ('860', 0.86)):
        for m in MS:
            n += 1
            py = cap_of(m, body, H['tax'], H['capmax'])
            cc = results[tag][m]
            if py != cc:
                bad.append('body=%.3f m=%d: Python %d vs C++ %d' % (body, m, py, cc))
    return (not bad), bad, n


def main():
    H = parse_host(HOST)
    print('== %s 插桩读数 · host 常量 body=%.3f tax=%.4f capmax=%d =='
          % (PKG, H['body'], H['tax'], H['capmax']))
    print('   host = ops/radius/%s/op_host/radius.cpp ；JUDGE_AIV=%d（本机无拓扑，用常数复现）'
          % (PKG, JUDGE_AIV))
    print('')

    # ---- ① 逐格 B ----
    print('-- ① 逐格实算（m 为 host 真实入参；safe_m = m，因为 host 没有对 m 的低位裁剪）--')
    print('   %-4s %5s %6s %9s %5s %6s %7s | %-9s %s'
          % ('格', 'm', 'n', 'B*', 'ceil', 'cap', 'B_eff', 'wide_axis', 'B_old(20 钳后)'))
    cells = {}
    for (nm, n, m, d, k, dt, bx, by) in SHAPES:
        bd, wide, cap = blockdim_of(n, m, k, H['body'], H['tax'], H['capmax'])
        bd_old, _w, _c = blockdim_of(n, m, k, 1.0e9, H['tax'], H['capmax'])  # body 极大 ⇒ 必钳 20
        cells[nm] = (n, m, d, k, dt, bx, by, bd, bd_old, wide)
        print('   %-4s %5d %6d %9.4f %5d %6d %7d | %-9s %d'
              % (nm, m, n, bstar(m, H['body'], H['tax']),
                 int(math.ceil(bstar(m, H['body'], H['tax']))), cap, bd,
                 'TRUE' if wide else 'false', bd_old))
    print('   （body=%.3f：c1/c7 ceil(%.4f)=%d；c2/c8 ceil(%.4f)=%d ⇒ 新 B 分别 %d / %d；旧值一律 20）'
          % (H['body'], bstar(75, H['body'], H['tax']), cap_of(75, H['body'], H['tax'], H['capmax']),
             bstar(20, H['body'], H['tax']), cap_of(20, H['body'], H['tax'], H['capmax']),
             cap_of(75, H['body'], H['tax'], H['capmax']), cap_of(20, H['body'], H['tax'], H['capmax'])))
    print('')

    # ---- ② 边界 ----
    print('-- ② 边界：clamp 必须挡住 m 很小 / body 很小 / m 极大 --')
    print('   %-6s %11s %5s %6s | %-6s %11s %5s %6s'
          % ('m', 'B*(b=%.3f)' % H['body'], 'cap', 'B_eff', 'm', 'B*(b=.86)', 'cap', 'B_eff'))
    for m in (0, 1, 2, 3, 4, 5, 7, 20, 40, 41, 75, 100, 5000):
        c1 = cap_of(m, H['body'], H['tax'], H['capmax'])
        c2 = cap_of(m, 0.86, H['tax'], H['capmax'])
        mm = m if m > 0 else JUDGE_AIV
        e1 = max(1, min(min(JUDGE_AIV, mm), c1))
        e2 = max(1, min(min(JUDGE_AIV, mm), c2))
        print('   %-6d %11.4f %5d %6d | %-6d %11.4f %5d %6d'
              % (m, bstar(m, H['body'], H['tax']), c1, e1, m, bstar(m, 0.86, H['tax']), c2, e2))
    print('   （B_eff = min(核数, m, cap) 后再 max(1,·)：这就是真正下发的 blockDim）')
    print('')

    # ---- ③ 每核 (qs0, qs1) 全表 + Σnq == m ----
    print('-- ③ 每核 (qs0, qs1) 全表 / Σnq == m / ok 计数（新 B vs 旧 B=20）--')
    for nm in ('c1', 'c2', 'c7', 'c8'):
        n, m, d, k, dt, bx, by, bd, bd_old, wide = cells[nm]
        for tag, B in (('新', bd), ('旧', bd_old)):
            tab = partition(m, B)
            tot = sum(q1 - q0 for q0, q1 in tab)
            contig = all(tab[i][1] == tab[i + 1][0] for i in range(len(tab) - 1))
            ok1 = sum(1 for q0, q1 in tab if q1 > q0)
            print('   %s %s B=%-2d  Σnq=%d/%d %s  ok=%d/%d %s'
                  % (nm, tag, B, tot, m, 'OK' if tot == m else '**丢/重**',
                     ok1, B, '连续' if contig else '**断裂**'))
            print('        ' + '  '.join('#%d[%d,%d)' % (b, a, c) for b, (a, c) in enumerate(tab)))
            cnt = [q1 - q0 for q0, q1 in tab]
            print('        条数序列 %s ⇒ 最长核 %d 条（= ⌈m/B⌉ = %d）、最短 %d 条、平均 %.2f'
                  % (','.join(str(x) for x in cnt), max(cnt),
                     int(math.ceil(m / float(B))) if B else 0, min(cnt), m / float(B)))
    print('')

    # ---- ④ 跨 bn 逐字节 + 探针 ----
    print('-- ④ 同一内核跑不同 bn：输出逐字节 + 探针（driver 实发的 q0/q1 与逐核命中）--')
    drv_p = make_drv()
    exe = compose('g', os.path.join(ROOT, 'build', 'research', '2dtile', 'drv.cpp'))
    exeP = compose('p', drv_p)
    bad = []
    cells_seen = 0
    tot_probe_rows = 0
    for (nm, n, m, d, k, dt, bx, by) in SHAPES:
        bd = cells[nm][7]
        bds = [bd, 20] + ([] if QUICK else [1])
        for r in RS:
            for ign in IGNS:
                for half, htag in ((400, 'sparse'), (4, 'dense')):
                    if half == 4 and r != 2.0:
                        continue
                    cn = '%s-%s-r%s-ign%d' % (nm, htag, r, ign)
                    blobs = {}
                    for B in bds:
                        raw, err = run_case(exe, cn, n, m, d, k, r, dt, ign, bx, by, half, B)
                        if raw is None:
                            bad.append('%s.bn%d 运行失败 %s' % (cn, B, (err or '')[:60]))
                            blobs[B] = None
                            continue
                        blobs[B] = raw
                    same = all(v is not None for v in blobs.values()) and \
                        len(set(blobs.values())) == 1
                    if not same:
                        bad.append('%s 跨 bn 输出不一致' % cn)
                    # 探针（只在新 B 与 20 两档）
                    got = {}
                    line = '   %-24s bn∈{%s} 输出%s' % (
                        cn, ','.join(str(x) for x in bds), '逐字节相同' if same else '**不同**')
                    for B in (bd, 20):
                        raw, err = run_case(exeP, cn, n, m, d, k, r, dt, ign, bx, by, half, B)
                        rows = parse_probe(err)
                        got[B] = rows
                        tot_probe_rows += len(rows)
                        exp = partition(m, B)
                        if len(rows) != B:
                            bad.append('%s.bn%d 探针回 %d 行（应 %d）' % (cn, B, len(rows), B))
                            continue
                        mism = []
                        for kv in rows:
                            b = kv['bid']
                            q0, q1 = exp[b]
                            if (kv['q0'], kv['q1']) != (q0, q1):
                                mism.append('#%d 探针[%d,%d) vs 算术[%d,%d)'
                                            % (b, kv['q0'], kv['q1'], q0, q1))
                        if mism:
                            bad.append('%s.bn%d 探针≠算术：%s' % (cn, B, '; '.join(mism[:3])))
                        else:
                            cells_seen += 1
                    g = got.get(bd, [])
                    if g:
                        okn = sum(1 for kv in g if kv['ok'])
                        h0 = sum(kv['h0'] for kv in g)
                        h1 = sum(kv['h1'] for kv in g)
                        line += ' | 探针 bn=%d: ok=%d/%d, Σhits=(%d,%d)' % (bd, okn, bd, h0, h1)
                    print(line)
    print('')

    # ---- ⑤ bn > m 的退化边界（有核拿到空区间）----
    print('-- ⑤ bn > m：空核必须被跳过且输出不变 --')
    n, m, d, k, dt, bx, by = cells['c2'][:7]
    base, _e = run_case(exe, 'c2-over', n, m, d, k, 0.126, dt, 0, bx, by, 400, cells['c2'][7])
    for B in (m + 1, m + 5, 40):
        raw, err = run_case(exe, 'c2-over', n, m, d, k, 0.126, dt, 0, bx, by, 400, B)
        rows = parse_probe(err) if False else []
        eq = (raw == base)
        print('   c2 m=%d bn=%-2d 输出%s' % (m, B, '相同' if eq else '**不同**'))
        if not eq:
            bad.append('c2 bn=%d 与基线不同' % B)
    print('')

    # ---- ⑥ 判题预测（[UNVERIFIED]）----
    print('-- ⑥ t/分预测（[UNVERIFIED]，本机无 NPU）--')
    TB = {'c1': 5.130, 'c2': 4.527, 'c7': 5.197, 'c8': 4.660}
    PREPS = [0.583, 1.381, 1.447]
    BODIES = [(H['body'], '%.3f = 默认（L≈3 落地后的目标）' % H['body']),
              (0.615, '0.615 = 今天 L=1 的实测（14 op + 写路 60 + 标量 165 = 1109 cycle）'),
              (0.481, '0.481 = 吃掉写路与标量后的乐观档')]
    for body, body_tag in BODIES:
        print('   body=%s' % body_tag)
        print('     %-4s %-6s %5s %5s %7s %7s %7s'
              % ('格', 'prep', 'B新', 'B旧', 't新', 't旧', 'Δ分'))
        for nm in ('c1', 'c2', 'c7', 'c8'):
            n, m, d, k, dt, bx, by = cells[nm][:7]
            Bn = blockdim_of(n, m, k, body, H['tax'], H['capmax'])[0]
            Bo = blockdim_of(n, m, k, 1.0e9, H['tax'], H['capmax'])[0]
            for p in PREPS:
                tn = t_model(Bn, m, p, body, H['tax'])
                to = t_model(Bo, m, p, body, H['tax'])
                print('     %-4s %-6.3f %5d %5d %7.3f %7.3f %+7.2f'
                      % (nm, p, Bn, Bo, tn, to, score(tn, TB[nm]) - score(to, TB[nm])))
    print('     （tbest 取 AGENTS.md §0.1 的 11-25 21:0x 快照 5.130/4.527/5.197/4.660；'
          '本机未当场复读 ⇒ 只看符号与量级）')
    print('')

    # ---- ⑪ (body, L) 二维：并发宽度 L 决定机身，机身决定 B，B 又决定 L ----
    print('-- ⑪ B*(body, L) 与不动点：每核 L 条并发 ⇒ body(L) = (max(98, 884/L) + 225)/1803 µs --')
    print('   （884 = 1109 − 60 − 165 的依赖段；98 = lchain 的单条串行下界；225 = 写路 + 标量）')
    print('     L     body(µs)   c1 B*  c1 收敛  c2 B*  c2 收敛 | c1 Δµs(L)  c2 Δµs(L)')
    GHZ = 1.803
    for L in (1, 2, 3, 4, 5, 6, 8):
        bl = (max(98.0, 884.0 / L) + 225.0) / (GHZ * 1000.0)
        row = []
        for mm in (75, 20):
            # 不动点：B → L' = ceil(m/B) → body(L') → B* ...
            B = cap_of(mm, bl, H['tax'], H['capmax'])
            for _ in range(40):
                L2 = int(math.ceil(mm / float(B)))
                b2 = (max(98.0, 884.0 / L2) + 225.0) / (GHZ * 1000.0)
                B2 = cap_of(mm, b2, H['tax'], H['capmax'])
                if B2 == B:
                    break
                B = B2
            Lf = int(math.ceil(mm / float(B)))
            row.append((bstar(mm, bl, H['tax']), B, Lf))
        d1 = t_model(row[0][1], 75, 0.583, (max(98.0, 884.0 / row[0][2]) + 225.0) / (GHZ * 1000.0),
                     H['tax']) - t_model(20, 75, 0.583, 0.615, H['tax'])
        d2 = t_model(row[1][1], 20, 0.583, (max(98.0, 884.0 / row[1][2]) + 225.0) / (GHZ * 1000.0),
                     H['tax']) - t_model(20, 20, 0.583, 0.615, H['tax'])
        print('     %-4d %8.3f   %6.2f  B=%-2d L=%-2d  %6.2f  B=%-2d L=%-2f | %+9.3f %+9.3f'
              % (L, bl, row[0][0], row[0][1], row[0][2],
                 row[1][0], row[1][1], row[1][2], d1, d2))
    print('   ⇒ 「B 收敛」= 解 B = cap(sqrt(m·body(⌈m/B⌉)/tax)) 的不动点（B 与每核并发数互为因果）')
    print('   ⇒ 右两列是「相对今天 B=20 / body=0.615」的 µs 差（负 = 赢）；L 越大机身越便宜')
    print('')

    # ---- ⑥ 之后：旧的 body 扫描（保留，用来看符号在哪里翻）----

    # ---- ⑦ wide_axis 形状（ms 三格 / cells 臂）：blockDim 必须一位不差 ----
    print('-- ⑦ wide_axis 形状：cap = block_dim ⇒ blockDim 与基线逐位相同（nOwn=nc/blockDim 也不变）--')
    CSC = [('c4like', 20000, 6000, 2, 64), ('c4dense', 20000, 6000, 2, 64),
           ('c4k8', 16384, 6144, 2, 8), ('c4k128', 24576, 6144, 2, 128),
           ('c4d3', 20000, 6000, 3, 32), ('c5f16', 61440, 5100, 3, 64),
           ('c5f16d2', 61440, 5100, 2, 32), ('cign', 20000, 20000, 2, 16)]
    allsame = True
    for (nm, n, m, d, k) in CSC:
        bd, wide, cap = blockdim_of(n, m, k, H['body'], H['tax'], H['capmax'])
        bd0, wide0, _ = blockdim_of(n, m, k, 1.0e9, H['tax'], H['capmax'])
        same = (bd == bd0 and wide)
        allsame &= same
        nc = 40 if n > 32768 else 80
        print('   %-9s n=%-6d m=%-5d k=%-3d wide=%-5s blockDim %d→%d %s  nc=%d nOwn(bn=%d)=%s'
              % (nm, n, m, k, wide, bd0, bd, '相同' if same else '**变了**', nc, bd,
                 '%.1f' % (nc / float(bd))))
    print('   ⇒ %s' % ('8/8 形状的 blockDim 一位不差；本包不碰 cells 臂' if allsame else '**有形状被改了**'))
    print('')

    # ---- ⑧ 能否变红 ----
    print('-- ⑧ 「能否变红 / 能否复现已知答案」：副本里换 kBodyUsPerQuery（交付包不动）--')
    red = os.path.join(HERE, '_red')
    if os.path.isdir(red):
        shutil.rmtree(red)
    shutil.copytree(os.path.join(ROOT, 'ops', 'radius', PKG), os.path.join(red, PKG))
    base_src = io.open(os.path.join(red, PKG, 'op_host', 'radius.cpp'), encoding='utf-8').read()
    pat = re.compile(r'static constexpr float kBodyUsPerQuery = [0-9.]+f;')
    if len(pat.findall(base_src)) != 1:
        raise SystemExit('副本替换锚点命中 %d 次（应为 1）' % len(pat.findall(base_src)))
    rp = os.path.join(red, PKG, 'op_host', 'radius.cpp')
    for body_r, want in ((0.86, '红控：B 应被推回 20 附近并变差'),
                         (0.615, '已知答案：c1/c7 的 B 必须正好回到 20')):
        io.open(rp, 'w', encoding='utf-8', newline='\n').write(
            pat.sub('static constexpr float kBodyUsPerQuery = %sf;' % ('%g' % body_r), base_src))
        HR = parse_host(rp)
        print('   副本 body=%.3f（%s）' % (HR['body'], want))
        for nm in ('c1', 'c2', 'c7', 'c8'):
            n, m, d, k, dt, bx, by, b_new, b_old, wide = cells[nm]
            b_r = blockdim_of(n, m, k, HR['body'], HR['tax'], HR['capmax'])[0]
            t_r = t_model(b_r, m, 0.583, HR['body'], HR['tax'])
            t_d = t_model(b_new, m, 0.583, H['body'], H['tax'])
            t_o = t_model(b_old, m, 0.583, HR['body'], HR['tax'])
            verdict = ('**没变差（与旧 B=20 持平）**' if abs(t_r - t_o) < 1e-9
                       else ('预测变差' if t_r > t_o else '预测变好'))
            print('     %s: 交付 B=%d / 副本 B=%d（旧 B=%d）；t=%.3f vs 旧 %.3f ⇒ %s'
                  % (nm, b_new, b_r, b_old, t_r, t_o, verdict))
            if abs(body_r - 0.615) < 1e-9 and nm in ('c1', 'c7') and b_r != H['capmax']:
                bad.append('body=0.615 时 %s 的 B=%d ≠ 20（已知答案必须是 20）' % (nm, b_r))
        print('     交付态（body=%.3f）同格 B=%d → 副本 t=%.3f vs 交付 t=%.3f'
              % (H['body'], b_new, t_r, t_d))
    p = subprocess.run([sys.executable, '-B',
                        os.path.join(ROOT, 'build', 'hostwin', 'host_syntax_check.py'),
                        os.path.join(red, PKG)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('   副本 host 语法门：%s' % ('PASS' if 'HOST SYNTAX PASS' in (p.stdout or '') else 'FAIL'))
    print('')

    # ---- ⑨ C++ 交叉验证：把 host 里的函数原文抽出来单独编译 ----
    print('-- ⑨ C++ 交叉验证：host 函数原文（不是手抄）在 g++ 里跑一遍，与 Python 逐值比对 --')
    cx_ok, cx_bad, cx_n = cpp_crosscheck(H)
    print('   %d 个 (body, m) 组合：%s' % (cx_n, 'Python == C++ 全部一致' if cx_ok else '**不一致**'))
    for b in cx_bad[:6]:
        print('     - %s' % b)
    if not cx_ok:
        bad.extend(cx_bad)
    print('')

    # ---- ⑩ body 扫描：符号在哪里翻 ----
    print('-- ⑩ body 扫描：解析式的 B 与「站着不动(B=20)」逐格比 µs（负 = 赢）--')
    BODIES = [0.061, 0.10, 0.15, 0.20, 0.25, 0.30, 0.39, 0.433, 0.50, 0.60, 0.86]
    print('    body     c1 B/Δµs        c2 B/Δµs        c7 B/Δµs        c8 B/Δµs')
    sweep = []
    for bd_ in BODIES:
        cells = []
        for nm, mm, tb in (('c1', 75, 5.130), ('c2', 20, 4.527),
                           ('c7', 75, 5.197), ('c8', 20, 4.660)):
            bb = cap_of(mm, bd_, H['tax'], H['capmax'])
            tn = t_model(bb, mm, 0.583, bd_, H['tax'])
            to = t_model(H['capmax'], mm, 0.583, bd_, H['tax'])
            d = tn - to
            flag = ('=' if bb == H['capmax'] else ('!' if d > 1e-9 else ' '))
            cells.append((nm, bb, d, flag))
            sweep.append((bd_, nm, mm, bb, tn, to, d))
        print('   %.3f' % bd_ + ''.join(
            '   %2d %s%+6.3f' % (c[1], c[3], c[2]) for c in cells))
    worse = [(b, n, d) for (b, n, m_, bb, tn, to, d) in sweep if d > 1e-9]
    noop = [(b, n) for (b, n, m_, bb, tn, to, d) in sweep if bb == H['capmax']]
    print('   ⇒ Δµs > 0（比 B=20 更慢）的组合 %d 个：%s' % (
        len(worse), '；'.join('body=%.3f %s %+.3f' % w for w in worse) or '无'))
    print('   ⇒ B 恰好退回 20（与旧值逐位相同、零风险零收益）的组合 %d 个：%s' % (
        len(noop), '、'.join('%s@%.3f' % (n, b) for b, n in noop) or '无'))
    print('   （prep=0.583 已从两边同时减掉，故 Δµs 与 prep 无关；! = 比旧 B=20 更慢，= = B 退回 20）')
    print('')

    print('== 汇总 ==')
    print('   跨 bn 逐字节：%s' % ('全部相同' if not [b for b in bad if '不一致' in b or '不同' in b]
                                else '**有不同**'))
    print('   探针 = 算术 的 (用例 × bn) 次：%d ；探针行总数：%d' % (cells_seen, tot_probe_rows))
    if bad:
        print('   **问题**：')
        for b in bad[:12]:
            print('     - %s' % b)
        return 1
    return 0


sys.exit(main())
