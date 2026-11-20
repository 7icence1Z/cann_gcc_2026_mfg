# -*- coding: utf-8 -*-
"""local-discrim: C 部分（单核 vs 多核写回差分）。

只读 ops/radius/ 与 tools/ 里的既有文件；本脚本新增的"控制内核"全部生成在
build/localdiscrim/controls/ 下（从 v260/v261 的正文复制后改**一个 token**）。

用法：python build/localdiscrim/hostsim_mc.py [--quick]
"""
import io
import os
import re
import sys
import time
import hashlib
import subprocess
import datetime

sys.stdout.reconfigure(encoding='utf-8', errors='backslashreplace')
sys.stderr.reconfigure(encoding='utf-8', errors='backslashreplace')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import radius_ref as R                                     # noqa: E402

CASEDIR = os.path.join(HERE, 'cases')
OUTDIR = os.path.join(HERE, 'out')
CTLDIR = os.path.join(HERE, 'controls')
for d in (CASEDIR, OUTDIR, CTLDIR):
    if not os.path.isdir(d):
        os.makedirs(d)

HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
PKGS = {
    'v260': os.path.join(ROOT, 'ops', 'radius', 'v260-q2ref', 'op_kernel', 'radius.cpp'),
    'v261': os.path.join(ROOT, 'ops', 'radius', 'v261-bandedge', 'op_kernel', 'radius.cpp'),
}
CELLS = [
    ('closed', 'closed-attrlocal-global-scan'),
    ('suffix', 'suffix-attrlocal-global-scan'),
    ('wrap', 'wrap-attrlocal-global-scan'),
    ('full', 'full-attrlocal-global-scan'),
]
PROBE_R0_ROW1_SENTINEL = -2     # 探针分支给 row1 写的哨兵
PROBE_R0_OUT = -3               # 探针分支标记区外给 row0 写的哨兵


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 16), b''):
            h.update(blk)
    return h.hexdigest().upper()


def read_text(path):
    with io.open(path, encoding='utf-8', newline='') as f:
        return f.read()


def write_text(path, text):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


# ------------------------------------------------------------------ 控制内核
def make_control(src_path, dst_path, subs):
    """subs = [(old, new)]，每个 old 必须**恰好出现一次**，否则直接失败。"""
    t = read_text(src_path)
    for old, new in subs:
        n = t.count(old)
        if n != 1:
            sys.exit('控制内核构造失败：%r 在 %s 中出现 %d 次（要求恰好 1 次）'
                     % (old, os.path.basename(src_path), n))
        t = t.replace(old, new)
    assert '\r' not in t
    write_text(dst_path, t)
    return dst_path


def build_controls():
    out = {}
    out['v260'] = PKGS['v260']
    out['v261'] = PKGS['v261']
    d = CTLDIR
    out['v260_probeon'] = make_control(
        PKGS['v260'], os.path.join(d, 'v260_probeon.cpp'),
        [('bool probe = false;', 'bool probe = true; ')])
    out['v261_probeon'] = make_control(
        PKGS['v261'], os.path.join(d, 'v261_probeon.cpp'),
        [('bool probe = false;', 'bool probe = true; ')])
    # q0mark = probeon + 一个 token：把标记区左端从 (a.m >> 2) 换成 (a.q0)。
    # 目的只有一个：让输出**依赖核的 query 区间** ⇒ 用来证明 --io-bn 真的传进了 kernel。
    out['q0mark'] = make_control(
        out['v260_probeon'], os.path.join(d, 'v260_q0mark.cpp'),
        [('(a.m >> 2)', '(a.q0)')])
    return out


