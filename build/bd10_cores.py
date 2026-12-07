# -*- coding: utf-8 -*-
"""`v1700-bd10` 的 bn=10 证据：blockDim 算术 + 每核 `ok=0/1` + `Σnq==m` + 跨 `bn` 输出逐字节 + host 行真编译。

## 为什么必须另建一个脚本（不该改 `bd40_cores.py`）
`build/bd40_cores.py::cap_of()` 写的是 `int((s.split(':')[1].strip().rstrip(';')))`，
对 `(m >= 40 ? 10 : 20)` 会抛 `ValueError`。它是冻结区既有脚本 ⇒ **新建本脚本**，解析器改成
"看得懂就返回 (谓词, 10, 20)，看不懂就抛"，**绝不猜**。

## 证据分四类（本包是纯 host 钳位，本地门禁不执行 host ⇒ 必须自己造证据）
  1. 算术：从两个包的 host **读**那一行，逐格代入 `m`（AGENTS §0.3）⇒ 八格 blockDim 前后值。
  2. 拓扑：把 driver 的 `bn` 显式设成 10（本包在判题机上对 c1/c7 的实际拓扑）⇒ 每核 `ok=0/1`、
     `Σnq == m`、区间连续、最长核条数，并与 bn=20/40 对照。
  3. 语义：同一个 fixture 在 `bn ∈ {10,20,40}` 上跑，**输出文件逐字节比较** —— 分区只改"哪核算哪条"，
     不许改一个输出字节；再逐字节对拍标量列 A / 向量列 B。
  4. 编译：把**包内实际那一行**抽出来（不是手抄），塞进一个同类型声明的小 TU，用 `-Wall -Wextra` 真编译，
     每个 `m` 打印 blockDim ⇒ 证明 `int64_t m >= 40 ? 10 : 20` 类型/常量合法（AGENTS §9 ⑳ 的反面：
     本行在 `[CORE-BEGIN]..[CORE-END]` **之外**，两道门禁根本编不到它）。

用法: python -X utf8 -B build/bd10_cores.py [包名]
"""
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(HERE, 'research', '2dtile'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1700-bd10'
PARENT = 'v940-c2vec'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'bd10_cores')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

AIV = 40          # 判题机真 AIV 核数（build/cb01/budget/REPORT.md L137，v534/v611 反证 ≥40）
BN = 10           # 本发在判题机上对 c1/c7 的 blockDim
# AGENTS §0.3 的逐格形状（m/k 是点估计；本表只用于 blockDim 算术与 fixture 造型，不当实测引用）
CELLS = [
    ('c1', 75, 32, 3, 'f32', 'narrow'),
    ('c2', 20, 32, 2, 'f32', 'narrow'),
    ('c3', 2048, 64, 2, 'f16', 'wide'),
    ('c4', 22272, 64, 2, 'f32', 'wide'),
    ('c5', 5376, 64, 3, 'f16', 'wide'),
    ('c6', 43264, 16, 2, 'f32', 'wide'),
    ('c7', 75, 32, 3, 'f16', 'narrow'),
    ('c8', 20, 32, 2, 'f16', 'narrow'),
]

RE_COND = re.compile(r'^\(\s*m\s*>=\s*(\d+)\s*\?\s*(\d+)\s*:\s*(\d+)\s*\)$')


def cap_of(pkg):
    """读 `int32_t cap = wide_axis ? block_dim : X;` 的 X。

    返回 (N, 谓词说明, 'op_host/radius.cpp:L')。
      * 纯整数 20   ⇒ N=20，谓词恒真（不分 m）
      * (m >= T ? A : B) ⇒ 返回一个函数对象：cap(m) = A if m>=T else B
    **看不懂就抛**（绝不猜）。
    """
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_host', 'radius.cpp')
    lines = io.open(p, encoding='utf-8').read().split('\n')
    hit = [(i, l) for i, l in enumerate(lines, 1) if 'wide_axis ? block_dim :' in l.split('//')[0]]
    assert len(hit) == 1, 'cap 行不唯一: %s' % [h[0] for h in hit]
    ln, raw = hit[0]
    tail = raw.split('wide_axis ? block_dim :', 1)[1].strip().rstrip(';').strip()
    if RE_COND.match(tail):
        t, a, b = (int(x) for x in RE_COND.match(tail).groups())

        def f(m, _t=t, _a=a, _b=b):
            return _a if m >= _t else _b
        return f, 'm>=%d ? %d : %d' % (t, a, b), 'op_host/radius.cpp:%d' % ln
    if re.match(r'^\d+$', tail):
        n = int(tail)

        def g(m, _n=n):
            return _n
        return g, '恒 %d' % n, 'op_host/radius.cpp:%d' % ln
    raise SystemExit('cap 表达式不认识，拒绝猜: %r (%s L%d)' % (tail, pkg, ln))


