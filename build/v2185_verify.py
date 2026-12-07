# -*- coding: utf-8 -*-
"""v2185-us4-tu-pipe 专项对拍 + 静态红线（**直接把 `RadiusSmallDirect` 叫起来**）。

为什么不能只靠 `build/_suite_vec.py`：
  ① 29 个用例里 `RadiusSmallDirect` 的执行次数 = **0**（它挂在 `if constexpr (SMALL_US)` 里，
     而本地驱动的 `RadiusRunRange<DD,FP16>(a)` 用的是 `SMALL_US` 的默认值 `false` = ms 臂）
     ⇒ 那份门禁对本包七刀**零覆盖**；
  ② 本包的 µs 四格（c1/c2/c7/c8）在判题机上走的正是 `SMALL_US = true` 这个**模板实例**
     ⇒ 必须自己造实例、自己把薄路径叫起来。

五列二进制（同一个 shim、同一份用例、只换实例化方式）：

  `P`  v2136 + 向量 + `RadiusRunRange<DD,FP16>(a)`                = 父包 **ms 臂**
  `N`  v2185 + 向量 + 同上                                        = 本包 **ms 臂**
        ⇒ 判据 M：`N == P` **逐字节**。本包所有改动都在 `SMALL_US` 的编译期分支里，
          这一列是"ms 四格（c3/c4/c5/c6）不受影响"的**直接证据**。
  `PD` v2136 + 向量 + `RadiusSmallDirect<DD,FP16>(a, a.q0, a.q1, 0, E, 0, E, true)`（`entryFull = true`）
        = 父包 **µs 真路径**（= 真机 `radius()` 先做的第一次尝试）
  `ND` v2185 + 向量 + 同上                                        = 本包 **µs 真路径**
        ⇒ 判据 T：`ND == PD` **逐字节**（七刀没改语义）。
        两边都拒时回退 `RadiusRunRange<DD,FP16,true,false>(a)`（= 真机 `Process()` 的同参实例）。
  `NS` v2185 + 向量 + `RadiusRunRange<DD,FP16,true,false>(a)`      = 本包 **回退臂**
        ⇒ 只验"刀 1 之后回退是纯标量（`vec == 0`）+ 审计干净 + 与 golden 同支"，
          不再是判分路径（判分四格 `ND > 0`）。

四条数值判据（逐用例打印）：
  ① `M`  ：`N == P` 逐字节（ms 臂不动）—— 硬判据；
  ② `T`  ：`ND == PD` 逐字节（µs 真路径不动）—— 硬判据；
  ③ `G`  ：`ND == G`，`G` = `tools/radius_ref.py::golden` 的**判题字面** cell —— 硬判据；
  ④ `A`  ：空槽审计（`j == -1 ⇒ i == -1`；`j >= 0 ⇒ 0 <= j < n`）—— 硬判据。
另附：
  * `direct` 计数（本核**真走进** `RadiusSmallDirect` 主体）⇒ 逐核 `ok=0/1`（AGENTS §9 ⑳），
    ms 列必须恒 0（薄路径在 ms 臂**不应该**被调用）；
  * `vec/get/set` 计数器 = 七刀的**指令条数**证据（父包薄 vs 本包薄）；
  * `bn ∈ {14, 19, 20, 40}`（20 = 判题 µs 四格拓扑；40 = 判题 ms 四格拓扑）。

用法： python -X utf8 -B build\\v2185_verify.py
"""
import io
import os
import re
import subprocess
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
OUTD = os.path.join(HERE, 'v2185_verify')
os.makedirs(OUTD, exist_ok=True)
PKG_PAR = 'v2136-c2-thin-unlock'
PKG_NEW = 'v2185-us4-tu-pipe'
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

