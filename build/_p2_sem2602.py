# -*- coding: utf-8 -*-
"""v2602-mbgolden 的本地语义检查（**只证语义，不证性能**）。

为什么必须自建：build/_suite_vec.py 的 29 个用例**全是 bx=by=1**，对本炮的唯一变量
（多批 seg=true 的写序）零覆盖；而 pre_submit 的 hostsim 只抽标量段且不设 a.seg。
本脚本复用 build/research/2dtile 的真语义脚手架（shim2dt.h 的 GM/UB/Gather 都是真实现），
把**待提交包 op_kernel/radius.cpp 的 [CORE] 段原样**编进 TU，并由 drv 的 `probe`/`bhead`
命令行参数直接驱动「旧参数组」与「新参数组」，逐元素对拍：

  S 列（安全）：bx=by=1 的全部 8 格形态 × {旧参数组 gainst 新参数组} ⇒ 必须逐元素相同
                （这就是「c1/c3-c7 不动」的机器证据，含 bn=1 与 bn=40 两种拓扑）
  F 列（修复）：多批稀疏 fixture，新参数组 vs 「候选池 = 本批命中 ++ 全数组命中」模型
                并同时给出旧参数组 vs 同一模型，用来看本炮有没有**鉴别力**
  G 列（诊断）：by > bx（b >= bx 越界查询）在三种候选模型下的读数，只记录不发散

用法: python -B build\\_p2_sem2602.py
输出: build/_p2_sem2602.log（UTF-8 + LF）
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np

DBT = os.path.join(HERE, 'research', '2dtile')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v2602-mbgolden', 'op_kernel', 'radius.cpp')
GXX = r'C:\mingw64\bin\g++.exe'
OUTD = os.path.join(DBT, '_p2sem2602')
os.makedirs(OUTD, exist_ok=True)
LOG = []


def log(s=''):
    LOG.append(s)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = _load(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'radius_ref')
SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')

# ---------------------------------------------------------------------------
# 1) 把待提交内核的 CORE 段编成一个可执行文件；drv.cpp 去掉 a.qblk 那一行
#    （v324 的 RadiusCoreArgs 没有该成员；本炮不改包，只改驱动副本）
# ---------------------------------------------------------------------------
shim = io.open(os.path.join(DBT, 'shim2dt.h'), encoding='utf-8').read()
drv = io.open(os.path.join(DBT, 'drv.cpp'), encoding='utf-8').read()
drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l and 'a.qblk' not in l)
core = SIM.extract_core(KERNEL)
tu = os.path.join(OUTD, '_tu_v2602.cpp')
parts = [
    '// 自动生成，勿手改（build/_p2_sem2602.py）  v2602-mbgolden',
    SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF, shim,
    'using namespace AscendC;',
    '// 标量列：不定义 RADIUS_HAVE_VEC（本包无向量臂）',
    core, drv,
]
io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
EXE = os.path.join(OUTD, '_v2602.exe')
p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', EXE, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write((p.stdout or '') + (p.stderr or ''))
    raise SystemExit('编译失败')
log('编译 OK: %s  (%d B TU)' % (os.path.basename(EXE), os.path.getsize(tu)))

CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def run(case, bn=1, probe=0, bhead=0, tag='x'):
    REF.dump_case(case, CASE)
    out = os.path.join(OUTD, 'out_%s.txt' % tag)
    q = subprocess.run([EXE, CASE, out, '1', str(bn), '0', str(probe), str(bhead)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if q.returncode != 0:
        return None, (q.stderr or '').strip()
    raw = io.open(out, 'rb').read()
    return raw, (q.stderr or '').strip()


def parse(raw):
    """输出格式: line1=E, line2=row0, line3=row1（int64 十进制）。"""
    txt = raw.decode('utf-8', 'replace').split('\n')
    e = int(txt[0])
    r0 = np.array([int(v) for v in txt[1].split()], dtype=np.int64)
    r1 = np.array([int(v) for v in txt[2].split()], dtype=np.int64)
    assert r0.size == e and r1.size == e, (r0.size, r1.size, e)
    return e, r0, r1


# ---------------------------------------------------------------------------
# 2) 候选池模型：  list = (本批命中 ++ 全数组命中)[:k]，不足补 (-1,-1)
#    mode: 'batch' = 只本批 / 'gold' = 本批++全数组 / 'full' = 只全数组
# ---------------------------------------------------------------------------
def model(case, mode='gold'):
    x, y = REF._as_case_arrays(case)
    n, dim = x.shape[0], x.shape[1]
    m = y.shape[0]
    k = int(case.k)
    px = np.ascontiguousarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.ascontiguousarray(case.ptr_y, dtype=np.int64).reshape(-1)
    if px.size < 2:
        px = np.array([0, n], dtype=np.int64)
    if py.size < 2:
        py = np.array([0, m], dtype=np.int64)
    bx, by = px.size - 1, py.size - 1
    r0 = np.full(m * k, -1, dtype=np.int64)
    r1 = np.full(m * k, -1, dtype=np.int64)
    if n == 0 or k == 0 or not (case.r > 0.0):
        return r0, r1
    r2 = np.float64(np.float32(case.r)) ** 2
    ign = bool(case.ignore_same)
    xs = x.astype(np.float64)
    ys = y.astype(np.float64)
    for i in range(m):
        b = int(np.searchsorted(py, i, side='right')) - 1
        b = max(0, min(by - 1, b))
        d2 = ((xs - ys[i]) ** 2).sum(axis=1)
        hit = d2 <= r2
        if ign and i < n:
            hit[i] = False
        allh = np.nonzero(hit)[0].tolist()
        if mode == 'full':
            cand = allh
        else:
            bb = max(0, min(bx - 1, b))
            bh = [j for j in allh if px[bb] <= j < px[bb + 1]]
            cand = bh if mode == 'batch' else (bh + allh)
        cand = cand[:k]
        for t, j in enumerate(cand):
            r0[i * k + t] = i
            r1[i * k + t] = j
    return r0, r1


def same(u, v):
    return u[-2].tobytes() == v[-2].tobytes() and u[-1].tobytes() == v[-1].tobytes()


def firstdiff(u, v):
    a = np.concatenate([u[-2], u[-1]])
    b = np.concatenate([v[-2], v[-1]])
    d = np.nonzero(a != b)[0]
    return int(d[0]) if d.size else -1


def desc(case):
    x, y = REF._as_case_arrays(case)
    return 'n=%d m=%d d=%d k=%d r=%g bx=%d by=%d %s ign=%d' % (
        x.shape[0], y.shape[0], x.shape[1], case.k, case.r,
        len(np.asarray(case.ptr_x)) - 1, len(np.asarray(case.ptr_y)) - 1,
        case.dtype, int(bool(case.ignore_same)))


# ---------------------------------------------------------------------------
# 3) S 列：单批（bx=by=1）⇒ 新旧参数组必须逐元素相同
# ---------------------------------------------------------------------------
log('')
log('== S 列：bx=by=1 单批，旧参数组 vs 新参数组（必须完全相同） ==')
log('  旧参数组 = SetTiling(probe=!2400sig && !gate322, bhead=gate322) 在单批下的取值：')
log('    2400 签名(c1/c7) ⇒ (0,0)；其余(c2..c6) ⇒ (1,0)')
S_CASES = [
    ('c1-like  2400sig', dict(seed=11, n=1024, m=75, d=2, k=32, r=0.10)),
    ('c2-like  2400sig', dict(seed=12, n=1024, m=75, d=2, k=32, r=0.35)),
    ('c3-like  fp16 k64', dict(seed=13, n=2049, m=40, d=3, k=64, r=0.20, dtype='f16')),
    ('c4-like  n16385', dict(seed=14, n=16385, m=33, d=2, k=64, r=0.06)),
    ('c5-like  n57344', dict(seed=15, n=57344, m=40, d=3, k=64, r=0.03)),
    ('c6-like  n4097 k8', dict(seed=16, n=4097, m=40, d=2, k=8, r=0.05)),
    ('c7-like  2400sig', dict(seed=17, n=1025, m=75, d=3, k=32, r=0.12, dtype='f16')),
    ('dense    r=4', dict(seed=18, n=2049, m=33, d=2, k=8, r=4.0)),
    ('ignSame  same pts', dict(seed=19, n=1025, m=1025, d=2, k=16, r=0.1,
                               ignore_same=True, same_points=True)),
    ('r=0      empty', dict(seed=20, n=4097, m=40, d=2, k=8, r=0.0)),
]
sbad = 0
for name, kw in S_CASES:
    case = REF.gen_case(**kw)
    old_pp = (0, 0) if name.startswith(('c1', 'c7')) else (1, 0)
    new_pp = (0, 1)
    okall = True
    for bn in (1, 40):
        u, eu = run(case, bn=bn, probe=old_pp[0], bhead=old_pp[1], tag='s_old')
        v, ev = run(case, bn=bn, probe=new_pp[0], bhead=new_pp[1], tag='s_new')
        if u is None or v is None:
            log('  %-20s %-58s bn=%-2d RUN-FAIL %s %s' % (name, desc(case), bn, eu[:60], ev[:60]))
            sbad += 1
            okall = False
            continue
        uu, vv = parse(u), parse(v)
        same_ = same(uu, vv)
        if not same_:
            sbad += 1
            okall = False
        log('  %-20s %-58s bn=%-2d 相同=%-5s%s' % (
            name, desc(case), bn, same_,
            '' if same_ else '  首个差异@%d' % firstdiff(uu, vv)))
    # 顺带：新参数组必须等于「只本批」模型？单批下 batch==全数组 ⇒ 三者同
    g = model(case, 'gold')
    u, _ = run(case, bn=1, probe=new_pp[0], bhead=new_pp[1], tag='s_new')
    log('       %-20s 新参数组 vs 候选池模型(gold) = %s' % (name, 'match' if u and same(parse(u), g) else 'MISMATCH'))

log('  S 列结论: %s (%d 处不一致 / %d 个形态)' % ('PASS' if sbad == 0 else 'FAIL', sbad, len(S_CASES)))

# ---------------------------------------------------------------------------
# 4) F 列：多批稀疏 ⇒ 新参数组 vs 候选池模型；并看旧参数组是否也 match（鉴别力）
# ---------------------------------------------------------------------------
log('')
log('== F 列：多批（by==bx），新参数组 vs 候选池模型(gold) ==')
log('   同时给出旧参数组（本批命中数 c 不足 K 时会被写错）的读数，作为本炮的鉴别力证据')
F_CASES = [
    # 名字,            参数,                                    旧参数组(probe,bhead)
    ('mb-f32-k8-sparse', dict(seed=31, n=1024, m=64, d=2, bx=4, k=8, r=0.08), (1, 0)),
    ('mb-f32-k8-dense', dict(seed=32, n=1024, m=64, d=2, bx=4, k=8, r=0.50), (1, 0)),
    ('mb-f32-k32-sparse', dict(seed=33, n=2048, m=64, d=2, bx=8, k=32, r=0.05), (1, 0)),
    ('mb-f32-k63-sparse', dict(seed=34, n=2048, m=96, d=2, bx=8, k=63, r=0.05), (1, 0)),
    ('mb-f16-k8-sparse', dict(seed=35, n=1024, m=64, d=2, bx=4, k=8, r=0.06, dtype='f16'), (1, 0)),
    ('mb-d3-k8-sparse', dict(seed=36, n=1024, m=64, d=3, bx=4, k=8, r=0.10), (1, 0)),
    ('mb-f32-k8-nbig', dict(seed=37, n=131072 + 512, m=64, d=2, bx=4, k=8, r=0.01), (1, 0)),
    ('sig8-bx1-by4-k8', dict(seed=38, n=1024, m=64, d=2, bx=1, by=4, k=8, r=0.08), (0, 1)),
]
fbad = 0
for name, kw, old_pp in F_CASES:
    case = REF.gen_case(**kw)
    g = model(case, 'gold')
    u, eu = run(case, bn=1, probe=0, bhead=1, tag='f_new')
    o, eo = run(case, bn=1, probe=old_pp[0], bhead=old_pp[1], tag='f_old')
    if u is None or o is None:
        log('  %-18s %-56s RUN-FAIL %s %s' % (name, desc(case), eu[:50], eo[:50]))
        fbad += 1
        continue
    uu, oo = parse(u), parse(o)
    new_ok = same(uu, g)
    old_ok = same(oo, g)
    if not new_ok:
        fbad += 1
    # 统计「本批命中数 < K」的查询数，解释差异来自哪
    x, y = REF._as_case_arrays(case)
    log('  %-18s %-56s 新==模型:%-5s 旧==模型:%-5s%s%s' % (
        name, desc(case), new_ok, old_ok,
        '' if new_ok else '  新首个差异@%d' % firstdiff(uu, g),
        '' if old_ok else '  旧首个差异@%d' % firstdiff(oo, g)))
log('  F 列结论: %s (%d 处新参数组 != 模型 / %d 个形态)' % ('PASS' if fbad == 0 else 'FAIL', fbad, len(F_CASES)))

# ---------------------------------------------------------------------------
# 5) G 列：by > bx（存在 b >= bx 的越界查询）—— 只记录，不发散
# ---------------------------------------------------------------------------
log('')
log('== G 列（诊断）：by > bx，越界查询在三种候选模型下的读数 ==')
case = REF.gen_case(seed=41, n=1024, m=96, d=2, bx=2, by=6, k=8, r=0.08)
u, _ = run(case, bn=1, probe=0, bhead=1, tag='g')
uu = parse(u) if u is not None else None
for mode in ('gold', 'batch', 'full'):
    m3 = model(case, mode)
    log('  bx=2 by=6 k=8 n=1024 m=96  新参数组 == 模型(%s): %s' % (
        mode, 'match' if uu and same(uu, m3) else 'MISMATCH@%d' % (firstdiff(uu, m3) if uu else -1)))
log('  (注：kernel 对 b >= bx 的查询把 b 钳到 bx-1，故 gold/batch 两模式在越界查询上同值；')
log('   该轴本炮**没有改动**（RadiusRunRange L387 与 v324 逐字相同），此处只留读数供隐藏格判读。)')

io.open(os.path.join(HERE, '_p2_sem2602.log'), 'w', encoding='utf-8', newline='\n').write('\n'.join(LOG) + '\n')
print('S_BAD=%d F_BAD=%d  (log -> build/_p2_sem2602.log)' % (sbad, fbad))
sys.exit(0 if (sbad == 0 and fbad == 0) else 1)