def per_core(m, bn):
    """与 kernel L2078-2079 逐字相同的分段：q0=m*bid/bn, q1=m*(bid+1)/bn。"""
    q = [(m * b // bn, m * (b + 1) // bn) for b in range(bn)]
    ok = [1 if b > a else 0 for (a, b) in q]
    tot = sum(b - a for (a, b) in q)
    cover = all(q[i][1] == q[i + 1][0] for i in range(bn - 1)) and q[0][0] == 0 and q[-1][1] == m
    return q, ok, tot, cover


def section_blockdim():
    f0, s0, loc0 = cap_of(PARENT)
    f1, s1, loc1 = cap_of(PKG)
    print('== ① blockDim 算术（AIV=%d，block_dim=min(AIV,m) 再被 narrow 钳位）==' % AIV)
    print('   %-12s cap=%s   (%s)' % (PARENT, s0, loc0))
    print('   %-12s cap=%s   (%s)' % (PKG, s1, loc1))
    print('   %-4s %-6s %-6s %-9s %-7s %-7s %-7s' %
          ('格', 'm', '轴', 'min(40,m)', 'before', 'after', 'Δ'))
    rows = []
    for (name, m, k, d, dt, ax) in CELLS:
        bd = min(AIV, m)
        before = min(bd, f0(m)) if ax == 'narrow' else bd
        after = min(bd, f1(m)) if ax == 'narrow' else bd
        rows.append((name, m, ax, bd, before, after))
        print('   %-4s %-6d %-6s %-9d %-7d %-7d %-7s' %
              (name, m, ax, bd, before, after, ('%+d' % (after - before))))
    print('   ⇒ 变的只有 c1/c7（20→10）；c2/c8（m=20）与 ms 四格一位不动')
    return rows


def section_topology(rows):
    print('\n== ② 每核查询区间（kernel L2078-2079 同式；判题拓扑 AIV=%d）==' % AIV)
    for (name, m, ax, bd, before, after) in rows:
        if ax != 'narrow':
            continue
        for tag, bn in (('before', before), ('after', after)):
            q, ok, tot, cover = per_core(m, bn)
            print('   %-3s %-7s bn=%-3d ok=1 %2d/%2d  ok=0 %2d   Σnq=%-3d(==m:%s)  '
                  '区间连续:%s  各核条数 %s'
                  % (name, tag, bn, sum(ok), bn, bn - sum(ok), tot, tot == m, cover,
                     [b - a for (a, b) in q]))
    # 本发包在判题机上真正会走的两个 bn
    for bn in (10, 20):
        q, ok, tot, cover = per_core(75, bn)
        print('   c1/c7 @bn=%-2d: ok=1 %d/%d  Σnq=%d  %s'
              % (bn, sum(ok), bn, tot, 'PASS' if (tot == 75 and cover and sum(ok) == bn) else 'FAIL'))


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/bd10_cores.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


# name                         n     m   d   k   r    dt    ign   same  half  bx  by
FIX = [
    ('c1-shape-m75-f32-d3',    4096,  75, 3, 32, 6.0, 'f32', False, False, 400, 1, 1),
    ('c7-shape-m75-f16-d3',    4096,  75, 3, 32, 6.0, 'f16', False, False, 400, 1, 1),
    ('c2-shape-m20-f32-seg',   4096,  20, 2, 32, 6.0, 'f32', False, False, 400, 4, 1),
    ('c8-shape-m20-f16-seg',   4096,  20, 2, 32, 6.0, 'f16', False, False, 400, 1, 4),
    ('c1-dense-m75-f32-d3',    4096,  75, 3, 32, 6.0, 'f32', False, False, 4,   1, 1),
]


def section_semantics():
    print('\n== ③ bn=10 真跑：跨 bn 输出逐字节 + A/B 列逐字节 ==')
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half, bx, by) in FIX:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, bx=bx, by=by, half=half)
        outs, res = {}, {}
        for bn in (10, 20, 40):
            oA = os.path.join(OUTD, '%s.%s.%d.A.txt' % (PKG, name, bn))
            oB = os.path.join(OUTD, '%s.%s.%d.B.txt' % (PKG, name, bn))
            rA, eA = ab.run(exA, c, oA, bn)
            rB, eB = ab.run(exB, c, oB, bn)
            if rA is None or rB is None:
                res[bn] = 'CRASH'
                print('  %-22s bn=%-3d CRASH %s' % (name, bn, (eA or eB)[:60]))
                continue
            res[bn] = 'OK' if rA == rB else 'DIFF'
            outs[bn] = io.open(oB, 'rb').read()
        same_xbn = len(set(outs.values())) == 1 and len(outs) == 3
        q10, ok10, tot10, cov10 = per_core(m, 10)
        hits = 0
        o = outs.get(10)
        if o:
            t = [int(x) for x in o.decode('utf-8').split()]
            hits = sum(1 for i in range(0, len(t), 2) if t[i] != -1)
        st = 'OK' if (same_xbn and all(v == 'OK' for v in res.values())) else 'BAD'
        if st != 'OK':
            bad += 1
        print('  %-22s m=%-3d  A==B@bn10/20/40: %s/%s/%s   跨bn逐字节:%s   ok=1 %d/10  '
              'Σnq=%-3d(==m:%s)  非空槽 %d  %s'
              % (name, m, res[10], res[20], res[40], '同' if same_xbn else '不同',
                 sum(ok10), tot10, tot10 == m, hits, st))
    print('  RESULT: %s (%d 个用例出问题 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(FIX)))
    return bad


TU = r'''// 自动生成（build/bd10_cores.py）：证明包内**实际那一行**在同样的声明下合法
#include <cstdint>
#include <cstdio>
int main() {
    const int32_t num_cores_aiv = 40;      // host L19-22
    const int64_t kk = 32;                 // host L96-99
    const int64_t nn = 448;
    const int64_t ms[] = {0, 1, 19, 20, 39, 40, 41, 75, 1536, 5376, 22272, 43264};
    for (int i = 0; i < (int)(sizeof(ms) / sizeof(ms[0])); ++i) {
        const int64_t m = ms[i];
        const int64_t n = nn;
        const bool wide_axis = (n >= 8192) || ((m > 0) && (m * kk >= 65536));
        int32_t block_dim = num_cores_aiv;
        if (m > 0 && m < static_cast<int64_t>(block_dim)) { block_dim = static_cast<int32_t>(m); }
CAP_LINE
        if (cap < block_dim) { block_dim = cap; }
        if (block_dim < 1) { block_dim = 1; }
        std::printf("m=%-6lld wide=%d cap=%-3d blockDim=%-3d\n",
                    (long long)m, (int)wide_axis, (int)cap, (int)block_dim);
    }
    return 0;
}
'''


def section_compile():
    print('\n== ④ host 那一行真编译（同类型声明；-Wall -Wextra）==')
    host_lines = io.open(HOST, encoding='utf-8').read().split('\n')
    hit = [l for l in host_lines if 'int32_t cap = wide_axis ? block_dim :' in l]
    assert len(hit) == 1, 'cap 行不唯一'
    cap_line = hit[0]
    ln = [i for i, l in enumerate(host_lines, 1) if l is hit[0] or l == hit[0]][0]
    print('  抽取 op_host/radius.cpp:%d → %r' % (ln, cap_line.strip()))
    tu = os.path.join(OUTD, '_hostline.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(TU.replace('CAP_LINE', cap_line))
    exe = os.path.join(OUTD, '_hostline.exe')
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-Wall', '-Wextra', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    warn = [l for l in (p.stderr or '').split('\n') if 'warning:' in l]
    print('  编译 returncode=%d，warning %d 条%s' % (p.returncode, len(warn), ('' if not warn else '：')))
    for w in warn:
        print('    ' + w)
    if p.returncode != 0:
        print((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('host 那一行编译失败')
    r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    for l in (r.stdout or '').split('\n'):
        if l.strip():
            print('   ' + l)
    return 0 if p.returncode == 0 else 1


def main():
    print('==' * 40)
    print('[bd10] %s  ·  bn=%d 拓扑真跑 + blockDim 前后表 + host 行真编译' % (PKG, BN))
    print('==' * 40)
    kd = io.open(KERNEL, 'rb').read()
    print('内核 md5 %s  %d B  CRLF=%d' %
          (hashlib.md5(kd).hexdigest().upper(), len(kd), kd.count(b'\r\n')))
    rows = section_blockdim()
    section_topology(rows)
    bad = section_semantics()
    rc = section_compile()
    print('\nRESULT: %s' % ('PASS' if (bad == 0 and rc == 0) else 'FAIL'))
    return 0 if (bad == 0 and rc == 0) else 1


sys.exit(main())
