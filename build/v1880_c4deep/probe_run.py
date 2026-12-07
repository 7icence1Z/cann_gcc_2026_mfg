# -*- coding: utf-8 -*-
r"""v1880-c4deep 插桩计量（判题拓扑 bn=40，hostsim —— **只计量、不给性能**）。

判据来源：AGENTS §9-⑳「`bn=40` 通过 ≠ 机制被执行」⇒ 必须报**执行计数**。
本脚本回答（对应交付报告第 3/4 条）：
  ① 每核 `ok=0/1` 计数（cells 臂进没进；`worth=` 区分"价差判据否掉"与"闸门否掉"）
  ② `Σnq == m` 校验（无溢出重扫时严格成立）
  ③ c4/c5 代理形状下 `RadiusCellExact` 的**实际调用次数** + `used`/`al`/`nq` 分布
  ④ 机制二前半前后**每查询 `GetValue` 次数**（同一份探针，`-DC4_BATCHVS=0/1` 两次编译）
  ⑤ 机制三的 UB 前提：c5 的 `al` 真的到 4032 且 `capacity=4096` 放得下

探针注入（只在 `build/v1880_c4deep/_probe_kernel.cpp`，**交付内核 0 处 fprintf**）：
  OK    worth=W ok=K                 —— 每核一行：进臂门的结果
  QC    m n k qs0 qs1 nc cap slab    —— 每核一行（进臂后）
  CELL  cell nc epoch size           —— 每（核, 网格）一行
  EX    first nq used al last        —— 每次 RadiusCellExact 入口
  EXEND vs=V                        —— 每次 RadiusCellExact 出口：本格内层 `GetValue` 次数
  GR    st len al used               —— 每次点扫描 slab

用法: python -X utf8 -B build\v1880_c4deep\probe_run.py
输出: build/v1880_c4deep/probe_<case>.txt
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1880-c4deep'
BN = 40
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v1880_c4deep')
PROBE = os.path.join(OUTD, '_probe_kernel.cpp')
assert os.path.isfile(KERNEL), KERNEL
os.makedirs(OUTD, exist_ok=True)

# name                n      m      d  k    r    dtype half   说明
CASES = [
    ('c4proxy-d3', 20000, 24000, 3, 64, 6.0, 'f32', 40),   # 判题 c4 密度代理（h≈37）
    ('c4proxy-d2', 20000, 24000, 2, 64, 6.0, 'f32', 40),   # 同上，D=2 分支
    ('c5proxy-d3', 61440,  5100, 3, 64, 6.0, 'f16', 60),   # 判题 c5 密度代理（al 顶到 4032）
    ('c3like-d2',  20000,  1792, 2, 64, 6.0, 'f32', 40),   # 预期 worth=0（c3 不进 cells 臂）
]

REPL = [
    # (旧, 新, 说明) —— 每条都必须唯一命中
    ('    const int al = (used+63)&~63;\n',
     '    const int al = (used+63)&~63;\n'
     '    fprintf(stderr, "EX first=%d nq=%d used=%d al=%d last=%d\\n", first, nq, used, al, (int)isLast);\n'
     '    long long c4vs = 0;\n', 'EX+计数器'),
    ('        if (used && st+len==a.n) {\n',
     '        fprintf(stderr, "GR st=%d len=%d al=%d used=%d\\n", st, len, al, used);\n'
     '        if (used && st+len==a.n) {\n', 'GR'),
    ('    RadiusCellUB u;\n',
     '    RadiusCellUB u;\n'
     '    fprintf(stderr, "QC m=%lld n=%lld k=%lld qs0=%lld qs1=%lld nc=%d cap=%d slab=%d\\n",\n'
     '            (long long)a.m, (long long)a.n, (long long)a.k, (long long)qs0, (long long)qs1,\n'
     '            nc, u.capacity, u.slab);\n', 'QC'),
    ('            int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);\n',
     '            int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);\n'
     '            fprintf(stderr, "CELL cell=%d nc=%d epoch=%lld size=%d\\n", cell, nc,\n'
     '                    (long long)epoch, size);\n', 'CELL'),
    ('        if (a.bx == 1 && a.by == 1 && armWorth &&\n'
     '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n',
     '        bool c4ok = (a.bx == 1 && a.by == 1 && armWorth);\n'
     '        if (c4ok) { c4ok = RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1); }\n'
     '        fprintf(stderr, "OK worth=%d ok=%d\\n", (int)armWorth, (int)c4ok);\n'
     '        if (c4ok) { return; }\n', 'OK'),
    # --- GetValue 计数器（机制二的两个支各埋一份）---
    ('            cnts[qq] = u.counts.GetValue((uint32_t)q);\n',
     '            cnts[qq] = u.counts.GetValue((uint32_t)q); ++c4vs;\n', 'vs-h-dr'),
    ('            iarr[qq] = epoch + u.rows.GetValue((uint32_t)(first + q));\n',
     '            iarr[qq] = epoch + u.rows.GetValue((uint32_t)(first + q)); ++c4vs;\n', 'vs-h-i'),
    ('            for (int d = 0; d < DD; ++d) { ysarr[qq][d] = u.ys.GetValue((uint32_t)(d * 512 + q)); }\n',
     '            for (int d = 0; d < DD; ++d) { ysarr[qq][d] = u.ys.GetValue((uint32_t)(d*512+q)); ++c4vs; }\n',
     'vs-h-ys'),
    ('            int count = u.counts.GetValue(q);\n',
     '            int count = u.counts.GetValue(q); ++c4vs;\n', 'vs-nb-dr'),
    ('            int64_t i = epoch + u.rows.GetValue(first+q);\n',
     '            int64_t i = epoch + u.rows.GetValue(first+q); ++c4vs;\n', 'vs-nb-i'),
    ('            const float y0 = u.ys.GetValue(q);\n',
     '            const float y0 = (++c4vs, u.ys.GetValue(q));\n', 'vs-nb-y0'),
    ('            const float y1 = (DD > 1) ? u.ys.GetValue(512 + q) : 0.0f;\n',
     '            const float y1 = (DD > 1) ? (++c4vs, u.ys.GetValue(512 + q)) : 0.0f;\n', 'vs-nb-y1'),
    ('            const float y2 = (DD > 2) ? u.ys.GetValue(1024 + q) : 0.0f;\n',
     '            const float y2 = (DD > 2) ? (++c4vs, u.ys.GetValue(1024 + q)) : 0.0f;\n', 'vs-nb-y2'),
    ('    return pending;\n}\n\ntemplate<int DD, bool FP16>\n__aicore__ inline void RadiusCellGroup',
     '    fprintf(stderr, "EXEND vs=%lld\\n", c4vs);\n'
     '    return pending;\n}\n\ntemplate<int DD, bool FP16>\n__aicore__ inline void RadiusCellGroup',
     'EXEND'),
]


def build_probe():
    with io.open(KERNEL, encoding='utf-8') as f:
        s = f.read()
    for old, new, tag in REPL:
        n = s.count(old)
        if n != 1:
            raise SystemExit('探针锚点命中 %d 次（应为 1）: %s' % (n, tag))
        s = s.replace(old, new, 1)
    with io.open(PROBE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    return PROBE


def compose(tag, defs):
    spec = importlib.util.spec_from_file_location('ab2dt', AB)
    ab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ab)
    ab.CASE = os.path.join(OUTD, '_probe_case_%d.txt' % os.getpid())
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(PROBE)
    parts = [
        '// 自动生成，勿手改（build/v1880_c4deep/probe_run.py）  %s bn=%d defs=%s' % (PKG, BN, defs),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, 'using namespace AscendC;', defs, '#define RADIUS_HAVE_VEC 1', core, drv,
    ]
    tu = os.path.join(OUTD, '_probe_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_probe_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('探针编译失败: %s' % tag)
    print('  探针编译 OK: %s' % exe)
    return ab, exe


def pct(v, q):
    if not v:
        return 0
    s = sorted(v)
    i = int(round((len(s) - 1) * q))
    return s[max(0, min(len(s) - 1, i))]


def kv(line, tag):
    d = {}
    for it in line[len(tag):].split():
        k, _, v = it.partition('=')
        d[k] = v
    return d


def run(ab, exe, name, n, m, d, k, r, dt, half):
    _nm, c = ab.case_of(name, n, m, d, k, r, dtype=dt, seed=7, half=half)
    out_f = os.path.join(OUTD, 'probe_%s.out' % name)
    return ab.run(exe, c, out_f, BN)


def analyse(name, m, err, label):
    lines = err.split('\n')
    ok = [kv(l, 'OK ') for l in lines if l.startswith('OK ')]
    qc = [kv(l, 'QC ') for l in lines if l.startswith('QC ')]
    cell = [kv(l, 'CELL ') for l in lines if l.startswith('CELL ')]
    ex = [kv(l, 'EX ') for l in lines if l.startswith('EX ')]
    end = [kv(l, 'EXEND ') for l in lines if l.startswith('EXEND ')]
    gr = [kv(l, 'GR ') for l in lines if l.startswith('GR ')]
    used = [int(e['used']) for e in ex]
    al = [int(e['al']) for e in ex]
    nq = [int(e['nq']) for e in ex]
    snq = sum(nq)
    okc = sum(1 for o in ok if o['ok'] == '1')
    worth = sum(1 for o in ok if o['worth'] == '1')
    out = ['[%s] %s （m=%d, bn=%d）' % (label, name, m, BN)]
    out.append('  核数=%d   worth=1 的核=%d   cells 臂 ok=1 的核=%d' % (len(ok), worth, okc))
    out.append('  QC 行=%d   Σnq=%d   m=%d   Σnq==m: %s' % (len(qc), snq, m, str(snq == m)))
    if qc:
        out.append('  nc=%s  cap=%s  slab=%s' % (qc[0]['nc'], qc[0]['cap'], qc[0]['slab']))
    if cell:
        sizes = [int(c['size']) for c in cell]
        out.append('  CELL 行=%d   每格 size: p50=%d max=%d' % (len(cell), pct(sizes, 0.5), max(sizes)))
    if gr:
        out.append('  GR 行=%d（每核 %0.2f 次）  slab used p50=%d max=%d'
                   % (len(gr), len(gr) / max(1, len(ok)), pct([int(g['used']) for g in gr], 0.5),
                      max(int(g['used']) for g in gr)))
    if ex:
        out.append('  Exact 次数=%d（每核 %0.2f）  nq p50=%d max=%d  Σnq=%d'
                   % (len(ex), len(ex) / max(1, len(ok)), pct(nq, 0.5), max(nq), snq))
        out.append('  used: p10=%d p50=%d p90=%d max=%d' % (pct(used, .1), pct(used, .5), pct(used, .9), max(used)))
        out.append('  al  : p10=%d p50=%d p90=%d max=%d   al<=cap(4096): %s'
                   % (pct(al, .1), pct(al, .5), pct(al, .9), max(al), str(max(al) <= 4096)))
        lan = sum(a2 * n2 for a2, n2 in zip(al, nq)) / float(m)
        out.append('  Σ(al×nq)/m = %0.1f lane/查询' % lan)
        if end and snq:
            vs = sum(int(e['vs']) for e in end)
            out.append('  GetValue 次数=%d  ⇒ **每查询 %0.2f 次**（2+DD 的理论值：D=2→4、D=3→5）'
                       % (vs, vs / float(snq)))
    else:
        out.append('  Exact 次数=0（该形状不进 cells 臂）')
    return '\n'.join(out)


def main():
    build_probe()
    ab1, exe1 = compose('vs1', '#define C4_BATCHVS 1')
    ab0, exe0 = compose('vs0', '#define C4_BATCHVS 0')
    rep = []
    for (name, n, m, d, k, r, dt, half) in CASES:
        print('== %s （n=%d m=%d D=%d k=%d %s half=%d）...' % (name, n, m, d, k, dt, half))
        raw, err = run(ab1, exe1, name, n, m, d, k, r, dt, half)
        t1 = analyse(name, m, err, 'C4_BATCHVS=1')
        print(t1)
        rep.append(t1)
        if name.startswith(('c4proxy', 'c5proxy')):
            raw, err = run(ab0, exe0, name, n, m, d, k, r, dt, half)
            t0 = analyse(name, m, err, 'C4_BATCHVS=0')
            print(t0)
            rep.append(t0)
    with io.open(os.path.join(OUTD, 'PROBE.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n\n'.join(rep) + '\n')
    print('\n  -> %s' % os.path.join(OUTD, 'PROBE.txt'))
    return 0


sys.exit(main())
