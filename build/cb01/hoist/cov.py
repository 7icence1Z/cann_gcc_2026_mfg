# -*- coding: utf-8 -*-
"""`v1430-c6gate` 的**执行级**插桩报告（新建脚本，不是常设门禁；只写 `build/cb01/c6gate/`）。

## 为什么是"执行级"而不是"布尔级"
`v1390-rowwide` 的 `cov.py` 报的是 `rowOK` 这个**布尔量的值**。本包的病灶恰恰在这里：
`rowOK` 的两处**读点**（L1353 选 `GatherMask` 的 src、L1389 选命中写路径）**都在 `if (!segGate)` 里面**
（L1329 / L1468）。`segGate == true` 的 chunk 根本走不到它们 ⇒ 把 `!segGate` 从 `rowOK` 里删掉，
**改的是布尔量的值，不是任何一条被执行的分支**。所以本脚本的主判据是"**哪条写路径真跑了**"：

  - `seg`    分段压实路（`segGate == true` 那一支，L1476 的段循环）真正写进去的命中数；
  - `m4q/m4slots`  `if (nhx >= 16)` 的 8 槽向量主体（本包想让它跑的东西）真跑的查询数 / 槽数；
  - `head/tail/nhx/oldpair/oldsingle/ignp/igns`  其余写路径的命中数；
  - 逐核 `Σnq == qs1-qs0`、`qscan`、`ntab`、`k`、`sg`。

## 三个变体（行数恒 2362：`par` = v1390，`new` = 本包，`hoist` = 仅诊断）
  - `par`   `ops/radius/v1390-rowwide`（本包的父包，`rowOK` 里带 `!segGate`）
  - `new`   `ops/radius/v1430-c6gate`（交付字节：删掉 `&& (!segGate)`）
  - `hoist` **诊断用，不交付**：把 L1329 的 `if (!segGate) {` 改成 `if (!segGate || rowOK) {`
            ⇒ 让 `segGate` 为真的 chunk（c6）真正走进 `rowOK` 的两处读点。用来回答
            "如果这一项真能生效，能消掉多少次标量存 / 下标取出"。
            只在本脚本的临时 TU 里，`ops/` 一个字节都不动。
  - `rev`   **不单独跑**：本包源码把 `&& (!segGate)` 加回去后与 `par` **逐字节相同**（md5 校验），
            ⇒ 负对照的读数按构造等于 `par`。

## 两趟对齐
`bs` 的最后一项是 `(reinterpret_cast<uint64_t>(a.o0) & 31u) == 0`；本地驱动 `o0` 来自
`std::vector<int64_t>`（16 B 对齐）⇒ 必须把 `o0` 强推 32 B 边界（判题机 `aclrtMalloc` 代用），否则
`bs` 恒假、读数由 malloc 决定。本脚本只跑 `aln` 趟。

## 用法
    python -B build\\cb01\\c6gate\\cov.py [--fast]
退出码 0 = 报告生成成功。
"""
import hashlib
import importlib.util
import io
import os
import subprocess
import sys
import time

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

OUTD = os.path.join(HERE, '_cov')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PKG_PAR = os.path.join(ROOT, 'ops', 'radius', 'v1390-rowwide', 'op_kernel', 'radius.cpp')
PKG_NEW = os.path.join(ROOT, 'ops', 'radius', 'v1430-c6gate', 'op_kernel', 'radius.cpp')
# v1445-hoist 的交付文件：行数比 v1430 多 16（只多注释行）⇒ 不能直接喂 `patch()`
#   （探针按 1-based 行号锚定）。改为在 `hoist` 变体上再叠 `nhx` 门限，并**另做一次代码同源性校验**
#   （`codeid()`：剥掉注释与探针后逐行比对 v1445 与 `_src_hoist.cpp`）。
PKG_HOIST = os.path.join(ROOT, 'ops', 'radius', 'v1445-hoist', 'op_kernel', 'radius.cpp')
GATE = None    # `--gates` 模式：待扫的 `nhx` 门限（1..32）
NLINE = 2362   # 含末尾空行（`split('\n')` 的产物）；`read` 工具的 2361 是内容行数

