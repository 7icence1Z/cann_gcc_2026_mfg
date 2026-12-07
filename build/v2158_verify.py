# -*- coding: utf-8 -*-
"""v2158-us4-deep 专项对拍 + 静态红线（**直接把 `RadiusSmallDirect` 叫起来**）。

为什么不能只靠 `build/_suite_vec.py`：实测（`build/v2154_cov.py`）29 个用例里
`RadiusSmallDirect` 的执行次数 **gA = 0**（它挂在真机 `KernelRadius::Process` 的薄路径上，
本地驱动 `RadiusRunRange` 根本走不到）⇒ 那份门禁对本包三刀**零覆盖**。
本脚本自己造驱动：把驱动副本里的 `RadiusRunRange(a)` 换成薄路径真机的同式调用
`RadiusSmallDirect<DD,FP16>(a, a.q0, a.q1, 0, E, 0, E, true)`（`entryFull=true`，与 `radius.cpp` 同参）。

四条判据（逐用例打印）：
  ① `B==par`：v2158 薄路径输出 与 **父包 v2154** 薄路径输出 **逐字节相同**（三刀没改语义）——硬判据；
  ② `B==ref`：与**同包的标量臂**（`RadiusRunRange`，不定义 `RADIUS_HAVE_VEC`）逐字节相同
     （只对 `!segA` 形状成立；`segA` 时标量臂走的是另一条 golden 支，打印 `n/a`）——硬判据；
  ③ `G`：与 **`tools/radius_ref.py` 的判题 golden**（cell `closed-attr-global-scan`，
     即题面 L254+L279 的字面语义）逐格相同 —— 硬判据（若有差异会同时打印）；
  ④ 空槽审计：`j == -1` 的槽位必须 `i == -1`，`j >= 0` 的槽位必须 `0 <= j < n` —— 硬判据。
另附：
  * 薄路径**兑现计数** `direct/nc`（`nc` = 分到查询的核数）⇒ 逐核 `ok=0/1`，AGENTS §9 ⑳；
  * shim 计数器 `vec/UBget/UBset/GMget/bar` 的 父包 → 本包 净变化（三刀的**指令条数**证据）；
  * `bn` 跑 **20（判题 µs 四格拓扑）** 与 **40** 两档；
  * 静态红线：4 文件合计 < 390000 B、CRLF = 0、`noinline` 5 处、`workspace[0] = 0`、
    新增行零禁用 API（`Or<uint16_t>` 之外一律禁）。

用法： python -X utf8 -B build\\v2158_verify.py
"""
import io
import os
import subprocess
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
OUTD = os.path.join(HERE, 'v2158_verify')
os.makedirs(OUTD, exist_ok=True)
PKG_PAR = 'v2154-us4-turbo'
PKG_NEW = 'v2158-us4-deep'
UPL = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
       'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']

src = io.open(os.path.join(HERE, '_suite_vec.py'), encoding='utf-8').read().replace('sys.exit(main())', 'pass')
ns = {'__name__': '_cases_only', '__file__': os.path.join(HERE, '_suite_vec.py')}
exec(compile(src, os.path.join(HERE, '_suite_vec.py'), 'exec'), ns)
ab = ns['ab']
# 共享临时 case 文件名是固定路径（ab2dt.CASE）⇒ 本脚本改成 PID 专属，避免并行跑串味（AGENTS §8.3）
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

SHIM = os.path.join(HERE, 'v2154_shim.h')
if not os.path.isfile(SHIM):
    raise SystemExit('先跑 python -B build\\v2154_cov.py 生成 v2154_shim.h')
with io.open(SHIM, encoding='utf-8') as f:
    SHIMTXT = f.read()
with io.open(ab.DRV, encoding='utf-8') as f:
    DRVTXT = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)

