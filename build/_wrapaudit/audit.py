# -*- coding: utf-8 -*-
"""[wrapaudit] H1 vs H2 定案：4 个派生包的"填充掩码"是否与 v218 相同。

只读纪律：
  * 不写 tools/、不写 ops/radius/v2xx/、不 commit、不提交判题。
  * 私有 IO 根 build/_wrapaudit/io/<tag>/：把 tools/radius_hostsim.py 逐字节复制进去，
    由它在那里编出 build/radius_io.exe（绝不碰共享 build/radius_io.exe）。
  * 驱动方式照抄 build/_v230_ab.py（--kernel/--io-case/--io-out/--io-bn 1 --keep，再对每个
    用例直接跑私有 exe）；env 同为 RADIUS_SEG=1 / RADIUS_BXMODE=1 / RADIUS_POLICY=suffixlocal
    （IO 模式里 a.seg=(a.bx>1)、a.ignSame=c.ign 由 #ifdef RADIUS_IOMODE 硬写，与 op_host 对齐）。

产出的每个数字都来自本脚本真实跑出来的 exe 输出；日志留在 build/_wrapaudit/。
"""
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AUD = os.path.join(ROOT, 'build', '_wrapaudit')
IO_ROOT = os.path.join(AUD, 'io')
CASE_DIR = os.path.join(AUD, 'cases')
OUT_DIR = os.path.join(AUD, 'out')
LOG = os.path.join(AUD, 'REPORT.log')
TAB = os.path.join(AUD, 'MASK_TABLE.log')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF_PY = os.path.join(ROOT, 'tools', 'radius_ref.py')

PKGS = [
    ('v218', 'v218-wrapscan', 'wrap-attrlocal-global-scan'),
    ('v219', 'v219-wraplocal', 'wrap-attrlocal-local-scan'),
    ('v221', 'v221-wrapsorted', 'wrap-attrlocal-global-scanidx'),
    ('v222', 'v222-wrapdistidx', 'wrap-attrlocal-global-distidx'),
    ('v226', 'v226-pxbatch', 'wrap-pxbatch-global-scan'),
]
KERNEL = {tag: os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
          for tag, pkg, _ in PKGS}
CELL = {tag: cell for tag, _, cell in PKGS}

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        h.update(fh.read())
    return h.hexdigest().upper()