PFX = '[C6G]'
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


# ================================================================ 探针
PRELUDE = r'''
static long long G_cur[24];
#define GI(k) (G_cur[k])
#define CFMT "[C6G] core qs0=%lld qs1=%lld q=%lld qscan=%lld m4q=%lld m4bulk=%lld m4slots=%lld" \
             " head=%lld tail=%lld nhx=%lld oldpair=%lld olds=%lld ignp=%lld igns=%lld" \
             " seg=%lld seggm=%lld segw=%lld qgm=%lld fill=%lld k=%lld sg=%d bsN=%lld\n"
#define CHUNK_FMT "[C6G] chunk qs0=%lld qs1=%lld qb=%lld nq=%lld nslot=%lld bs=%d burst=%d" \
                  " seg=%d ign=%d sg=%d k=%lld ntab=%lld wok=%d aln=%d rem=%lld nb=%lld\n"
#define ROK_FMT "[C6G] rok qs0=%lld qs1=%lld qb=%lld nq=%lld rok=%d mb=%lld\n"
'''

# (1-based 行号, 必须包含的子串, 在该行**之后**插入的文本)
PATCH_AFTER = [
    (963, ': (int64_t)GrdChunk<DD>::NB;', '    for (int gz = 0; gz < 24; ++gz) { G_cur[gz] = 0; }'
     ' std::fprintf(stderr, "[C6G] enter qs0=%lld qs1=%lld k=%lld r=%d\\n", (long long)qs0,'
     ' (long long)qs1, (long long)a.k, (int)(a.r > 0.0f));'),
    (1301, '&& (a.k > 0) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u);',
     '            { std::fprintf(stderr, ROK_FMT, (long long)qs0, (long long)qs1, (long long)qbase,'
     ' (long long)nq, (int)rowOK, (long long)remain); ++GI(18); }'),
    (1217, '}',
     '        { std::fprintf(stderr, CHUNK_FMT, (long long)qs0, (long long)qs1, (long long)qbase,'
     ' (long long)nq, (long long)nslot, (int)bs, (int)sk.burst, (int)a.seg, (int)a.ignSame,'
     ' (int)segGate, (long long)a.k, (long long)ntab, (int)wOK,'
     ' (int)(reinterpret_cast<uint64_t>(a.o0) & 31u), (long long)remain, (long long)NB);'
     ' ++GI(0); }'),
    (1305, 'if (qfl.GetValue((uint32_t)q) != 0u) { continue; }', '                { ++GI(1); }'),
    (1352, '', '                    { ++GI(16); }'),                        # !segGate 支的 GatherMask
    (1366, 'for (; r + 1 < nh && cntq + 1 < kk; r += 2) {', '                            { ++GI(10); }'),
    (1373, 'for (; r < nh && cntq < kk; ++r) {', '                            { ++GI(11); }'),
    (1392, 'if (nhx >= 16) {', '                                    { ++GI(2); }'),
    (1409, 'for (int64_t r = 0; r < h1; ++r) {', '                                        { ++GI(5); }'),
    (1420, 'if (m4 > 0) {', '                                        { ++GI(3); GI(4) += (long long)m4; }'),
    (1432, 'for (; done < nhx; ++done) {', '                                        { ++GI(6); }'),
    (1443, 'for (int64_t r = 0; r < nhx; ++r) {', '                                        { ++GI(7); }'),
    (1454, 'for (; r + 1 < nh && cntq + 1 < kk; r += 2) {', '                            { ++GI(8); }'),
    (1461, 'for (; r < nh && cntq < kk; ++r) {', '                            { ++GI(9); }'),
    (1476, 'for (int32_t s = 0; s < nseg && cntq < kk; ++s) {', '                        { ++GI(15); }'),
    (1488, 'for (int64_t r = 0; r < nh && cntq < kk; ++r) {', '                                { ++GI(12); }'),
    (1495, 'for (int64_t r = 0; r < nh && cntq < kk; ++r) {', '                                { ++GI(12); }'),
    (1518, 'for (int64_t c = cs; c < kk; ++c) {', '                    { ++GI(17); }'),
]

