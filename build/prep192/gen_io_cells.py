# -*- coding: utf-8 -*-
"""构造性实测：把 (bx,by) 四格通过 IO 模式分别喂给 v115 / v192 的**真实 kernel 核心**，逐元素对拍。

为什么需要：本地 519 条内置用例 bx==by 恒成立（519/519），
所以 (2,1)/(1,2) 两格内置集覆盖不到；这里用 tools/radius_hostsim.py 的 IO 模式
（用例文件第 3 行独立给 BX BY）补上，shape 取 M=75,K=32 ⇒ E=2400（= 用例 1 的 m*k）。

IO 驱动里与 host SetTiling 对齐的只有两行（radius_hostsim.py:344-346）：
    a.ignSame = c.ign;  a.seg = (a.bx > 1);
与本仓 op_host/op_kernel 的写法一致（v115 L275 / v192 L260：args_.seg = (td.bx > 1u)）。
"""
import os
import random
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
K115 = os.path.join(ROOT, 'ops', 'radius', 'v115-suffixlocal', 'op_kernel', 'radius.cpp')
K192 = os.path.join(ROOT, 'ops', 'radius', 'v192-equalbatch', 'op_kernel', 'radius.cpp')
CASES = os.path.join(HERE, 'io_cases')

D, K, M, N = 2, 32, 75, 300          # E = M*K = 2400 = 用例 1 的 m*k
R = 1.0


def f32hex(vals):
    return ''.join(struct.pack('<f', v).hex() for v in vals)


def make_xy(seed, scale):
    rnd = random.Random(seed)
    xs = [rnd.uniform(-scale, scale) for _ in range(N * D)]
    ys = [rnd.uniform(-scale, scale) for _ in range(M * D)]
    return xs, ys


def write_case(path, px, py, xs, ys, ign=0):
    lines = []
    lines.append('%d %d %d %d %d f32' % (N, M, D, K, ign))
    lines.append(float(R).hex())
    lines.append('%d %d' % (len(px) - 1, len(py) - 1))
    lines.append(' '.join(str(v) for v in px))
    lines.append(' '.join(str(v) for v in py))
    lines.append(f32hex(xs))
    lines.append(f32hex(ys))
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def run_io(kernel, case, tag, out):
    # --seg 必须加：radius_hostsim.py:330-331 在 G_SEG=0 时把 a.bx/a.by 都设成 c.B(=bx)，
    # 会让 by 取错（(2,1) 会被当成 by=2，py 越界读）。G_SEG=1 才走 px.size()-1 / py.size()-1。
    p = subprocess.run([sys.executable, HOSTSIM, '--io-case', case, '--io-out', out,
                        '--io-bn', '1', '--seg', '--kernel', kernel],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('IO 失败 %s / %s:\n%s\n%s' % (tag, kernel, p.stdout[-3000:], p.stderr[-3000:]))
    with open(out, encoding='utf-8') as f:
        return f.read()


def read_out(txt):
    lines = [ln for ln in txt.strip().splitlines() if ln.strip()]
    E = int(lines[0])
    a = [int(v) for v in lines[1].split()]
    b = [int(v) for v in lines[2].split()]
    assert len(a) == E and len(b) == E
    return a + b


def main():
    os.makedirs(CASES, exist_ok=True)
    dense = make_xy(20261117, 2.0)     # 稠密：每查询命中数 ≫ K ⇒ 起点差一点就看得见
    sparse = make_xy(20261117, 7.7)    # 稀疏：命中/查询 ~4，接近用例 1 的 291 槽 /75 查询
    cells = [
        # name, px, py, which data, 说明
        ('c11', [0, N], [0, M], 'dense', '(1,1) 全量窗'),
        ('c21', [0, 150, N], [0, M], 'dense', '(2,1) by=1 ⇒ b 恒 0'),
        ('c12', [0, N], [0, 11, M], 'dense', '(1,2) bx=1 ⇒ seg 关 ⇒ b 不进公式'),
        ('c22_neq', [0, 150, N], [0, 11, M], 'dense', '(2,2) py 非均分 ⇒ b 不同'),
        ('c22_eq', [0, 150, N], [0, 38, M], 'dense', '(2,2) py=[0,38,75] 恰等于均分 ⇒ b 同'),
        ('c22_neq_sparse', [0, 150, N], [0, 11, M], 'sparse', '(2,2) py 非均分 + 稀疏数据'),
        ('c11_sparse', [0, N], [0, M], 'sparse', '(1,1) 稀疏对照'),
    ]
    data = {'dense': dense, 'sparse': sparse}
    print('%-16s %-6s %-8s %-8s %-8s %s' % ('case', 'bx', 'by', '差元素数', '总元素', '结论'))
    rows = []
    for name, px, py, dk, desc in cells:
        xs, ys = data[dk]
        case = os.path.join(CASES, name + '.txt')
        write_case(case, px, py, xs, ys)
        o115 = os.path.join(CASES, name + '_v115.out')
        o192 = os.path.join(CASES, name + '_v192.out')
        a = read_out(run_io(K115, case, name, o115))
        b = read_out(run_io(K192, case, name, o192))
        nd = sum(1 for x, y in zip(a, b) if x != y)
        first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None)
        verdict = '逐元素相同' if nd == 0 else '不同(首个差 idx=%d: %d vs %d)' % (first, a[first], b[first])
        rows.append((name, len(px) - 1, len(py) - 1, nd, len(a), verdict, desc))
    for r in rows:
        print('%-16s %-6d %-8d %-10d %-10d %s   # %s' % r)
    # 额外：ign=1 也跑一遍 (2,2) eq/neq（剔除基准 yb 不同是否也可见）
    print('\n[附] ign=1 的 (2,2) 两格：')
    for name, px, py, dk in (('c22_neq_ign', [0, 150, N], [0, 11, M], 'dense'),
                             ('c22_eq_ign', [0, 150, N], [0, 38, M], 'dense')):
        xs, ys = data[dk]
        case = os.path.join(CASES, name + '.txt')
        write_case(case, px, py, xs, ys, ign=1)
        a = read_out(run_io(K115, case, name, os.path.join(CASES, name + '_v115.out')))
        b = read_out(run_io(K192, case, name, os.path.join(CASES, name + '_v192.out')))
        nd = sum(1 for x, y in zip(a, b) if x != y)
        print('  %-14s bx=%d by=%d 差元素数=%d/%d' % (name, len(px) - 1, len(py) - 1, nd, len(a)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