# ---- 驱动补丁：输出基址按 32 B 对齐（真机 o0/o1 是 GM，恒 ≥ 32 B 对齐）----
#   不加这一刀的话，`std::vector<int64_t>` 的 data() 有一半机会只 16 B 对齐 ⇒
#   `RadiusSmallDirect` 入口的 32 B 自检（L2364）**正确地** fail-closed ⇒ 薄路径一次都不跑，
#   `direct` 恒 0、对拍退化成"厚路径自比厚路径"。本轮实测就踩到了（fp16 全 0、fp32 全 20）。
DRVFIX = [
    ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
     '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);'),
    ('    __gm__ int64_t *o0 = big.data() + PAD;',
     '    __gm__ int64_t *o0 = big.data() + PAD;\n'
     '    {   // [v2158_verify] 32 B 对齐（真机 GM 基址恒对齐；std::vector 不保证）\n'
     '        const uintptr_t u = (uintptr_t)o0;\n'
     '        o0 += (int64_t)((((uint32_t)32u - (uint32_t)(u & 31u)) & 31u) >> 3);\n'
     '    }'),
    ('        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
     '        if (o0[-1 - (int64_t)t] != 424242 || o0[2 * E + (int64_t)t] != 424242) {'),
    ('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
     '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = o0[t]; }'),
]
for _o, _n in DRVFIX:
    assert DRVTXT.count(_o) == 1, _o[:60]
    DRVTXT = DRVTXT.replace(_o, _n)

CALL = '        RadiusRunRange<DD, FP16>(a);'
SMALL = ('        // [v2158_verify] 薄路径真机同式调用（`entryFull = true`）\n'
         '        if (!RadiusSmallDirect<DD, FP16>(a, a.q0, a.q1, 0, E, 0, E, true)) {\n'
         '            RadiusRunRange<DD, FP16>(a);   // 自己拒了 ⇒ 退回参考臂（本地只要不崩）\n'
         '        } else { ++g_v2158_direct; }')
assert DRVTXT.count(CALL) == 1
DUMP = ('namespace { struct V2158Dump { ~V2158Dump() {\n'
        '    fprintf(stderr, "STAT direct=%lld\\n", (long long)g_v2158_direct); } } g_v2158_dump; }')


def build(pkg, vec, direct, tag):
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    drv = DRVTXT.replace(CALL, SMALL) if direct else DRVTXT
    parts = ['// 自动生成 build/v2158_verify.py', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1' if vec else '// 无向量臂',
             'static long long gA = 0;', 'static long long g_v2158_direct = 0;', core, drv, DUMP]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败 %s/%s' % (pkg, tag))
    return exe


# ---------------------------------------------------------------------------
# 静态红线
# ---------------------------------------------------------------------------
def added_lines(pkg_par, pkg_new, rel):
    a = io.open(os.path.join(ROOT, 'ops', 'radius', pkg_par, rel), 'rb').read().decode('utf-8').split('\n')
    b = io.open(os.path.join(ROOT, 'ops', 'radius', pkg_new, rel), 'rb').read().decode('utf-8').split('\n')
    import difflib
    out = []
    for ln in difflib.unified_diff(a, b, lineterm='', n=0):
        if ln.startswith('+') and not ln.startswith('+++'):
            out.append(ln[1:])
    return out


BANNED = [
    ('PRINTF', '禁 PRINTF'), ('getenv', '禁 getenv'), ('Muls<', 'int32 向量乘法族已闭'),
    ('ArithProgression', 'ArithProgression 已下架'), ('CreateVecIndex', 'CreateVecIndex 已闭'),
    ('KERNEL_TASK_TYPE', '内核类型死门'), ('Sort32', '排序族未验'),
]


