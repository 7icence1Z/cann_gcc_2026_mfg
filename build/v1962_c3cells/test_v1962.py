# -*- coding: utf-8 -*-
# =====================================================================
# [v1962-c3-cells] **c3 专用**门禁：判题拓扑 bn=40 下的插桩证据
#
# 为什么另写这一发：AGENTS.md §9 ㉑（原 ⑳）——五道常设门禁**全部**用 `bn=1` 跑，
#   而本包唯一变量（c3 档进 cells 臂 + `nc=40`）恰恰是**每核工作量/并行度**分支
#   ⇒ 29/29 + 8/8 + 13/13 + 8/8 全绿**对它是零覆盖**（等于"旧路自比旧路"）。
#   所以必须另跑 `bn=40`，并且**报插桩执行计数**，不能只报"六门全绿"。
#
# 本脚本做四件事（四列，全部纯 CPU 语义模拟，不碰真机、不碰提交包）：
#   col A = 本包 · **不定义** RADIUS_HAVE_VEC ⇒ 逐查询标量链（契约实现，作语义对照）
#   col B = 本包 · 定义 RADIUS_HAVE_VEC + **插桩**（文本注入到 TU **副本**，包内零插桩）
#   col P = 父包 v1942-cells-novs · 定义 RADIUS_HAVE_VEC（基线：c3 走 RadiusGridScan）
#   col G = numpy 参考（tools/radius_ref.py 的 `golden`）—— 单批 ⇒ 窗口/批次口径无歧义
#
# 判据（全部必须成立才算 PASS）：
#   ① col B 与 col A **逐 token 全等**（所有用例）；
#   ② col B 与 col G **逐 token 全等**（`ignSame == 0` 的用例；`ignSame == 1` 的 golden 口径
#      在 DEFAULT_CELL 里是 `excl='none'`，与契约不符，故那一类只走 ①，见文件末"边界"段）；
#   ③ 对**应当进 c3 档**的用例（`tier=True`）：40 个核**每个**都
#      `enter==1 ∧ nc==40 ∧ cell==1 ∧ epochs==1 ∧ groups==1 ∧ slabs==ceil(n/2048)`，
#      且 `Σcell==40`、`ΣnqSum==m`、`slow==0`；稀疏/中密两档还要求 **40/40 核 `fastNq>0`**
#      （= 收尾真走 `RadiusCellExactFast`）；
#   ④ 对**不该进 c3 档**的用例（`tier=False`）：`nc` 必须与父包**同一个值**
#      （n≤32768 ⇒ 80，n>32768 ⇒ 40），即 c4/c5 的旋钮一字未动；`armWorth` 自身不过的
#      形状 `enter==0`（结构性，与 `m`/`k` 无关）。
#   ⑤ 父包列 P 与本包列 B 的 `STAT` 结构计数并排打印（dc/get/vec/gath）——
#      这是"进臂"的**直接证据**：grid 臂每查询 × 每块一次压实，cells 臂每核 1 遍。
#
# 用法：python -X utf8 -B build/v1962_c3cells/test_v1962.py
#   日志：build/v1962_c3cells/test_v1962.log（UTF-8 + LF）
# 退出码 0 = 全部判据成立。
# =====================================================================
import hashlib
import importlib.util
import io
import os
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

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


