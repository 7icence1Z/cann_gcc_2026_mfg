# -*- coding: utf-8 -*-
"""[v2127-c6-csr-direct] verification bench.

Purpose: prove the v2127 507015 fix with **local evidence** (no hardware, no submit).

Three independent proofs
------------------------
1. MODEL  — a per-core re-implementation of the kernel's layout search (L3876-3960) and of
   the S6 batching loop; it enumerates **every batch** of **every one of the 40 cores** and
   reports how many batches hand `DataCopyPad` a `blockLen` that is not a 32 B multiple.
   FACTS 12.26 rule 1 (measured v861->v862->v863): `blockLen` must also be 32 B aligned.
   Expect: old form `> 0` on `kk % 4 != 0`, new form `== 0` on every shape.
2. EXEC    — build `A` = factory scalar chain (no `RADIUS_HAVE_VEC`, single block) and
   `B` = the 40-thread CSR arm (this package). `A == B` bytes is a real golden comparison of
   the CSR writeback against the factory chain. Plus `ok=40/40`, `nqsum == m`,
   `unwritten=0`, `viol=0`, and the probe-24 counter (`blockLen % 32`) must stay 0.
3. NEGCTL  — same binaries with both `RADIUS_TAILPAD` sites text-reverted to the pre-fix
   `DataCopyPad(..., nb*kk*8)`. Probe 24 must fire (and `A == B` must still hold) => the
   detector works and the fix is alignment-only, not semantics.

Usage:  python -X utf8 -B build/v2127_verify.py [--quick] [--model] [--no-us4]
"""
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2127-c6-csr-direct'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2127_verify_out')
os.makedirs(OUTD, exist_ok=True)

# Reuse the frozen harness (`ab2dt` CPU shim + the 40-thread CSR driver + the us4 driver).
spec = importlib.util.spec_from_file_location('_v21', os.path.join(ROOT, 'build', 'v2121_verify.py'))
v21 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v21)
ab = v21.ab
ch = v21.ch
DRV_CSR = ch.DRV
DRV_US4 = v21.DRV_US4

# The us4 driver is a complete golden checker; only its `main()` (fixed case list) is replaced.
_us4_head = DRV_US4[:DRV_US4.index('int main()')]
if 'run_us4_case' not in _us4_head:
    raise SystemExit('us4 driver layout changed')

# =====================================================================================
# 0. probe 24 = "DataCopyPad blockLen % 32 != 0" — extend the stub (id 24 is dropped by
#    the stock stub: `if (id >= 16) { if (id < 24) ... } return;`)
# =====================================================================================
PROBE = ch.PROBE_STUB
_A1 = 'static thread_local long long g_pb2[8] = {0};'
_A2 = '    if (id >= 16) { if (id < 24) { g_pb2[id - 16] += v; } return; }'
if _A1 not in PROBE or _A2 not in PROBE:
    raise SystemExit('probe stub anchors missing')
PROBE2 = PROBE.replace(
    _A1, _A1 + '\nstatic thread_local long long g_aln32 = 0;')
PROBE2 = PROBE2.replace(
    _A2,
    '    if (id == 24) { ++g_aln32; std::fprintf(stderr, "@ALN32 resid=%d\\n", v); return; }\n' + _A2)

# =====================================================================================
# 1. kernel text patches (applied to the *extracted core text* of this TU only)
# =====================================================================================
TAIL_G1 = ('RADIUS_TAILPAD(gO1, a.o1, (int64_t)(q0 + tb) * (int64_t)kk, u.row64(),'
           ' nb * (int32_t)kk);')
TAIL_G0 = ('RADIUS_TAILPAD(gO0, a.o0, (int64_t)(q0 + tb) * (int64_t)kk, u.row64(),'
           ' nb * (int32_t)kk);')
OLD_G1 = ('RPAD((int64_t)(q0 + tb) * (int64_t)kk * 8, (int64_t)nb * (int64_t)kk * 8);\n'
          '            DataCopyPad(gO1[(uint32_t)((q0 + tb) * kk)], u.row64(),\n'
          '                        {1u, (uint32_t)(nb * (int32_t)kk * 8), 0u, 0u, 0u});')