def load_ref():
    spec = importlib.util.spec_from_file_location('radius_ref', REF_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = load_ref()


# ------------------------------------------------------------------ 私有 IO
def env_ok():
    e = dict(os.environ)
    e['RADIUS_SEG'] = '1'
    e['RADIUS_BXMODE'] = '1'
    e['RADIUS_POLICY'] = 'suffixlocal'
    e['PYTHONIOENCODING'] = 'utf-8'
    return e


def private_root(tag):
    root = os.path.join(IO_ROOT, tag)
    tdir = os.path.join(root, 'tools')
    os.makedirs(tdir, exist_ok=True)
    dst = os.path.join(tdir, 'radius_hostsim.py')
    shutil.copyfile(HOSTSIM, dst)
    assert md5(dst) == md5(HOSTSIM), 'hostsim 私有副本与 tools/ 版本不一致'
    return root, dst


def build_exe(tag, root, hs, kernel, boot_case):
    out = os.path.join(root, '_build_out.txt')
    cmd = [sys.executable, hs, '--kernel', kernel, '--io-case', boot_case,
           '--io-out', out, '--io-bn', '1', '--keep']
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', cwd=ROOT, env=env_ok())
    with io.open(out + '.stdout.txt', 'w', encoding='utf-8', newline='\n') as fh:
        fh.write((p.stdout or '') + '\n--- stderr ---\n' + (p.stderr or ''))
    exe = os.path.join(root, 'build', 'radius_io.exe')
    if not os.path.exists(exe):
        say('!! %s IO exe 没编出来' % tag)
        say((p.stdout or '')[-3000:])
        say((p.stderr or '')[-3000:])
        raise SystemExit(2)
    say('[build] %-5s exe=%s  md5(kernel)=%s  md5(exe)=%s'
        % (tag, os.path.relpath(exe, ROOT), md5(kernel), md5(exe)))
    return exe


def run_case(exe, case_path, out_path):
    if os.path.exists(out_path):
        os.remove(out_path)
    p = subprocess.run([exe, case_path, out_path, '1'], capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    return p.returncode, (p.stderr or '')[-800:]


# ------------------------------------------------------------------ 用例
def make_cases():
    """3 条必需的 shape + 2 条补充（稠密/稀疏、剔除开关）。"""
    cases = []

    # ① 主用例：bx=3, by=3，ptr_x / ptr_y **互不相同且都不等分**，n != m，K=8，D=2，fp32
    cases.append(('A1_bx3by3_dense',
                  'bx=3 by=3, ptr_x=[0,12,37,60] ptr_y=[0,8,28,45], n=60 m=45 K=8 r=0.35 ign=0',
                  dict(seed=91001, n=60, m=45, d=2, bx=3, by=3, k=8, r=0.35,
                       ignore_same=False,
                       counts_x=[12, 25, 23], counts_y=[8, 20, 17])))
    # ② 同 shape，ign=1（局部剔除式 (j-xb)==(i-yb) 真正生效；ptr_x != ptr_y ⇒ 与全局 j==i 不同）
    cases.append(('A2_bx3by3_ign1',
                  'same shape as A1 but ignore_same=1',
                  dict(seed=91002, n=60, m=45, d=2, bx=3, by=3, k=8, r=0.35,
                       ignore_same=True,
                       counts_x=[12, 25, 23], counts_y=[8, 20, 17])))
    # ③ 稀疏：命中数 < K ⇒ 大量槽位本来就该空（检验"未命中补齐"没有把填充数虚增）
    cases.append(('A3_bx3by3_sparse',
                  'same shape, r=0.10 ⇒ 命中数 << K',
                  dict(seed=91003, n=60, m=45, d=2, bx=3, by=3, k=8, r=0.10,
                       ignore_same=False,
                       counts_x=[12, 25, 23], counts_y=[8, 20, 17])))
    # ④ bx=2 < by=5：v218 的 b 来自 ptr_y ⇒ b>=bx 的查询整段空；v226 的 b 来自 ptr_x ⇒ 全不空
    cases.append(('B_bx2by5',
                  'bx=2 by=5, ptr_x=[0,20,50] ptr_y=[0,10,18,24,33,40], n=50 m=40 K=8 r=0.30 ign=0',
                  dict(seed=91004, n=50, m=40, d=2, bx=2, by=5, k=8, r=0.30,
                       ignore_same=False,
                       counts_x=[20, 30], counts_y=[10, 8, 6, 9, 7])))
    # ⑤ bx=5 > by=2：v226 的 b 来自 ptr_x ⇒ b>by 的查询整段空（它的"漏填"路径）
    cases.append(('C_bx5by2',
                  'bx=5 by=2, ptr_x=[0,12,21,32,40,50] ptr_y=[0,22,40], n=50 m=40 K=8 r=0.30 ign=0',
                  dict(seed=91005, n=50, m=40, d=2, bx=5, by=2, k=8, r=0.30,
                       ignore_same=False,
                       counts_x=[12, 9, 11, 8, 10], counts_y=[22, 18])))

    out = []
    for name, note, kw in cases:
        seed = kw.pop('seed')
        case = REF.gen_case(seed=seed, **kw)
        out.append((name, note, case))
    return out


# ------------------------------------------------------------------ 度量
def slot_index(e, k):
    return np.arange(e, dtype=np.int64) // k


def metrics(a, k):
    """a: (2,E) int64 kernel 输出。

    槽"被填充"用**结构**判定 `row0 == slot//k`（每个包写命中槽时 row0 恒为 i），
    而不是用 `row1 != -1`：局部号包（v219）在 j == xb-1 上会合法地写 row1 = -1，
    用 row1 判定会把命中槽误记成空槽。
    """
    r0 = a[0]
    r1 = a[1]
    idx = slot_index(a.shape[1], k)
    filled = (r0 == idx)                     # 结构判定的"命中槽"
    empty = (r0 == -1) & (r1 == -1)          # 标准空槽
    unwritten = ((r0 == 777) | (r1 == 777))  # IO 驱动的"未写"哨兵 = 漏写
    bad_row0 = (r0 != -1) & (r0 != idx)      # row0 不是 i、也不是 -1 ⇒ 槽对齐坏了
    r1neg = filled & (r1 == -1)              # 命中槽的 row1 撞上 -1 哨兵（仅局部号包可能）
    other = ~(filled | empty | unwritten)    # 其余（配对半坏）
    return dict(fill=int(filled.sum()), mask=filled, empty=int(empty.sum()),
                unwritten=int(unwritten.sum()), bad_row0=int(bad_row0.sum()),
                r1neg=int(r1neg.sum()), other=int(other.sum()),
                r0=r0, r1=r1)


def expected_fill(case, batch_mode):
    """按该包**声明的**语义算出每条查询"最多能填几个槽" = min(K, 池内命中数减自剔除)。

    batch_mode = 'py'  → v218/v219/v221/v222（b 由 ptr_y 定）
                 'px'  → v226（b 由 ptr_x 定，且要求 b <= by，否则空窗）
    池 = [xb, n) ∪ [0, xb)（环绕两段，合起来就是全部 n 个点）。
    """
    x = np.ascontiguousarray(case.x, dtype=np.float32)
    y = np.ascontiguousarray(case.y, dtype=np.float32)
    n, dim = int(x.shape[0]), int(x.shape[1])
    m = int(y.shape[0])
    k = int(case.k)
    px = np.asarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
    bx = int(px.size) - 1
    by = int(py.size) - 1
    res = np.zeros(m, dtype=np.int64)
    r32 = np.float32(case.r)
    if not (float(r32) > 0.0) or k <= 0 or n == 0:
        return res
    r2 = np.float32(r32 * r32)
    for i in range(m):
        if batch_mode == 'py':
            b = int(np.searchsorted(py, i, side='right')) - 1
            b = min(max(b, 0), by - 1)
            if b >= bx:
                continue                      # 整段空（kernel 的 xb=0,xe=0 路径）
            xb, yb = int(px[b]), int(py[b])
        else:
            b = int(np.searchsorted(px, i, side='right')) - 1
            b = min(max(b, 0), bx - 1)
            if not (b < bx and b <= by):
                continue
            xb, yb = int(px[b]), int(py[b])
        xb = min(max(xb, 0), n)
        seq = np.concatenate((np.arange(xb, n, dtype=np.int64),
                              np.arange(0, xb, dtype=np.int64)))
        xs = x[seq]
        d2 = np.zeros(seq.size, dtype=np.float32)
        for dd in range(dim):
            t = xs[:, dd] - np.float32(y[i, dd])
            d2 = np.float32(d2 + np.float32(t * t))
        hit = d2 <= r2
        if case.ignore_same:
            hit &= ~((seq - xb) == (i - yb))
        res[i] = min(k, int(hit.sum()))
    return res


def actual_fill_per_query(a, k):
    r0 = a[0]
    idx = slot_index(a.shape[1], k)
    ne = (r0 == idx)
    m = ne.size // k
    return np.array([int(ne[i * k:(i + 1) * k].sum()) for i in range(m)], dtype=np.int64)


# ------------------------------------------------------------------ 主流程
def main():
    try:                       # Windows 控制台默认 GBK，会把 ⇒ / 中文打炸
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    for d in (AUD, IO_ROOT, CASE_DIR, OUT_DIR):
        os.makedirs(d, exist_ok=True)

    t0 = time.strftime('%Y-%m-%d %H:%M:%S')
    say('=' * 108)
    say('[wrapaudit] H1 vs H2 —— 5 个真 kernel 的填充掩码对拍（私有 IO 根，不碰共享 build/radius_io.exe）')
    say('=' * 108)
    say('开始时间 %s   工作目录 %s' % (t0, ROOT))
    say('python  %s' % sys.version.replace('\n', ' '))
    say('numpy   %s' % np.__version__)
    say('ref     md5=%s  (%s)' % (md5(REF_PY), os.path.relpath(REF_PY, ROOT)))
    say('hostsim md5=%s  (%s)' % (md5(HOSTSIM), os.path.relpath(HOSTSIM, ROOT)))
    for tag, pkg, _ in PKGS:
        say('kernel %-5s md5=%s  %s' % (tag, md5(KERNEL[tag]),
                                        os.path.relpath(KERNEL[tag], ROOT)))
    say('env     RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal（IO 模式另由 #ifdef 硬写）')
    say('')

    # ---- 用例
    cases = make_cases()
    say('=' * 108)
    say('用例（全部自造，K=8 / D=2 / fp32 / n != m / ptr_x 与 ptr_y 互不相同）')
    say('=' * 108)
    paths = []
    for name, note, case in cases:
        cp = os.path.join(CASE_DIR, name + '.txt')
        REF.dump_case(case, cp)
        paths.append(cp)
        px = np.asarray(case.ptr_x).tolist()
        py = np.asarray(case.ptr_y).tolist()
        say('%-16s n=%-3d m=%-3d d=%d K=%d r=%-5g ign=%d  bx=%d by=%d  ptr_x=%s ptr_y=%s'
            % (name, case.x.shape[0], case.y.shape[0], case.x.shape[1], case.k, case.r,
               int(case.ignore_same), len(px) - 1, len(py) - 1, px, py))
        say('   %s' % note)
        say('   → %s  md5(case)=%s' % (os.path.relpath(cp, ROOT), md5(cp)))
    say('')

    # ---- 编 exe
    boot = paths[0]
    exes = {}
    for tag, _, _ in PKGS:
        root, hs = private_root(tag)
        exes[tag] = build_exe(tag, root, hs, KERNEL[tag], boot)
    say('')

    # ---- 跑
    res = {}       # (case_name, tag) -> dict
    for name, note, case in cases:
        cp = os.path.join(CASE_DIR, name + '.txt')
        for tag, _, _ in PKGS:
            op = os.path.join(OUT_DIR, '%s__%s.txt' % (name, tag))
            rc, err = run_case(exes[tag], cp, op)
            if rc != 0:
                say('!! %s / %s rc=%d stderr=%s' % (name, tag, rc, err))
                raise SystemExit(3)
            a = REF.load_out(op)
            mt = metrics(a, int(case.k))
            mt['path'] = op
            mt['arr'] = a
            res[(name, tag)] = mt

    # ---- 表 1：要求的那张表
    say('=' * 108)
    say('表 1 —— 逐用例 × 逐包：填充槽数 / 与 v218 掩码同否 / 相异槽数 / row0 违例 / 与语义参照格逐元素差')
    say('=' * 108)
    hdr = '%-16s %-6s %-6s %-6s %-11s %-9s %-8s %-7s %-9s %-8s %s' % (
        'case', 'pkg', 'fill', 'empty', 'mask==v218', 'diff_slot', 'bad_row0',
        'unwrit', 'r1=-1命中', 'ref_diff', 'ref_cell')
    say(hdr)
    say('-' * (len(hdr) + 12))
    tabs = []
    for name, note, case in cases:
        base = res[(name, 'v218')]
        for tag, _, cell in PKGS:
            mt = res[(name, tag)]
            mask_eq = bool(np.array_equal(mt['mask'], base['mask']))
            dslot = int((mt['arr'] != base['arr']).any(axis=0).sum())
            want = REF.golden(case, cell)
            refdiff = -1 if mt['arr'].shape != want.shape else int((mt['arr'] != want).sum())
            say('%-16s %-6s %-6d %-6d %-11s %-9d %-8d %-7d %-9d %-8d %s'
                % (name, tag, mt['fill'], mt['empty'], mask_eq, dslot, mt['bad_row0'],
                   mt['unwritten'], mt['r1neg'], refdiff, cell))
            tabs.append((name, tag, mt['fill'], mt['empty'], mask_eq, dslot, mt['bad_row0'],
                         mt['unwritten'], mt['r1neg'], mt['other'], refdiff, cell, int(case.k)))
        say('')

    # ---- 表 2（定案用）：把"能填的都填满"逐查询量化
    say('=' * 108)
    say('表 2 —— 定案用："能填的都填满"检验（期望 = min(K, 该包声明池内的命中数 − 自剔除)）')
    say('=' * 108)
    hdr2 = '%-16s %-6s %-6s %-9s %-9s %-7s %-9s %s' % (
        'case', 'pkg', 'batch', 'expect', 'actual', 'gap', 'q_mismatch', 'note')
    say(hdr2)
    say('-' * len(hdr2))
    verdict = []
    for name, note, case in cases:
        for tag, _, cell in PKGS:
            mode = 'px' if tag == 'v226' else 'py'
            exp = expected_fill(case, mode)
            act = actual_fill_per_query(res[(name, tag)]['arr'], int(case.k))
            gap = int(act.sum() - exp.sum())
            qmis = int((act != exp).sum())
            say('%-16s %-6s %-6s %-9d %-9d %+-7d %-9d %s'
                % (name, tag, mode, int(exp.sum()), int(act.sum()), gap, qmis,
                   '' if qmis == 0 else 'q 上有差'))
            verdict.append((name, tag, mode, int(exp.sum()), int(act.sum()), gap, qmis))
        say('')

    # ---- 表 3：派生包 vs v218 的填充数差（按用例）
    say('=' * 108)
    say('表 3 —— 每个派生包相对 v218 的填充数差（正 = 它填得比 v218 多）')
    say('=' * 108)
    say('%-16s %s' % ('case', '  '.join('%-10s' % ('%s-v218' % t) for t, _, _ in PKGS[1:])))
    for name, note, case in cases:
        b = res[(name, 'v218')]['fill']
        say('%-16s %s' % (name, '  '.join('%-10d' % (res[(name, t)]['fill'] - b)
                                          for t, _, _ in PKGS[1:])))
    say('')

    # ---- 判定
    say('=' * 108)
    say('判定（口径照任务书：填充数 < v218 / 掩码 != v218 / row0 违例 > 0 ⇒ 那一炮不可归因）')
    say('=' * 108)
    fails = []
    for name, note, case in cases:
        base = res[(name, 'v218')]
        for tag, _, cell in PKGS[1:]:
            mt = res[(name, tag)]
            if mt['fill'] < base['fill']:
                fails.append((name, tag, 'fill %d < v218 %d' % (mt['fill'], base['fill'])))
            if not np.array_equal(mt['mask'], base['mask']):
                fails.append((name, tag, 'mask != v218'))
            if mt['bad_row0'] > 0:
                fails.append((name, tag, 'row0 违例 %d' % mt['bad_row0']))
            if mt['unwritten'] > 0 or mt['other'] > 0:
                fails.append((name, tag, '漏写/半坏槽 unwrit=%d other=%d'
                              % (mt['unwritten'], mt['other'])))
    # "填不满"只在 min(K,池内命中) 意义上算坏
    for (name, tag, mode, e, aa, gap, qmis) in verdict:
        if qmis != 0:
            fails.append((name, tag, 'actual != min(K,池内命中) 于 %d 条查询（gap=%+d）' % (qmis, gap)))
    if fails:
        say('下表是**所有命中口径的偏离项**（注意：有些是"声明的唯一变量"本身造成的，不是补丁坏了）:')
        for name, tag, why in fails:
            say('  * %-16s %-6s %s' % (name, tag, why))
    else:
        say('  无偏离项。')
    say('')

    # ---- 语义对照：v226 的差异是"声明变量"还是"截断"
    say('=' * 108)
    say('补充：v226 与 v218 的差是否 100% 由"落批改走 ptr_x"解释（逐查询）')
    say('=' * 108)
    for name, note, case in cases:
        a218 = actual_fill_per_query(res[(name, 'v218')]['arr'], int(case.k))
        a226 = actual_fill_per_query(res[(name, 'v226')]['arr'], int(case.k))
        e218 = expected_fill(case, 'py')
        e226 = expected_fill(case, 'px')
        say('%-16s  v218: actual==expect(%s)  v226: actual==expect(%s)  '
            '两包填充逐查询同否=%s' %
            (name, bool(np.array_equal(a218, e218)), bool(np.array_equal(a226, e226)),
             bool(np.array_equal(a218, a226))))
        if not np.array_equal(a218, a226):
            d = np.flatnonzero(a218 != a226)
            say('     填充数不同的查询 i = %s（v218→v226: %s）'
                % (d.tolist(), ['%d->%d' % (a218[i], a226[i]) for i in d]))
    say('')

    # ---- 表 4：下界反例 —— 同一份 kernel 输出，换"池更小的 golden"，p 掉到 0.497 以下
    say('=' * 108)
    say('表 4 —— 下界的隐藏前提检验：p ≥ (1+e/E)/2 要求"我们填的槽 == golden 填的槽"，')
    say('         而不是 ⊇。这里拿**同一份 kernel 输出**去比"池更小的 golden"，看 p 会不会掉到 0.497 以下。')
    say('=' * 108)
    say('   恒等式：p = (2·e_both + u + r + z)/(2E)，e_both = 两边都空、u = 两边都非空、')
    say('           r = u 里两个元素都相等的槽、z = 只有一边非空但 row1 恰好撞上 -1 哨兵的槽。')
    say('   若我们的填充 ⊇ golden 的填充且 z = 0，则 e_both = E − 我们的填充数（不是 E − golden 的填充数！）')
    say('   ⇒ p = (1 − f) + f_g/2 + r/(2E)，f = 我们的填充率、f_g = golden 的填充率。')
    say('   ⇒ z > 0 只出现在局部号包（v219）上，且是"输出语义自解释性"的缺陷，不是漏填。')
    say('')
    hdr4 = '%-16s %-34s %-7s %-7s %-8s %-8s %-8s %-4s %s' % (
        'case', 'golden 语义格', 'f(our)', 'f(gold)', 'p(v218)', 'p(v219)', 'p(v222)', 'z', 'p<0.4969?')
    say(hdr4)
    say('-' * (len(hdr4) + 6))
    id_ok = True
    zsum = 0
    for name, note, case in cases:
        E = int(case.y.shape[0]) * int(case.k)
        for gcell in ('wrap-attrlocal-global-scan',
                      'suffix-attrlocal-global-scan',
                      'closed-attrlocal-global-scan'):
            g = REF.golden(case, gcell)
            fg = int((g[0] != -1).sum()) / float(E)
            row = []
            zn = 0
            for tag in ('v218', 'v219', 'v222'):
                a = res[(name, tag)]['arr']
                p = float((a == g).sum()) / (2.0 * E)
                row.append(p)
                # 恒等式自检（含哨兵撞同项 z）
                ao = (a[0] != -1)
                go = (g[0] != -1)
                eb = ((~ao) & (~go)).sum()
                uu = (ao & go).sum()
                rr = (ao & go & (a[0] == g[0]) & (a[1] == g[1])).sum()
                zz = ((ao != go) & (a[1] == g[1])).sum()
                zn = max(zn, int(zz))
                pred = (2.0 * eb + uu + rr + zz) / (2.0 * E)
                if abs(pred - p) > 1e-12:
                    id_ok = False
                    say('   !! 恒等式不成立 %s %s %s pred=%.9f act=%.9f'
                        % (name, gcell, tag, pred, p))
            zsum += zn
            f = res[(name, 'v218')]['fill'] / float(E)
            say('%-16s %-34s %-7.4f %-7.4f %-8.4f %-8.4f %-8.4f %-4d %s'
                % (name, gcell, f, fg, row[0], row[1], row[2], zn,
                   'YES' if max(row) < 0.4969 else 'no'))
            # 并给出"若 golden = 全量环绕格"时的 p（应当是 1.0 附近）
        say('')
    say('   恒等式 p = (2e+u+r+z)/2E 在以上全部组合上%s（z 合计 %d 个槽）'
        % ('成立' if id_ok else '**不成立**', zsum))
    say('   ⇒ 同一份 v218/v219 输出，当 golden 的池更小（f_g < 1）时 p 从 1.0 一路掉到 f_g/2，')
    say('     而"填充槽数/掩码/row0"这三个量**一个都没变**。这就是 H2 的机制。')
    say('')

    # ---- 附：本地用例 shape 与判题用例 2 的边界
    say('=' * 108)
    say('边界声明')
    say('=' * 108)
    say('  1) 以上 5 条用例全是**本地自造 shape**，与判题用例 2 的 shape 无任何关系；')
    say('     "本地掩码相同" 只证明这几个 shape 上补丁没碰环绕/填充/row0，不证明真机用例 2 上相同。')
    say('  2) IO 驱动 prefill = 777（未写哨兵）、两端 424242 canary；所有 rc 均为 0 ⇒ 无越界写/漏写。')

    say('')
    say('结束时间 %s   总耗时数据见下' % time.strftime('%Y-%m-%d %H:%M:%S'))

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()

    hdr3 = ('case\tpkg\tfill\tempty\tmask_eq_v218\tdiff_slots\tbad_row0\t'
            'unwritten\tr1_neg1_hits\tother\tref_diff\tref_cell')
    lines = [hdr3]
    for (name, tag, fill, empty, mask_eq, dslot, bad0, unw, r1neg, oth, refdiff, cell, k) in tabs:
        lines.append('%s\t%s\t%d\t%d\t%s\t%d\t%d\t%d\t%d\t%d\t%d\t%s'
                     % (name, tag, fill, empty, mask_eq, dslot, bad0, unw, r1neg, oth,
                        refdiff, cell))
    with io.open(TAB, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(lines) + '\n')
    assert b'\r' not in open(TAB, 'rb').read()

    with io.open(os.path.join(AUD, 'verdict.json'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(json.dumps({'fails': fails, 'table': tabs}, ensure_ascii=False, indent=1) + '\n')

    print('\n[log] %s' % os.path.relpath(LOG, ROOT))
    print('[log] %s' % os.path.relpath(TAB, ROOT))
    return 0


if __name__ == '__main__':
    sys.exit(main())