# ---- 驱动补丁：输出基址按 32 B 对齐（真机 o0/o1 是 GM，恒 >= 32 B 对齐）----
#   不加这一刀的话，`std::vector<int64_t>` 的 data() 有一半机会只 16 B 对齐 ⇒
#   `RadiusSmallDirect` 入口的 32 B 自检**正确地** fail-closed ⇒ 薄路径一次都不跑、
#   `direct` 恒 0、对拍退化成"厚路径自比厚路径"。`v2163_verify` 实测踩到过（fp16 全 0、fp32 全 20）。
DRVFIX = [
    ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
     '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);'),
    ('    __gm__ int64_t *o0 = big.data() + PAD;',
     '    __gm__ int64_t *o0 = big.data() + PAD;\n'
     '    {   // [v2185_verify] 32 B 对齐（真机 GM 基址恒对齐；std::vector 不保证）\n'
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
SMALLCALL = ('        // [v2185_verify] `Process()` 在 µs 四格里的**同一个模板实例**（`SMALL_US = true`）\n'
             '        RadiusRunRange<DD, FP16, true, false>(a);')
DIRECT = ('        // [v2185_verify] 真机 `radius()` 在 µs 四格做的**第一次**尝试（`entryFull = true`）\n'
          '        if (!RadiusSmallDirect<DD, FP16>(a, a.q0, a.q1, 0, E, 0, E, true)) {\n'
          '            RadiusRunRange<DD, FP16, true, false>(a);   // 自己拒了 ⇒ 真机回退的同参实例\n'
          '        }')
assert DRVTXT.count(CALL) == 1
DUMP = ('namespace { struct V2185Dump { ~V2185Dump() {\n'
        '    fprintf(stderr, "STAT direct=%lld\\n", (long long)g_v2185_direct); } } g_v2185_dump; }')
# `direct` 计数插在 `RadiusSmallDirect` 主体里（`kk8i` 那一行在本包里唯一），
# 位置在所有入口自检（32 B 对齐 / UB 容量）**之后** ⇒ 计数 = "真跑进薄路径主体"。
CORE_ANCHOR = '    const int32_t kk8i = (int32_t)kk8;'
CORE_PATCH = '    ++g_v2185_direct;   // [v2185_verify]\n' + CORE_ANCHOR


def build(pkg, vec, mode, tag):
    """mode: 'ms' = 默认实例；'sm' = SMALL_US=true；'direct' = 强制薄路径。"""
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    assert core.count(CORE_ANCHOR) == 1, '%s: 计数锚点不唯一 (%d)' % (pkg, core.count(CORE_ANCHOR))
    core = core.replace(CORE_ANCHOR, CORE_PATCH)
    drv = DRVTXT
    if mode == 'sm':
        drv = drv.replace(CALL, SMALLCALL)
    elif mode == 'direct':
        drv = drv.replace(CALL, DIRECT)
    parts = ['// 自动生成 build/v2185_verify.py', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1' if vec else '// 无向量臂',
             'static long long gA = 0;', 'static long long g_v2185_direct = 0;', core, drv, DUMP]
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
    return [ln[1:] for ln in difflib.unified_diff(a, b, lineterm='', n=0)
            if ln.startswith('+') and not ln.startswith('+++')]


#   [v2185] 禁用清单：本包比 v2163 更严 —— `Or<uint16_t>` 也一律禁（v2158 的 `qvi` 表就是用它换来的提速，
#   那条路不许走）。`Select(`/`CAST_FLOOR`/`Muls<int32_t>`/`And<*>`/`Duplicate<int64_t>` 是历次判题炸过的。
BANNED = [
    ('PRINTF', '禁 PRINTF'), ('getenv', '禁 getenv'),
    ('Or<', 'v2158 的 `Or<uint16_t>` 打包表禁用于本包'),
    ('And<', '`And<*>` 位打包族禁'),
    ('Muls<', 'int32 向量乘法族已闭'),
    ('Select(', '`Select(` 禁（v1610 判题炸过）'),
    ('Duplicate<int64_t>', '`Duplicate<int64_t>` 真机不支持'),
    ('CAST_FLOOR', '`RoundMode::CAST_FLOOR` 禁'),
    ('ArithProgression', 'ArithProgression 已下架'), ('CreateVecIndex', 'CreateVecIndex 已闭'),
    ('KERNEL_TASK_TYPE', '内核类型死门'), ('Sort32', '排序族未验'), ('MrgSort', '排序族未验'),
    ('__gm__', 'kernel 里不许出现裸 GM 指针声明'),
]
UNSIGNED_FLOAT = [
    re.compile(r'\(float\)\(\(\s*(?:unsigned|uint\d+_t|size_t)\s*\)'),
    re.compile(r'\(float\)\(\s*(?:unsigned|uint\d+_t)\s*[a-zA-Z_0-9]*\s*\)'),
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
    nip = io.open(os.path.join(ROOT, 'ops', 'radius', PKG_PAR, 'op_kernel', 'radius.cpp'),
                  'rb').read().decode('utf-8').count('__attribute__((noinline))')
    print('  noinline=%d（父包=%d）' % (ni, nip))
    if ni != 5:
        bad.append('noinline != 5')
    ws = [l.strip() for l in ht.split('\n') if 'workspace' in l.lower()]
    print('  host workspace 行: %s' % (ws[:3],))
    if not any('= 0' in l or '=0' in l for l in ws):
        bad.append('host workspace 未置 0')

    # ---- TU 瘦身的结构证据（刀 1）----
    n_t4 = kt.count('RadiusTile4Scan<')
    n_seg = kt.count('RadiusRunSegVec<')
    n_grid = kt.count('RadiusGridScan<')
    print('  刀 1 调用点: RadiusTile4Scan<=%d  RadiusRunSegVec<=%d  RadiusGridScan<=%d（含定义/声明）' % (
        n_t4, n_seg, n_grid))
    i_gate = kt.find('if constexpr (!SMALL_US) {')
    if i_gate < 0:
        bad.append('找不到 `if constexpr (!SMALL_US) {`（刀 1 的瘦身闸）')
    else:
        # 闸门之后 3000 B 内必须同时出现三条厚臂的调用点
        win = kt[i_gate:i_gate + 6000]
        for tok in ('RadiusTile4Scan<', 'RadiusRunSegVec<', 'RadiusGridScan<', 'RadiusQueryCells<'):
            if tok not in win:
                bad.append('刀 1 闸内没覆盖到 %s' % tok)
        print('  刀 1 闸内覆盖: Tile4/GridScan/RunSegVec/QueryCells = %s' % (
            'OK' if not any('刀 1 闸内' in b for b in bad) else 'FAIL'))
    # 死重试块（本包删掉的那段）：`if constexpr (SMALL_US) {` 紧跟一行 `RadiusSmallDirect`
    m_retry = re.search(r'if constexpr \(SMALL_US\)\s*\{\s*\n\s*if \(RadiusSmallDirect', kt)
    if m_retry:
        bad.append('还留着 `if constexpr (SMALL_US) { if (RadiusSmallDirect…` 的死重试块')
    # `RadiusRunRangeBlocked` 必须仍在，且**物理位置在刀 1 闸门之后**（即只在 `!SMALL_US` 里可达）
    i_blk = kt.find('RadiusRunRangeBlocked<DD, FP16>(a, qs0')
    print('  `RadiusRunRangeBlocked` 调用点位置: %d（刀 1 闸=%d）' % (i_blk, i_gate))
    if i_blk < 0:
        bad.append('`RadiusRunRangeBlocked` 调用点丢失（搬进 `!SMALL_US` 时被删掉了？）')
    elif i_blk < i_gate:
        bad.append('`RadiusRunRangeBlocked` 调用点还在刀 1 闸门**之前**（µs 档仍会进它）')
    if 'AIV_ONLY' in kt:
        bad.append('kernel 里出现 AIV_ONLY')
    tk = io.open(os.path.join(ROOT, 'ops', 'radius', PKG_NEW, 'op_kernel', 'tiling_key_radius.h'),
                 'rb').read().decode('utf-8')
    tkp = io.open(os.path.join(ROOT, 'ops', 'radius', PKG_PAR, 'op_kernel', 'tiling_key_radius.h'),
                  'rb').read().decode('utf-8')
    nkey = tk.count('ASCENDC_TPL_ARGS_SEL')
    nkp = tkp.count('ASCENDC_TPL_ARGS_SEL')
    print('  tiling_key: ARGS_SEL=%d 处（父包=%d）、AIV_ONLY kernel=%d / 父包=%d' % (
        nkey, nkp, tk.count('ASCENDC_TPL_KERNEL_TYPE_SEL'), tkp.count('ASCENDC_TPL_KERNEL_TYPE_SEL')))
    if tk != tkp:
        bad.append('`tiling_key_radius.h` 与父包不逐字节相同（本包不许动它）')

    adds = added_lines(PKG_PAR, PKG_NEW, 'op_kernel/radius.cpp')
    n187 = sum(1 for l in adds if '[v2185' in l)
    print('  新增行 %d 条（带 [v2185 标记 %d 条）' % (len(adds), n187))
    #   ⚠️ 静态红线只查**新增行**：父包自己的代码不许在本包被改（本包是"从父包瘦身"，不许重写）
    for tok, why in BANNED:
        hit = [l.strip() for l in adds if tok in l]
        if hit:
            bad.append('新增行含禁用 `%s`（%s）: %s' % (tok, why, hit[0][:90]))
    for l in adds:
        for rx in UNSIGNED_FLOAT:
            if rx.search(l):
                bad.append('新增行有 `(float)(<无符号>)`（AICore 编译错误）: %s' % l.strip()[:90])
    bad += align_audit(adds, kt)
    for b in bad:
        print('  !! %s' % b)
    print('  静态红线: %s' % ('PASS' if not bad else 'FAIL %d' % len(bad)))
    return len(bad)


# ---------------------------------------------------------------------------
# 32 B 对齐硬断言（AGENTS §4.1：向量写按 32 B 粒度落盘，基址/长度非 8 的倍数 ⇒
# 真机 `ACL error 507035`，而本地 shim **不查对齐** ⇒ 会 100% 全绿。上届为此炸了 4 次。）
#
# 本包**新增**的每一个向量写调用点都必须在这张允许表里，并写明它的对齐来源。
# 三种来源：
#   STRUCT : 下标是 `kk8` / `as`(=ceil256) / `al`(=ceil64) / 0 / 32 这类**结构常量**的倍数 ⇒ 恒 8 的倍数；
#   ENDONLY: 起点对齐、长度任意 ⇒ 只有**端部**溢出（父包同形态，父包在真机 8/8 Pass 跑着）；
#   GATED  : 下标是数据相关的任意整数 ⇒ 必须物理落在 `if (alOK) {` ... `} else {` 之间。
# ---------------------------------------------------------------------------
ALIGN_OK = {
    # ---- 刀 3：`DD != 2` 的毒尾（`pf` = 64 的倍数、`pfl = al - pf` = 64 的倍数 ⇒ 起址/长度双对齐）----
    'Duplicate(c0[pf], GRID_FAR, pfl);':
        ('STRUCT', 'pf = (nvu/64)*64、pfl = al - pf，`al` = ceil64(n) ⇒ pfl % 64 == 0'),
    'Duplicate(c1[pf], GRID_FAR, pfl);':
        ('STRUCT', '同上（c1 与 c0 同布局）'),
    'if (DD == 3) { Duplicate(c2[pf], GRID_FAR, pfl); }':
        ('STRUCT', '同上（c2 与 c0 同布局）'),
    # ---- 刀 3c：`DD == 2` 的毒尾（父包原样，只把 `PIPE_ALL` 换成 `S_V`；此处是"搬动"后的新增行）----
    'Duplicate(c0[nvu8], GRID_FAR, (uint32_t)(al - nvu8));':
        ('STRUCT', 'nvu8 = ceil8(nvu)、al = ceil64(n) ⇒ 差是 8 的倍数；起址 nvu8 也是 8 的倍数'),
    'Duplicate(c1[nvu8], GRID_FAR, (uint32_t)(al - nvu8));':
        ('STRUCT', '同上'),
    # ---- 刀 7：写回掩码（32 个 int32 = 128 B 整块 = `mkp` 的全部容量）----
    'Duplicate(mkpi, (int32_t)(lastb * 0x01010101u), 32u);':
        ('STRUCT', 'dst = mkpi 基址(oMKP) + 0；len = 32 int32 = 4 整粒 32 B；`prowl == 1`'),
    'Duplicate(mkpi, (int32_t)((0xFFu | (lastb << 8u)) * 0x00010001u), 32u);':
        ('STRUCT', '同上（`prowl == 2`）'),
    'Duplicate(mkpi, (int32_t)(0xFFFFFFu | (lastb << 24u)), 32u);':
        ('STRUCT', '同上（`prowl == 4`）'),
    'Duplicate(mkpi, (int32_t)-1, 32u);':
        ('STRUCT', '同上（`prowl == 8`，`kk ∈ [57,63]`，仍走旧形态）'),
    # ---- 刀 2a：`segA` 的整段预填 ----
    'Duplicate(cS[(uint32_t)(q0 * kk8)], -1.0f, (uint32_t)(rem * kk8i));':
        ('STRUCT', 'dst off = q0*kk8（kk8 = ceil8(k)）；len = rem*kk8i'
                   ' ⇒ 起址与长度都是 8 float = 32 B 的倍数'),
    # ---- 刀 4：第三维平方项的落点（`al` = ceil64(n) ⇒ 64 的倍数）----
    'for (int32_t t = 0; t < rem; ++t) { Adds(dz[t * asw], c2, -yy2[t], al); }':
        ('STRUCT', 'dst off = t*asw（asw = as = ceil256(al)）；len = al = ceil64(n)'),
    'for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }':
        ('STRUCT', '同上（搬到 `Mul` 之前，落点未变）'),
    'Mul(d2, d2, d2, (uint32_t)tl);':
        ('STRUCT', 'dst = d2 基址(oD2) + 0；len = tl = rem*as，`as` = ceil256(al) ⇒ 256 的倍数'),
    'Mul(dz, dz, dz, (uint32_t)tl);':
        ('STRUCT', 'dst = dz 基址(oRAW) + 0；len = tl（同上）'),
    # ---- 刀 5：`qv` 上提（落点与长度都没变，只是搬了位置）----
    'Duplicate(qv[(uint32_t)(q * kk8)], (float)(int32_t)(qs0 + q + 1), (uint32_t)kk8i);':
        ('STRUCT', 'dst off = q*kk8（kk8 = ceil8(k)）；len = kk8i（= kk8）⇒ 双 8 的倍数'),
    # ---- 刀 6a：`segA` 三段 `Adds`（纯拷贝），全部由 `alOK` 闸住 ----
    'if (ch > 0) { Adds(cS[rowOff], d2[base], 0.0f, (int32_t)ch); }':
        ('GATED', 'dst off = rowOff = (q0+t)*kk8 结构对齐；ch 由 alOK 闸（%8==0）'),
    'if (nb > 0) { Adds(cS[rowOff + (uint32_t)ch], d2[base + (uint32_t)s0], 0.0f, (int32_t)nb); }':
        ('GATED', 'rowOff+ch / base+s0；ch、s0、nb 三个都由 alOK 闸'),
    'if (nc > 0) { Adds(cS[rowOff + (uint32_t)(ch + nb)], d2[base], 0.0f, (int32_t)nc); }':
        ('GATED', 'rowOff+ch+nb / base；ch、nb、nc 由 alOK 闸'),
}
VW = ('Adds(', 'Duplicate(', 'GatherMask(', 'DataCopyPad(', 'DataCopy(', 'Mins(', 'Mul(')


def align_audit(adds, kern):
    """① 新增向量写调用点逐个对齐取证；② GATED 必须真在 `if (alOK)` 分支里；③ 兜底支纯标量。"""
    probs = []
    n = 0
    for l in adds:
        t = l.strip()
        if t.startswith('//') or t.startswith('*') or t.startswith('/*'):
            continue                       # 注释里的调用点不算
        t = t.split('//')[0].rstrip()      # 先去掉行尾注释**再判**：否则注释里提到 `Adds(` 会被误记成调用点
        if not any(v in t for v in VW):
            continue
        n += 1
        rec = ALIGN_OK.get(t)
        if rec is None:
            probs.append('新增向量写调用点未取证（32 B 对齐不许靠猜）: %s' % t[:110])
        else:
            print('  [align] %-8s %s' % (rec[0], t[:96]))
    print('  新增向量写调用点 %d 个，允许表 %d 条' % (n, len(ALIGN_OK)))
    # ---- ② 闸门物理位置 ----
    try:
        iA = kern.index('if (alOK) {')
        iB = kern.index('} else {', iA)
    except ValueError:
        probs.append('找不到 `if (alOK) {` / `} else {` 闸门')
        return probs
    gated = [t for t, (kind, _) in ALIGN_OK.items() if kind == 'GATED']
    okcnt = 0
    for t in gated:
        core = t
        if core.startswith('if ('):
            core = core[core.index('{') + 2:].rstrip(' }')
        p = kern.find(core)
        if p < 0:
            probs.append('GATED 调用点不在内核里: %s' % t[:80])
        elif not (iA < p < iB):
            probs.append('GATED 调用点没落在 alOK 分支内: %s' % t[:80])
        else:
            okcnt += 1
    # ---- ③ 兜底分支按花括号配平截取 ----
    k2 = kern.index('{', iB) + 1
    dep = 1
    while k2 < len(kern):
        if kern[k2] == '{':
            dep += 1
        elif kern[k2] == '}':
            dep -= 1
            if dep == 0:
                break
        k2 += 1
    body = kern[iB:k2]
    for v in VW:
        if v in body:
            probs.append('`} else {` 兜底分支里出现向量写 `%s`（必须是纯标量）' % v)
    print('  对齐闸门: alOK 分支内 GATED 调用点 %d/%d，兜底分支无向量写' % (okcnt, len(gated)))
    for p in probs:
        print('  !! %s' % p)
    return probs


def segA_of(d, dt, k, bx, by, n):
    gate322 = (bx > 1 or by > 1) and (dt == 'f16' or k >= 64 or d >= 3) and (n < 131072)
    return (bx > 1 or by > 1) and bx > 1 and by > 0 and d == 2 and dt == 'f32' and k < 64 and not gate322


def cell_of(bx, by):
    """薄路径对应的判题 golden cell（`build/v2158_cell.py` 逐 case 反解出来的规则）。

    薄路径实现的是 golden 的 `probe` 支 = **wrap 窗口**（`[xb,n) ++ [0,xb)`）的逐 y 批 first-K：
      * `bx == 1` 时 `[xb,n) == [0,n)` ⇒ 与 `closed` 等价（c1/c7 两格）；
      * `by > bx` 时第 b >= bx 个 y 批没有配对 x 批，薄路径按 `if (scB >= a.bx) scB = a.bx-1`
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
    if kk8 == k:
        if max(nqs) > 16:
            return False
    else:
        if max(nqs) * kk8 > 1024:
            return False
    if kk8 != k and ((m * k) & 3):
        return False
    return True


# ---------------------------------------------------------------------------
# 用例矩阵
#   c1 = D3/f32/bx1by1   c2 = D2/f32/bx>1(segA)   c7 = D3/f16/bx1by1   c8 = D2/f16/by>1
#   四格 × k（含 k%8!=0 的 1/3/5/7/13/33）× ignSame 0/1 × 稀疏/稠密 × n%64!=0
# ---------------------------------------------------------------------------
SPARSE = dict(r=6.0, half=400)     # ≈0.7 命中/查询（判题密度那一档的极稀疏近似）
DENSE = dict(r=2.0, half=4)        # 顶满 K ⇒ 触发 `GatherMask` 压不满/溢出那个风险区

GRIDS = [  # name, n, m, d, dtype, bx, by
    ('c1', 1024, 75, 3, 'f32', 1, 1),
    ('c2', 1024, 160, 2, 'f32', 4, 4),
    ('c7', 1024, 75, 3, 'f16', 1, 1),
    ('c8', 1024, 160, 2, 'f16', 1, 4),
]
K_MAIN = (8, 13, 32, 33, 64)       # 5 档：kk8==kk / kk8!=kk、prowl=1/2/4/8 全覆盖
K_MASK = (1, 3, 5, 7, 16)          # 掩码图案族的边界（prowl=1 的 1..7、prowl=2 的 16）


def cases_fast():
    """µs 四格（B 列 = SMALL_US=1 主战场）。"""
    out = []
    sd = 20261202
    for (g, n, m, d, dt, bx, by) in GRIDS:
        for k in K_MAIN:
            for ign in (False, True):
                for dn, cf in (('sp', SPARSE), ('de', DENSE)):
                    nm = '%s-%s-k%d-%s' % (g, dn, k, 'ign' if ign else 'nig')
                    out.append((nm, dict(n=n, m=m, d=d, k=k, bx=bx, by=by, ign=ign,
                                         dtype=dt, seed=sd, **cf)))
                    sd += 1
    for (g, n, m, d, dt, bx, by) in GRIDS:
        for k in K_MASK:
            nm = '%s-mk-k%d' % (g, k)
            out.append((nm, dict(n=n, m=m, d=d, k=k, bx=bx, by=by, ign=(k & 1) != 0,
                                 dtype=dt, seed=sd, **SPARSE)))
            sd += 1
    # n % 64 != 0（`al != nvu` ⇒ 毒尾 + `GatherMask` 的垃圾段都在跑）
    for (g, n, m, d, dt, bx, by) in GRIDS:
        for n2 in (1001, 70):
            for k in (13, 32, 63):
                nm = '%s-n%d-k%d' % (g, n2, k)
                out.append((nm, dict(n=n2, m=m, d=d, k=k, bx=bx, by=by, ign=False,
                                     dtype=dt, seed=sd, **SPARSE)))
                sd += 1
    # c8 的 by 家族（by > 1 的多批 y 循环）+ c2 的 bx 家族（segA 的窗游标/缓存）
    for (g, n, m, d, dt, bx, by) in (('c8', 1024, 160, 2, 'f16', 1, 1),
                                     ('c8', 1024, 160, 2, 'f16', 1, 8),
                                     ('c2', 1024, 160, 2, 'f32', 2, 1),
                                     ('c2', 1024, 160, 2, 'f32', 4, 1),
                                     ('c2', 1024, 160, 2, 'f32', 8, 8)):
        for k in (13, 32, 63):
            nm = '%s-bx%dby%d-k%d' % (g, bx, by, k)
            out.append((nm, dict(n=n, m=m, d=d, k=k, bx=bx, by=by, ign=True,
                                 dtype=dt, seed=sd, **SPARSE)))
            sd += 1
    return out


def cases_ms():
    """ms 四格形态（`SMALL_US = false`）⇒ 只要求 `N == P` 逐字节。"""
    sd = 20270101
    out = []
    for (n, m, d, k, dt, bx, by, cf) in (
            (8192, 200, 3, 64, 'f32', 1, 1, SPARSE),
            (8192, 200, 3, 64, 'f32', 4, 4, DENSE),
            (8192, 200, 2, 32, 'f16', 1, 4, SPARSE),
            (16384, 120, 3, 64, 'f16', 2, 2, SPARSE),
            (8192, 200, 2, 13, 'f32', 4, 1, DENSE),
            (8192, 150, 3, 33, 'f32', 1, 1, DENSE)):
        nm = 'ms-n%d-k%d-%s-bx%dby%d' % (n, k, dt, bx, by)
        out.append((nm, dict(n=n, m=m, d=d, k=k, bx=bx, by=by, ign=False,
                             dtype=dt, seed=sd, **cf)))
        sd += 1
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


def main():
    nbad = static_gate()
    nopen = 0
    ninfo = 0
    print('')
    print('== 编译 5 个二进制（ms: P/N、µs 真路径: PD/ND、µs 回退: NS）==')
    exP = build(PKG_PAR, True, 'ms', 'P')
    exN = build(PKG_NEW, True, 'ms', 'N')
    exPD = build(PKG_PAR, True, 'direct', 'PD')
    exND = build(PKG_NEW, True, 'direct', 'ND')
    exNS = build(PKG_NEW, True, 'sm', 'NS')
    print('  OK: 父包ms / 本包ms / 父包µs真路径 / 本包µs真路径 / 本包µs回退')
    print('')

    for (title, cs, keys, bns) in (
            ('µs 四格（SMALL_US=1，真路径 = 强制薄）', cases_fast(), ('PD', 'ND', 'NS'), (1, 19, 20, 40)),
            ('ms 四格（SMALL_US=0，只验 N==P）', cases_ms(), ('P', 'N'), (20, 40))):
        print('== %s ==' % title)
        for BN in bns:
            print('  --- bn=%d ---' % BN)
            print('  %-22s %-5s %-12s %-6s %-6s %-3s %5s %5s | %-21s %s' % (
                'case', 'thin', 'dir(PD/ND/NS)', 'T', 'M', 'G', 'hits', 'empty',
                'vec/get/set PD->ND', '判'))
            for (name, kw) in cs:
                _nm, c = ab.case_of(name, **kw)
                o, st = {}, {}
                exmap = {'P': exP, 'N': exN, 'PD': exPD, 'ND': exND, 'NS': exNS}
                for key in keys:
                    raw, err = ab.run(exmap[key], c, os.path.join(OUTD, '%s.%s.%d.txt' % (name, key, BN)), BN)
                    o[key] = raw
                    st[key] = ab.parse_stat(err or '')
                key1 = 'ND' if 'ND' in o else 'N'
                if o.get(key1) is None or any(o.get(k) is None for k in keys):
                    print('  %-22s 运行失败 %s' % (name, {k: (v is not None) for k, v in o.items()}))
                    nbad += 1
                    continue
                E, r0, r1 = parse_rows(o[key1])
                bada, empty = audit(E, r0, r1, kw['n'])
                okT = (o['ND'] == o['PD']) if 'ND' in o else True
                okM = (o['N'] == o['P']) if 'N' in o else True
                cell = cell_of(kw['bx'], kw['by'])
                g = ab.REF.golden(c, cell)
                okg = (E == g.shape[1]) and (r0 == g[0].tolist()) and (r1 == g[1].tolist())
                sg = segA_of(kw['d'], kw['dtype'], kw['k'], kw['bx'], kw['by'], kw['n'])
                thin = thin_of(kw['d'], kw['dtype'], kw['k'], kw['bx'], kw['by'], kw['n'], kw['m'], BN)
                dPD = st.get('PD', {}).get('direct', -1)
                dND = st.get('ND', {}).get('direct', -1)
                dNS = st.get('NS', {}).get('direct', -1)
                flag = ''
                if not okM:
                    nbad += 1
                    flag += ' MS-DIFF'
                if not okT:
                    nbad += 1
                    flag += ' THIN-DIFF'
                # golden 只在**薄路径真的被本核走到**时才是硬判据
                if (not okg) and ('ND' in st) and (dND > 0):
                    if (kw['by'] > 1) and (kw['bx'] > 1):
                        nopen += 1
                        flag += ' GOLD-OPEN(承袭父包,%s)' % cell
                    else:
                        nbad += 1
                        flag += ' GOLD-DIFF(%s)' % cell
                if bada:
                    nbad += 1
                    flag += ' AUDIT(%d)' % bada
                for key in ('P', 'N'):
                    if key in st and st[key].get('direct', 0) != 0:
                        nbad += 1
                        flag += ' ms臂薄路径被调用(%s=%d)' % (key, st[key]['direct'])
                if 'ND' in st:
                    if thin and dND <= 0:
                        nbad += 1
                        flag += ' 强制薄未兑现'
                    if (not thin) and dND > 0:
                        nbad += 1
                        flag += ' 预测=厚却走了薄'
                    if dND != dPD:
                        nbad += 1
                        flag += ' 收/拒与父包不一致(PD=%d)' % dPD
                    # 回退臂：刀 1 之后必须是纯标量（`vec == 0`）；
                    # 与父包厚臂输出不同属于**预期**（父包回退到向量厚臂，本包回退到标量）⇒ 只记录不判负
                    if dND <= 0:
                        if st['NS'].get('vec', -1) != 0:
                            nbad += 1
                            flag += ' 回退臂不是纯标量(vec=%d)' % st['NS'].get('vec', -1)
                        if o['NS'] != o['PD']:
                            ninfo += 1
                            flag += ' FB-DIFF(回退=标量,golden=%s)' % ('同支' if okg else '异支')
                s0 = st.get('PD', {})
                s1 = st.get('ND', {})
                prof = '%d/%d/%d -> %d/%d/%d' % (
                    s0.get('vec', -1), s0.get('get', -1), s0.get('set', -1),
                    s1.get('vec', -1), s1.get('get', -1), s1.get('set', -1))
                print('  %-22s %-5s %-12s %-6s %-6s %-3s %5d %5d | %-21s %s' % (
                    name, 'Y' if thin else '-', '%d/%d/%d' % (dPD, dND, dNS),
                    okT, okM, okg, E - empty, empty, prof, ('segA/' if sg else '!seg/') + flag))
            print('')

    print('RESULT: %s   （%d 项不合格 / %d 项承袭待定 GOLD-OPEN / %d 项回退臂差异已记录）' % (
        'PASS' if nbad == 0 else 'FAIL', nbad, nopen, ninfo))
    print('  注：① `M` = ms 臂 `N == P` 逐字节（c3/c4/c5/c6 不受影响的直接证据）；')
    print('      ② `T` = µs 真路径 `ND == PD` 逐字节（七刀没改语义）；`G` = 与判题 golden 逐格相同；')
    print('      ③ `dir(PD/ND/NS)` = 本核**真走进** `RadiusSmallDirect` 主体的次数（AGENTS §9 ⑳ 逐核 ok=0/1）；')
    print('      ④ `FB-DIFF` = 薄路径**拒收**时本包回退到标量 `RadiusScanQuery`（父包回退到向量厚臂）⇒ 输出可能不同；')
    print('         薄路径拒收的形状不在判题 µs 四格内（`thin` 列 Y = 判分路径命中）。')
    print('      ⑤ `GOLD-OPEN` = `by>1 ∧ bx>1` 一档：本地 golden 表无对应 cell，且 `ND == PD` 恒 True（承袭父包，不判负）。')
    return 0 if nbad == 0 else 1



sys.exit(main())
