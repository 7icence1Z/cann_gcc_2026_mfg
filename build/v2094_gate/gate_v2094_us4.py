# -*- coding: utf-8 -*-
# =====================================================================
# [v2094-us4-qvs-l1-fix] 专项对拍门禁（本包唯一新增门禁；本机 CPU 语义模拟）
#
# 为什么新写：本包 3 处 kernel 改动（L2c 掩码提前 / q-vs 压实段批发射）全在 `RadiusSmallDirect`，
#   现成的 `_suite_vec.py` / `_suite_seg.py` / `_suite_cells.py` / `v1032_pc.py` 都只调
#   `RadiusRunRange<DD,FP16>` 的默认实例 ⇒ 零覆盖。
#   ⚠️ v2094 已把 **L2b（入口延迟读）整块撤回**（T19 c4 WA）⇒ 入口与父包**逐字节相同**。
#
# 三列（同一份驱动，argv 的 mode 选入口，见 `drv2093.cpp`）：
#   A = mode 0  `RadiusRunRange<DD,FP16>`            ← 生产臂（父包默认实例）
#   B = mode 1  复刻 `radius()` 入口快路 + `RadiusSmallDirect<...,entryFull=true>`；decline 则逐位回落 A
#   G = golden  `tools/radius_ref.py` 的 `window='full'` 格 = 朴素全扫 `[0,N)`、升序、全局 j（判题口径）
#
# 两个二进制（**同一份驱动 + 同一份 shim**，只换 kernel 核体）：
#   child  = ops/radius/v2094-us4-qvs-l1-fix/op_kernel/radius.cpp（带 `-DV2093_QVPROBE`）
#   parent = ops/radius/v2072-t11-combo/op_kernel/radius.cpp（不带该宏）
#
# 判据（每条用例都要过）：
#   ① `B(child) ≡ B(parent)` 逐 token —— 直扫臂（含 q-vs 批发射、L2c）输出不许变；
#   ② `A(child) ≡ A(parent)` 逐 token —— 生产臂一个字节都不许动（`RadiusRunSegVecF32` 未碰）；
#   ③ `hit + fb + skip == bn`（每核核账，AGENTS §9 ⑳）；`Σnq == m`（k%8==0 时精确相等）；
#   ④ engage 用例：`B ≡ G`、`fb == 0`、`hit == eff`（**全部有工作的核都进臂**）、`qvm > 0`（q-vs 真跑）；
#      decline 用例：`hit == 0`、`fb == eff`、`B ≡ A`、`by == 1` 时还要 `B ≡ G`。
#   ⑤ 汇总：c1/c7 画像的 `qvm/qvq/qvs` 触发计数必须 > 0（否则"新段没跑"，AGENTS §9 ⑳ 第二例）。
#
# ⚠️ 本脚本**只证语义**。q-vs 省下的屏障值多少 µs，本地一个字都证明不了。
#
# 用法：python -X utf8 -B build/v2094_gate/gate_v2094_us4.py
# 退出码 0 = 全过。
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import difflib
import numpy as np

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = _load(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'radius_ref')
SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')