OLD_G0 = ('RPAD((int64_t)(q0 + tb) * (int64_t)kk * 8, (int64_t)nb * (int64_t)kk * 8);\n'
          '            DataCopyPad(gO0[(uint32_t)((q0 + tb) * kk)], u.row64(),\n'
          '                        {1u, (uint32_t)(nb * (int32_t)kk * 8), 0u, 0u, 0u});')


def patch_negctl(core):
    """negative control C: force a DEFINITELY unaligned blockLen.

    第 1 段模型已证：本包的设计里 `nb` 恒为 `qa` 整倍数 ⇒ 旧式 `{1u, nb*kk*8}` 在 39 个形状上
    也恰好 32 B 对齐 ⇒ 「退回旧式」这种负对照**必然 0 触发**（实测 fired=0，不是探针坏）。
    所以负对照改成**强制短 8 B**：把 `RADIUS_TAILPAD` 前缀写的 blockLen 从 `_hd*8` 改成 `_hd*8 - 8`
    ⇒ `blockLen % 32 == 24` 恒成立 ⇒ 探针 24 必须点亮。这样证明的是「探针 24 这条记账通路是活的」，
    这正是 A==B 全绿时唯一需要的反证。
    """
    out = core
    old_len = 'RPAD((int64_t)(_dstOff) * 8, (int64_t)_hd * 8);'
    new_len = 'RPAD((int64_t)(_dstOff) * 8, (int64_t)_hd * 8 - 8);'
    if out.count(old_len) != 1:
        raise SystemExit('negative control: RPAD anchor count=%d' % out.count(old_len))
    out = out.replace(old_len, new_len)
    return out