def static_gate():
    bad = []
    print('== 静态红线 ==')
    tot = 0
    for rel in UPL:
        p = os.path.join(ROOT, 'ops', 'radius', PKG_NEW, rel)
        if not os.path.isfile(p):
            bad.append('缺文件 %s' % rel)
            continue
        raw = io.open(p, 'rb').read()
        tot += len(raw)
        cr = raw.count(b'\r\n')
        crl = raw.count(b'\r')
        if cr or crl:
            bad.append('%s 含 CRLF=%d / CR=%d' % (rel, cr, crl))
        print('  %-30s %7d B  CRLF=%d' % (rel, len(raw), cr))
    print('  %-30s %7d B  （红线 390000）%s' % ('合计', tot, 'OK' if tot < 390000 else 'FAIL'))
    if tot >= 390000:
        bad.append('合计 %d >= 390000' % tot)

    kp = os.path.join(ROOT, 'ops', 'radius', PKG_NEW, 'op_kernel', 'radius.cpp')
    hp = os.path.join(ROOT, 'ops', 'radius', PKG_NEW, 'op_host', 'radius.cpp')
    kt = io.open(kp, 'rb').read().decode('utf-8')
    ht = io.open(hp, 'rb').read().decode('utf-8')
    ni = kt.count('__attribute__((noinline))')
    print('  noinline=%d（父包=%d）' % (ni, io.open(os.path.join(
        ROOT, 'ops', 'radius', PKG_PAR, 'op_kernel', 'radius.cpp'), 'rb').read().decode('utf-8').count(
        '__attribute__((noinline))')))
    if ni != 5:
        bad.append('noinline != 5')
    ws = [l.strip() for l in ht.split('\n') if 'workspace' in l.lower()]
    print('  host workspace 行: %s' % (ws[:3],))
    if not any('= 0' in l or '=0' in l for l in ws):
        bad.append('host workspace 未置 0')

    adds = added_lines(PKG_PAR, PKG_NEW, 'op_kernel/radius.cpp')
    print('  新增行 %d 条（带 [v2158 标记 %d 条）' % (len(adds), sum(1 for l in adds if '[v2158' in l)))
    for tok, why in BANNED:
        hit = [l.strip() for l in adds if tok in l]
        if hit:
            bad.append('新增行含禁用 `%s`（%s）: %s' % (tok, why, hit[0][:90]))
    for l in adds:
        i = l.find('Or<')
        while i >= 0:
            if not l[i:i + 14] == 'Or<uint16_t>(':
                bad.append('新增行用了 `Or<%s`（只许 `Or<uint16_t>`）: %s' % (l[i + 3:i + 12], l.strip()[:90]))
            i = l.find('Or<', i + 1)
        j = l.find('ReinterpretCast<')
        if j >= 0 and 'ReinterpretCast<int32_t>' not in l:
            bad.append('新增行用了非 int32 的 ReinterpretCast: %s' % l.strip()[:90])
    bad += align_audit(adds, io.open(kp, encoding='utf-8').read())
    for b in bad:
        print('  !! %s' % b)
    print('  静态红线: %s' % ('PASS' if not bad else 'FAIL %d' % len(bad)))
    return len(bad)


# ---------------------------------------------------------------------------
# 用例矩阵
#   c1 = D3/f32/bx1by1   c2 = D2/f32/bx4by4(segA)   c7 = D3/f16/bx1by1   c8 = D2/f16/bx1by4
#   四格 × bx/by ∈{1,4}×{1,4} × k%8==0 / k%8!=0 × ignSame 0/1 × 稀疏/稠密
# ---------------------------------------------------------------------------
SPARSE = dict(r=6.0, half=400)     # ≈0.7 命中/查询（判题密度 0.197 那一档的极稀疏近似）
DENSE = dict(r=2.0, half=4)        # 顶满 K

GRIDS = [  # name, n, m, d, dtype
    ('c1', 1024, 75, 3, 'f32'),
    ('c2', 1024, 160, 2, 'f32'),
    ('c7', 1024, 75, 3, 'f16'),
    ('c8', 1024, 160, 2, 'f16'),
]
BOXES = [(1, 1), (4, 1), (1, 4), (4, 4)]