GXX = r'C:\mingw64\bin\g++.exe'
PKG = {'child': os.path.join(ROOT, 'ops', 'radius', 'v2094-us4-qvs-l1-fix', 'op_kernel', 'radius.cpp'),
       'parent': os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo', 'op_kernel', 'radius.cpp')}
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
SORTSTUB = os.path.join(HERE, '_sortstub.h')
DRV = os.path.join(HERE, 'drv2094.cpp')
EXE = {k: os.path.join(HERE, '_drv2094_%s.exe' % k) for k in PKG}
TU = {k: os.path.join(HERE, '_tu2094_%s.cpp' % k) for k in PKG}
CASE = os.path.join(HERE, '_case2094.txt')
OUTD = os.path.join(HERE, '_out2094')
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


def compose(which):
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(SORTSTUB, 'r', encoding='utf-8') as f:
        sortstub = f.read()          # shim2dt.h 无排序模型 ⇒ 补 v1932 的 Sort32/MrgSort 桩
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = SIM.extract_core(PKG[which])
    parts = [
        '// 自动生成，勿手改（build/v2093_gate/gate_v2094_us4.py）',
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        shim, sortstub,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
    ]
    if which == 'child':
        parts.append('#define V2093_QVPROBE 1')
    # ---- CSR 臂命中计数：在 TU 里给 `RadiusGlobalCSR` 的唯一 `return true` 前插一个自增 ----
    #   ⚠️ 只改**门禁 TU 的文本**，`ops/radius/v2094*/` 一个字节都不动（`src_audit()` 会证明这一点）。
    parts.append('#define V2094_CSRHIT 1')
    parts.append('long long g_v2094_csr_hit = 0;')
    parts += [core, drv]
    with io.open(TU[which], 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    with io.open(TU[which], 'r', encoding='utf-8') as f:
        tu = f.read()
    anchor = ('        SetFlag<HardEvent::MTE3_V>(0);        // 下一批 `Duplicate(row32)`/`Cast(row64)` 前必须等 MTE3 读完\n'
              '        WaitFlag<HardEvent::MTE3_V>(0);\n'
              '    }\n'
              '    PipeBarrier<PIPE_ALL>();\n'
              '    return true;\n'
              '}\n')
    assert tu.count(anchor) == 1, 'RadiusGlobalCSR 的 `return true` 锚点命中 %d 次' % tu.count(anchor)
    tu = tu.replace(anchor, anchor.replace(
        '    return true;\n}\n',
        '    { extern long long g_v2094_csr_hit; ++g_v2094_csr_hit; }\n'
        '    return true;\n}\n'))
    with io.open(TU[which], 'w', encoding='utf-8', newline='\n') as f:
        f.write(tu)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', EXE[which], TU[which]],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % EXE[which])


def run(which, mode, case, bn):
    name, cobj = case
    REF.dump_case(cobj, CASE)
    out = os.path.join(OUTD, '%s_%s_m%d_bn%d.txt' % (which, name, mode, bn))
    p = subprocess.run([EXE[which], CASE, out, str(mode), str(bn), '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    st = {}
    for ln in (p.stderr or '').strip().split('\n'):
        if ln.startswith('CSRHIT '):
            st['csrhit'] = int(ln.split()[1].split('=')[1])
        elif ln.startswith('STAT ') or ln.startswith('PROBE '):
            for it in ln.split()[1:]:
                k, v = it.split('=')
                st[k] = int(v)
        elif ln.startswith('CANARY'):
            raise SystemExit('CANARY 越界: %s' % ln)
    if p.returncode != 0:
        raise SystemExit('运行失败 %s mode=%d case=%s bn=%d: %s' %
                         (which, mode, name, bn, (p.stderr or '').strip()))
    with io.open(out, 'rb') as f:
        return f.read(), st


def cloud(rng, cnt, d, half=400, step=0.5):
    return (rng.integers(-half, half + 1, size=(cnt, d)) * step).astype(np.float32)


def mk(n, m, d, k, r, bx, by, ign=False, dtype='f32', seed=1, px=None, py=None):
    rng = np.random.default_rng(seed)
    gx = cloud(rng, n, d)
    gy = cloud(rng, m, d)
    if px is None:
        px = [int(round(n * i / bx)) for i in range(bx + 1)] if bx > 1 else [0, n]
    if py is None:
        py = [int(round(m * i / by)) for i in range(by + 1)] if by > 1 else [0, m]
    return REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype)


def cmp_tok(a, b):
    ta, tb = a.split(), b.split()
    if len(ta) != len(tb):
        return 'LEN %d/%d' % (len(ta), len(tb))
    bad = sum(1 for x, y in zip(ta, tb) if x != y)
    return 'OK' if bad == 0 else 'DIFF %d tok' % bad


def gold_text(cobj):
    cell = dict(window='full', excl=('attr' if cobj.ignore_same else 'none'),
                jframe='global', order='scan', band='le', trunc='first', slots='global',
                batch='py', start='px', fill=REF.FILL, beyond='full')
    g = REF.golden(cobj, cell)
    e = g.shape[1]
    r0 = ' '.join(str(int(v)) for v in g[0])
    r1 = ' '.join(str(int(v)) for v in g[1])
    return ('%d\n%s\n%s\n' % (e, r0, r1)).encode('utf-8')


# ---------------------------------------------------------------------------
# 用例表： (name, case, bn 列表, expect)
#   expect = 'engage'  ⇒ 直扫臂应当兑现（hit == eff、fb == 0）
#            'decline' ⇒ 闸外（bx > 1 / n>2048 / k>64 / r=0）：hit == 0、fb == eff
# ---------------------------------------------------------------------------
def build_cases():
    C = []
    # ---- c1 画像：fp32 D=3、单批、m=75、bn=20（判题 µs-4 拓扑）----
    for n in (128, 256, 512, 1024, 2048):
        for k in (8, 16, 32, 64):
            C.append(('c1-f32-d3-n%-4d-k%-2d' % (n, k),
                      mk(n, 75, 3, k, 6.0, 1, 1), (20,), 'engage'))
    # ---- c7 画像：fp16 D=3、单批、m=75 ----
    for n in (128, 256, 512, 1024, 2048):
        for k in (8, 16, 32, 64):
            C.append(('c7-f16-d3-n%-4d-k%-2d' % (n, k),
                      mk(n, 75, 3, k, 6.0, 1, 1, dtype='f16'), (20,), 'engage'))
    # ---- c8 画像：fp16 D=2、bx=1、by=2、m=28（判题 c8 形状）----
    for n in (128, 256, 512, 1024):
        C.append(('c8-f16-d2-bx1by2-n%d' % n,
                  mk(n, 28, 2, 16, 6.0, 1, 2, dtype='f16', py=[0, 14, 28]), (14, 20), 'engage'))
    # ---- c2 画像：fp32 D=2、bx=2、by=2、m=28（判题 c2 形状；`bx>1` ⇒ 直扫臂必须 decline）----
    for n in (128, 256, 512, 1024):
        C.append(('c2-f32-d2-bx2by2-n%d' % n,
                  mk(n, 28, 2, 16, 6.0, 2, 2, px=[0, n // 2, n], py=[0, 14, 28]), (14, 20), 'decline'))
    C.append(('c2-f32-d2-bx2by1-k64', mk(1024, 28, 2, 64, 6.0, 2, 1, px=[0, 512, 1024]), (14, 20), 'decline'))

    # ---- 边界：m 扫（本包 L1 的 cap = min(20, ceil(m/2)) 直接作用在 m 上）----
    for m in (1, 2, 3, 19, 20, 21, 24, 28, 39, 40, 41):
        C.append(('edge-m%-3d' % m, mk(1024, m, 3, 32, 6.0, 1, 1), (20,), 'engage'))
    # ---- 边界：k%8 != 0（`entryFull` 的 64 B 接缝支）----
    #   ⚠️ `k % 8 != 0` 的臂还要求 `o1 = o0 + m*k` 也 64 B 对齐 ⇒ `m*k % 8 != 0` 时**必 decline**
    #      （父包既有闸，不是本包引入）：`m=75,k=25 ⇒ m*k=1875` 奇数 ⇒ o1 只 8 B 对齐 ⇒ 闸外。
    C.append(('edge-k25-m64', mk(512, 64, 3, 25, 6.0, 1, 1), (20,), 'engage'))
    C.append(('edge-k25-m75', mk(512, 75, 3, 25, 6.0, 1, 1), (20,), 'decline'))
    C.append(('edge-k31-d2', mk(1024, 64, 2, 31, 6.0, 1, 1), (20,), 'engage'))
    C.append(('edge-k63-d2', mk(1024, 48, 2, 63, 6.0, 1, 1), (20,), 'engage'))
    # ---- 边界：ignSame / r=0 / 空批 / n 非 8 倍数 / 闸外 ----
    C.append(('edge-ign1', mk(512, 75, 3, 32, 6.0, 1, 1, ign=True), (20,), 'engage'))
    C.append(('edge-r0', mk(512, 75, 3, 32, 0.0, 1, 1), (20,), 'decline'))
    C.append(('edge-n65', mk(65, 75, 3, 32, 6.0, 1, 1), (20,), 'engage'))
    C.append(('edge-n127', mk(127, 75, 3, 32, 6.0, 1, 1), (20,), 'engage'))
    C.append(('edge-n130', mk(130, 75, 3, 32, 6.0, 1, 1), (20,), 'engage'))
    C.append(('edge-n1022', mk(1022, 75, 3, 32, 6.0, 1, 1), (20,), 'engage'))
    C.append(('edge-n2043', mk(2043, 75, 3, 32, 6.0, 1, 1), (20,), 'engage'))
    C.append(('edge-n4096', mk(4096, 75, 2, 32, 6.0, 1, 1), (20,), 'decline'))
    C.append(('edge-k65', mk(1024, 75, 2, 65, 6.0, 1, 1), (20,), 'decline'))
    C.append(('edge-empty-ybat', mk(1024, 28, 2, 16, 6.0, 1, 2, dtype='f16', py=[0, 0, 28]),
              (14, 20), 'engage'))
    C.append(('edge-empty-xbat', mk(1024, 28, 2, 16, 6.0, 2, 1, px=[0, 0, 1024]), (20,), 'decline'))
    # ---- 边界：bn（核数）扫 —— L1 改的是 host 的 cap，bn 是它的输出 ----
    C.append(('edge-bn1-m75', mk(512, 75, 3, 32, 6.0, 1, 1), (1,), 'decline'))   # nq=75 ⇒ 容量 decline
    C.append(('edge-bn40-m75', mk(512, 75, 3, 32, 6.0, 1, 1), (40,), 'engage'))
    C.append(('edge-bn40-m28', mk(1024, 28, 2, 16, 6.0, 1, 2, dtype='f16', py=[0, 14, 28]),
              (40,), 'engage'))
    C.append(('edge-bn8-m28', mk(1024, 28, 2, 16, 6.0, 1, 2, dtype='f16', py=[0, 14, 28]),
              (8,), 'engage'))
    return C


def main():
    def done(rc):
        with io.open(os.path.join(HERE, '_log_gate_v2094.txt'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(LOG) + '\n')
        return rc

    os.makedirs(OUTD, exist_ok=True)
    log('=' * 118)
    log('[v2094-us4-qvs-l1-fix] 专项对拍：L1 host cap / L2a spin / L2b 入口延迟读 / L2c 掩码提前 / q-vs 压实段批发射')
    log('  A = RadiusRunRange<DD,FP16>（生产臂）   B = 复刻入口快路 + RadiusSmallDirect（decline ⇒ 回落 A）')
    log('  G = radius_ref window=full（朴素全扫 [0,N)、升序、全局 j = 判题 golden）')
    log('  child = v2094（-DV2093_QVPROBE）；parent = v2072（无该宏）⇒ B/A 两列逐 token 比父包')
    log('=' * 118)
    compose('child')
    compose('parent')
    log('  编译 OK: %s | %s' % (os.path.basename(EXE['child']), os.path.basename(EXE['parent'])))
    log('')
    log('%-22s %-8s %-8s %-8s %-8s %-5s %-5s %-5s %-6s %-8s %s' %
        ('case', 'expect', 'B==Bpar', 'A==Apar', 'B==G', 'hit', 'fb', 'skip', 'nq/m', 'qvb/qvm/qvq', 'note'))
    log('-' * 118)
    nbad = 0
    tot_qvb = 0
    tot_qvm = 0
    tot_qvq = 0
    tot_qvs = 0
    storeA = {}
    bnset = {}
    rows = 0
    for (name, c, bns, expect) in build_cases():
        m_ = len(c.y)
        kk = int(c.k)
        by = len(c.ptr_y) - 1
        g = gold_text(c)
        for bn in bns:
            rawA, stA = run('child', 0, (name, c), bn)
            rawB, stB = run('child', 1, (name, c), bn)
            rawAp, _ = run('parent', 0, (name, c), bn)
            rawBp, _ = run('parent', 1, (name, c), bn)
            storeA[(name, bn)] = rawA
            bnset.setdefault(name, []).append(bn)
            rBBp = cmp_tok(rawB, rawBp)
            rAAp = cmp_tok(rawA, rawAp)
            rBG = cmp_tok(rawB, g)
            rAG = cmp_tok(rawA, g)
            hit = stB.get('hit', 0)
            fb = stB.get('fb', 0)
            sk = stB.get('skip', 0)
            nq = stB.get('nq', 0)
            qvb = stB.get('qvb', 0)
            qvm = stB.get('qvm', 0)
            qvq = stB.get('qvq', 0)
            qvs = stB.get('qvs', 0)
            eff = sum(1 for b in range(bn) if (m_ * b // bn) < (m_ * (b + 1) // bn))
            nqmax = max([(m_ * (b + 1) // bn) - (m_ * b // bn) for b in range(bn)] + [0])
            ok = True
            why = []
            if rBBp != 'OK':
                ok = False
                why.append('B≠Bpar(%s)' % rBBp)
            if rAAp != 'OK':
                ok = False
                why.append('A≠Apar(%s)' % rAAp)
            if hit + fb + sk != bn:
                ok = False
                why.append('核账 hit+fb+skip=%d≠bn=%d' % (hit + fb + sk, bn))
            if expect == 'engage':
                # `k % 8 != 0`（kAli 支）会把 [q0,q1) 按 `qa` 外扩到 8 的倍数 ⇒ 相邻核的区间
                #   在舍入点**首尾相接**，一部分核外扩后 `nq == 0`（由邻核覆盖）⇒ 那里 `hit < eff`
                #   是**正确行为**，判据换成 `hit > 0 ∧ fb == 0 ∧ Σnq == m`（并集覆盖由 B≡G 兜底）。
                if (kk & 7) == 0:
                    if hit != eff:
                        ok = False
                        why.append('hit=%d≠eff=%d' % (hit, eff))
                else:
                    if hit <= 0:
                        ok = False
                        why.append('kAli 支 hit=0')
                if fb != 0:
                    ok = False
                    why.append('fb=%d≠0' % fb)
                if rBG != 'OK':
                    ok = False
                    why.append('B≠G(%s)' % rBG)
                if nq != m_:
                    ok = False
                    why.append('Σnq=%d≠m=%d' % (nq, m_))
                if nqmax >= 2 and qvm <= 0:
                    ok = False
                    why.append('q-vs 未触发')
                note = '直扫臂 ≡ 判题 golden ≡ 父包'
            else:
                if hit != 0:
                    ok = False
                    why.append('闸外却进臂 hit=%d' % hit)
                if fb != eff:
                    ok = False
                    why.append('fb=%d≠eff=%d' % (fb, eff))
                if rBG != 'OK' and by == 1:
                    ok = False
                    why.append('B≠G(%s)' % rBG)
                note = '闸外 fail-closed ✓'
            if by > 1 and rAG != 'OK':
                note += '（生产臂环序≠G，父包既有性质，不判）'
            tot_qvb += qvb
            tot_qvm += qvm
            tot_qvq += qvq
            tot_qvs += qvs
            rows += 1
            nbad += 0 if ok else 1
            log('%-22s %-8s %-8s %-8s %-8s %-5d %-5d %-5d %3d/%-4d %2d/%2d/%-5d %s' %
                ('%s@bn%d' % (name, bn), expect, rBBp, rAAp, rBG, hit, fb, sk, nq, m_,
                 qvb, qvm, qvq, ('✓ ' + note) if ok else ('❌ ' + '；'.join(why))))
    log('')
    log('【bn 不变性】L1 的 cap 只改「开几个核」，不许改输出 ⇒ 同一用例换 bn，A 列必须逐 token 相等')
    nb_bad = 0
    for name in sorted(bnset):
        bnl = bnset[name]
        if len(bnl) < 2:
            continue
        base = bnl[0]
        nan = 0
        for bn in bnl[1:]:
            r = cmp_tok(storeA[(name, bn)], storeA[(name, base)])
            nan += 0 if r == 'OK' else 1
        nb_bad += nan
        log('  %-26s bn=%s  %s' % (name, bnl, 'A 逐 token 相同 ✓' if nan == 0 else '❌ A 随 bn 变'))
    if nb_bad:
        nbad += nb_bad
    log('')
    log('【L1 host 公式复核】纯算术复刻（不是 host 执行；host 侧由 `build/_prefire_check.py` 过语法）')
    log('  %-6s %-7s %-7s %-8s %-8s %-6s  %s' % ('m', 'bn_new', 'bn_old', 'ceil_old', 'ceil_new', 'Δbn', '结论'))
    for m in (0, 1, 2, 3, 19, 20, 21, 24, 28, 39, 40, 41, 75, 87, 512):
        bd0 = 40 if m == 0 else min(40, m)          # host: block_dim = min(AIV=40, m)
        cap_new = 20
        if m < 8192:                                 # !wide_axis（µs 四格的 m*k 远小于 65536）
            halfm = (m + 1) // 2 if m > 0 else 1
            cap_new = halfm if halfm < 20 else 20
            cap_new = cap_new if cap_new >= 1 else 1
        bn_new = max(1, min(bd0, cap_new))
        bn_old = max(1, min(bd0, 20))
        c_old = -(-max(m, 1) // bn_old)
        c_new = -(-max(m, 1) // bn_new)
        log('  %-6d %-6d %-6d %-10d %-10d %-8d %s' %
            (m, bn_new, bn_old, c_old, c_new, bn_old - bn_new,
             '块少 ⇒ 纯赚' if c_new <= c_old and bn_new < bn_old else
             ('不变' if bn_new == bn_old else '机身 +1 档（m≤20 的已知代价面）')))
    log('')
    nbad += csr_section()
    nbad += src_audit()
    nbad += asm_section()
    log('')
    log('汇总：%d 条（用例 × bn）；不合格 %d 条；q-vs 插桩合计 qvb=%d qvm=%d qvq=%d qvs=%d'
        % (rows, nbad, tot_qvb, tot_qvm, tot_qvq, tot_qvs))
    if nbad == 0 and tot_qvm > 0 and tot_qvq > 0:
        log('RESULT: PASS   （B≡Bpar、A≡Apar、engage 用例 B≡G ∧ fb=0 ∧ hit=eff、decline 用例 fail-closed、'
            'q-vs 真跑）')
        return done(0)
    if nbad == 0:
        log('RESULT: FAIL   （q-vs 插桩恒 0：新压实段一次都没跑，"相同"是零证据）')
        return done(1)
    log('RESULT: FAIL   (%d 条不合格)' % nbad)
    return done(1)


# ---------------------------------------------------------------------------
# 【T19 回归专项】SMALL_US==0 ∧ USE_CSR==1（c4/c5 那一支）必须与父包**逐 token 相同**
#   T19 读数：c4 Wrong Answer（precision_ratio 0.994359375）⇒ v2093 的 L2b 已整块撤回。
#   本段直接驱动 `RadiusRunRange<DD,FP16,false,true>`（= `radius<...,0,1>` 的同一个模板实参），
#   bn 必须是 40（kernel 侧 `a.bn != 40` 就不进 CSR），`CSRHIT > 0` 才算"真跑到了 CSR 臂"。
# ---------------------------------------------------------------------------
def build_csr_cases():
    C = [
        ('csr-d2n8k-a', mk(8192, 1024, 2, 32, 6.0, 1, 1, ign=False, dtype='f32', seed=41), False),
        ('csr-d2n8k-b', mk(8192, 1024, 2, 32, 6.0, 1, 1, ign=True, dtype='f32', seed=42), True),
        ('csr-d3n16k-a', mk(16384, 1024, 3, 64, 6.0, 1, 1, ign=False, dtype='f32', seed=43), False),
        ('csr-d3n16k-b', mk(16384, 1024, 3, 64, 6.0, 1, 1, ign=True, dtype='f32', seed=44), True),
        ('csr-d3n16k-f16', mk(16384, 1024, 3, 64, 6.0, 1, 1, ign=True, dtype='f16', seed=45), True),
        ('csr-d2n8k-f16-m2k', mk(8192, 2048, 2, 32, 6.0, 1, 1, ign=False, dtype='f16', seed=46), False),
        ('csr-d2n4k-k8', mk(4096, 1500, 2, 8, 6.0, 1, 1, ign=True, dtype='f32', seed=47), True),
    ]
    return C


def csr_section():
    log('【T19 回归 · `SMALL_US==0` / `USE_CSR==1` 实例】`RadiusRunRange<DD,FP16,false,true>`')
    log('  判据：A(child) ≡ A(parent) 逐 token（硬性）；A ≡ G（硬性）；bn=40（判题拓扑）')
    log('  ⚠️ 本段**不断言 CSR 臂被兑现**：`RadiusGlobalCSR` 的跨核协议靠 `SyncAll`，本地 shim 里它是空操作、')
    log('     40 个 block 是串行跑的 ⇒ 本地跑 CSR 臂得到的是"假的"多核语义，那样的"相同"没有意义。')
    log('     该实例的**机器码零改动**由 `asm_c4.py`（g++ -O2 -S 逐行比对 + 阳性对照）证明。')
    log('%-18s %-7s %-9s %-9s %s' % ('case', 'A==Apar', 'A==G', 'csr/par', 'note'))
    log('-' * 118)
    bad = 0
    for (name, c, ign) in build_csr_cases():
        g = gold_text(c)
        rA, stA = run('child', 2, (name, c), 40)
        rP, stP = run('parent', 2, (name, c), 40)
        rAAp = cmp_tok(rA, rP)
        rAG = cmp_tok(rA, g)
        hC = stA.get('csrhit', 0)
        hP = stP.get('csrhit', 0)
        ok = (rAAp == 'OK') and (rAG == 'OK')
        why = []
        if rAAp != 'OK':
            why.append('A≠Apar(%s)' % rAAp)
        if rAG != 'OK':
            why.append('A≠G(%s)' % rAG)
        bad += 0 if ok else 1
        log('%-18s %-7s %-9s %-9s %s' % (name, rAAp, rAG, '%d/%d' % (hC, hP),
                                         ('ignSame=1 ' if ign else 'ignSame=0 ') + ('✓' if ok else '❌ ' + '；'.join(why))))
    log('  `SMALL_US==0` 段不合格 = %d' % bad)
    return bad


def _brace_guard_reach(src, call_pat, guard_pat):
    """证明 `call_pat` 的每一处出现都在某个 `guard_pat` 的**作用域内**（作用域按花括号配平算）。

    用于 AGENTS §4 的口径：改动的函数只要只被 `if constexpr (SMALL_US)` 包着，`SMALL_US==0` 的
    实例里它就**不会被实例化**（机器码里没有它）。返回 (命中数, 全部在保护内?)。
    """
    lines = src.split('\n')
    calls = [i for i, l in enumerate(lines) if call_pat in l]
    guards = [i for i, l in enumerate(lines) if guard_pat in l]
    if not calls:
        return 0, False
    if not guards:
        return len(calls), False
    ok = True
    for ci in calls:
        inside = False
        for gi in guards:
            if gi >= ci:
                continue
            depth = 0
            opened = False
            for k in range(gi, ci + 1):
                depth += lines[k].count('{') - lines[k].count('}')
                if '{' in lines[k]:
                    opened = True
                if opened and k > gi and depth <= 0:
                    break
            else:
                inside = inside or (opened and depth >= 1)
        ok = ok and inside
    return len(calls), ok


def src_audit():
    """证 `SMALL_US==0` 的实例里「改动的代码全部被裁掉」——逐行核，而不是靠人眼。"""
    log('【源码作用域审计】`SMALL_US == 0` 的实例里，改动的代码必须全部在 `if constexpr` / `#ifdef` 之外可达')
    bad = 0
    with io.open(PKG['child'], 'r', encoding='utf-8') as f:
        child = f.read()
    with io.open(PKG['parent'], 'r', encoding='utf-8') as f:
        parent = f.read()
    cl = child.split('\n')
    pl = parent.split('\n')
    sm = difflib.SequenceMatcher(None, pl, cl, autojunk=False)
    kstart = child.index('bool RadiusSmallDirect(const RadiusCoreArgs &a,')
    kstart = child[:kstart].count('\n')
    rest = child[child.index('bool RadiusSmallDirect(const RadiusCoreArgs &a,'):]
    kend = kstart + [i for i, l in enumerate(rest.split('\n')) if l.startswith('template <')][0]
    probe_a = child[:child.index('#ifdef V2093_QVPROBE')].count('\n')
    _i0 = child.index('#ifdef V2093_QVPROBE')
    # `#endif` 后面还跟着一行空行（探针块整体插入带出的分隔行），一并算进探针窗口
    probe_b = child[:_i0 + child[_i0:].index('#endif')].count('\n') + 2
    out = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        for j in range(j1, j2):
            if not (kstart <= j <= kend or probe_a <= j <= probe_b):
                log('  ❌ 改动落在 `RadiusSmallDirect` / 探针块之外：child L%d  %s' % (j + 1, cl[j][:90]))
                out += 1
    log('  kernel：改动行全部落在 `RadiusSmallDirect`（L%d–L%d）或 `#ifdef V2093_QVPROBE`（L%d–L%d）之内：%s'
        % (kstart + 1, kend + 1, probe_a + 1, probe_b + 1, '✓' if out == 0 else '❌ %d 行越界' % out))
    bad += out
    ncall, guarded = _brace_guard_reach(child, 'RadiusSmallDirect<', 'if constexpr (SMALL_US)')
    log('  `RadiusSmallDirect<...>` 调用点 %d 处，全部在 `if constexpr (SMALL_US)` 作用域内：%s'
        % (ncall, '✓（⇒ `SMALL_US==0` 的 TU 里该函数不被实例化）' if guarded else '❌'))
    if not guarded:
        bad += 1
    # host：只有两处
    hc = PKG['child'].replace(os.path.join('op_kernel', 'radius.cpp'), os.path.join('op_host', 'radius.cpp'))
    hp = PKG['parent'].replace(os.path.join('op_kernel', 'radius.cpp'), os.path.join('op_host', 'radius.cpp'))
    with io.open(hc, 'r', encoding='utf-8') as f:
        hs = f.read()
    with io.open(hp, 'r', encoding='utf-8') as f:
        ps = f.read()
    add = [l for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ps.split('\n'), hs.split('\n'),
                                                               autojunk=False).get_opcodes()
           if tag != 'equal' for l in hs.split('\n')[j1:j2]]
    code = [l for l in add if l.strip() and not l.strip().startswith('//')]
    log('  host：新增非注释代码行 %d 行 = %s' % (len(code), ' | '.join(x.strip() for x in code)))
    must = ['tiling->spin = 0u;', 'if (!wide_axis) {', 'cap = (halfm < 20) ? (int32_t)halfm : 20;']
    miss = [m for m in must if not any(m in l for l in code)]
    if miss:
        log('  ❌ host 缺预期改动：%s' % miss)
        bad += 1
    else:
        log('  host：改动 = L1（`!wide_axis` 的 cap）+ L2a（`tiling->spin = 0u`），无第三处：✓')
    return bad


def asm_section():
    """`SMALL_US==0` 的实例与父包**机器码逐行相同**（含 `radius<>` 入口函数）。

    这是本门禁里唯一能覆盖 `RadiusGlobalCSR` 的证据：本地 shim 的 `SyncAll` 是空操作，跑 40 个
    block 得到的是"伪多核"语义 ⇒ 行为级"相同"没有意义；而**机器码相同 ⇒ 行为必然相同**。
    `asm_c4.py` 自带阳性对照（`SMALL_US==1` 实例必须不同），`asm_ctrl.py` 另证仪器对入口改动敏感。
    """
    log('【机器码同一性】`SMALL_US==0`（c4/c5 与 c3/c6 的实例）：g++ -O2 -S 与父包逐行比对')
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B', os.path.join(HERE, 'asm_c4.py')],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    for ln in (p.stdout or '').split('\n'):
        if ln.strip():
            log('  ' + ln)
    if p.returncode != 0:
        for ln in (p.stderr or '').strip().split('\n')[-8:]:
            if ln.strip():
                log('  ! ' + ln)
        log('  ⇒ 机器码同一性 ❌')
        return 1
    log('  ⇒ 机器码同一性 ✓：c4/c3 的实例与父包是**同一个二进制**；µs 实例确被改动看见（仪器有灵敏度）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
