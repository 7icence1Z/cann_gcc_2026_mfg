# -*- coding: utf-8 -*-
"""v2187-us4-c2c8-vec 专项对拍 + 静态红线（**直接把 `RadiusSmallDirect` 叫起来**）。

为什么不能只靠 `build/_suite_vec.py`：
  ① 29 个用例里 `RadiusSmallDirect` 的执行次数 = **0**（它挂在 `if constexpr (SMALL_US)` 里，
     而本地驱动的 `RadiusRunRange<DD,FP16>(a)` 用的是 `SMALL_US` 的默认值 `false` = ms 臂）
     ⇒ 那份门禁对本包**零覆盖**；
  ② 本包的 µs 四格（c1/c2/c7/c8）在判题机上走的正是 `SMALL_US = true` 这个**模板实例**
     ⇒ 必须自己造实例、自己把薄路径叫起来。

本包 = `v2136-c2-thin-unlock` + **四把刀，全部只在 `RadiusSmallDirect` 一个函数体里**：

  刀 A  `segA` 的 `-1` 预填：`rem` 条 `Duplicate` → **1 条**（父包 L2658-2661）
  刀 B  `px[b]` / `px[b+1]` / `py[b+1]` 按窗号缓存（父包 L2712-2721 的 3~4 次/查询 GM 标量读）
  刀 C  三区段「整段向量拷贝 `Adds` + ≤7 个标量零头」（父包 L2745-2766 的 ≤kk 次 `SetValue`/`GetValue`）
  刀 D  `k % 8 != 0` 写回掩码的解析式一条 `Duplicate`（父包 L2827-2834 的 2 次流水线排干 + nq 次标量存）

`!segA` 支、ms 四格（c3–c6）的代码**逐字节不动**（本包没有 v2185 的刀 1/3/4/5/8）。

五列二进制（同一个 shim、同一份用例、只换实例化方式）：

  `P`  v2136 + 向量 + `RadiusRunRange<DD,FP16>(a)`                = 父包 **ms 臂**
  `N`  v2187 + 向量 + 同上                                        = 本包 **ms 臂**
        ⇒ 判据 M：`N == P` **逐字节**（ms 四格不受影响的直接证据）。
  `PD` v2136 + 向量 + `RadiusSmallDirect<DD,FP16>(a, a.q0, a.q1, 0, E, 0, E, true)`（`entryFull = true`）
        = 父包 **µs 真路径**（= 真机 `radius()` 先做的第一次尝试）
  `ND` v2187 + 向量 + 同上                                        = 本包 **µs 真路径**
        ⇒ 判据 T：`ND == PD` **逐字节**（四把刀没改语义）。
        两边都拒时回退 `RadiusRunRange<DD,FP16,true,false>(a)`（= 真机 `Process()` 的同参实例）。
  `NS` v2187 + 向量 + `RadiusRunRange<DD,FP16,true,false>(a)`      = 本包 **回退臂**
        ⇒ 只验"回退臂与 golden 同支 / 审计干净"，不判负（本包**没改**回退臂）。

四条数值判据（逐用例打印）：
  ① `M`  ：`N == P` 逐字节（ms 臂不动）—— 硬判据；
  ② `T`  ：`ND == PD` 逐字节（µs 真路径不动）—— 硬判据；
  ③ `G`  ：`ND == G`，`G` = `tools/radius_ref.py::golden` 的**判题字面** cell —— 硬判据；
  ④ `A`  ：空槽审计（`j == -1 ⇒ i == -1`；`j >= 0 ⇒ 0 <= j < n`）—— 硬判据。

另外（AGENTS §9 ⑳ 与「不先证明这条分支跑了，逐字节相同等于零证据」）：
  * `bn ∈ {1, 19, 20, 40}`（20 = 判题 µs 四格拓扑；40 = 判题 ms 四格拓扑；19 = 分区边界）
    ⇒ 逐核 `ok=0/1` 由 `direct` 列给出，并校验 `Σnq == m`；
  * **插桩执行计数**（父包/本包同锚点）：
      `q`   = 走进 `segA` 标量段的查询数         父包 `set`  = `cS` 标量存次数（≤kk/查询）
      `gm`  = `px`/`py` 的 **GM 标量读**次数      本包 `rm`   = 标量零头元素数
      `mkpset` = 掩码逐行标量存次数              本包 `d1/d2/d4` = 解析式掩码三条各跑几次
      `v0/v1/v2` = 三区段向量拷贝各跑几次         `d8` = `prow == 8` 旧形态跑几次
    ⇒ 只在**本包真的跑进新代码**时，"`ND == PD`"才是一条证据。

用法： python -X utf8 -B build\\v2187_verify.py [--quick]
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
OUTD = os.path.join(HERE, 'v2187_verify')
os.makedirs(OUTD, exist_ok=True)
PKG_PAR = 'v2136-c2-thin-unlock'
PKG_NEW = 'v2187-us4-c2c8-vec'
UPL = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
       'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
QUICK = '--quick' in sys.argv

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
     '    {   // [v2187_verify] 32 B 对齐（真机 GM 基址恒对齐；std::vector 不保证）\n'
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
SMALLCALL = ('        // [v2187_verify] `Process()` 在 µs 四格里的**同一个模板实例**（`SMALL_US = true`）\n'
             '        RadiusRunRange<DD, FP16, true, false>(a);')
DIRECT = ('        // [v2187_verify] 真机 `radius()` 在 µs 四格做的**第一次**尝试（`entryFull = true`）\n'
          '        if (!RadiusSmallDirect<DD, FP16>(a, a.q0, a.q1, 0, E, 0, E, true)) {\n'
          '            RadiusRunRange<DD, FP16, true, false>(a);   // 自己拒了 ⇒ 真机回退的同参实例\n'
          '        }')
assert DRVTXT.count(CALL) == 1

KEYS = ('direct', 'q', 'gm', 'set', 'mkpset', 'pf', 'v0', 'v1', 'v2', 'rm', 'd1', 'd2', 'd4', 'd8')
DUMP = ('namespace { struct V2187Dump { ~V2187Dump() {\n'
        '    fprintf(stderr, "STAT direct=%lld q=%lld gm=%lld set=%lld mkpset=%lld pf=%lld '
        'v0=%lld v1=%lld v2=%lld rm=%lld d1=%lld d2=%lld d4=%lld d8=%lld\\n",\n'
        '        (long long)g_v2187_direct, (long long)g_v2187_q, (long long)g_v2187_gm,\n'
        '        (long long)g_v2187_set, (long long)g_v2187_mkpset, (long long)g_v2187_pf,\n'
        '        (long long)g_v2187_v0, (long long)g_v2187_v1, (long long)g_v2187_v2,\n'
        '        (long long)g_v2187_rm, (long long)g_v2187_d1, (long long)g_v2187_d2,\n'
        '        (long long)g_v2187_d4, (long long)g_v2187_d8); } } g_v2187_dump; }')
DECL = '\n'.join('static long long g_v2187_%s = 0;' % k for k in KEYS)

# `direct` 计数插在 `RadiusSmallDirect` 主体里（`kk8i` 那一行在本包里唯一），
# 位置在所有入口自检（32 B 对齐 / UB 容量）**之后** ⇒ 计数 = "真跑进薄路径主体"。
CORE_ANCHOR = '    const int32_t kk8i = (int32_t)kk8;'
CORE_PATCH = '    ++g_v2187_direct;   // [v2187_verify]\n' + CORE_ANCHOR

# ---------------------------------------------------------------------------
# 插桩锚点（**逐字**取父包/本包的同一行；缩进由正则在替换时保留）
#   每项 = (正则锚点, 注入的语句, 期望命中次数)
#   多插一条 `++g_...;` 只影响本机 cycle，不影响任何输出字节。
# ---------------------------------------------------------------------------
INSTR_PAR = [
    # 查询数 / `py[b+1]`：父包每查询**至少**读一次（循环不推进时恰好一次）⇒ 这个计数是本包的**乐观**口径
    (r'while \(\(scB \+ 1\) < a\.by && a\.py\[scB \+ 1\] <= qi\) \{ \+\+scB; \}',
     '++g_v2187_q;\n++g_v2187_gm;   // py[b+1]', 1),
    (r'xb  = a\.px\[scB\];', '++g_v2187_gm;   // px[b]', 2),
    (r'xbe = a\.px\[scB \+ 1\];', '++g_v2187_gm;   // px[b+1]', 2),
    (r'cS\.SetValue\(rowOff \+ \(uint32_t\)nSl, d2\.GetValue\(base \+ \(uint32_t\)s\)\);',
     '++g_v2187_set;', 3),
    (r'Duplicate\(cS\[\(uint32_t\)\(\(q0 \+ \(int64_t\)t\) \* kk8\)\], -1\.0f, kk8i\);',
     '++g_v2187_pf;', 1),
    (r'Duplicate\(mkpi, \(int32_t\)-1, 32u\);', '++g_v2187_d8;', 1),
    (r'mkp\.SetValue\(r \* prow \+ prow - 1u, lastb\);', '++g_v2187_mkpset;', 1),
]
INSTR_NEW = [
    (r'Duplicate\(cS\[\(uint32_t\)\(q0 \* kk8\)\], -1\.0f, \(uint32_t\)\(rem \* kk8i\)\);',
     '++g_v2187_pf;', 1),
    (r'while \(\(scB \+ 1\) < a\.by\) \{', '++g_v2187_q;', 1),
    (r'if \(scB != scBc\) \{ scBc = scB; pyc = a\.py\[scB \+ 1\]; \}',
     '++g_v2187_gm;   // py[b+1]（缓存缺页）', 1),
    (r'xbec = a\.px\[scB \+ 1\];', '++g_v2187_gm;   // px[b]/px[b+1]（缓存缺页）', 1),
    (r'n8a = \(int32_t\)ch & ~7;', '++g_v2187_v0;', 1),
    (r'n8b = \(int32_t\)nb & ~7;', '++g_v2187_v1;', 1),
    (r'n8c = \(int32_t\)nc & ~7;', '++g_v2187_v2;', 1),
    (r'const int32_t nn = rmN\[t \* 3 \+ g\];', 'g_v2187_rm += rmN[t * 3 + g];', 1),
    (r'cS\.SetValue\(\(uint32_t\)\(d0 \+ i\), d2\.GetValue\(\(uint32_t\)\(s1 \+ i\)\)\);',
     '++g_v2187_set;', 1),
    (r'Duplicate\(mkpi, \(int32_t\)\(lastb \* 0x01010101u\), 32u\);', '++g_v2187_d1;', 1),
    (r'Duplicate\(mkpi, \(int32_t\)\(\(0xFFu \| \(\(uint32_t\)lastb << 8u\)\) \* 0x00010001u\), 32u\);',
     '++g_v2187_d2;', 1),
    (r'Duplicate\(mkpi, \(int32_t\)\(0xFFFFFFu \| \(\(uint32_t\)lastb << 24u\)\), 32u\);',
     '++g_v2187_d4;', 1),
    (r'Duplicate\(mkpi, \(int32_t\)-1, 32u\);', '++g_v2187_d8;', 1),
    (r'mkp\.SetValue\(r \* prow \+ prow - 1u, lastb\);', '++g_v2187_mkpset;', 1),
]


def inject(core, anch, code, cnt, tag):
    # 行尾注释不算锚点的一部分（父包同一行常带 `// 与标量支 L3263 同式` 之类的尾注）
    rx = re.compile(r'(?m)^([ \t]*)' + anch + r'[ \t]*(?://[^\n]*)?$')
    hits = rx.findall(core)
    assert len(hits) == cnt, '%s: 锚点命中 %d 次（期望 %d）: %s' % (tag, len(hits), cnt, anch[:70])
    return rx.sub(lambda m: '\n'.join(m.group(1) + c for c in code.split('\n'))
                  + '\n' + m.group(0), core)


def build(pkg, vec, mode, tag):
    """mode: 'ms' = 默认实例；'sm' = SMALL_US=true；'direct' = 强制薄路径。"""
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    assert core.count(CORE_ANCHOR) == 1, '%s: 计数锚点不唯一 (%d)' % (pkg, core.count(CORE_ANCHOR))
    core = core.replace(CORE_ANCHOR, CORE_PATCH)
    for (anch, code, cnt) in (INSTR_NEW if pkg == PKG_NEW else INSTR_PAR):
        core = inject(core, anch, code, cnt, '%s/%s' % (pkg, tag))
    drv = DRVTXT
    if mode == 'sm':
        drv = drv.replace(CALL, SMALLCALL)
    elif mode == 'direct':
        drv = drv.replace(CALL, DIRECT)
    parts = ['// 自动生成 build/v2187_verify.py', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1' if vec else '// 无向量臂',
             'static long long gA = 0;', DECL, core, drv, DUMP]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败 %s/%s' % (pkg, tag))
    return exe


# ---------------------------------------------------------------------------
# 静态红线
# ---------------------------------------------------------------------------
def rd(pkg, rel):
    return io.open(os.path.join(ROOT, 'ops', 'radius', pkg, rel), 'rb').read().decode('utf-8')


def added_lines(pkg_par, pkg_new, rel):
    a = rd(pkg_par, rel).split('\n')
    b = rd(pkg_new, rel).split('\n')
    import difflib
    return [ln[1:] for ln in difflib.unified_diff(a, b, lineterm='', n=0)
            if ln.startswith('+') and not ln.startswith('+++')]


#   [v2187] 禁用清单与 v2185 同严：`Or<uint16_t>` / `And<*>` / `Muls<` / `Select(` / `CAST_FLOOR` /
#   `Duplicate<int64_t>` / `ArithProgression` / `CreateVecIndex` / `KERNEL_TASK_TYPE` / 排序族 / 裸 `__gm__`。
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

# ---------------------------------------------------------------------------
# 四把刀的**结构证据**：锚点在、且与父包同锚点逐字对齐
# ---------------------------------------------------------------------------
MUST_HAVE = [   # (锚点, 说明, 期望次数)
    ('Duplicate(cS[(uint32_t)(q0 * kk8)], -1.0f, (uint32_t)(rem * kk8i));',
     '刀 A：整段预填（1 条替 rem 条）', 1),
    ('Duplicate(tmpf[t * asw], -1.0f, kk8i);', '`!segA` 预填**逐字节未动**（刀 A 只动 segA 支）', 1),
    ('Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i);', '`!segA` 发布**逐字节未动**', 1),
    ('if (scB != scBc) { scBc = scB; pyc = a.py[scB + 1]; }', '刀 B：`py[b+1]` 缓存', 1),
    ('xbc  = ((xwB >= 0) && (scB == xwB + 1)) ? xbec : a.px[scB];',
     '刀 B：`px[b]` 缓存（含"逐窗推进时复用上一窗 xbe"）', 1),
    ('Adds(cS[rowOff], d2[base], 0.0f, n8a);', '刀 C：段 0（head）整段向量拷贝', 1),
    ('Adds(cS[rowOff + (uint32_t)ch], d2[base + (uint32_t)s0], 0.0f, n8b);', '刀 C：段 1（tail）', 1),
    ('Adds(cS[rowOff + (uint32_t)(ch + nb)], d2[base], 0.0f, n8c);', '刀 C：段 2（环绕尾）', 1),
    ('n8a = (int32_t)ch & ~7;', '刀 C：段 0 长度取 8 的倍数', 1),
    ('int32_t rmD[12], rmS[12], rmN[12];', '刀 C：零头描述符表（rem<=4 ⇒ 12 项）', 1),
    ('Duplicate(mkpi, (int32_t)(lastb * 0x01010101u), 32u);', '刀 D：`prow==1` 解析式掩码', 1),
    ('Duplicate(mkpi, (int32_t)((0xFFu | ((uint32_t)lastb << 8u)) * 0x00010001u), 32u);',
     '刀 D：`prow==2`', 1),
    ('Duplicate(mkpi, (int32_t)(0xFFFFFFu | ((uint32_t)lastb << 24u)), 32u);', '刀 D：`prow==4`', 1),
    ('mkp.SetValue(r * prow + prow - 1u, lastb);', '刀 D：`prow==8` 旧形态**保留**', 1),
]
MUST_NOT = [    # 本包**不许**出现的（= v2185 的其它刀 / 已闭族 / 已证死的形态）
    ('if constexpr (!SMALL_US) {', 'v2185 刀 1（TU 瘦身）没叠进来'),
    ('alOK', 'v2185 刀 6a 的一次性合取门已作废（本包改为逐段判）'),
    ('g_v2185', 'v2185 的插桩没串进来'),
    ('GatherMask(cS[', 'v2149 机制②（越界行污染）禁'),
]

# ---------------------------------------------------------------------------
# 32 B 对齐硬断言（AGENTS §4.1：向量写按 32 B 粒度落盘，基址/长度非 8 的倍数 ⇒
# 真机 `ACL error 507035`，而本地 shim **不查对齐** ⇒ 会 100% 全绿。上届为此炸了 4 次。）
#
# 本包**新增**的每一个向量写调用点都必须在这张表里，并写明它的对齐来源：
#   STRUCT : 下标是 `kk8`(=ceil8(k)) / `as`(=ceil256) / `al`(=ceil64) / 0 / 32 这类**结构常量**的倍数；
#   GATED  : 长度是数据相关量 ⇒ 必须物理落在**按段**的对齐 `if` 里，且长度取 `& ~7`。
# ---------------------------------------------------------------------------
ALIGN_OK = {
    # ---- 刀 A：整段预填（父包逐查询 32 B 写，本包合并成一段 ⇒ 起址/长度都仍是 kk8 的倍数）----
    'Duplicate(cS[(uint32_t)(q0 * kk8)], -1.0f, (uint32_t)(rem * kk8i));':
        ('STRUCT', 'dst off = q0*kk8、len = rem*kk8i（`kk8 = ceil8(k)`）⇒ 起址与长度都是 8 float = 32 B 的倍数'),
    # ---- 刀 D：写回掩码（32 个 int32 = 128 B 整块 = `mkp` 的全部容量，不多写一个字节）----
    'Duplicate(mkpi, (int32_t)(lastb * 0x01010101u), 32u);':
        ('STRUCT', 'dst = mkpi 基址(oMK) + 0；len = 32 int32 = 4 整粒 32 B；`prow == 1`'),
    'Duplicate(mkpi, (int32_t)((0xFFu | ((uint32_t)lastb << 8u)) * 0x00010001u), 32u);':
        ('STRUCT', '同上（`prow == 2`）'),
    'Duplicate(mkpi, (int32_t)(0xFFFFFFu | ((uint32_t)lastb << 24u)), 32u);':
        ('STRUCT', '同上（`prow == 4`）'),
    'Duplicate(mkpi, (int32_t)-1, 32u);':
        ('STRUCT', '同上（`prow == 8`，`k ∈ [57,63]`，仍走旧形态）'),
    # ---- 刀 C：三区段整段拷贝（长度 `n8x` 恒 8 的倍数；起址由各自的 `if` 逐段判）----
    'Adds(cS[rowOff], d2[base], 0.0f, n8a);':
        ('GATED', '段 0：dst off = rowOff = (q0+t)*kk8（结构对齐）；len = n8a = ch & ~7'),
    'Adds(cS[rowOff + (uint32_t)ch], d2[base + (uint32_t)s0], 0.0f, n8b);':
        ('GATED', '段 1：dst = rowOff+ch、src = base+s0；len = n8b = nb & ~7；闸 (ch&7)==0 ∧ (s0&7)==0'),
    'Adds(cS[rowOff + (uint32_t)(ch + nb)], d2[base], 0.0f, n8c);':
        ('GATED', '段 2：dst = rowOff+ch+nb、src = base；len = n8c = nc & ~7；闸 ((ch+nb)&7)==0'),
}
#   GATED 的物理闸：每一段必须紧跟在自己的 `if (...)` 里，语句形态逐字固定（改一个字就审不过）。
GATED_SRC = [
    ('            if ((ch >= 8) && ((rowOff & 7u) == 0u)) {',
     '                n8a = (int32_t)ch & ~7;',
     '                Adds(cS[rowOff], d2[base], 0.0f, n8a);'),
    ('            if ((nb >= 8) && ((ch & 7) == 0) && ((s0 & 7) == 0) && ((rowOff & 7u) == 0u)) {',
     '                n8b = (int32_t)nb & ~7;',
     '                Adds(cS[rowOff + (uint32_t)ch], d2[base + (uint32_t)s0], 0.0f, n8b);'),
    ('            if ((nc >= 8) && (((ch + nb) & 7) == 0) && ((rowOff & 7u) == 0u)) {',
     '                n8c = (int32_t)nc & ~7;',
     '                Adds(cS[rowOff + (uint32_t)(ch + nb)], d2[base], 0.0f, n8c);'),
]
VW = ('Adds(', 'Duplicate(', 'GatherMask(', 'DataCopyPad(', 'DataCopy(', 'Mins(', 'Mul(')


def align_audit(adds, kern):
    """① 新增向量写调用点逐个对齐取证；② GATED 必须逐段落在自己的对齐闸里；③ 零头走标量。"""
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
            print('  [align] %-6s %s' % (rec[0], t[:96]))
    print('  新增向量写调用点 %d 个，允许表 %d 条' % (n, len(ALIGN_OK)))
    # ---- ② GATED：三段必须**逐字**是 "if (...& 7...){ len&~7; Adds }" 的三行形态 ----
    okc = 0
    for (gate, n8l, ads) in GATED_SRC:
        blk = gate + '\n' + n8l + '\n' + ads
        c = kern.count(blk)
        if c != 1:
            probs.append('GATED 三行形态命中 %d 次（期望 1）: %s' % (c, ads[:70]))
        else:
            okc += 1
    print('  逐段对齐闸: %d/%d 段形态逐字命中' % (okc, len(GATED_SRC)))
    # ---- ③ 零头必须是纯标量：`V_S` 之后、`S_V` 之前，不许再出现向量写 ----
    i = kern.find('int32_t rmD[12], rmS[12], rmN[12];')
    i = kern.find('SetFlag<HardEvent::V_S>(0);', i)
    j = kern.find('SetFlag<HardEvent::S_V>(0);', i)
    if i < 0 or j < 0:
        probs.append('找不到零头段 / 其后的 `S_V`')
    else:
        body = kern[i:j]
        for v in VW:
            if v in body:
                probs.append('零头段里出现向量写 `%s`（必须是纯标量）' % v)
        # 两趟之间必须有且只有一道 `V_S`（向量段 → 标量零头）
        if body.count('WaitFlag<HardEvent::V_S>(0);') != 1:
            probs.append('向量段与零头之间 `V_S` 不是恰好 1 道（%d）'
                         % body.count('WaitFlag<HardEvent::V_S>(0);'))
        print('  零头段: 纯标量 + 1 道 `V_S` 定序 OK' if not any('零头段' in p or '向量段与' in p for p in probs)
              else '  零头段: FAIL')
    for p in probs:
        print('  !! %s' % p)
    return probs


def knife_audit(kern):
    """四把刀必须在、其它刀必须不在**新增行**里；且**改动只落在两个区域**（`segA` 支 + 掩码块）。"""
    probs = []
    import difflib
    a = rd(PKG_PAR, 'op_kernel/radius.cpp').split('\n')
    b = rd(PKG_NEW, 'op_kernel/radius.cpp').split('\n')
    dif = list(difflib.unified_diff(a, b, lineterm='', n=0))
    adds = [ln[1:] for ln in dif if ln.startswith('+') and not ln.startswith('+++')]
    rems = [ln[1:] for ln in dif if ln.startswith('-') and not ln.startswith('---')]
    kadd = '\n'.join(adds)
    # 禁用形态只在**新增行的代码部分**里查：注释里点名 `alOK`（说明"为什么不叠它"）是**必须的**，
    # 而父包自己就有 `if constexpr (!SMALL_US)` 等字样 ⇒ 只能查"本包新写的代码有没有那个形态"。
    kcode = '\n'.join(l.split('//')[0] for l in adds)
    for (tok, why, cnt) in MUST_HAVE:
        c = kern.count(tok)
        if c != cnt:
            probs.append('锚点 %d/%d 次: %s（%s）' % (c, cnt, tok[:70], why))
    for (tok, why) in MUST_NOT:
        if tok in kcode:
            probs.append('新增代码出现禁用形态 `%s`（%s）' % (tok, why))
    print('  四把刀锚点: %d/%d 必在、%d/%d 必不在' % (
        len(MUST_HAVE) - sum(1 for p in probs if '锚点 ' in p), len(MUST_HAVE),
        len(MUST_NOT) - sum(1 for p in probs if '禁用形态' in p), len(MUST_NOT)))
    # 删掉的父包行：只许是 segA 的标量三元组 / 逐批预填 / 掩码三步 —— 逐条打出来人工可核
    print('  删掉的父包行 %d 条:' % len(rems))
    for l in rems:
        t = l.strip()
        if t:
            print('    - %s' % t[:104])
    hunks = [ln for ln in dif if ln.startswith('@@')]
    print('  改动 hunk 数 = %d（刀A | 刀B 声明 | 刀B 改写 | 刀C | 刀D）' % len(hunks))
    for h in hunks:
        print('    %s' % h)
    if not (3 <= len(hunks) <= 6):
        probs.append('hunk 数 %d 不在 [3,6]（改动可能溢出到了 `!segA` 支或 ms 通路）' % len(hunks))
    # 允许区间（按**新文件**行号）
    def lnof(s):
        for i, l in enumerate(b):
            if s in l:
                return i + 1
        return -1
    ipre = lnof('Duplicate(cS[(uint32_t)(q0 * kk8)], -1.0f, (uint32_t)(rem * kk8i));')
    iseg = lnof('===== [v2187 · 唯一变量 B]')
    imsk = lnof('===== [v2187 · 唯一变量 D]')
    print('  锚点行号: 刀A=%d  刀B=%d  刀D=%d' % (ipre, iseg, imsk))
    if min(ipre, iseg, imsk) < 0:
        probs.append('找不到刀 A/B/D 的锚点行号')
    else:
        allow = ((ipre - 16, ipre + 22), (iseg - 8, imsk - 2), (imsk - 2, imsk + 40))
        for h in hunks:
            m = re.match(r'@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@', h)
            if not m:
                probs.append('hunk 头解析失败: %s' % h)
                continue
            c = int(m.group(1))
            d = int(m.group(2) or '1')
            hi = c + max(d, 1) - 1
            if not any(lo <= c and hi <= up for (lo, up) in allow):
                probs.append('hunk 越界: 新文件 %d..%d 不在允许区间 %s' % (c, hi, allow))
    return probs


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

    kt = rd(PKG_NEW, 'op_kernel/radius.cpp')
    ht = rd(PKG_NEW, 'op_host/radius.cpp')
    ni = kt.count('__attribute__((noinline))')
    nip = rd(PKG_PAR, 'op_kernel/radius.cpp').count('__attribute__((noinline))')
    print('  noinline=%d（父包=%d）' % (ni, nip))
    if ni != 5 or ni != nip:
        bad.append('noinline != 5（或与父包不同）')
    ws = [l.strip() for l in ht.split('\n') if 'workspace' in l.lower()]
    print('  host workspace 行: %s' % (ws[:3],))
    if not any('= 0' in l or '=0' in l for l in ws):
        bad.append('host workspace 未置 0')
    if kt.count('RadiusSmallDirect<') != rd(PKG_PAR, 'op_kernel/radius.cpp').count('RadiusSmallDirect<'):
        bad.append('`RadiusSmallDirect` 的调用点数与父包不同（本包不改调用点）')
    if 'AIV_ONLY' in kt:
        bad.append('kernel 里出现 AIV_ONLY')
    tk = rd(PKG_NEW, 'op_kernel/tiling_key_radius.h')
    if tk != rd(PKG_PAR, 'op_kernel/tiling_key_radius.h'):
        bad.append('`tiling_key_radius.h` 与父包不逐字节相同（本包不许动它）')
    if rd(PKG_NEW, 'op_kernel/radius_tiling.h') != rd(PKG_PAR, 'op_kernel/radius_tiling.h'):
        bad.append('`radius_tiling.h` 与父包不逐字节相同（本包不许动它）')
    print('  tiling_key / radius_tiling: 与父包逐字节相同 OK'
          if not any('逐字节相同' in b for b in bad) else '  tiling_key / radius_tiling: FAIL')

    adds = added_lines(PKG_PAR, PKG_NEW, 'op_kernel/radius.cpp')
    n187 = sum(1 for l in adds if '[v2187' in l)
    print('  新增行 %d 条（带 [v2187 标记 %d 条）' % (len(adds), n187))
    for tok, why in BANNED:
        hit = [l.strip() for l in adds if tok in l]
        if hit:
            bad.append('新增行含禁用 `%s`（%s）: %s' % (tok, why, hit[0][:90]))
    for l in adds:
        for rx in UNSIGNED_FLOAT:
            if rx.search(l):
                bad.append('新增行有 `(float)(<无符号>)`（AICore 编译错误）: %s' % l.strip()[:90])
    bad += knife_audit(kt)
    bad += align_audit(adds, kt)
    for b in bad:
        print('  !! %s' % b)
    print('  静态红线: %s' % ('PASS' if not bad else 'FAIL %d' % len(bad)))
    return len(bad)


# ---------------------------------------------------------------------------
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
#   c1 = D3/f32/bx1by1  c2 = D2/f32/bx>1(segA)  c7 = D3/f16/bx1by1  c8 = D2/f16/by>1
#   四格 × k（含 k%8!=0 1/3/5/7/13/33 与 prow==8 的 57/63）× ignSame 0/1 × 稀疏/稠密 × n%64!=0
# ---------------------------------------------------------------------------
SPARSE = dict(r=6.0, half=400)     # ≈0.7 命中/查询（判题密度那一档的极稀疏近似）
DENSE = dict(r=2.0, half=4)        # 顶满 K ⇒ 触发 `GatherMask` 压不满/溢出那个风险区

GRIDS = [  # name, n, m, d, dtype, bx, by
    ('c1', 1024, 75, 3, 'f32', 1, 1),
    ('c2', 1024, 160, 2, 'f32', 4, 4),
    ('c7', 1024, 75, 3, 'f16', 1, 1),
    ('c8', 1024, 160, 2, 'f16', 1, 4),
]
K_MAIN = (8, 13, 32, 33, 64)       # kk8==kk / kk8!=kk、prow=1/2/4/8 全覆盖
K_MASK = (1, 3, 5, 7, 9, 15, 25, 27, 31, 57, 63)   # 刀 D 四条分支的边界全覆盖（prow=1/2/4/8）


def cases_fast():
    """µs 四格（B 列 = SMALL_US=1 主战场）。"""
    out = []
    sd = 20271202
    km = K_MAIN if not QUICK else (13, 32)
    kk = K_MASK if not QUICK else (5, 27, 63)
    for (g, n, m, d, dt, bx, by) in GRIDS:
        for k in km:
            for ign in (False, True):
                for dn, cf in (('sp', SPARSE), ('de', DENSE)):
                    nm = '%s-%s-k%d-%s' % (g, dn, k, 'ign' if ign else 'nig')
                    out.append((nm, dict(n=n, m=m, d=d, k=k, bx=bx, by=by, ign=ign,
                                         dtype=dt, seed=sd, **cf)))
                    sd += 1
    for (g, n, m, d, dt, bx, by) in GRIDS:
        for k in kk:
            nm = '%s-mk-k%d' % (g, k)
            out.append((nm, dict(n=n, m=m, d=d, k=k, bx=bx, by=by, ign=(k & 1) != 0,
                                 dtype=dt, seed=sd, **SPARSE)))
            sd += 1
    if QUICK:
        return out
    # n % 64 != 0（`al != nvu` ⇒ 毒尾 + `GatherMask` 的垃圾段都在跑）
    for (g, n, m, d, dt, bx, by) in GRIDS:
        for n2 in (1001, 70):
            for k in (13, 32, 63):
                nm = '%s-n%d-k%d' % (g, n2, k)
                out.append((nm, dict(n=n2, m=m, d=d, k=k, bx=bx, by=by, ign=False,
                                     dtype=dt, seed=sd, **SPARSE)))
                sd += 1
    # c8 的 by 家族（by > 1 的多批 y 循环）+ c2 的 bx 家族（刀 B 的窗游标缓存：bx=2/4/8）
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
    # 段 1/2 的向量门要求四者同时成立：`nAC ≡ 0 (mod 8)` ∧ `ch ≡ 0 (mod 8)` ∧ `ch < kk` ∧ `H-nAC >= 8`
    #   —— 这是**数据巧合**，稀疏档（命中 0~3）与稠密档（`ch` 顶到 `kk` ⇒ `nb = 0`）都命中不了。
    #   ⇒ 扫 `r` 把每查询命中数扫到 8~40 这一带，是本机**唯一**可能点亮它们的办法。
    for (g, n, m, d, dt, bx, by) in (('c1', 1024, 75, 3, 'f32', 1, 1),
                                     ('c2', 1024, 160, 2, 'f32', 4, 4),
                                     ('c2', 1024, 160, 2, 'f32', 8, 1)):
        for k in (32, 64):
            for r in (8.0, 12.0, 16.0, 24.0, 40.0):
                for rep in (0, 1):
                    nm = '%s-hi-k%d-r%g-s%d' % (g, k, r, rep)
                    out.append((nm, dict(n=n, m=m, d=d, k=k, bx=bx, by=by, ign=False,
                                         dtype=dt, seed=sd, r=r, half=400)))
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


AGG = {}       # (key, 列) -> 累计
MECH = {}      # 机制兑现（触发次数）


def agg(col, st):
    for k in KEYS:
        AGG[(k, col)] = AGG.get((k, col), 0) + st.get(k, 0)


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
            ('µs 四格（SMALL_US=1，真路径 = 强制薄）', cases_fast(), ('PD', 'ND', 'NS'),
             (20,) if QUICK else (1, 19, 20, 40)),
            ('ms 四格（SMALL_US=0，只验 N==P）', cases_ms(), ('P', 'N'), (20, 40))):
        print('== %s ==' % title)
        for BN in bns:
            print('  --- bn=%d ---' % BN)
            print('  %-22s %-4s %-11s %-5s %-5s %-5s %5s %5s | %-12s %s' % (
                'case', 'thin', 'dir(PD/ND/NS)', 'T', 'M', 'G', 'hits', 'empty',
                'q/gm/set', '判'))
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
                    # 回退臂：本包**没改**它 ⇒ 只做审计/记录，不判负
                    if dND <= 0:
                        if o['NS'] != o['PD']:
                            ninfo += 1
                            flag += ' FB-DIFF(父包回退到向量厚臂)'
                if 'ND' in st and 'PD' in st:
                    agg('PD', st['PD'])
                    agg('ND', st['ND'])
                    for k2 in ('pf', 'v0', 'v1', 'v2', 'rm', 'd1', 'd2', 'd4', 'd8'):
                        MECH[k2] = MECH.get(k2, 0) + st['ND'].get(k2, 0)
                s0 = st.get('PD', {})
                s1 = st.get('ND', {})
                prof = '%d/%d/%d -> %d/%d/%d' % (
                    s0.get('q', -1), s0.get('gm', -1), s0.get('set', -1),
                    s1.get('q', -1), s1.get('gm', -1), s1.get('set', -1))
                print('  %-22s %-4s %-11s %-5s %-5s %-5s %5d %5d | %-12s %s' % (
                    name, 'Y' if thin else '-', '%d/%d/%d' % (dPD, dND, dNS),
                    okT, okM, okg, E - empty, empty, prof, ('segA/' if sg else '!seg/') + flag))
            print('')

    # ---- 串行标量操作对照（父包 PD vs 本包 ND，只统计 µs 四格的 segA 用例）----
    print('== 串行标量操作对照（Σ 全部 bn 的 µs 用例；`gm` = GM 标量读，`set` = `cS` 标量存）==')
    print('  %-10s %12s %12s %12s' % ('量', '父包 PD', '本包 ND', '差'))
    for k2, why in (('q', '查询数（两点相同）'), ('gm', 'px/py GM 标量读'), ('set', 'cS 标量存'),
                    ('mkpset', '掩码逐行标量存'), ('pf', 'segA 预填 Duplicate 条数')):
        a1 = AGG.get((k2, 'PD'), 0)
        a2 = AGG.get((k2, 'ND'), 0)
        print('  %-10s %12d %12d %12d   %s' % (k2, a1, a2, a2 - a1, why))
    print('  机制兑现（本包 ND 累计触发次数）: ' +
          '  '.join('%s=%d' % (k2, MECH.get(k2, 0))
                    for k2 in ('pf', 'v0', 'v1', 'v2', 'rm', 'd1', 'd2', 'd4', 'd8')))
    for k2, need in (('pf', '刀 A 整段预填'), ('v0', '刀 C 段 0 向量拷贝'),
                     ('d1', '刀 D prow==1'), ('d2', '刀 D prow==2'), ('d4', '刀 D prow==4'),
                     ('d8', '刀 D prow==8 旧形态')):
        if MECH.get(k2, 0) <= 0:
            nbad += 1
            print('  !! 机制从未兑现: %s（`%s` == 0 ⇒ 这条刀一条证据都没有）' % (k2, need))
    if AGG.get(('q', 'ND'), 0) != AGG.get(('q', 'PD'), 0):
        nbad += 1
        print('  !! 两边查询数不同（segA 段覆盖面变了？）')
    print('')

    print('RESULT: %s   （%d 项不合格 / %d 项承袭待定 GOLD-OPEN / %d 项回退臂差异已记录）' % (
        'PASS' if nbad == 0 else 'FAIL', nbad, nopen, ninfo))
    print('  注：① `M` = ms 臂 `N == P` 逐字节（c3/c4/c5/c6 不受影响的直接证据）；')
    print('      ② `T` = µs 真路径 `ND == PD` 逐字节（四把刀没改语义）；`G` = 与判题 golden 逐格相同；')
    print('      ③ `dir(PD/ND/NS)` = 本核**真走进** `RadiusSmallDirect` 主体的次数（AGENTS §9 ⑳ 逐核 ok=0/1）；')
    print('      ④ `q/gm/set` = 该核的 查询数 / GM 标量读 / `cS` 标量存（**插桩实测**，不是预测）；')
    print('      ⑤ `FB-DIFF` = 薄路径**拒收**时本包回退到向量厚臂 ⇒ 与父包薄路径输出可能不同，属预期；')
    print('      ⑥ `GOLD-OPEN` = `by>1 ∧ bx>1` 一档：本地 golden 表无对应 cell，且 `ND == PD` 恒 True（承袭父包，不判负）。')
    return 0 if nbad == 0 else 1


sys.exit(main())