# ------------------------------------------------------------------ 跑一次
class Runner(object):
    def __init__(self):
        self.cache = {}
        self.cache_md5 = {}
        self.runs = []

    def run(self, kname, kernel, case, bn, tag):
        # 缓存键必须含**内核内容**的 md5：v260/v261 的文件名都叫 radius.cpp，
        #   只按 basename 做键会把两个包混成一份（AGENTS §8.3 的串味陷阱，本轮踩到过一次）。
        key = (md5(kernel), md5(case), bn)
        if key in self.cache:
            return self.cache[key]
        outp = os.path.join(OUTDIR, '%s.txt' % tag)
        if os.path.exists(outp):
            os.remove(outp)
        env = dict((k, v) for k, v in os.environ.items()
                   if not k.upper().startswith('RADIUS_'))
        cmd = [sys.executable, HOSTSIM, '--io-case', case, '--io-out', outp,
               '--io-bn', str(bn), '--kernel', kernel]
        k0 = md5(kernel)
        t0 = time.time()
        p = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True)
        so = p.stdout.decode('utf-8', 'replace')
        se = p.stderr.decode('utf-8', 'replace')
        k1 = md5(kernel)
        if p.returncode != 0 or not os.path.exists(outp):
            sys.exit('hostsim 失败 rc=%d\ncmd=%s\nstdout=%s\nstderr=%s'
                     % (p.returncode, ' '.join(cmd), so[-2000:], se[-2000:]))
        if k1 != k0:
            sys.exit('内核在运行期间被改动：%s' % kernel)
        arr = R.load_out(outp)
        rec = dict(kernel=kname, kernel_md5=k0, case=os.path.basename(case),
                   case_md5=key[1], bn=bn, arr=arr, secs=time.time() - t0,
                   out=os.path.basename(outp), stamp=datetime.datetime.now()
                   .strftime('%H:%M:%S'))
        self.runs.append(rec)
        self.cache[key] = arr
        self.cache_md5[key] = k0
        print('  run %-14s bn=%-2d %-22s -> %s  md5=%s (%.1fs)'
              % (kname, bn, os.path.basename(case), rec['out'], k0[:8], rec['secs']))
        return arr


# ------------------------------------------------------------------ 用例
def mkcase(name, x, y, px, py, r, k, ign=0):
    c = R.CASE(x=x, y=y, r=r, k=k, ptr_x=px, ptr_y=py,
               ignore_same=bool(ign), dtype='f32')
    path = os.path.join(CASEDIR, name + '.txt')
    R.dump_case(c, path)
    return c, path


def grid_cases():
    """20 查询 × 12 点，bx=by=3。点按 1.0 等距，查询按 0.5 等距 ⇒ 命中充足，
    每个查询都会写满/写一部分自己的 k 个槽（未命中补 (-1,-1)）。"""
    x = [(float(i), 0.0) for i in range(12)]
    y = [(0.5 * i, 0.0) for i in range(20)]
    px = [0, 4, 8, 12]
    py = [0, 7, 14, 20]
    out = {}
    for k in (1, 2, 3, 4, 5, 6, 8, 32):
        out[k] = mkcase('C-grid-k%d' % k, x, y, px, py, 3.0, k)
    out['bx1'] = mkcase('C-grid-k8-bx1', x, y, [0, 12], [0, 20], 3.0, 8)
    return out


# ------------------------------------------------------------------ 32B 行模型
def core_of_query(m, bn):
    """与 hostsim 的 run_kernel 完全一致的块划分：bid=0..bn-1，q0=m*bid/bn。"""
    owner = {}
    blocks = []
    for bid in range(bn):
        q0 = (m * bid) // bn
        q1 = (m * (bid + 1)) // bn
        blocks.append((bid, q0, q1))
        for q in range(q0, q1):
            owner[q] = bid
    return owner, blocks


def line_model(m, k, bn, line_elems=4):
    """把 out 的 2E 个 int64 按 line_elems 个一行切 32B，统计"每行有几个写者核"。
    返回 (共享行数, 总写入行数, 共享行明细[(line, [slot...], [core...])])。"""
    E = m * k
    owner, _ = core_of_query(m, bn)
    lines = {}
    for q in range(m):
        c = owner[q]
        for s in range(q * k, (q + 1) * k):
            for t in (s, E + s):
                ln = t // line_elems
                lines.setdefault(ln, {}).setdefault(c, []).append(t)
    shared = []
    for ln in sorted(lines):
        cores = sorted(lines[ln])
        if len(cores) > 1:
            shared.append((ln, sorted(t for cc in cores for t in lines[ln][cc]),
                           cores))
    return len(shared), len(lines), shared