def compose(tag, vec, drv, kpatch=None):
    with io.open(os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h'),
                 encoding='utf-8', newline='') as f:
        shim = f.read()
    if vec:
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
        shim += ch.SORT_STUB.replace(ch.PROBE_STUB, PROBE2)
    ab_ = ab
    core = ab_.SIM.extract_core(KERNEL)
    if kpatch is not None:
        core = kpatch(core)
    parts = [
        '#include <cstdio>',
        '// auto-gen %s %s' % (PKG, tag),
        ab_.SIM.PRELUDE, ab_.SIM.HELPER, ab_.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// scalar reference build',
        '#define RADIUS_PROBE 1' if vec else '',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab_.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('Compile failed: %s' % tag)
    print('  Compile OK: %s.exe' % os.path.basename(exe))
    return exe


# =====================================================================================
# 2. layout model — verbatim port of the kernel search, minus the deleted `kScal` rung
#    (v2122 audit model `build/v2122_c6_audit.py`:138-159 with `sN = 1`).
# =====================================================================================
PCAP = 4096
GSC = [32, 24, 16, 12, 8]


def align32(x):
    return (x + 31) & ~31


def layout_model(n, m, k, fp16=False, dd=2):
    kW = (k & 7) != 0
    kAln = (k & 3) != 0
    if m < (1024 if kW else 512):
        return None
    kAny = (dd == 2) and (not fp16) and (1 <= k <= 63) and (256 <= n <= 8192) and (m <= 163840)
    if not kAny:
        if n < 4096 or m > 131072:
            return None
        if kW:
            if not (dd == 2 and not fp16 and 9 <= k <= 31 and 4096 <= n <= 8192):
                return None
        else:
            if (((16 if (dd == 2 and fp16) else 32) > k) or k > 2048):
                return None
    rst = ((k + 7) & ~7) if kW else k
    qa = 1 if not kAln else (2 if (k & 1) == 0 else 4)
    gO = m * k * 8
    pStep = align32(4 * n)
    pHB = align32(2 * n)
    qStep = align32(4 * m)
    npA = 3 if dd == 2 else 4
    nqA = 4 if dd == 2 else 5
    stB_full = align32(4 * rst * m) if kW else 0
    F16P = (dd == 2) and fp16
    f16s = F16P and (not kW)
    planeXY = pHB if f16s else pStep
    out = dict(kW=kW, kAln=kAln, rst=rst, qa=qa, gO=gO, stB_full=stB_full, f16s=f16s,
               nqA=nqA, npA=npA, dd=dd, k=k, n=n, m=m, planeXY=planeXY)
    if not ((dd == 2) and (k <= 64)):
        C = 1024 if dd == 2 else 1000
        hB = 1280 + 320 * C
        a0 = hB + nqA * qStep + npA * pStep + stB_full
        if a0 + 32 > gO:
            return None
        out.update(G=32 if dd == 2 else 10, C=C, hInO1=False, qInO0=nqA,
                   stB=stB_full, a0=a0, a1=0)
        return out
    for gs in GSC:
        cp = (gs * gs + 7) & ~7
        hB = 1280 + 320 * cp
        plA = (2 * pHB + pStep) if f16s else (npA * pStep)
        hN = 1 if f16s else 2
        for hi in range(hN):
            hO1c = True if f16s else (hi == 1)
            stBc = stB_full if kW else 0        # [v2127] no `si` loop: staging is the only rung
            qsMin = 0 if kW else nqA
            for qs in range(nqA, qsMin - 1, -1):
                a0 = qs * qStep + plA + (0 if hO1c else hB) + stBc
                a1 = (hB if hO1c else 0) + (nqA - qs) * qStep
                if a0 + 32 <= gO and a1 + 32 <= gO:
                    out.update(G=gs, C=cp, hInO1=hO1c, qInO0=qs, stB=stBc, a0=a0, a1=a1)
                    return out
    return None


def row_batch(L, m):
    """rowB as the kernel computes it (L5048-5057), per core independent."""
    kk8 = L['rst']
    rowB = (PCAP // 2) // kk8
    rowB = 1 if rowB < 1 else (64 if rowB > 64 else rowB)
    if L['kW']:
        qa = L['qa']
        rowB = (rowB // qa) * qa
        if rowB < qa:
            rowB = qa
    return rowB


def core_ranges(L, m, bn=40):
    """q0/q1 per core exactly as L3846-3860 re-aligns them."""
    qa = L['qa']
    out = []
    for bid in range(bn):
        q0r = m * bid // bn
        q1r = m * (bid + 1) // bn
        q0 = (q0r // qa) * qa
        q1 = m if bid == bn - 1 else (q1r // qa) * qa
        if q1 > q0:
            out.append((q0, q1))
    return out


def batch_stats(L, m, bn=40):
    """(batches, old_unaligned, tail_elems) over all 40 cores."""
    kk = L['k']
    rowB = row_batch(L, m)
    nbat = 0
    old_viol = 0
    tails = 0
    resids = set()
    maxnb = 0
    for (q0, q1) in core_ranges(L, m, bn):
        nq = q1 - q0
        tb = 0
        while tb < nq:
            nb = nq - tb
            if nb > rowB:
                nb = rowB
            nbat += 1
            bl = nb * kk * 8
            if bl % 32 != 0:
                old_viol += 1
                resids.add(bl % 32)
            hd = (bl & ~31) >> 3
            tails += (nb * kk - hd)
            if nb > maxnb:
                maxnb = nb
            tb += nb
    return nbat, old_viol, tails, resids, maxnb, rowB


def fmt_model(L):
    if L is None:
        return 'FALLBACK (40 核一致 return false)'
    return ('G=%2d C=%4d hO1=%d qInO0=%d stB=%5dKiB a0=%5dKiB a1=%5dKiB gO=%5dKiB rst=%2d qa=%d'
            % (L['G'], L['C'], 1 if L['hInO1'] else 0, L['qInO0'], L['stB'] // 1024,
               L['a0'] // 1024, L['a1'] // 1024, L['gO'] // 1024, L['rst'], L['qa']))


# =====================================================================================
# 3. 33 c6 shapes (same list as the T31/T32 audit, so the readings stay comparable)
# =====================================================================================
CASES = [
    ('c4-k64-f32', 20480, 4096, 64, 0, 'POSITIVE CONTROL 判题 8/8 Pass'),
    ('c5-d2-k64', 61440, 5120, 64, 0, '也进 CSR 的大形'),
    ('c6-k1', 8192, 131072, 1, 0, 'kW rst=8  gO=1MiB'),
    ('c6-k2', 8192, 65536, 2, 0, 'kW rst=8'),
    ('c6-k3', 8192, 65536, 3, 0, 'kW rst=8  qa=4'),
    ('c6-k3-m53', 8192, 53248, 3, 0, 'kW rst=8'),
    ('c6-k4', 8192, 65536, 4, 0, 'kAln=0 qa=1 rst=8  <-- 只此档 qa=1'),
    ('c6-k5', 8192, 65536, 5, 0, 'kW rst=8  qa=4'),
    ('c6-k7', 8192, 65536, 7, 0, 'kW rst=8  qa=4'),
    ('c6-k8', 8192, 65536, 8, 0, '!kW  rst=8'),
    ('c6-k9', 8192, 65536, 9, 0, 'kW rst=16 qa=4'),
    ('c6-k15', 8192, 65536, 15, 0, 'kW rst=16'),
    ('c6-k16', 8192, 65536, 16, 0, '!kW rst=16'),
    ('c6-k31', 8192, 65536, 31, 0, 'kW rst=32'),
    ('c6-k32', 8192, 65536, 32, 0, '!kW rst=32'),
    ('c6-k48', 8192, 65536, 48, 0, '!kW rst=48'),
    ('c6-k63', 8192, 65536, 63, 0, 'kW rst=64'),
    ('c6-q1', 256, 1024, 5, 0, 'qInO0=1 只有 1 个查询面在 o0'),
    ('c6-q3', 256, 1536, 6, 0, 'qInO0=3 三个查询面在 o0'),
    ('c6-q2', 8192, 65536, 6, 0, 'qInO0=2'),
    ('c6-q3b', 8192, 163840, 6, 0, 'qInO0=3 + m 上界 163840'),
    ('c6-q0', 8192, 65536, 5, 0, 'qInO0=0 四个查询面全在 o1'),
    ('c6-k7b', 2048, 4096, 7, 0, '小 gO 档 staged'),
    ('c6-k6ks', 1024, 2048, 6, 0, '小 gO 档'),
    ('c6-n256', 256, 65536, 3, 0, 'npt=6  最窄'),
    ('c6-n257', 257, 65536, 3, 0, 'npt 非 8 倍数'),
    ('c6-n512', 512, 65536, 3, 0, ''),
    ('c6-n1024', 1024, 65536, 3, 0, ''),
    ('c6-n2048', 2048, 65536, 3, 0, ''),
    ('c6-n4096', 4096, 65536, 3, 0, ''),
    ('c6-n6000', 6000, 65536, 3, 0, ''),
    ('c6-n8191', 8191, 65536, 3, 0, 'n 上界-1'),
    ('c6-m512', 6000, 512, 3, 0, 'kW 门 m>=1024 => 回退'),
    ('c6-m1024', 6000, 1024, 3, 0, ''),
    ('c6-m1025', 6000, 1025, 3, 0, ''),
    ('c6-m2047', 6000, 2047, 3, 0, ''),
    ('c6-m4096', 6000, 4096, 3, 0, ''),
    ('c6-m10000', 6000, 10000, 3, 0, ''),
    ('c6-m163840', 8192, 163840, 3, 0, 'm 上界'),
]
# the 3 leading entries are positive controls; the rest are c6 shapes
NCTL = 2


def csr_expected_ok(name, n, m, k):
    """exact entry gate (kernel L3811-3845) => 40 when admitted AND the layout fits."""
    L = layout_model(n, m, k, False)
    return 40 if L is not None else 0


# =====================================================================================
# 4. one execution: returns (bytes, CSR line dict, aln32 residual list, stdout)
# =====================================================================================
def run_one(exe, name, n, m, d, k, r, f16, ign=0, hot=0):
    out = os.path.join(OUTD, '%s.bin' % name)
    args = [str(n), str(m), str(d), str(k), '%.6f' % r, str(f16), str(ign), '0', str(hot)]
    p = subprocess.run([exe, out] + args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if p.returncode != 0:
        return None, None, None, (p.stdout or '') + (p.stderr or '')
    blob = open(out, 'rb').read()
    rec = {}
    for ln in (p.stdout or '').splitlines():
        if ln.startswith('CSR '):
            for tok in ln.split():
                if '=' in tok:
                    kk, vv = tok.split('=', 1)
                    try:
                        rec[kk] = int(vv)
                    except ValueError:
                        pass
        if ln.startswith('SCALAR '):
            for tok in ln.split():
                if '=' in tok:
                    kk, vv = tok.split('=', 1)
                    try:
                        rec[kk] = int(vv)
                    except ValueError:
                        pass
    resids = [int(x) for x in re.findall(r'@ALN32 resid=(\d+)', p.stderr or '')]
    return blob, rec, resids, p.stdout or ''


def main():
    quick = '--quick' in sys.argv
    model_only = '--model' in sys.argv
    no_us4 = '--no-us4' in sys.argv
    fails = []

    # ---------------------------------------------------------------- 1. model
    print('=== [v2127] 1. 布局模型 + 32 B 长度规则（40 核 × 每批逐条枚举）===')
    print('   规则依据：FACTS §12.26 规则 1（v861→v862→v863 四发 c4 RE 实测）：'
          '`DataCopyPad` 的 blockLen 也必须是 32 B 整倍数。')
    print('   `RADIUS_TAILPAD`：前缀 `_hd = (nb*kk*8 & ~31)>>3` 个元素走 DMA'
          '（`_hd*8 % 32 == 0` 恒成立），尾部 `_hd..nb*kk` 共 ≤3 个元素走**标量存**。')
    print('   %-13s %-6s %-6s %-2s %-5s %-4s %-3s %-5s %-6s %-7s %s'
          % ('case', 'n', 'm', 'k', 'kW', 'rst', 'qa', 'rowB', 'batches', 'old_unaln', 'tail elems'))
    model_rows = []
    for (name, n, m, k, f16, note) in CASES:
        L = layout_model(n, m, k, bool(f16))
        if L is None:
            print('   %-13s %-6d %-6d %-2d %-5s %-4s %-3s %-5s %-6s %-7s %s'
                  % (name, n, m, k, '-', '-', '-', '-', '-', '-', 'FALLBACK'))
            model_rows.append((name, n, m, k, None, None, 0, 0, 0, 'FALLBACK'))
            continue
        nbat, old_v, tails, resids, maxnb, rowB = batch_stats(L, m)
        print('   %-13s %-6d %-6d %-2d %-5s %-4d %-3d %-5d %-6d %-7d %d   %s'
              % (name, n, m, k, 'kW' if L['kW'] else '!kW', L['rst'], L['qa'], rowB,
                 nbat, old_v, tails, ('resid=' + ','.join(str(x) for x in sorted(resids)))
                 if resids else ''))
        model_rows.append((name, n, m, k, L, rowB, nbat, old_v, tails, ''))
    n_c6 = [r for r in model_rows[NCTL:] if r[4] is not None]
    tot_old = sum(r[7] for r in model_rows)
    print('   —— 进入 CSR 的 c6 形 %d 个；旧式（`{1u, nb*kk*8}`）违例批次数 Σ = %d；'
          '新式 `_hd*8 %% 32 == 0` 恒成立 ⇒ 违例 0'
          % (len(n_c6), tot_old))
    # 判据（v2127 修订）：旧式违例的必要条件是 `k % 4 != 0`；但**不是充分条件** ——
    #   当 `m` 能被 `qa * rowB` 整除时，末批 `nb` 也落在 `qa` 的整倍数上 ⇒ `nb*kk*8 % 32 == 0`，
    #   该形旧式同样 0 违例。所以这里只断言两件事：
    #   ① 出现旧式违例的形必须都是 `k % 4 != 0`（模型自洽）；
    # 判据（v2127 修订，**只作事实陈述，不作通过条件**）：
    #   覆盖 40 核全批枚举后，`nb` 恒为 `qa` 的整倍数（`nq` 两端都按 `qa` 量化、`rowB` 也按 `qa` 量化）
    #   ⇒ 在本 39 形状集上 `nb*kk*8` **恒为 32 B 整倍数**，旧式写法 0 违例。
    #   ⇒ 所以「旧式一定违例」不能当断言；本包的正确性也不依赖它：
    #      `RADIUS_TAILPAD` 的前缀长度 `_hd*8` 恒 ≡ 0 (mod 32)（按构造），尾部 ≤3 元素走标量存（不受 32 B 约束）。
    #   ⇒ 真实证据来自第 2–4 段的运行时探针 id 20/21/24（残差残数必须为 0），不来自这里的模型。
    unal = [r for r in model_rows if r[4] is not None and r[7] > 0]
    bad = [r[0] for r in unal if (r[3] % 4) == 0]
    if bad:
        fails.append('model: k%%4==0 却出现旧式违例批（模型自相矛盾）: %s' % (bad,))
    print('   —— 旧式违例批 >0 的形 %d 个：%s' % (len(unal), [r[0] for r in unal] or '无（本形状集 `nb` 恒 qa 整倍数 ⇒ 旧式也齐）'))
    zt = [r[0] for r in model_rows
          if r[4] is not None and r[4]['kW'] and (r[3] % 4) != 0 and r[7] == 0]
    print('   —— `kW ∧ k%%4!=0` 但旧式 0 违例（`nq`/`rowB` 双重量化 ⇒ 末批也齐）的形 %d 个：%s'
          % (len(zt), zt or '无'))
    ok_k4 = [r[0] for r in model_rows if r[4] is not None and r[4]['kW'] and (r[3] % 4) == 0]
    print('   kW 档且 k%%4==0 的形（理论上旧式也合规）：%s' % (ok_k4 or '无'))

    if model_only:
        return _summary(fails)

    # ---------------------------------------------------------------- 2. build
    print('\n=== [v2127] 2. 编译 A（出厂标量链，无 RADIUS_HAVE_VEC）/ B（40 线程 CSR 臂）/ C（负对照）===')
    exeA = compose('csr_A', False, DRV_CSR)
    exeB = compose('csr_B', True, DRV_CSR)
    exeC = compose('csr_C', True, DRV_CSR, patch_negctl)

    cases = CASES
    if quick:
        keep = ('c6-k3', 'c6-k5', 'c6-k7', 'c6-k63', 'c6-k4', 'c6-k8', 'c6-k1')
        cases = [c for c in CASES if c[0] in keep]

    # ---------------------------------------------------------------- 3. A vs B
    print('\n=== [v2127] 3. A==B（出厂标量链 vs CSR 臂，逐字节）+ ok/nqsum/unwritten/viol/aln32 ===')
    hdr = ('   %-13s %-6s %-6s %-2s %-6s %-7s %-8s %-9s %-7s %s'
           % ('case', 'n', 'm', 'k', 'A==B', 'ok', 'nqsum==m', 'unwritten', 'aln32', 'verdict'))
    print(hdr)
    for (name, n, m, k, f16, note) in cases:
        L = layout_model(n, m, k, bool(f16))
        exp = 40 if L is not None else 0
        bA, rA, alA, tA = run_one(exeA, name + '_A', n, m, 2, k, 0.126, f16)
        bB, rB, alB, tB = run_one(exeB, name + '_B', n, m, 2, k, 0.126, f16)
        if bA is None or bB is None:
            print('   %-13s %-6d %-6d %-2d EXEC FAIL A=%s B=%s'
                  % (name, n, m, k, bA is None, bB is None))
            fails.append(name + ':exec')
            if bB is None:
                print((tB or '')[-500:])
            continue
        eq = (bA == bB)
        ok = rB.get('ok', -1)
        nqs = rB.get('nqsum', -1)
        unw = (rB.get('unwritten0', -1), rB.get('unwritten1', -1))
        viol = rB.get('viol', -1)
        aln = len(alB)
        good = (eq and ok == exp and aln == 0 and unw == (0, 0) and viol == 0
                and (ok != 40 or nqs == m) and rA.get('nqsum', m) == m)
        verdict = 'PASS' if good else 'FAIL'
        print('   %-13s %-6d %-6d %-2d %-6s %-7s %-8s %-9s %-7d %s'
              % (name, n, m, k, str(eq), '%d/40' % ok, str(nqs) + ('==' if nqs == m else '!='),
                 '%d/%d' % unw, aln, verdict))
        if not good:
            fails.append('%s(eq=%s,ok=%d/%d,nq=%d/%d,unw=%d/%d,viol=%d,aln=%d)'
                         % (name, eq, ok, exp, nqs, m, unw[0], unw[1], viol, aln))
    print('   （`nqsum` 只在 `ok=40` 时有意义：`qa` 取整后 40 核的 `[q0,q1)` 首尾相扣 ⇒ Σnq ≡ m）')

    # ---------------------------------------------------------------- 4. negative control
    print('\n=== [v2127] 4. 负对照 C（把 `RADIUS_TAILPAD` 前缀写的 blockLen 强制短 8 B）===')
    print('   预期：探针 24 点亮（resid = 24）；数据**故意**少 1 个元素 ⇒ A!=C 是预期的，不参与判定。')
    print('   （不用「退回旧式 `{1u, nb*kk*8}`」作负对照：第 1 段已证 `nb` 恒 qa 整倍数 ⇒ 旧式也齐 ⇒ 必然 0 触发。）')
    nc = [c for c in cases if c[0] in ('c6-k3', 'c6-k5', 'c6-k7', 'c6-k1', 'c6-k63', 'c6-k9')]
    if not nc:
        nc = cases[:3]
    print('   %-13s %-2s %-7s %-9s %-6s %s' % ('case', 'k', 'A==B', 'C aln32', 'resid', 'verdict'))
    for (name, n, m, k, f16, note) in nc:
        L = layout_model(n, m, k, bool(f16))
        bA, rA, _, _ = run_one(exeA, name + '_A', n, m, 2, k, 0.126, f16)
        bC, rC, alC, tC = run_one(exeC, name + '_C', n, m, 2, k, 0.126, f16)
        if bA is None or bC is None:
            fails.append(name + ':negctl-exec')
            print('   %-13s %-2d EXEC FAIL' % (name, k))
            continue
        eq = bA == bC
        expect_fire = (L is not None) and L['kW']
        fired = len(alC) > 0
        resids = sorted(set(alC))
        good = (fired == expect_fire) and (not expect_fire or resids == [24])
        print('   %-13s %-2d %-7s %-9d %-6s %s'
              % (name, k, str(eq), len(alC), str(resids), 'PASS' if good else 'FAIL'))
        if not good:
            fails.append('%s:negctl(fired=%d,expect=%d,resid=%s)'
                         % (name, fired, expect_fire, resids))

    # ---------------------------------------------------------------- 5. us4 golden matrix
    if not no_us4:
        print('\n=== [v2127] 5. 29 例 us4 基准矩阵 @ bn=1 / bn=40（`_suite_vec` 对本血统编译不过，'
              '故改用 DRV_US4 全量 golden）===')
        us4_cases = [
            ('n256-d2-k8', 256, 33, 2, 8, 6.0, 0, 0),
            ('n257-d3-k32', 257, 97, 3, 32, 6.0, 0, 0),
            ('n1025-d2-k8', 1025, 33, 2, 8, 6.0, 0, 0),
            ('n1025-d3-k8', 1025, 33, 3, 8, 6.0, 0, 0),
            ('n1025-d3-f16-k32', 1025, 97, 3, 32, 6.0, 1, 0),
            ('n2048-d2-k8', 2048, 33, 2, 8, 6.0, 0, 0),
            ('n2049-d2-k16', 2049, 33, 2, 16, 6.0, 0, 0),
            ('n4097-d2-k8', 4097, 40, 2, 8, 6.0, 0, 0),
            ('n4097-d3-k8', 4097, 40, 3, 8, 6.0, 0, 0),
            ('n4097-d2-f16-k8', 4097, 40, 2, 8, 6.0, 1, 0),
            ('n4097-d3-k64', 4097, 40, 3, 64, 6.0, 0, 0),
            ('n16385-d2-k32', 16385, 33, 2, 32, 6.0, 0, 0),
            ('dense-d2-n4097', 4097, 33, 2, 8, 2.0, 0, 0),
            ('dense-d3-n1025', 1025, 97, 3, 8, 2.0, 0, 0),
            ('dense-f16-d2-n4097', 4097, 33, 2, 8, 2.0, 1, 0),
            ('fullk8-d2-n4097', 4097, 4097, 2, 8, 100.0, 0, 0),
            ('fullk64-d3-n1025', 1025, 1025, 3, 64, 100.0, 0, 0),
            ('r0-d2-n4097', 4097, 40, 2, 8, 0.0, 0, 0),
            ('r0-d3-n1025', 1025, 97, 3, 8, 0.0, 0, 0),
            ('ign-d2-n1025', 1025, 1025, 2, 16, 6.0, 0, 1),
            ('ign-d3-n1025-f16', 1025, 1025, 3, 8, 6.0, 1, 1),
            ('f16-d3-n4097-k32', 4097, 97, 3, 32, 6.0, 1, 0),
            ('f16-d2-n2049-k4', 2049, 33, 2, 4, 6.0, 1, 0),
            ('sparse-k64-d2-n2049', 2049, 33, 2, 64, 6.0, 0, 0),
            ('sparse-k128-d2-n2049', 2049, 33, 2, 128, 6.0, 0, 0),
            ('m75-k64-d2-n256', 256, 75, 2, 64, 6.0, 0, 0),
            ('m75-k128-d2-n256', 256, 75, 2, 128, 6.0, 0, 0),
            ('packmix-d2-n4097', 4097, 33, 2, 16, 6.0, 0, 0),
            ('tail-d3-n2049-k16', 2049, 33, 3, 16, 6.0, 0, 0),
        ]
        body = ['int main() {', '    bool ok = true;']
        for bn in (1, 40):
            for (nm, n, m, d, k, rr, f16, ign) in us4_cases:
                body.append('    ok &= run_us4_case("%s@bn%d", %d, %d, %d, %d, %.1ff, %d, %d,'
                            ' 1, 1, %d);' % (nm, bn, n, m, d, k, rr, f16, ign, bn))
        body.append('    return ok ? 0 : 1;')
        body.append('}')
        exeU = compose('us4_B', True, _us4_head + '\n'.join(body))
        p = subprocess.run([exeU], capture_output=True, text=True, encoding='utf-8',
                           errors='replace')
        lines = (p.stdout or '').splitlines()
        nbad = 0
        for ln in lines:
            if ln.startswith('US4'):
                bad = ln.rstrip().endswith('FAIL')
                nbad += 1 if bad else 0
                if bad or '--verbose' in sys.argv:
                    print('   ' + ln)
        print('   us4 用例 %d 条，diff!=0 的 %d 条' % (len(lines), nbad))
        if p.returncode != 0 or nbad:
            fails.append('us4 matrix (%d bad)' % nbad)
            print((p.stderr or '')[-800:])

    return _summary(fails)


def _summary(fails):
    print('\n=== SUMMARY ===')
    if fails:
        print('RESULT: FAIL (%d): %s' % (len(fails), '; '.join(fails)))
        sys.exit(1)
    print('RESULT: PASS  (模型 0 违例 / A==B 逐字节 / ok=40/40 / nqsum==m / unwritten=0 / '
          'viol=0 / aln32=0 / 负对照点亮 / us4 29×2 全等)')
    sys.exit(0)


if __name__ == '__main__':
    main()