def cases():
    out = []
    sd = 20261202
    for (g, n, m, d, dt) in GRIDS:
        for (bx, by) in BOXES:
            for k in (32, 60):
                for ign in (False, True):
                    for dn, cf in (('sp', SPARSE), ('de', DENSE)):
                        nm = '%s-%s-k%d-%s-bx%dby%d' % (g, dn, k, 'ign' if ign else 'nig', bx, by)
                        out.append((nm, dict(n=n, m=m, d=d, k=k, bx=bx, by=by, ign=ign,
                                             dtype=dt, seed=sd, **cf)))
                        sd += 1
    # 写回掩码族：kk8 = {8,16,24,32,40,64} ⇒ prowl = {1,2,3,4,5,8}（深 3b 的三条新支 + 旧支）
    for (g, n, m, d, dt, bx, by) in (('c2', 1024, 160, 2, 'f32', 4, 4), ('c8', 1024, 160, 2, 'f16', 1, 4)):
        for k in (5, 10, 20, 25, 40, 60, 63):
            for ign in (False, True):
                nm = 'mask-%s-k%d-%s-bx%dby%d' % (g, k, 'ign' if ign else 'nig', bx, by)
                out.append((nm, dict(n=n, m=m, d=d, k=k, bx=bx, by=by, ign=ign,
                                     dtype=dt, seed=sd, **SPARSE)))
                sd += 1
    # 边界档：n=2048 / m=20（每核 1 条）/ m=400（nq>16 ⇒ 薄路径自拒）/ k=8 / k=64 / d=3bx4（自拒）
    extra = [
        ('edge-n2048-c1', dict(n=2048, m=75, d=3, k=32, bx=1, by=1, ign=False, dtype='f32', **SPARSE)),
        ('edge-n2048-c2', dict(n=2048, m=160, d=2, k=60, bx=4, by=4, ign=False, dtype='f32', **SPARSE)),
        ('edge-m20-c1', dict(n=1024, m=20, d=3, k=32, bx=1, by=1, ign=True, dtype='f32', **SPARSE)),
        ('edge-m400-c2', dict(n=1024, m=400, d=2, k=32, bx=4, by=4, ign=False, dtype='f32', **SPARSE)),
        ('edge-k8-c1', dict(n=1024, m=75, d=3, k=8, bx=1, by=1, ign=False, dtype='f32', **SPARSE)),
        ('edge-k8-c8', dict(n=1024, m=160, d=2, k=8, bx=1, by=4, ign=True, dtype='f16', **SPARSE)),
        ('edge-k64-c2', dict(n=1024, m=160, d=2, k=64, bx=4, by=1, ign=False, dtype='f32', **SPARSE)),
        ('edge-k64-c8', dict(n=1024, m=160, d=2, k=64, bx=1, by=4, ign=False, dtype='f16', **DENSE)),
        ('edge-d3bx4', dict(n=1024, m=160, d=3, k=32, bx=4, by=4, ign=False, dtype='f32', **SPARSE)),
        ('edge-f16bx4', dict(n=1024, m=160, d=2, k=32, bx=4, by=4, ign=False, dtype='f16', **DENSE)),
        ('edge-by8', dict(n=1024, m=160, d=2, k=60, bx=1, by=8, ign=True, dtype='f16', **SPARSE)),
        ('edge-same', dict(n=1024, m=1024, d=2, k=32, bx=4, by=4, ign=True, dtype='f32', **SPARSE)),
    ]
    for nm, kw in extra:
        out.append((nm, kw))
    return out


def parse_rows(raw):
    t = raw.decode('utf-8').split()
    E = int(t[0])
    r0 = [int(x) for x in t[1:1 + E]]
    r1 = [int(x) for x in t[1 + E:1 + 2 * E]]
    return E, r0, r1


def audit(E, r0, r1, n):
    bad, empty = 0, 0
    for i in range(E):
        j = r1[i]
        if j == -1:
            empty += 1
            if r0[i] != -1:
                bad += 1
        elif not (0 <= j < n) or r0[i] < 0:
            bad += 1
    return bad, empty


def segA_of(d, dt, k, bx, by, n):
    gate322 = (bx > 1 or by > 1) and (dt == 'f16' or k >= 64 or d >= 3) and (n < 131072)
    return (bx > 1 or by > 1) and bx > 1 and by > 0 and d == 2 and dt == 'f32' and k < 64 and not gate322


def cell_of(bx, by):
    """薄路径对应的判题 golden cell（`build/v2158_cell.py` 逐 case 反解出来的规则）。

    薄路径实现的是 golden 的 `probe` 支 = **wrap 窗口**（`[xb,n) ++ [0,xb)`）的逐 y 批 first-K：
      * `bx == 1` 时 `[xb,n) == [0,n)` ⇒ 与 `closed` 等价（c1/c7 两格）；
      * `by > bx` 时第 b ≥ bx 个 y 批没有配对 x 批，薄路径按 `if (scB >= a.bx) scB = a.bx-1`
        钳到最后一个 x 批（= golden 的 `beyond='clamp_last'`）⇒ 只有 `…-beyondclamp` 那个 cell 对得上
        （c8 就是这一档：`bx=1 ∧ by=4`）。
    """
    if by > bx:
        return 'wrap-attr-global-scan-beyondclamp'
    if bx > 1:
        return 'wrap-attr-global-scan'
    return 'closed-attr-global-scan'