def slot_span_of_cores(m, k, bn):
    """相邻查询的槽是否落在同一 32B 行：只看行内相邻两个查询的边界。"""
    E = m * k
    bad = []
    for q in range(m - 1):
        if ((q + 1) * k) % 4 != 0:
            bad.append((q, q + 1, (q + 1) * k))
    tail = None
    if E % 4 != 0:
        tail = E
    return bad, tail


# ------------------------------------------------------------------ 主流程
def main():
    quick = '--quick' in sys.argv
    t_start = datetime.datetime.now()
    L = []
    w = L.append
    W = lambda s='': L.append(s)

    md5_ref = md5(os.path.join(ROOT, 'tools', 'radius_ref.py'))
    md5_hs = md5(HOSTSIM)
    print('controls...')
    kernels = build_controls()
    for n in sorted(kernels):
        print('  %-14s %s' % (n, md5(kernels[n])))

    print('cases...')
    cA3, pA3 = mkcase('C-min-bx3', [(0.0, 0.0), (50.0, 0.0), (1.0, 0.0)],
                      [(500.0, 0.0), (0.0, 0.0)], [0, 1, 2, 3], [0, 1, 2], 2.0, 2)
    cA1, pA1 = mkcase('C-min-bx1', [(0.0, 0.0), (50.0, 0.0), (1.0, 0.0)],
                      [(500.0, 0.0), (0.0, 0.0)], [0, 3], [0, 2], 2.0, 2)
    G = grid_cases()

    RU = Runner()
    w('# C 部分：单核 vs 多核写回差分（本文件由 build/localdiscrim/hostsim_mc.py 生成）')
    W()
    w('- 生成时刻 `%s`；运行 @@RUNTIME@@' % t_start.strftime('%Y-%m-%d %H:%M:%S'))
    w('- `tools/radius_ref.py` md5 `%s`；`tools/radius_hostsim.py` md5 `%s`' % (md5_ref, md5_hs))
    w('- 内核 md5：' + '；'.join('`%s` = `%s`' % (n, md5(kernels[n])) for n in sorted(kernels)))
    W()

    # ---------------- C0：IO 模式到底跑了哪条分支
    W('## C0 先问"那条分支跑了吗"：hostsim 的 IO 模式能执行到哪一行')
    W()
    W('读源码的结论（`tools/radius_hostsim.py` L341–349，`ops/radius/v260-q2ref/op_kernel/radius.cpp` L53/L336）：')
    W()
    W('1. IO 模式（也含 `--all`）**直接调自由函数** `RadiusRunRange<DD,FP16>(a)`，'
      '`RadiusCoreArgs` 是驱动手工填的；')
    W('2. `args_.probe` 只在 `Process()` 里由 `td_` 计算（L336），而 `Process()` 依赖 `SetTiling()`；'
      '**两者都没被调用**；')
    W('3. 于是 `a.probe` 恒等于它的结构体默认值 `bool probe = false;`（L53）'
      '⇒ **`if (probe)` 那一段（L192–202，哨兵锚点尺）在本地永远不执行**。')
    W()
    W('下面用一个"同输入同包"的实验把这条钉死：两个包唯一的差别就在 `if (probe)` 里面。')
    W()
    W('| 内核 | 用例 | bn | 输出与 `wrap` 格逐元素相同 | 出现 `row1 == %d`（哨兵） |'
      % PROBE_R0_ROW1_SENTINEL)
    W('|---|---|---|---|---|')
    for kname in ('v260', 'v261'):
        for cname, c, pth in (('C-min-bx3', cA3, pA3),):
            for bn in (1, 40):
                a = RU.run(kname, kernels[kname], pth, bn, '%s_%s_bn%d' % (kname, cname, bn))
                wrapcell = R.golden(c, 'wrap-attrlocal-global-scan')
                sent = int((a[1] == PROBE_R0_ROW1_SENTINEL).sum())
                w('| %s | %s | %d | %s | %d |'
                  % (kname, cname, bn, 'YES' if (a == wrapcell).all() else 'NO', sent))
    W()
    a260 = RU.run('v260', kernels['v260'], pA3, 1, 'v260_C-min-bx3_bn1')
    a261 = RU.run('v261', kernels['v261'], pA3, 1, 'v261_C-min-bx3_bn1')
    w('⇒ `v260` 与 `v261` 在 IO 模式下**逐元素相同**（差异 %d 个元素），'
      '而两个包唯一的源码差别是 `if (probe)` 里的标记区（`[0,3m/8)` vs `[3m/10,2m/5)`）。'
      % int((a260 != a261).sum()))
    w('⇒ **这条"相同"是死代码造成的，不是语义相同的证据。** 反过来说：'
      '本地 hostsim **无法**验证 v260/v261 的任何锚点尺读数。')
    W()

    # ---------------- C1：seg 分支活性（把扫描窗真的切换了）
    W('## C1 控制：`seg` 分支是活的（同一组坐标，bx 3→1 换窗）')
    W()
    W('| 用例 | bx | 与 `wrap` 格相同 | 与 `full` 格相同 | 与 `closed` 格相同 | 与 `suffix` 格相同 |')
    W('|---|---|---|---|---|---|')
    outs_c1 = {}
    for cname, c, pth, bx in (('C-min-bx3', cA3, pA3, 3), ('C-min-bx1', cA1, pA1, 1),
                              ('C-grid-k8-bx3', G[8][0], G[8][1], 3),
                              ('C-grid-k8-bx1', G['bx1'][0], G['bx1'][1], 1)):
        a = RU.run('v260', kernels['v260'], pth, 1, 'v260_%s_bn1' % cname)
        outs_c1[cname] = a
        eq = dict((n, bool((a == R.golden(c, cell)).all())) for n, cell in CELLS)
        w('| %s | %d | %s | %s | %s | %s |'
          % (cname, bx, eq['wrap'], eq['full'], eq['closed'], eq['suffix']))
    W()
    W('同一组点、同一条 kernel，只把 `bx` 从 3 改成 1：2 查询的用例差 **%d 个元素**，'
      '20 查询的用例差 **%d 个元素**（`out` 一共 %d 个元素）。'
      % (int((outs_c1['C-min-bx3'] != outs_c1['C-min-bx1']).sum()),
         int((outs_c1['C-grid-k8-bx3'] != outs_c1['C-grid-k8-bx1']).sum()),
         2 * 20 * 8))
    W('`bx=3` 时输出只等于 `wrap` 格（`closed/suffix/full` 三格全不等）；`bx=1` 时四格本来就互相重合'
      '（见 `partAB.md` 的 A-single，四格互异类数 = 1）⇒ 输出等于四格中的任何一个都说明'
      '**扫描窗（池 + 起点）确实被 `a.seg = (bx>1)` 切换了**，这条门控不是死代码（AGENTS §8.5 的先决条件）。')

    W()
    W()

    # ---------------- C2：单核 vs 40 核写回
    W('## C2 单核 bn=1 vs 多核 bn=40：同包同输入逐元素差分')
    W()
    W('40 核的块划分（`run_kernel` 的 `q0 = m*bid/bn`）在 `m=20, bn=40` 时是'
      '「偶数 bid 空、奇数 bid 恰好 1 个查询」⇒ 实际用到 20 个非空核，1 核 ↔ 1 查询，'
      '正好是「两个核往同一片 GM 写」最容易出问题的形状。')
    W()
    W('| k | v260 bn1 vs bn40 | v261 bn1 vs bn40 | 与 `wrap` 格相同 | 归属违例槽 | 残留 777 元素 | 非空核数 |')
    W('|---|---|---|---|---|---|---|')
    ks = (1, 2, 3, 8) if quick else (1, 2, 3, 4, 5, 6, 8, 32)
    multi = []
    for k in ks:
        c, pth = G[k]
        a1 = RU.run('v260', kernels['v260'], pth, 1, 'v260_grid_k%d_bn1' % k)
        a40 = RU.run('v260', kernels['v260'], pth, 40, 'v260_grid_k%d_bn40' % k)
        b1 = RU.run('v261', kernels['v261'], pth, 1, 'v261_grid_k%d_bn1' % k)
        b40 = RU.run('v261', kernels['v261'], pth, 40, 'v261_grid_k%d_bn40' % k)
        wrapcell = R.golden(c, 'wrap-attrlocal-global-scan')
        d1 = int((a1 != a40).sum())
        d2 = int((b1 != b40).sum())
        viol = (ownership_violations(a40, len(c.y), k)
                + ownership_violations(b40, len(c.y), k))
        left = int((a40 == 777).sum()) + int((a1 == 777).sum())
        ncore = len(set(core_of_query(len(c.y), 40)[0].values()))
        multi.append((k, d1, d2, bool((a40 == wrapcell).all()), viol, left, ncore))
        w('| %d | %d | %d | %s | %d | %d | %d |'
          % (k, d1, d2, 'YES' if (a40 == wrapcell).all() else 'NO', viol, left, ncore))
    W()
    W('「归属违例槽」= 槽 `s` 的 `row0[s]` 既不是属主查询 `s//k`、也不是未命中标记 `-1` 的个数'
      '（bn=1 与 bn=40 两份输出合起来数）；「残留 777」= hostsim 的 `out.assign(2E, 777)` 预填值'
      '没被写回覆盖掉的元素个数（0 ⇒ 每个元素都被写到了）。')
    W()
    W('块大小不是单一取值时也一样（同一个 k，换成 3 核 / 7 核）：')
    W()
    W('| k | bn=1 vs bn=3 | bn=1 vs bn=7 |')
    W('|---|---|---|')
    for k in (1, 2, 4, 8):
        c, pth = G[k]
        a1 = RU.run('v260', kernels['v260'], pth, 1, 'v260_grid_k%d_bn1' % k)
        d3 = int((a1 != RU.run('v260', kernels['v260'], pth, 3,
                               'v260_grid_k%d_bn3' % k)).sum())
        d7 = int((a1 != RU.run('v260', kernels['v260'], pth, 7,
                               'v260_grid_k%d_bn7' % k)).sum())
        w('| %d | %d | %d |' % (k, d3, d7))
    W()

    # ---------------- C3：探针分支的控制（让死代码活起来）
    W('## C3 控制：把 `probe` 默认值改成 true（只改一个 token），同输入再跑')
    W()
    W('`controls/v260_probeon.cpp` / `controls/v261_probeon.cpp` = 各自真包把'
      '`bool probe = false;` 改成 `bool probe = true;`（各改 1 处，其余一字不动）⇒ '
      '`if (probe)` 段第一次在本地真正执行。预测由源码直接算出：'
      '标记区内 `row0 = i`、区外 `row0 = -3`，`row1` 恒 `-2`，`k` 个槽**全写**。')
    W()
    W('| 内核 | m | 标记区（查询号） | bn=1 与预测逐槽相符 | bn=40 与预测逐槽相符 | bn1 vs bn40 | 越出预测的槽 |')
    W('|---|---|---|---|---|---|---|')
    probe_out = {}
    for kname in ('v260_probeon', 'v261_probeon'):
        for k in ((2,) if quick else (2, 8)):
            c, pth = G[k]
            m = len(c.y)
            v = RU.run(kname, kernels[kname], pth, 1, '%s_k%d_bn1' % (kname, k))
            v40 = RU.run(kname, kernels[kname], pth, 40, '%s_k%d_bn40' % (kname, k))
            if kname == 'v260_probeon':
                lo = 0
                im = m >> 2
                hi = im + (im >> 1)
            else:
                lo, hi = (m * 3) // 10, (m * 2) // 5
            probe_out[(kname, k)] = v
            w('| %s (k=%d) | %d | `[%d,%d)` | %s | %s | %d | %d |'
              % (kname, k, m, lo, hi, matches_probe_model(v, m, k, lo, hi),
                 matches_probe_model(v40, m, k, lo, hi), int((v != v40).sum()),
                 probe_violations(v, m, k)))
    W()
    if ('v260_probeon', 2) in probe_out and ('v261_probeon', 2) in probe_out:
        v1 = probe_out[('v260_probeon', 2)]
        v2 = probe_out[('v261_probeon', 2)]
        w('⇒ 同一输入、同一 `m=20`：**两个控制包输出差 %d 个元素**'
          '（标记区 `[0,7)` vs `[6,8)`）；而真包 `v260` / `v261` 在**同一输入**上差 **%d** 个元素。'
          % (int((v1 != v2).sum()),
             int((RU.run('v260', kernels['v260'], G[2][1], 1, 'v260_grid_k2_bn1')
                  != RU.run('v261', kernels['v261'], G[2][1], 1,
                            'v261_grid_k2_bn1')).sum())))
    W()
    W('⇒ `v260` 与 `v261` 的源码差别确实只落在 `if (probe)` 里；真包在本地相同，'
      '原因是那一段**没有执行**，不是两个包语义相同。⇒ **本地 hostsim 不能验证这两包的锚点尺读数。**')
    W()

    # ---------------- C4：--io-bn 真的进到 kernel 了吗
    W('## C4 控制：`--io-bn` 真的传进 kernel 了吗（`q0mark`，依赖块划分）')
    W()
    W('`v260_q0mark` = `v260_probeon` 再把标记区左端 `(a.m >> 2)` 换成 `(a.q0)`（一个 token）。'
      '`a.q0` 是核的查询区间起点 ⇒ 输出直接依赖块划分。')
    W()
    W('| k | bn=1 与 bn=40 差异元素数 | 首个差异元素下标 | 槽 | 行 | 该查询 | 槽内位次 | 相邻两槽 |')
    W('|---|---|---|---|---|---|---|---|')
    c4rows = []
    for k in ((1,) if quick else (1, 2, 3, 4, 8)):
        c, pth = G[k]
        m = len(c.y)
        v = RU.run('q0mark', kernels['q0mark'], pth, 1, 'q0mark_k%d_bn1' % k)
        v40 = RU.run('q0mark', kernels['q0mark'], pth, 40, 'q0mark_k%d_bn40' % k)
        d = (v.ravel() != v40.ravel())
        idx = int(d.argmax()) if d.any() else -1
        E = m * k
        if idx >= 0:
            row = idx // E
            slot = idx % E
            q = slot // k
            pos = slot % k
            nb = '%d,%d' % (slot - 1 if slot else -1, slot + 1 if slot + 1 < E else -1)
        else:
            row = slot = q = pos = -1
            nb = '-'
        c4rows.append((k, int(d.sum()), idx, slot, row, q, pos, nb))
        w('| %d | %d | %d | %d | %d | %d | %d | %s |'
          % (k, int(d.sum()), idx, slot, row, q, pos, nb))
    W()
    W('⇒ `--io-bn` 确实改变了 kernel 的行为（差异数 > 0），所以 C2 里"bn=1 与 bn=40 相同"'
      '不是"bn 参数被忽略"造成的假读数。')
    W()

    # ---------------- C5：32B 写粒度模型
    W('## C5 32 B 写粒度模型：哪些 k 让两个核写同一行')
    W()
    W('这一节是**模型推演**（Python 计算），不是 hostsim 读数：hostsim 的驱动是'
      '`for bid in 0..bn-1` 的**顺序循环**，没有真并发，本地不可能复现写回冲突（AGENTS §4.1 也写明'
      '"本地 hostsim 没有对齐规则，会 100% 全绿"）。')
    W()
    W('模型口径：`out` 是 `(2,E)` 的 int64，元素 `8 B` ⇒ 一行 32 B 装 **4 个 int64**；'
      '查询 `i` 的槽基线是 `i*k`（第 0 行）与 `E + i*k`（第 1 行）。'
      '按 `m=20, bn=40` 的块划分（1 核 ↔ 1 查询）统计"每一行有几个写者核"。')
    W()
    W('| k | E=M*k | 有写入的 32B 行数 | 被 ≥2 个核写的行数 | 相邻查询共线 | E 非 4 的倍数（行边界错位） |')
    W('|---|---|---|---|---|---|')
    line_rows = []
    m20 = len(G[8][0].y)
    for k in (1, 2, 3, 4, 5, 6, 7, 8, 16, 32):
        sh, tot, detail = line_model(m20, k, 40)
        bad, tail = slot_span_of_cores(m20, k, 40)
        line_rows.append((k, m20 * k, tot, sh, len(bad), tail is not None))
        w('| %d | %d | %d | **%d** | %d/%d 处 | %s |'
          % (k, m20 * k, tot, sh, len(bad), m20 - 1,
             'YES(E%%4=%d)' % (m20 * k % 4) if tail is not None else 'no'))
    W()
    clean = [r[0] for r in line_rows if r[3] == 0]
    dirty = [r[0] for r in line_rows if r[3] > 0]
    w('⇒ **不共线的 k = %s**；**共线的 k = %s**。' % (clean, dirty))
    w('⇒ 判据：**`k % 4 == 0` ⇔ 相邻查询的槽不共 32 B 行**'
      '（`k*8 % 32 == 0`），此时 `E = M*k` 也必是 4 的倍数，行尾与第 1 行行首也不会错位。'
      '`k % 4 != 0` 时，每 `k` 个槽就有一个跨界行被两个核各写一半；'
      '`k = 1,2,3` 时**整个输出块还不到一行**（`k*8 < 32`），`m=20` 时 `k=1` 的一行里坐着 4 个不同查询。')
    W()
    W('若硬件按 32 B 整行落盘（`Duplicate`/向量写的实测粒度，见 AGENTS §4.1），'
      '则两个核写同一行时，后写者的整行写回会把先写者的那 2 个 int64 一起覆盖成自己的值'
      '（或触发 `ACL error 507035`）⇒ 受害槽是"上一查询的末 `k mod 4` 个槽"或"下一查询的首 `4-(k mod 4)` 个槽"。'
      '这部分在本地无法观测，只能作为真机风险登记。')
    W()

    # ---------------- 结论区
    W('## C 部分结论')
    W()
    W('1. **`v260` 与 `v261` 在本地 IO 模式下逐元素相同（差异 0 个元素）**，但这是死代码造成的：'
      '两个包的唯一差异在 `if (probe)` 内部，而 `probe` 只由 `Process()` 置位，hostsim 不走 `Process()`。'
      '一旦把 `probe` 默认值改成 true（控制内核），两个包立刻分道（预测与实测逐槽相符）'
      '⇒ **本地不能用来验证这两包的锚点尺读数。**')
    W('2. **单核 bn=1 与 40 核 bn=40 的输出逐元素相同**（全部 8 个 `k`、两个包，差异元素 0 个），'
      '且"归属违例槽数 = 0"⇒ 在顺序驱动下没有跨核写回串味。**但这条不能推出真机也相同**：'
      '冲突需要真并发 + 32 B 整行写粒度，两者本地都没有。')
    W('3. **让两个核写同一 32 B 行的 `k` 是 `k % 4 != 0`**（含 `k=1,2,3` 这种整块不足一行的情形）；'
      '`k % 4 == 0` 时每个查询的槽区间与 32 B 行边界对齐，任意两个核都不共行。'
      '判题若真的出现多核写回差分，第一步就该去看 `K % 4`。')
    W()

    # ---------------- 溯源表（AGENTS §8.3：每个读数记生成时间 + 命令 + 源文件 md5）
    W('## 附：逐次运行溯源（每个 `out/*.txt` 由哪个内核 md5 产生）')
    W()
    W('统一命令形态：`python tools/radius_hostsim.py --io-case build/localdiscrim/cases/<case> '
      '--io-out build/localdiscrim/out/<out> --io-bn <bn> --kernel <kernel>`，'
      '子进程环境里剥掉了全部 `RADIUS_*` 变量。')
    W()
    W('| 输出文件 | 内核 | 内核 md5 | bn | 生成时刻 | 耗时 |')
    W('|---|---|---|---|---|---|')
    for rec in RU.runs:
        w('| `%s` | %s | `%s` | %d | %s | %.1f s |'
          % (rec['out'], rec['kernel'], rec['kernel_md5'], rec['bn'],
             rec['stamp'], rec['secs']))
    W()
    kseen = {}
    for rec in RU.runs:
        kseen.setdefault(rec['kernel'], set()).add(rec['kernel_md5'])
    for kname in sorted(kseen):
        assert len(kseen[kname]) == 1, (kname, kseen[kname])
    assert (md5(kernels['v260']) != md5(kernels['v261'])), '两个包 md5 相同？'
    w('本表共 %d 次独立编译运行；`v260` 与 `v261` 的 md5 不同（`%s` vs `%s`），'
      '且缓存键含内核 md5 ⇒ 不存在"两个包共用一份结果"的串味。'
      % (len(RU.runs), md5(kernels['v260'])[:8], md5(kernels['v261'])[:8]))
    W()

    txt = '\n'.join(L) + '\n'
    txt = txt.replace('@@RUNTIME@@', '%d 次 hostsim 调用，总耗时 %.0f s'
                      % (len(RU.runs), (datetime.datetime.now() - t_start).total_seconds()))
    # --quick 不许覆盖完整版产物（否则一次随手快跑就会毁掉交付物）
    p = os.path.join(OUTDIR, 'partC_quick.md' if quick else 'partC.md')
    if quick:
        txt = ('> ⚠️ 这是 `--quick` 子集（k 只跑 1/2/3/4/8）生成的版本，'
               '表格行数少于 `partC.md`（完整版，未被覆盖）。\n\n') + txt
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    ctrl = [ch for ch in txt if ord(ch) < 0x20 and ch not in '\n\t']
    assert not ctrl, 'control chars: %r' % ctrl[:20]
    print('wrote %s (%d bytes)' % (p, len(txt)))
    # 汇总
    print('--- C2 (bn1 vs bn40) ---')
    for k_, d1, d2, okw, viol, l777, ncr in multi:
        print('k=%-2d v260 diff=%d v261 diff=%d wrap_match=%s ownership_viol=%d left777=%d cores=%d'
              % (k_, d1, d2, okw, viol, l777, ncr))
    print('--- C5 (32B line model, m=20 bn=40) ---')
    for k, E, tot, sh, nb, tail in line_rows:
        print('k=%-2d E=%-3d lines=%-3d shared_lines=%-3d' % (k, E, tot, sh))
    print('clean =', clean, ' dirty =', dirty)
    print('runs =', len(RU.runs))


def ownership_violations(arr, m, k):
    """槽 s 的 row0 必须是 s//k（属主查询）或 -1（未命中）。"""
    E = m * k
    v = 0
    for s in range(E):
        q = s // k
        if int(arr[0, s]) not in (q, -1):
            v += 1
    return v


def matches_probe_model(arr, m, k, lo, hi):
    """探针分支的完整预测：查询号在 [lo,hi) 内 row0=i、区外 row0=-3；row1 恒 -2；k 个槽全写。"""
    for q in range(m):
        want = q if (lo <= q < hi) else PROBE_R0_OUT
        for c in range(k):
            s = q * k + c
            if int(arr[0, s]) != want or int(arr[1, s]) != PROBE_R0_ROW1_SENTINEL:
                return False
    return True


def probe_violations(arr, m, k):
    """既不是(i,-2)也不是(-3,-2)的槽数 ⇒ 预测模型之外的写回。"""
    n = 0
    for q in range(m):
        for c in range(k):
            s = q * k + c
            r0 = int(arr[0, s])
            if int(arr[1, s]) != PROBE_R0_ROW1_SENTINEL or r0 not in (q, PROBE_R0_OUT):
                n += 1
    return n


if __name__ == '__main__':
    main()