PATCH_BEFORE = [
    (1482, 'GatherMask(sel, ixseg.ReinterpretCast<int32_t>()', '                        { ++GI(13); }'),
]

PATCH_BEFORE_RET = (
    1556, 'return true;',
    '    std::fprintf(stderr, CFMT, (long long)qs0, (long long)qs1, GI(0), GI(1), GI(2), GI(3), GI(4),'
    ' GI(5), GI(6), GI(7), GI(8), GI(9), GI(10), GI(11), GI(12), GI(13), GI(15), GI(16), GI(17),'
    ' (long long)a.k, (int)segGate, (long long)NB);\n')

HOIST_FROM = '                if (!segGate) {'
TERM_REV = '            const bool rowOK = bs && sk.burst && (!a.seg) && (!a.ignSame) && (!segGate)'

DRV_PAD_OLD = ('    const int64_t PAD = 64;\n'
               '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);')
DRV_PAD_NEW = ('    int64_t PAD = 64;\n'
               '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);\n'
               '    while ((((unsigned long long)(std::uintptr_t)(big.data() + PAD)) & 31u) != 0u)'
               ' { ++PAD; }')


def patch(lines, which):
    out = list(lines)
    isgate = which.startswith('g') and which[1:].isdigit()
    if which == 'hoist' or isgate:
        idx = [k for k, l in enumerate(out) if l.strip() == HOIST_FROM.strip()]
        if len(idx) != 1:
            raise SystemExit('hoist 锚点命中 %d 次' % len(idx))
        out[idx[0]] = out[idx[0]].replace('if (!segGate) {', 'if (!segGate || rowOK) {')
    for ln, need, text in PATCH_AFTER:
        if need and need not in out[ln - 1]:
            raise SystemExit('探针锚点 L%d 内容不符：%r\n  实际：%r' % (ln, need, out[ln - 1]))
        out[ln - 1] = out[ln - 1] + '\n' + text
    for ln, need, text in PATCH_BEFORE:
        if need not in out[ln - 1]:
            raise SystemExit('前置探针锚点 L%d 内容不符：%r' % (ln, out[ln - 1]))
        out[ln - 1] = text + '\n' + out[ln - 1]
    ln, need, text = PATCH_BEFORE_RET
    if need not in out[ln - 1]:
        raise SystemExit('尾部锚点 L%d 内容不符：%r' % (ln, out[ln - 1]))
    out[ln - 1] = text + out[ln - 1]
    if isgate:
        # 只抬/降 `nhx` 门限那一个比较常量（L1392），其余一个字节不动
        t = int(which[1:])
        k = [i for i, l in enumerate(out) if 'if (nhx >= 16) {' in l]
        if len(k) != 1:
            raise SystemExit('门限锚点命中 %d 次' % len(k))
        out[k[0]] = out[k[0]].replace('if (nhx >= 16) {', 'if (nhx >= %d) {' % t)
    return '\n'.join(out)


EXE = {}