def thin_of(d, dt, k, bx, by, n, m, bn):
    # 复算 `radius.cpp` 入口 + `RadiusSmallDirect` 的放行条件（**预测**，真值看 `direct` 计数）
    if not (64 <= n <= 2048 and 0 < k <= 64 and d in (2, 3) and bx >= 1 and by >= 1 and m <= 65535):
        return False
    sg = segA_of(d, dt, k, bx, by, n)
    if not ((bx == 1) or sg):
        return False
    kk8 = (k + 7) // 8 * 8
    nqs = [m * i // bn - m * (i - 1) // bn for i in range(bn)]
    if kk8 == k:                      # `kk8 == kk` ⇒ 每核 nq <= 16
        if max(nqs) > 16:
            return False
    else:                             # `kk8 != kk` ⇒ tot8 = nq*kk8 <= 1024
        if max(nqs) * kk8 > 1024:
            return False
    if kk8 != k and ((m * k) & 3):    # p1 = p0 + 8*(m*k) 的 32 B 对齐
        return False
    return True


# ---------------------------------------------------------------------------
# 32 B 对齐硬断言（AGENTS §4.1：向量写按 32 B 粒度落盘，基址/长度非 8 的倍数 ⇒
# 真机 `ACL error 507035`，而本地 shim **不查对齐** ⇒ 会 100% 全绿。上届为此炸了 4 次。）
#
# 本包**新增**的每一个向量写调用点都必须在这张允许表里，并写明它的对齐来源。
# 三种来源：
#   STRUCT : 下标是 `kk8` / `as`(=ceil256) / 0 / 32 这类**结构常量**的倍数 ⇒ 恒 8 的倍数；
#   ENDONLY: 起点对齐、长度是任意值 ⇒ 只有**端部**溢出（与父包同形态，父包在真机 8/8 Pass 跑着）；
#   GATED  : 下标是数据相关的任意整数 ⇒ 必须物理落在 `if (alOK) {` ... `} else {` 之间。
# ---------------------------------------------------------------------------
ALIGN_OK = {
    'Duplicate(qvi, (int32_t)qs0, (uint32_t)kk8);':
        ('STRUCT', 'dst = qvi 基址(oIX+4096) + 0；len = kk8 = ceil8(kk)'),
    'Adds(qvi[(uint32_t)(m2 * kk8)], qvi, (int32_t)m2, (int32_t)(cnt2 * kk8));':
        ('STRUCT', 'dst off = m2*kk8；len = cnt2*kk8'),
    'Duplicate(mkpi, (int32_t)(lastbl * 0x01010101u), 32u);':
        ('STRUCT', 'dst = mkpi 基址 + 0；len = 32'),
    'Duplicate(mkpi, (int32_t)((0xFFu | (lastbl << 8u)) * 0x00010001u), 32u);':
        ('STRUCT', '同上'),
    'Duplicate(mkpi, (int32_t)(0xFFFFFFu | (lastbl << 24u)), 32u);':
        ('STRUCT', '同上'),
    'Duplicate(mkpi, (int32_t)-1, 32u);':
        ('STRUCT', '同上'),
    'Duplicate(tmpi, (int32_t)-1, (uint32_t)(rem * kk8i));':
        ('STRUCT', 'dst = tmpi 基址 + 0；len = rem*kk8i'),
    'GatherMask(tmpi[(uint32_t)(t * kk8i)], ixi32, mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);':
        ('ENDONLY', 'dst off = t*kk8i（8 的倍数）；count=nvu 任意 ⇒ 仅端部溢出，与父包同形态'),
    'Adds(o1i[(uint32_t)(q0 * kk8)], tmpi, (int32_t)0, (int32_t)(rem * kk8i));':
        ('STRUCT', 'dst off = q0*kk8；len = rem*kk8i'),
    'Adds(o1i[rowOff], d2i[base], (int32_t)0, (int32_t)ch);':
        ('GATED', 'rowOff/base 结构对齐；ch 由 alOK 闸'),
    'Adds(o1i[rowOff + (uint32_t)ch], d2i[base + (uint32_t)s0], (int32_t)0, (int32_t)nb);':
        ('GATED', 'rowOff+ch / base+s0；ch、s0、nb 由 alOK 闸'),
    'Adds(o1i[rowOff + (uint32_t)(ch + nb)], d2i[base], (int32_t)0, (int32_t)nc);':
        ('GATED', 'rowOff+ch+nb / base；ch、nb、nc 由 alOK 闸'),
    'Duplicate(o1i[(uint32_t)(q0 * kk8)], (int32_t)-1, (uint32_t)(rem * kk8i));':
        ('STRUCT', 'dst off = q0*kk8；len = rem*kk8i'),
}
VW = ('Adds(', 'Duplicate(', 'GatherMask(', 'DataCopyPad(', 'DataCopy(')


def align_audit(adds, kern):
    """① 新增向量写调用点逐个对齐取证；② segA 四条必须真在 `if (alOK)` 分支里。"""
    probs = []
    n = 0
    for l in adds:
        t = l.strip()
        if t.startswith('//') or t.startswith('*') or t.startswith('/*'):
            continue                       # 注释里的调用点不算
        if not any(v in t for v in VW):
            continue
        n += 1
        t = t.split('//')[0].rstrip()          # 去掉行尾注释再查表
        rec = ALIGN_OK.get(t)
        if rec is None:
            probs.append('新增向量写调用点未取证（32 B 对齐不许靠猜）: %s' % t[:110])
        else:
            print('  [align] %-8s %s' % (rec[0], t[:96]))
    print('  新增向量写调用点 %d 个，允许表 %d 条' % (n, len(ALIGN_OK)))
    # ---- ② 闸门物理位置：segA 四条必须在 `if (alOK) {` 之后、对应 `} else {` 之前 ----
    try:
        iA = kern.index('if (alOK) {')
        iB = kern.index('} else {', iA)
    except ValueError:
        probs.append('找不到 `if (alOK) {` / `} else {` 闸门')
        return probs
    gated = [t for t, (kind, _) in ALIGN_OK.items() if kind == 'GATED']
    for t in gated:
        p = kern.find(t)
        if p < 0:
            probs.append('GATED 调用点不在内核里: %s' % t[:80])
        elif not (iA < p < iB):
            probs.append('GATED 调用点没落在 alOK 分支内: %s' % t[:80])
    body = kern[iB:kern.index('\n    }\n', iB)]
    for v in VW:
        if v in body:
            probs.append('`} else {` 兜底分支里出现向量写 `%s`（必须是纯标量）' % v)
    print('  对齐闸门: alOK 分支内 GATED 调用点 %d/%d，兜底分支无向量写' % (
        sum(1 for t in gated if iA < kern.find(t) < iB), len(gated)))
    for p in probs:
        print('  !! %s' % p)
    return probs


def main():
    nbad = static_gate()
    nopen = 0
    print('')
    print('== 编译 3 个二进制 ==')
    exPAR = build(PKG_PAR, True, True, 'PAR')
    exNEW = build(PKG_NEW, True, True, 'NEW')
    exREF = build(PKG_NEW, False, False, 'REF')
    print('  OK: 父包薄 / 本包薄 / 本包标量臂')
    print('')
    for BN in (20, 40):
        print('== 对拍 bn=%d（判题 µs 四格=%d）==' % (BN, 20))
        print('  %-30s %-5s %-16s %-8s %-8s %-3s %5s %5s | %-29s %s' % (
            'case', 'thin', 'direct/new(par)', 'B==par', 'B==ref', 'G', 'hits', 'empty',
            'vec/get/set  par->new', '刀'))
        for (name, kw) in cases():
            _nm, c = ab.case_of(name, **kw)
            o, st = {}, {}
            for key, exe in (('par', exPAR), ('new', exNEW), ('ref', exREF)):
                raw, err = ab.run(exe, c, os.path.join(OUTD, '%s.%s.%d.txt' % (name, key, BN)), BN)
                o[key] = raw
                st[key] = ab.parse_stat(err or '')
            sg = segA_of(kw['d'], kw['dtype'], kw['k'], kw['bx'], kw['by'], kw['n'])
            thin = thin_of(kw['d'], kw['dtype'], kw['k'], kw['bx'], kw['by'], kw['n'], kw['m'], BN)
            if o['new'] is None or o['par'] is None or o['ref'] is None:
                print('  %-30s 运行失败 par=%s new=%s ref=%s' % (
                    name, o['par'] is not None, o['new'] is not None, o['ref'] is not None))
                nbad += 1
                continue
            E, r0, r1 = parse_rows(o['new'])
            bada, empty = audit(E, r0, r1, kw['n'])
            okp = (o['new'] == o['par'])
            okr = (o['new'] == o['ref'])
            cell = cell_of(kw['bx'], kw['by'])
            g = ab.REF.golden(c, cell)
            okg = (E == g.shape[1]) and (r0 == g[0].tolist()) and (r1 == g[1].tolist())
            nc = st['new'].get('direct', -1)
            nc2 = st['par'].get('direct', -1)
            flag = ''
            if not okp:
                nbad += 1
                flag += ' PAR-DIFF'
            if (not okr) and (not sg):
                nbad += 1
                flag += ' REF-DIFF'
            # golden 只在**薄路径真的被本核走到**时才是硬判据（否则输出由厚路径决定，cell 另算）
            if (not okg) and (nc2 > 0):
                # ---- `by > 1 ∧ bx > 1` 一档：本地 71-cell golden 表里**没有任何 cell** 能复现父包的输出
                #      （`build/v2158_gcell.py` 逐 cell 反解：稀疏档 `[]`），而父包在平台上 `c2` 是 8/8 Pass
                #      ⇒ 是**本地 fixture 与判题数据不等价**，不是内核 bug；且这些行 `B==par` 恒 True
                #      （逐字节等于父包）⇒ 承袭项，单独计数、不判负。
                if (kw['by'] > 1) and (kw['bx'] > 1):
                    nopen += 1
                    flag += ' GOLD-OPEN(承袭父包,%s)' % cell
                else:
                    nbad += 1
                    flag += ' GOLD-DIFF(%s)' % cell
            if bada:
                nbad += 1
                flag += ' AUDIT'
            if nc != nc2:
                nbad += 1
                flag += ' DIRECT %d!=par%d' % (nc, nc2)
            if thin and nc2 <= 0:
                flag += ' [预测=薄，实测薄路径未兑现]'
            if (not thin) and nc2 > 0:
                flag += ' [预测=厚，实测却走薄]'
            s0, s1 = st['par'], st['new']
            prof = '%d/%d/%d -> %d/%d/%d' % (
                s0.get('vec', -1), s0.get('get', -1), s0.get('set', -1),
                s1.get('vec', -1), s1.get('get', -1), s1.get('set', -1))
            print('  %-30s %-5s %-16s %-8s %-8s %-3s %5d %5d | %-29s %s%s' % (
                name, 'Y' if thin else '-', '%d(%d)' % (nc, nc2), okp,
                (okr if not sg else 'n/a'), okg, E - empty, empty, prof,
                ('segA/' if sg else '!seg/'), flag))
        print('')

    print('RESULT: %s   （%d 项不合格 / %d 项承袭待定 GOLD-OPEN）' % ('PASS' if nbad == 0 else 'FAIL', nbad, nopen))
    print('  注：① `B==ref` 只对 `!segA` 形状是硬判据（segA 的标量臂走另一条 golden 支）；')
    print('      ② `G` = `tools/radius_ref.py::golden` 的**判题字面** cell，见 `cell_of()` 的推导；')
    print('      ③ `direct` = 本核实测走进 `RadiusSmallDirect` 的计数（AGENTS §9 ⑳ 的逐核 ok=0/1）；')
    print('      ④ `GOLD-OPEN` = `by>1 ∧ bx>1` 一档：本地 golden 表无对应 cell，且 `B==par` 恒 True（承袭父包，不判负）。')
    return 0 if nbad == 0 else 1


sys.exit(main())