AB = _load(os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'), 'ab2dt')
REF = AB.REF
SIM = AB.SIM
GXX = AB.GXX
SHIM = AB.SHIM

NEWK = os.path.join(ROOT, 'ops', 'radius', 'v1962-c3-cells', 'op_kernel', 'radius.cpp')
PARK = os.path.join(ROOT, 'ops', 'radius', 'v1942-cells-novs', 'op_kernel', 'radius.cpp')
DRV = os.path.join(HERE, 'drv2.cpp')
CASEP = os.path.join(HERE, '_case.txt')
OUTD = os.path.join(HERE, '_out')
LOG = []

# ---- 探针定义块（拼在 core 之前；drv2.cpp 用 extern 引用）----
PROBE_DEFS = '\n'.join([
    '// ---- [test_v1962] 插桩探针：只在本测试的 TU 副本里存在 ----',
    'long long g_pr_enter[128];',
    'long long g_pr_cell[128];',
    'long long g_pr_nc[128];',
    'long long g_pr_rowsLen[128];',
    'long long g_pr_groups[128];',
    'long long g_pr_nqSum[128];',
    'long long g_pr_fastNq[128];',
    'long long g_pr_slow[128];',
    'long long g_pr_midflush[128];',
    'long long g_pr_slabs[128];',
    'long long g_pr_used[128];',
    'long long g_pr_epochs[128];',
    'long long g_pr_tier[128];',
    'long long g_pr_gmask[128];',
    'int g_pr_bid = 0;',
])

# ---- 插桩点：(锚点原文, 追加的语句) ----------------------------------------------------
# 锚点必须在本包源码里**恰好出现 1 次**，否则本脚本直接报错退出（防止包改了而探针静默失配）。
INJ = [
    # ⓪ 档位判据 / 入口闸逐条位掩码（只为定位"为何没进"，成功路径上只多两条赋值）
    ('        armWorth = armWorth || RadiusC3CellsTier<DD, FP16>(a);',
     '        g_pr_tier[g_pr_bid] = RadiusC3CellsTier<DD, FP16>(a) ? 1 : 0;\n'
     '        g_pr_gmask[g_pr_bid] = armWorth ? 1 : 0;'),
    ('    const int64_t slots=a.m*a.k;',
     '    { long long m_=0; if (a.m<512) m_|=1; if (a.m>65536) m_|=2; if (a.n<1024) m_|=4;\n'
     '      if (a.n>0x1000000) m_|=8; if (a.k<=0) m_|=16; if (a.k&7) m_|=32;\n'
     '      if (!(a.r>0.0f)) m_|=64; if (!(a.r2<=3.402823466e38f)) m_|=128;\n'
     '      if (reinterpret_cast<uint64_t>(a.o0)&63u) m_|=256; if (a0!=0) m_|=512;\n'
     '      if (a1!=0) m_|=1024; if (b0<slots) m_|=2048; if (b1<slots) m_|=4096;\n'
     '      g_pr_gmask[g_pr_bid] |= (m_<<8); }'),
    # ① 过了入口闸（=真进 cells 臂）之后立刻记一笔，并记下本核的 nc
    ('    const int nc = RadiusC3CellsTier<DD, FP16>(a) ? 40 : ((a.n > 32768) ? 40 : 80);',
     '    ++g_pr_enter[g_pr_bid]; g_pr_nc[g_pr_bid] = nc;'),
    # ② 本核**拥有**的格数（走过 ticket 闸的格子）
    ('        if (ticket<qs0 || ticket>=qs1) { continue; }',
     '        ++g_pr_cell[g_pr_bid];'),
    # ③ epoch 数（c3 档 m≤2048 ⇒ 恒 1）；④ 本格枚举出的查询数
    ('        for (int64_t epoch=0; epoch<a.m; epoch+=65536) {',
     '            ++g_pr_epochs[g_pr_bid];'),
    ('            int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);',
     '            g_pr_rowsLen[g_pr_bid] += size;'),
    # ⑤ 组数与组内查询数（ΣnqSum 必须 == m）
    ('                RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<512 ? size-first : 512);',
     '                ++g_pr_groups[g_pr_bid];\n'
     '                g_pr_nqSum[g_pr_bid] += (size-first<512) ? (size-first) : 512;'),
    # ⑥ 每个组扫了几个 slab（c3 档恒 == ceil(n/2048) ⇒ 每核只扫 1 遍全点）
    ('    for (int st=0; st<a.n; st+=u.slab) {',
     '        ++g_pr_slabs[g_pr_bid];'),
    # ⑦ 收尾快路 / 老慢路 / 中途 flush（容量闸）
    ('                RadiusCellExactFast<DD>(a,u,epoch,first,nq,used);',
     '                g_pr_fastNq[g_pr_bid] += nq; g_pr_used[g_pr_bid] = used;'),
    ('                if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used,true)) { break; }',
     '                ++g_pr_slow[g_pr_bid];'),
    ('                cleanSinglePass = false;',
     '                ++g_pr_midflush[g_pr_bid];'),
]


def log(s=''):
    print(s)
    LOG.append(s)


def core_patched(path):
    """取 [CORE-BEGIN]..[CORE-END] 原文并注入探针；锚点必须唯一。"""
    core = SIM.extract_core(path)
    for anchor, add in INJ:
        c = core.count(anchor)
        if c != 1:
            raise SystemExit('插桩锚点命中 %d 次（应为 1）：%r' % (c, anchor))
        core = core.replace(anchor, anchor + '\n' + add, 1)
    return core


def compose(tag, core_text, vec):
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [
        '// 自动生成，勿手改（build/v1962_c3cells/test_v1962.py）  %s' % tag,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF, PROBE_DEFS, shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// 标量列：不给 RADIUS_HAVE_VEC',
        core_text, drv,
    ]
    tu = os.path.join(HERE, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(HERE, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    log('  编译 OK: %s' % os.path.basename(exe))
    return exe


def run(exe, case, out, bn):
    REF.dump_case(case, CASEP)
    p = subprocess.run([exe, CASEP, out, '1', str(bn)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = (p.stderr or '')
    if p.returncode != 0:
        return None, {}, {}, err
    with io.open(out, 'rb') as f:
        raw = f.read()
    pr = {}
    st = {}
    for ln in err.split('\n'):
        if ln.startswith('PROBE '):
            d = {}
            for it in ln[6:].split():
                k, v = it.split('=')
                d[k] = int(v)
            pr[d['bid']] = d
        elif ln.startswith('STAT ') or ln.startswith('ST2 '):
            for it in ln.split()[1:]:
                if '=' in it:
                    k, v = it.split('=')
                    try:
                        st[k] = int(v)
                    except ValueError:
                        pass
    return raw, pr, st, err


def parse_out(raw):
    t = raw.split()
    E = int(t[0])
    v = np.array([int(x) for x in t[1:1 + 2 * E]], dtype=np.int64)
    return v.reshape(2, E)


# ---- 用例表：name, n, m, d, k, r, dtype, ign, half, tier, dens ----
#   tier=True  ⇒ 期望进 c3 档（nc=40、每核 1 格、快路）
#   dens ∈ {sparse, med, dense}：判题数据是稀疏的（命中率 10~20%），sparse/med 是**判题口径**，
#     dense 是 `ab2dt.cloud(half=4)` 的**超稠密**压力档（h ≫ k，正是 §4(d-2) 点名的反区）。
CASES = [
    ('c3-sparse-n16384-m1023-k32', 16384, 1023, 2, 32, 6.0, 'f16', False, 400, True, 'sparse'),
    ('c3-med-n16384-m1023-k32',    16384, 1023, 2, 32, 20.0, 'f16', False, 400, True, 'med'),
    ('c3-sparse-n16384-m768-k16',  16384,  768, 2, 16, 6.0, 'f16', False, 400, True, 'sparse'),
    ('c3-med-n16384-m768-k16',     16384,  768, 2, 16, 20.0, 'f16', False, 400, True, 'med'),
    ('c3-sparse-n16384-m512-k8',   16384,  512, 2,  8, 6.0, 'f16', False, 400, True, 'sparse'),
    ('c3-med-n16384-m512-k8',      16384,  512, 2,  8, 20.0, 'f16', False, 400, True, 'med'),
    ('c3-sparse-n16384-m1023-k24', 16384, 1023, 2, 24, 6.0, 'f16', False, 400, True, 'sparse'),
    ('c3-sparse-n8192-m1023-k32',   8192, 1023, 2, 32, 6.0, 'f16', False, 400, True, 'sparse'),
    ('c3-med-n8192-m512-k16',       8192,  512, 2, 16, 20.0, 'f16', False, 400, True, 'med'),
    ('c3-dense-n16384-m1023-k32',  16384, 1023, 2, 32, 2.0, 'f16', False,   4, True, 'dense'),
    ('c3-dense-n16384-m768-k16',   16384,  768, 2, 16, 2.0, 'f16', False,   4, True, 'dense'),
    # 闸门反面：`armWorth` 自己就不过 ⇒ 根本不进 cells 臂（enter=0，结构性）
    ('gate-n2048-m768-k16',         2048,  768, 2, 16, 6.0, 'f16', False, 400, False, 'gate'),
    # 闸门反面：**进臂但档位判据必须为假** ⇒ nc 与父包同值 80（m>2048 / k>32 / ignSame=1）
    ('gate-m6000-f16-k16',         20000, 6000, 2, 16, 6.0, 'f16', False, 400, False, 'gate'),
    ('gate-k64-m6000-f16',         20000, 6000, 2, 64, 6.0, 'f16', False, 400, False, 'gate'),
    ('gate-ign-m6000-f16',         20000, 6000, 2, 16, 6.0, 'f16', True,  400, False, 'gate'),
    # c4 / c5 回归：父包的 nc 与收尾形态必须一字不动
    ('reg-c4like-f32-m6000',       20480, 6000, 2, 64, 6.0, 'f32', False, 400, False, 'reg'),
    ('reg-c5like-f16-d3-m5100',    61440, 5100, 3, 64, 6.0, 'f16', False, 400, False, 'reg'),
]


def main():
    os.makedirs(OUTD, exist_ok=True)
    log('=' * 112)
    log('[v1962-c3-cells] c3 档专用门禁 —— 判题拓扑 bn=40 · 插桩执行计数 · 逐 token 对 golden')
    log('=' * 112)
    for p in (NEWK, PARK):
        d = io.open(p, 'rb').read()
        log('  %-52s %7d B  md5 %s  crlf %d' % (
            os.path.relpath(p, ROOT).replace('\\', '/'), len(d),
            hashlib.md5(d).hexdigest().upper(), d.count(b'\r\n')))
    log('  drv2.cpp md5 %s   shim2dt.h md5 %s' % (
        hashlib.md5(io.open(DRV, 'rb').read()).hexdigest().upper(),
        hashlib.md5(io.open(SHIM, 'rb').read()).hexdigest().upper()))
    log('')

    cA = core_patched(NEWK)     # 标量列也注探针（不会被调用，但保证链接一致）
    cB = cA
    cP = SIM.extract_core(PARK)  # 父包：不注探针（它算 nc 的那行不同），只用 STAT
    log('插桩 %d 处，逐处锚点命中 1 次（已校验）' % len(INJ))
    exA = compose('A_scalar', cA, False)
    exB = compose('B_vec_probe', cB, True)
    exP = compose('P_parent_vec', cP, True)
    log('')

    bad = 0
    rows = []
    c0 = None
    for (name, n, m, d, k, r, dt, ign, half, tier, dens) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = AB.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, half=half)
        if name == CASES[0][0]:
            c0 = c
        oA = os.path.join(OUTD, name + '.A.txt')
        oB = os.path.join(OUTD, name + '.B.txt')
        oP = os.path.join(OUTD, name + '.P.txt')
        rA, _, _, eA = run(exA, c, oA, 40)
        rB, prB, stB, eB = run(exB, c, oB, 40)
        rP, _, stP, eP = run(exP, c, oP, 40)
        note = []
        if rA is None or rB is None or rP is None:
            log('  %-30s 运行失败 A=%s B=%s P=%s' % (name, eA.strip(), eB.strip(), eP.strip()))
            bad += 1
            continue
        ab_ok = (rA == rB)
        g_ok = None
        if not ign:
            g = REF.golden(c, REF.DEFAULT_CELL)
            b = parse_out(rB)
            g_ok = bool(b.shape == g.shape and np.array_equal(b, g))
            if not g_ok and b.shape == g.shape:
                note.append('golden 差异 %d tok' % int((b != g).sum()))
        pab_ok = (rB == rP)
        if not ab_ok:
            bad += 1
            note.append('A!=B')
        if g_ok is False:
            bad += 1
        nb = len(prB)
        cells = sum(prB[b]['cell'] for b in prB)
        nqs = sum(prB[b]['nqSum'] for b in prB)
        nfast = sum(1 for b in prB if prB[b]['fastNq'] > 0)
        nslow = sum(prB[b]['slow'] for b in prB)
        nmid = sum(prB[b]['midflush'] for b in prB)
        nenter = sum(1 for b in prB if prB[b]['enter'] > 0)
        ncs = sorted({prB[b]['nc'] for b in prB})
        slabexp = -(-n // 2048)
        # 两条判据分开算：
        #   core_ok  = 拓扑判据（进臂 + nc + 每核 1 格 + 1 epoch）——**密度无关，任何 c3 用例都必须满**
        #   full_ok  = 收尾形态判据（1 组 + 扫满 ceil(n/2048) 遍 + 无中途 flush + 无慢路）
        # 超稠密档（`h ≫ k`）会把 `used` 顶过 `capacity=4096` ⇒ 中途 flush ⇒ `cleanSinglePass=false`
        #   ⇒ 快路按设计关闭（这是 v1942 的 fail-closed，**不是本包引入的**）⇒ 那一档不要求 full_ok。
        core_ok = 0
        full_ok = 0
        for b in prB:
            q = prB[b]
            if q['enter'] == 1 and q['nc'] == 40 and q['cell'] == 1 and q['epochs'] == 1:
                core_ok += 1
            if (q['enter'] == 1 and q['nc'] == 40 and q['cell'] == 1 and q['epochs'] == 1
                    and q['groups'] == 1 and q['slabs'] == slabexp and q['slow'] == 0):
                full_ok += 1
        if tier:
            okA = (core_ok == nb == 40 and cells == 40 and nqs == m)
            if not okA:
                bad += 1
                note.append('拓扑判据失败 核OK=%d/%d cells=%d Σnq=%d/%d' % (core_ok, nb, cells, nqs, m))
            if dens in ('sparse', 'med'):
                if not (full_ok == 40 and nfast == 40 and nmid == 0):
                    bad += 1
                    note.append('快路判据失败 full=%d/40 fast=%d/40 mid=%d' % (full_ok, nfast, nmid))
            else:   # dense：只要求"退得对"——中途 flush 已发生、快路按设计关闭
                if not (nmid > 0 and nfast == 0):
                    bad += 1
                    note.append('稠密档应触发中途 flush 且关快路（mid=%d fast=%d）' % (nmid, nfast))
        else:
            want = 40 if n > 32768 else 80
            if nenter == 0:
                if dens == 'gate' and name.startswith('gate-n2048'):
                    note.append('enter=0（armWorth 自拦，符合预期）')
                elif name.startswith('gate-n2048'):
                    note.append('enter=0')
            else:
                ok = all(prB[b]['nc'] == want for b in prB)
                if not ok:
                    bad += 1
                note.append('enter=%d nc=%s(期望 %d)%s' % (
                    nenter, ncs, want, '' if ok else ' ✗'))
        stB2 = stB
        stP2 = stP
        rows.append((name, n, m, d, k, r, dt, ign, dens, tier,
                     ab_ok, g_ok, nb, cells, nqs, nfast, nslow, nmid, nenter,
                     sorted(ncs), slabexp, core_ok, full_ok, stB, stP))
        log('  %-30s n=%-6d m=%-5d d=%d k=%-3d r=%-5.1f %s%s   A==B:%-5s golden:%-5s '
            'P==B:%-5s 核=%2d 格=%3d Σnq=%5d fast=%2d slow=%d mid=%d tier=%s mask=%s' % (
                name, n, m, d, k, r, dt, ' ign' if ign else '    ',
                ab_ok, ('n/a' if g_ok is None else g_ok), pab_ok,
                nb, cells, nqs, nfast, nslow, nmid,
                sorted({prB[b]['tier'] for b in prB}) if nb else [],
                sorted({prB[b]['gmask'] for b in prB}) if nb else []))
        if note:
            log('      └ %s' % ('; '.join(note)))

    # ---- 明细：c3 档代表用例的逐核表（AGENTS §9 ㉑ 要的"每核 ok 计数"）----
    log('')
    log('=' * 112)
    log('逐核明细（tier 用例）')
    log('  拓扑 ok = enter=1 ∧ nc=40 ∧ cell=1 ∧ epochs=1  ← 任何 c3 形状都必须 40/40')
    log('  快路 ok = 拓扑 ok ∧ groups=1 ∧ slabs=ceil(n/2048) ∧ 无慢路  ← 稀疏/中密必须 40/40')
    log('=' * 112)
    for (name, n, m, d, k, r, dt, ign, dens, tier, ab_ok, g_ok, nb, cells, nqs,
         nfast, nslow, nmid, nenter, ncs, slabexp, core_ok, full_ok, stB, stP) in rows:
        if not tier:
            continue
        log('  %-30s %-6s 拓扑 ok=%d/%d  快路 ok=%d/%d  Σcell=%d  Σnq=%d (m=%d)  '
            'slabs/核=%d  fast=%d/40  mid=%d' % (
                name, dens, core_ok, nb, full_ok, nb, cells, nqs, m, slabexp, nfast, nmid))
    log('')
    log('逐核表（%s，bn=40）' % CASES[0][0])
    log('  bid  q0    q1    enter nc cell epochs groups nqSum slabs fastNq slow mid  used')
    r0, pr0, _, _ = run(exB, c0, os.path.join(OUTD, '_percore.txt'), 40)
    for b in sorted(pr0):
        q = pr0[b]
        log('  %3d %5d %5d %5d %2d %4d %6d %6d %5d %5d %6d %4d %3d %6d' % (
            b, q['q0'], q['q1'], q['enter'], q['nc'], q['cell'], q['epochs'], q['groups'],
            q['nqSum'], q['slabs'], q['fastNq'], q['slow'], q['midflush'], q['used']))

    # ---- 结构计数：父包（grid 臂）vs 本包（cells 臂）----
    log('')
    log('=' * 112)
    log('结构计数（伪 UB 桩，**不是 µs**；只在"两臂各自跑了什么"这一层可比）')
    log('  vec = 向量指令条数（桩的老口径，**不含** GatherMask）')
    log('  get = UB 标量读次数 —— ⚠️ 桩把 `Cast(int64←int32)` / `Cast(int32←float)` 实现成逐元素')
    log('        `GetValue+SetValue` 循环（包内 L1433-1440），而 `RadiusCellExactFast` 每查询有 4 条这种')
    log('        Cast（各 kk 元素）⇒ **桩里凭空多 4k·m 次标量读**。真机上这两种 Cast 各是 1 条向量指令。')
    log('        故"快路"行给出 `扣桩` 后的值 = get − 4·k·m（父包不扣：它不走那 4 条 Cast）。')
    log('=' * 112)
    log('  %-30s %-32s %-40s' % ('用例', '父包 v1942 (grid 臂)', '本包 v1962 (cells 臂)'))

    for (name, n, m, d, k, r, dt, ign, dens, tier, ab_ok, g_ok, nb, cells, nqs,
         nfast, nslow, nmid, nenter, ncs, slabexp, core_ok, full_ok, stB, stP) in rows:
        raw = stB.get('get', -1)
        if nfast > 0 and raw > 0:
            btxt = 'vec=%-6d get=%-7d 扣桩=%d' % (stB.get('vec', -1), raw, raw - 4 * k * m)
        else:
            btxt = 'vec=%-6d get=%-7d 扣桩=n/a(未走快路)' % (stB.get('vec', -1), raw)
        log('  %-30s vec=%-6d get=%-7d        %s' % (
            name, stP.get('vec', -1), stP.get('get', -1), btxt))

    log('')
    log('汇总：反例 %d 条' % bad)
    log('边界（老实说）：')
    log('  ① 本脚本是**伪 UB + 伪向量 API 的 CPU 语义模拟**，只证语义与结构计数；')
    log('     `STAT/ST2` 的条数**不是周期、不是 µs**，任何时间结论都必须等判题机读数。')
    log('  ② `ignSame==1` 的用例只过 A==B 一关：`radius_ref.DEFAULT_CELL` 是 `excl=\'none\'`，')
    log('     与契约（`ignore_same_index=1` ⇒ 跳 `j==i`）不同口径，故不对 golden。')
    log('  ③ 插桩只存在于本脚本拼出的 TU **副本**里；提交包 `op_kernel/radius.cpp` 一行插桩都没有。')
    log('  ④ 40 核"全都 ok"只覆盖本脚本这 11 个 c3 用例；判题 c3 的真实 `n/m/k/r` 仍在')
    log('     v1951/v1936 的解码区间内（n≈16384、m∈[512,1023]、k∈{8,16,24,32}），未逐点穷举。')

    with io.open(os.path.join(HERE, 'test_v1962.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