def compose(which):
    if which in EXE:
        return EXE[which]
    path = PKG_PAR if which == 'par' else PKG_NEW
    with io.open(path, encoding='utf-8') as f:
        lines = f.read().split('\n')
    if len(lines) != NLINE:
        raise SystemExit('%s 行数 %d != %d（探针行号会错位，拒绝出报告）' % (which, len(lines), NLINE))
    src = patch(lines, which)
    tmp = os.path.join(OUTD, '_src_%s.cpp' % which)
    with io.open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    core = ab.SIM.extract_core(tmp)
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    if drv.count(DRV_PAD_OLD) != 1:
        raise SystemExit('驱动的 PAD 那两行变了：请核对 drv.cpp。')
    drv = drv.replace(DRV_PAD_OLD, DRV_PAD_NEW)
    parts = ['// 自动生成，勿手改（build/cb01/c6gate/cov.py）  变体 %s  探针版  aln 趟' % which,
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim, 'using namespace AscendC;',
             PRELUDE, '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % which)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % which)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('探针版编译失败（%s）' % which)
    EXE[which] = exe
    return exe


# ================================================================ 点云
FAR = 2000.0
BLK = 512


def clustered(n, m, d, j):
    """受控点云（与 v1390 的 cov.py 同源）：每（查询, 块）命中数恰为 `j`。"""
    gx = np.full((n, d), np.float32(FAR), dtype=np.float32)
    per_grp = BLK // j
    centers = []
    for b in range(n // BLK):
        base = b * BLK
        for c in range(per_grp):
            gid = b * per_grp + c
            cx = 8.0 * (gid % 32)
            cy = 8.0 * ((gid // 32) % 32)
            centers.append((cx, cy))
            for e in range(j):
                gx[base + c * j + e, 0] = np.float32(cx)
                gx[base + c * j + e, 1] = np.float32(cy)
    if not centers:
        raise SystemExit('clustered() 需要 n >= 512')
    gy = np.zeros((m, d), dtype=np.float32)
    for q in range(m):
        cx, cy = centers[q % len(centers)]
        gy[q, 0] = np.float32(cx)
        gy[q, 1] = np.float32(cy)
    return gx, gy


def uniform(n, m, d, seed=11, half=4.0, grid=None):
    """均匀云。`grid=0.5` 时量化到 0.5 格点（fp16 逐位可表示）。"""
    rng = np.random.default_rng(seed)
    gx = rng.uniform(-half, half, size=(n, d))
    gy = rng.uniform(-half, half, size=(m, d))
    if grid:
        gx = np.round(gx / grid) * grid
        gy = np.round(gy / grid) * grid
    return gx.astype(np.float32), gy.astype(np.float32)


def mkcase(gx, gy, r, k, dt='f32', ign=False):
    return REF._mk_case(gx, gy, r, k, [0, len(gx)], [0, len(gy)], ignore_same=ign, dtype=dt)


# ================================================================ 跑 + 解析
def parse(err):
    ch, rok, core, ent = [], [], [], []
    for ln in (err or '').split('\n'):
        ln = ln.strip()
        if not ln.startswith(PFX):
            continue
        body = ln[len(PFX):].strip()
        head = body.split(' ', 1)[0]
        kv = {}
        for it in body.split():
            if '=' in it:
                k, v = it.split('=', 1)
                kv[k] = int(v)
        (ch if head == 'chunk' else rok if head == 'rok' else
         core if head == 'core' else ent).append(kv)
    return dict(chunk=ch, rok=rok, core=core, enter=ent)


def _dedup(rows):
    seen, out = set(), []
    for x in rows:
        key = (x['qs0'], x['qs1'], x['qb'], x['nq'])
        if key in seen:
            continue
        seen.add(key)
        out.append(x)
    return out


def run(exe, case, tag, bn):
    out = os.path.join(OUTD, '%s.txt' % tag)
    raw, err = ab.run(exe, case, out, bn)
    if raw is None:
        raise SystemExit('驱动崩溃（%s）：%s' % (tag, (err or '')[:300]))
    d = parse(err)
    if not d['chunk']:
        raise SystemExit('无探针输出（%s）' % tag)
    return raw, d


KEYS = ('q', 'qscan', 'm4q', 'm4bulk', 'm4slots', 'head', 'tail', 'nhx', 'oldpair', 'olds',
        'ignp', 'igns', 'seg', 'seggm', 'segw', 'qgm', 'fill')


def stats(raw, d, m):
    ch = _dedup(d['chunk'])
    rk = _dedup(d['rok'])
    per = {}
    for x in ch:
        per[(x['qs0'], x['qs1'])] = per.get((x['qs0'], x['qs1']), 0) + x['nq']
    bad = [k for k, v in per.items() if v != k[1] - k[0]]
    tot = {k: 0 for k in KEYS}
    for c in d['core']:
        for k in KEYS:
            tot[k] += c.get(k, 0)
    hits = tot['seg'] + tot['head'] + tot['tail'] + tot['nhx'] + tot['oldpair'] + tot['olds'] + \
        tot['ignp'] + tot['igns'] + tot['m4slots']
    return dict(nchunk=len(ch), ncore=len(per), qsum=sum(x['nq'] for x in ch), badcore=bad,
                neval=len(rk), nrem0=sum(1 for x in ch if x['rem'] == 0),
                nbs=sum(1 for x in ch if x['bs']), bscov=sum(x['nq'] for x in ch if x['bs']),
                nrok=sum(1 for x in rk if x['rok']), rokcov=sum(x['nq'] for x in rk if x['rok']),
                nsg=sum(1 for x in ch if x['sg']), bssg=sum(1 for x in ch if x['bs'] and x['sg']),
                ntab=ch[0]['ntab'] if ch else -1, k=ch[0]['k'] if ch else -1,
                sg=ch[0]['sg'] if ch else -1, nb=ch[0]['nb'] if ch else -1,
                chunk_nq=ch, rok_rows=rk, per=per, raw=raw, tot=tot, hits=hits,
                ok=len(per) - len(bad), ncorelines=len(d['core']),
                nenter=len(d['enter']))


# ================================================================ 用例矩阵
SHAPES = {
    'c6-10400': dict(n=4096, m=10400, d=2, k=16, dt='f32', bn=40, half=4.0, grid=None),
    'c6-52k': dict(n=8192, m=52028, d=2, k=16, dt='f32', bn=40, half=4.0, grid=None),
    'c6-256': dict(n=4096, m=10240, d=2, k=16, dt='f32', bn=40, half=4.0, grid=None),
    'c6-257': dict(n=4096, m=10280, d=2, k=16, dt='f32', bn=40, half=4.0, grid=None),
    'c1': dict(n=448, m=75, d=3, k=32, dt='f32', bn=20, half=4.0, grid=0.5),
    'c3': dict(n=20480, m=1250, d=2, k=64, dt='f16', bn=40, half=4.0, grid=0.5),
    'c7': dict(n=448, m=75, d=3, k=32, dt='f16', bn=20, half=4.0, grid=0.5),
}
JS = ['j4', 'j8', 'j15', 'j16', 'j17', 'j32']
RS = ['r0.i0', 'r0.i1', 'r0.1.i0', 'r0.1.i1', 'r0.126.i0', 'r0.126.i1', 'r2.i0', 'r2.i1']
PLAN = [
    ('c6-10400', JS + RS, ('par', 'new', 'hoist')),
    ('c6-52k', ['j16', 'r0.126.i0'], ('par', 'new', 'hoist')),
    ('c6-256', ['j16', 'r0.126.i0', 'r2.i0'], ('par', 'new', 'hoist')),
    ('c6-257', ['j16', 'r0.126.i0', 'r2.i0'], ('par', 'new', 'hoist')),
    ('c1', ['j16', 'r0.126.i0', 'r2.i0'], ('par', 'new')),
    ('c3', ['j16', 'r0.126.i0', 'r2.i0'], ('par', 'new')),
    ('c7', ['j16', 'r0.126.i0', 'r2.i0'], ('par', 'new')),
]


def build_cases(plan):
    cases = {}
    for lbl, keys, _ in plan:
        s = SHAPES[lbl]
        for kk in keys:
            if kk.startswith('j'):
                j = int(kk[1:])
                gx, gy = clustered(s['n'], s['m'], s['d'], j) if s['n'] >= 512 else \
                    uniform(s['n'], s['m'], s['d'], seed=11, half=s['half'], grid=s['grid'])
                r = 1.0
                ign = False
            else:
                body = kk[1:]
                rr, ig = body.split('.i')
                r, ign = float(rr), bool(int(ig))
                gx, gy = uniform(s['n'], s['m'], s['d'], seed=11, half=s['half'], grid=s['grid'])
            cases[(lbl, kk)] = mkcase(gx, gy, r, s['k'], dt=s['dt'], ign=ign)
    return cases


def codeid(which):
    """剥掉注释与探针后，逐行比对**交付文件 v1445-hoist** 与探针版源码 ⇒ 证明"测的就是交付字节"。"""
    a = io.open(PKG_HOIST, encoding='utf-8').read().split('\n')
    b = io.open(os.path.join(OUTD, '_src_%s.cpp' % which), encoding='utf-8').read().split('\n')

    def norm(lines):
        out = []
        for s in lines:
            if ('[C6G]' in s) or ('GI(' in s) or ('G_cur' in s) or ('std::fprintf' in s):
                continue
            t = s.split('//')[0].strip()
            if not t:
                continue
            out.append(t)
        return out
    A, B = norm(a), norm(b)
    if A == B:
        return 'PASS  剥注释/探针后**代码逐行同源**：%d 行' % len(A)
    for i in range(min(len(A), len(B))):
        if A[i] != B[i]:
            return 'FAIL  第 %d 条代码行不同：交付=%r / 探针版=%r  (A=%d B=%d)' \
                % (i + 1, A[i][:66], B[i][:66], len(A), len(B))
    return 'FAIL  行数不同 A=%d B=%d' % (len(A), len(B))


def main():
    global OUTD
    fast = '--fast' in sys.argv
    gates = '--gates' in sys.argv
    if gates:   # 两种模式用不同产物目录：`_par.exe` 等固定文件名不许并发串味（AGENTS §8.3）
        OUTD = os.path.join(HERE, '_covg')
        os.makedirs(OUTD, exist_ok=True)
    t_all = time.time()
    VARS = ('par', 'g1', 'g2', 'g4', 'g8', 'g16', 'g24', 'g32') if gates else ('par', 'new', 'hoist')
    log('== v1445-hoist 执行级插桩：%s ==' % ('`nhx` 门限扫描 ' + '/'.join(VARS) if gates else '`par` / `new` / `hoist`'))
    log('   `par` = v1390-rowwide（seg 支的老路）  `new` = 父包 v1430-c6gate  `hoist`/`gN` = 本包（入口判据扩成 `!segGate || rowOK`）')
    for w, p in (('par', PKG_PAR), ('new', PKG_NEW), ('hoist', PKG_HOIST)):
        b = io.open(p, 'rb').read()
        log('   %-5s %-46s %6d B  lines %d  md5 %s' %
            (w, os.path.relpath(p, ROOT).replace('\\', '/'), len(b), b.count(b'\n'),
             hashlib.md5(b).hexdigest().upper()))
    newl = io.open(PKG_NEW, encoding='utf-8').read().split('\n')
    newl[1299] = TERM_REV
    newl[1295] = newl[1295].replace('五条', '六条')
    rev = '\n'.join(newl).encode('utf-8')
    revmd5 = hashlib.md5(rev).hexdigest().upper()
    parmd5 = hashlib.md5(io.open(PKG_PAR, 'rb').read()).hexdigest().upper()
    log('   负对照：父包 + `&& (!segGate)` 复原 ⇒ md5 %s ；父包的父包 v1390 md5 %s ⇒ %s'
        % (revmd5, parmd5, '逐字节相同（负对照按构造 = par）' if revmd5 == parmd5 else '❌ 不同'))
    for w in VARS:
        t0 = time.time()
        compose(w)
        log('   探针版编译 OK：%-5s（%.1f s）' % (w, time.time() - t0))
    log('   同源性：%s' % codeid('g16' if gates else 'hoist'))

    if gates:
        plan = [('c6-10400', ['j8', 'j15', 'j16', 'r0.126.i0'], VARS),
                ('c6-52k', ['j16', 'r0.126.i0'], ('par', 'g8', 'g16'))]
        if fast:
            plan = [p for p in plan if p[0] != 'c6-52k']
    else:
        plan = [p for p in PLAN if not (fast and p[0] == 'c6-52k')]
    cases = build_cases(plan)
    store = {}

    log('')
    log('== ① 逐格表（"覆率A"=布尔 `rowOK` 的覆盖；"覆率B"=**真进 m4 向量主体**的覆盖）==')
    log('   %-10s %-11s %-5s %6s %6s %7s %7s %7s %7s %6s %8s %7s %8s %8s %8s %s'
        % ('fixture', 'density', 'var', 'chunk', 'rem0', 'bs真', 'sg真', 'bs∧sg', '求值',
           'rowOK真', 'rowOK覆盖', '覆率A', 'm4查询', 'm4槽', '命中数', 'Σnq==m / 核ok'))
    for lbl, keys, vars_ in plan:
        s = SHAPES[lbl]
        m = s['m']
        for kk in keys:
            for w in vars_:
                raw, d = run(compose(w), cases[(lbl, kk)], '%s.%s.%s' % (lbl, kk, w), s['bn'])
                st = stats(raw, d, m)
                store[(lbl, kk, w)] = st
                log('   %-10s %-11s %-5s %6d %6d %7d %7d %7d %7d %6d %8d %6.1f%% %8d %8d %8d %s'
                    % (lbl, kk, w, st['nchunk'], st['nrem0'], st['nbs'], st['nsg'], st['bssg'],
                       st['neval'], st['nrok'], st['rokcov'],
                       100.0 * st['rokcov'] / m if st['neval'] else 0.0, st['tot']['m4q'],
                       st['tot']['m4slots'], st['hits'],
                       '%s / %d' % ('OK' if (st['qsum'] == m and not st['badcore']) else
                                    '❌%d' % st['qsum'], st['ok'])))
            log('   ' + '-' * 126)

    log('')
    log('== ② 写路径分解（本跑总量；"标量存"= RadiusPut2 次数 x 2，"下标取出"= 同一次数）==')
    log('   %-10s %-11s %-5s %8s %8s %8s %8s %8s %8s %8s %8s %8s %8s %8s'
        % ('fixture', 'density', 'var', 'qscan', '逐命中', '掩码字', 'm4槽', 'GatherMask',
           '头段', '尾段', 'nhx支', '老路', 'ign支', '空槽填'))
    for lbl, keys, vars_ in plan:
        for kk in keys:
            if kk not in ('j16', 'r0.126.i0', 'r2.i0', 'r0.i0'):
                continue
            for w in vars_:
                st = store[(lbl, kk, w)]
                t = st['tot']
                log('   %-10s %-11s %-5s %8d %8d %8d %8d %8d %8d %8d %8d %8d %8d %8d'
                    % (lbl, kk, w, t['qscan'], st['hits'], t['segw'], t['m4slots'],
                       t['seggm'] + t['qgm'], t['head'], t['tail'], t['nhx'],
                       t['oldpair'] + t['olds'], t['ignp'] + t['igns'], t['fill']))
            log('   ' + '-' * 126)

    log('')
    log('== ③ 输出逐字节对拍（`new`/`hoist` vs `par`；token 级，含扫描序）==')
    bad = 0
    for lbl, keys, vars_ in plan:
        for kk in keys:
            a = store[(lbl, kk, 'par')]['raw']
            for w in vars_:
                if w == 'par':
                    continue
                r = ab.cmp_bytes(a, store[(lbl, kk, w)]['raw'])
                if r != 'OK':
                    bad += 1
                    log('   ❌ %-10s %-11s %-5s %s' % (lbl, kk, w, r))
    log('   %s（不一致格数 %d；`hoist` 只在 segGate 为真的格上与 `new` 不同）'
        % ('全部逐字节相同' if bad == 0 else '有差异', bad))

    log('')
    log('== ④ chunk 数：每核 chunk 数（父包步长 512 → 本包步长 WSLOT/kk=256）==')
    for lbl, keys, vars_ in plan:
        s = SHAPES[lbl]
        for w in ('par', 'new'):
            st = store.get((lbl, 'j16', w))
            if st is None:
                continue
            per = {}
            for x in st['chunk_nq']:
                per.setdefault((x['qs0'], x['qs1']), []).append(x['nq'])
            seqs = ['+'.join(map(str, v)) for v in list(per.values())[:3]]
            log('   %-10s %-4s chunk 总数 %-5d 每核最多 %d 个；前 3 核 nq 序列：%s  （ntab=%d k=%d NB=%d）'
                % (lbl, w, st['nchunk'], max(len(v) for v in per.values()), ', '.join(seqs),
                   st['ntab'], st['k'], st['nb']))

    rep = 'GATE_SCAN.txt' if gates else 'COV_REPORT.txt'
    with io.open(os.path.join(HERE, rep), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    log('')
    log('报告已落盘：build/cb01/hoist/%s   总耗时 %.1f s' % (rep, time.time() - t_all))
    return 0


if __name__ == '__main__':
    sys.exit(main())
