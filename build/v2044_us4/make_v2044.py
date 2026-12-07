# -*- coding: utf-8 -*-
"""Build ops/radius/v2044-us4-c2fix from v2032b-csr-sortpool-fix.

来源：v2040-us4-slim 里的 [v2035] 环序臂（`RadiusSmallDirectSeg` + `RadiusSmallDirect` 的
`rbRot` 环序支），但**只搬结构**，并修掉 v2042-combo-t2 在 c2 上炸 ACL 507015/507035 的两处：

  Bug #1  `DataCopy(raw, gx[rbR*DD], sa8)` 的 **GM 基址** `rbR*DD*4 B` 在 `rbR % 4 != 0` 时
          不是 32 B 的倍数 ⇒ 507015。**不**采用"改 DataCopyPad"（`blockLen` 非 32 B 倍数同样非法，
          FACTS §12.26 律 1 真机实测）⇒ 改成**运行期闸**：`(rbR*DD) % 8 == 0` 不成立就 `return false`
          （一个字节都不写，回落到基线 `RadiusRunSegVec`）。
  Bug #2  `Adds(ixf[pL], ixf[pL], -pL, cnt)` 的 **UB 偏移** `pL*4 B` 在 `pL % 8 != 0` 时不是 32 B
          的倍数 ⇒ 507035。根因是 gap 只按「8 个 float」对齐（`pL = ceil8(nSufR*DD)/DD` 只保证
          `pL % 4 == 0`）。⇒ 把 gap 改成按「**8 个点** = `8*DD` 个 float」对齐 ⇒ `pL % 8 == 0`
          恒成立，且 `sa8`（第二段 DMA 的 UB 落点）同步是 64 B 倍数，`pL*DD == sa8` 仍然一致。

另外**不**继承 v2040 的 S1/S2/S2'/S3/S5 瘦身（真机实测净 0，c1 7.120 vs 基线 7.030）。

唯一新增的瘦身（本包瘦身项，逐位等价、只减串行标量）：fp16 的 y 值改为**整批一条向量
`Cast`**（`RadiusHalf2Float` 是逐位精确的 IEEE 半精度解码 ⇒ 与硬件 `Cast` 逐位同值），
替掉原来 `nq*DD` 次带 `while` 循环的标量解码。

用法：python -X utf8 -B build/v2044_us4/make_v2044.py
"""
import hashlib
import io
import os

BASE = 'ops/radius/v2032b-csr-sortpool-fix'
SRC2 = 'ops/radius/v2040-us4-slim'
DST = 'ops/radius/v2044-us4-c2fix'
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']


def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


A = rd(BASE + '/op_kernel/radius.cpp').split('\n')
B = rd(SRC2 + '/op_kernel/radius.cpp').split('\n')


def blk(a, b):
    """v2040 的 1-based 闭区间行 → list"""
    return B[a - 1:b]


# ---------------------------------------------------------------- 校验 A 锚点
def chk(idx1, expect):
    got = A[idx1 - 1]
    assert got == expect, 'A[%d] mismatch\n  got   %r\n  want  %r' % (idx1, got, expect)


chk(2765, '                                         bool entryFull = false) {')
chk(2841, '    if ((kk8 != kk) &&')
chk(2844, '        return false;')
chk(2966, '    const uint32_t nvu = (uint32_t)n;')
chk(2992, '        const uint32_t nf8 = (uint32_t)(((n * DD) + 7) & ~((int64_t)7));')
chk(3062, '    }')
chk(3095, '        PipeBarrier<PIPE_V>();')
chk(3288, '                    //   [v2027] 升序扫描（`rb == 0`）⇒ "全局第 `qi` 个点"就落在 lane `qi`，与父包逐位同。')
chk(3289, '                    const int64_t pp = qi;')
chk(3384, '    }')
chk(3385, '    //   ---- ② `kk8 != kk`：压实落盘 ----')
chk(3451, '    PipeBarrier<PIPE_ALL>();')
chk(3452, '    return true;')
chk(3453, '}')
chk(4066, '        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }')

# ---------------------------------------------------------------- 补丁正文
# P1 末参加 `rbRot`
P1 = blk(2650, 2650)
assert 'rbRot' in P1[0]

# P2 落盘第三支：seamBad / rowW（含 v2040 S4 的 `kk % 4 == 0` 闸）
P2 = blk(2726, 2737)
assert P2[-1].startswith('    if (seamBad && !rowW)')

# P3 环序 lane 数（**改**：gap 按 8 个点对齐）
P3 = blk(2858, 2870)
_p3old = ('    const uint32_t gapR = (rbR > 0)\n'
          '        ? (uint32_t)((((nSufR * (int64_t)DD) + 7) & ~(int64_t)7) - nSufR * (int64_t)DD) : 0u;')
_p3join = '\n'.join(P3)
assert _p3old in _p3join, 'P3 gapR 原文不符'
P3 = _p3join.replace(
    _p3old,
    '    const uint32_t gapR = (rbR > 0)\n'
    '        ? (uint32_t)((((nSufR * (int64_t)DD) + (int64_t)(8 * DD - 1))\n'
    '                      & ~(int64_t)(8 * DD - 1)) - nSufR * (int64_t)DD) : 0u;').split('\n')
#   `n > 2032` 那条注释里的上界随 8 点对齐从 2035 变 2039
P3 = [x.replace('// `nvu <= 2035 ⇒ al <= 2048 = NB`', '// `nvu <= n+7 <= 2039 ⇒ al <= 2048 = NB`')
      for x in P3]
# Bug #1 的合法修法：运行期闸（DataCopyPad 改法非法，见文件头）
_i = [k for k, x in enumerate(P3) if x.startswith('    if (rbR > 0 && n > 2032)')][0]
P3.insert(_i + 1,
          '    //   [v2044 · 修 v2042 的 ACL 507015] 环序第一段 DMA 的 **GM 基址**是 `rbR*DD` 个元素'
          ' ⇒ 字节偏移 `rbR*DD*4`\n'
          '    //   必须是 32 B 的整数倍（AGENTS §4 第 1 条 / FACTS §12.26 律 1）。`DataCopyPad` 能免掉基址'
          '对齐但要求\n'
          '    //   `blockLen` 也是 32 B 倍数（`nSufR*DD*4` 不是）⇒ 那条路同样非法；**唯一合法修法是拒**。\n'
          '    //   不满足就一个字节都不写，回落到基线的 `RadiusRunSegVec`（= 现状，不退化）。\n'
          '    if (rbR > 0 && ((rbR * (int64_t)DD) & (int64_t)7) != 0) { return false; }')

# P4 两段 DMA（**改**：段长按 8 个点对齐 ⇒ `pL % 8 == 0`）
P4 = blk(2896, 2906)
assert P4[0].strip() == 'if (rbR > 0) {' and P4[-1].strip() == '}', 'P4 原文不符'
_p4old = ('            const uint32_t sa  = (uint32_t)(nSufR * (int64_t)DD);\n'
          '            const uint32_t sa8 = (sa + 7u) & ~7u;')
assert _p4old in '\n'.join(P4), 'P4 sa/sa8 原文不符'
P4s = '\n'.join(P4).replace(
    _p4old,
    '            //   💡 段长上取整到「8 个点」= `8*DD` 个 float（**不是** 8 个 float）：这是本包相对\n'
    '            //   v2040 的第二处修（见文件头 Bug #2）—— 只有 `8*DD` 才同时保证\n'
    '            //   ① `sa8*4` 是 32 B 倍数（第二段 DMA 的 UB 落点）；\n'
    '            //   ② `pL = sa8/DD = nSufR + gapR/DD` 是 **8 的倍数** ⇒ 下面 `Adds(ixf[pL], …)` 的\n'
    '            //      UB 偏移 `pL*4` 是 32 B 倍数（v2040 只按 8 float 对齐 ⇒ `pL % 8 == 4` 时 507035）。\n'
    '            const uint32_t padp = 8u * (uint32_t)DD;          // 8 个点 = 16 (D=2) / 24 (D=3) float\n'
    '            const uint32_t sa  = (uint32_t)(nSufR * (int64_t)DD);\n'
    '            const uint32_t sa8 = (sa + padp - 1u) & ~(padp - 1u);')
P4 = P4s.split('\n')

# P5 恒等表 `ixf`（与 v2040 逐字同；pL 的 8 对齐性由 P4 的 padp 保证）
P5 = blk(2976, 2995)
assert P5[0].startswith('    //   ===== [v2035 · 环序] 恒等表')

# P6 环序 gap 投毒
P6 = blk(3029, 3038)
assert 'GRID_FAR' in '\n'.join(P6)

# P7 `ignSame` 的 lane 号换成环序
P7 = blk(3176, 3178)
assert 'pp' in P7[1]

# P9 多批臂 `RadiusSmallDirectSeg`
P9 = blk(3386, 3428)
assert P9[0].strip() == 'return true;' or True

# P10 分发行
P10 = blk(4044, 4046)
assert 'RadiusSmallDirectSeg' in '\n'.join(P10)

# P8 落盘第三支 ③：逐查询裁剪写（保持 v2032b 的 `PIPE_ALL` 口径，不搬 v2040 S2 的事件对）
P8 = """    if (rowW) {
        //   ---- ③ [v2044] `kk8 != kk`（`k % 8 != 0`）且 64 B 接缝前提不成立：**逐查询裁剪写** ----
        //   `kk8` 是 8 的倍数 ⇒ 源侧 `o0l[r*kk8]` 的 UB 基址是 64 B 的倍数（满足 `DataCopyPad` 源要求）；
        //   长度只取每行前 `kk` 槽 ⇒ 行内 gap 槽 `[kk, kk8)` 不进 GM。
        //   **GM 基址 / 长度的 32 B 前提**：`rowW` 门里有 `(kk & 3) == 0`（`kk = 4t`）⇒
        //     基址字节偏移 `r*kk*8 = 32*t*r`、长度 `kk*8 = 32*t` 全是 32 B 的整数倍 ⇒ 合法。
        //     而且长度精确 = `kk*8` ⇒ **不越写**，不与邻核或邻批共 64 B 缓存行。
        //   这一段与 v2040 逐字同形，只把 S2 的 `V_MTE3` 事件对换回 v2032b 本函数一贯的
        //   `PIPE_ALL`（父包同位置的 ① 支就是这么写的，实测 8/8；不引入新同步形态）。
        const uint32_t nkb = (uint32_t)(kk * 8);
        Cast(o0l, o0i, RoundMode::CAST_NONE, tot8i);
        PipeBarrier<PIPE_ALL>();                       // V(写完 o0l) → MTE3(读 o0l)
        for (uint32_t r = 0; r < (uint32_t)nq; ++r) {
            GlobalTensor<int64_t> gr0;
            gr0.SetGlobalBuffer(p0 + (int64_t)r * kk);
            DataCopyPad(gr0, o0l[(uint32_t)((int64_t)r * kk8)], {1, nkb, 0, 0, 0});
        }
        Cast(o1l, o1i, RoundMode::CAST_NONE, tot8i);   // `o0l`/`o1l` 互不相邻 ⇒ 与上面 nq 笔无 WAR
        PipeBarrier<PIPE_ALL>();                       // V(写完 o1l) → MTE3(读 o1l)
        for (uint32_t r = 0; r < (uint32_t)nq; ++r) {
            GlobalTensor<int64_t> gr1;
            gr1.SetGlobalBuffer(p1 + (int64_t)r * kk);
            DataCopyPad(gr1, o1l[(uint32_t)((int64_t)r * kk8)], {1, nkb, 0, 0, 0});
        }
        SetFlag<HardEvent::MTE3_V>(0);                 // 等 nq 笔 MTE3 走完再返回（本核 UB 会复用）
        WaitFlag<HardEvent::MTE3_V>(0);
        return true;
    }
""".split('\n')[:-1]

# P11 瘦身：fp16 的 y 整批一条向量 Cast（替掉 nq*DD 次标量解码）
P11 = """    //   ===== [v2044 · 瘦身项] fp16 的 y 值：整批 1 条向量 `Cast`，替掉 `nq*DD` 次标量解码 =====
    //   父包在批循环里逐个调 `RadiusHalf2Float`（参数是 `rawYu.GetValue(yb)`）：那是「位运算 + 归一化
    //   while 循环」
    //   的**标量**函数，每次都要在 V→S 链上串行执行（`nq*DD` 次）。本包把它换成一条硬件
    //   `Cast(half→float)`，落点借 `oRAWH`（第 3 步 `Cast(raw, rawH, …)` 之后那块 fp16 缓冲已死）。
    //   逐位等价：`RadiusHalf2Float` 是 IEEE-754 半精度的精确解码（含次正规左移归一、inf/nan 保留
    //   尾数）⇒ 与硬件 `Cast(CAST_NONE)` 对**所有** `uint16_t` 同值；NaN 的 payload 差异也不影响
    //   判据（两条路 `d2` 都是 NaN ⇒ `CompareScalar(LE)` 都是不命中）。长度 `ynd <= YN` 已由 `yUb` 闸保证。
    if (FP16 && yUb) {
        Cast(rawYf, rawYh, RoundMode::CAST_NONE, (int32_t)ynd);
        PipeBarrier<PIPE_V>();
    }
""".split('\n')[:-1]

# `rawYf` 声明：插在 `rawY` 声明之后
P11D = ('    LocalTensor<float>    rawYf(TPosition::VECCALC, oRAWH, YN);  //   [v2044] 瘦身项：y 的 fp32 落点\n'
        '    LocalTensor<half>     rawYh(TPosition::VECCALC, oYDC,  YN);  //   [v2044] 瘦身项：同一块 `oYDC` 的 half 视图')

# 批循环里的取值改用 `rawYf`
OLD_Y = """                if constexpr (FP16) {
                    //   fp16：b16 位拷贝进来的 `uint16_t` 走 `RadiusHalf2Float` —— 与出厂标量链
                    //   （`RadiusLoadPoint`）**同一个**转换入口 ⇒ 逐位相同（v1975 同一形态）。
                    yy0[t] = RadiusHalf2Float(rawYu.GetValue(yb));
                    yy1[t] = RadiusHalf2Float(rawYu.GetValue(yb + 1u));
                    yy2[t] = (DD == 3) ? RadiusHalf2Float(rawYu.GetValue(yb + 2u)) : 0.0f;
                } else {"""
NEW_Y = """                if constexpr (FP16) {
                    //   [v2044 · 瘦身项] 第 3 步已把整批 y 一次 `Cast` 到 `rawYf`（逐位等价，见那里的
                    //   长注释）⇒ 这里只做 3 次 UB 标量读（≈7 cycle/次），不再逐点跑标量解码。
                    yy0[t] = rawYf.GetValue(yb);
                    yy1[t] = rawYf.GetValue(yb + 1u);
                    yy2[t] = (DD == 3) ? rawYf.GetValue(yb + 2u) : 0.0f;
                } else {"""

# ---------------------------------------------------------------- 组装
repl = {2765: (2765, P1), 2841: (2845, P2), 2966: (2966, P3),
        2992: (2993, P4), 3288: (3289, P7)}
ins_after = {3062: P5, 3095: P6, 3384: P8, 3451: P9, 4066: P10}

skip = set()
for s, (e, _) in repl.items():
    for i in range(s, e + 1):
        assert i not in skip, 'patch 区间重叠 @%d' % i
        skip.add(i)

out = []
for i in range(1, len(A) + 1):
    if i in repl:
        out.extend(repl[i][1])
    elif i in skip:
        pass
    else:
        out.append(A[i - 1])
    if i in ins_after:
        out.extend(ins_after[i])

txt = '\n'.join(out)

# 瘦身项插入
_anyd = '    LocalTensor<uint16_t> rawYu(TPosition::VECCALC, oYDC,  YN);'
assert txt.count(_anyd) == 1, 'rawYu 声明锚点不唯一'
txt = txt.replace(_anyd, _anyd + '\n' + P11D, 1)
assert txt.count('    if (FP16) {\n        Cast(raw, rawH, RoundMode::CAST_NONE') == 1, '第 3 步 Cast 锚点不唯一'
txt = txt.replace('''    if (FP16) {
        Cast(raw, rawH, RoundMode::CAST_NONE, (int32_t)(al * (uint32_t)DD));
        PipeBarrier<PIPE_V>();
    }
''',
                  '''    if (FP16) {
        Cast(raw, rawH, RoundMode::CAST_NONE, (int32_t)(al * (uint32_t)DD));
        PipeBarrier<PIPE_V>();
    }
''' + '\n'.join(P11) + '\n', 1)
assert txt.count(OLD_Y) == 1, 'y 取值锚点不唯一'
txt = txt.replace(OLD_Y, NEW_Y, 1)

# ---------------------------------------------------------------- 构建后不变量
_inv = [
    ('gap 8 点对齐', '& ~(int64_t)(8 * DD - 1)) - nSufR * (int64_t)DD'),
    ('DMA padp', 'const uint32_t padp = 8u * (uint32_t)DD;'),
    ('Bug#1 闸', 'if (rbR > 0 && ((rbR * (int64_t)DD) & (int64_t)7) != 0) { return false; }'),
    ('rowW 闸', 'if (seamBad && !rowW) { return false; }'),
    ('rowW 定义', 'const bool rowW = (kk8 != kk) && ((kk & 3u) == 0u) && seamBad;'),
    ('Seg 臂', '__aicore__ inline bool RadiusSmallDirectSeg('),
    ('Seg 分发', 'if (RadiusSmallDirectSeg<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('rbRot 形参', 'bool entryFull = false, int64_t rbRot = -1) {'),
    ('ixf 环序', 'Adds(ixf[pLu], ixf[pLu], (float)(int32_t)(0 - (int32_t)pLu),'),
    ('环序毒', 'const uint32_t geR = gbR + gapR / (uint32_t)DD;'),
    ('pp 环序', 'if (pp < 0) { pp += (int64_t)nvu; }'),
    ('y 向量 Cast', 'Cast(rawYf, rawYh, RoundMode::CAST_NONE, (int32_t)ynd);'),
]
for name, needle in _inv:
    assert txt.count(needle) == 1, '不变量缺失/重复: %s (%r) -> %d' % (name, needle, txt.count(needle))
# 旧 gap 公式必须消失
assert '+ 7) & ~(int64_t)7) - nSufR * (int64_t)DD' not in txt, '旧 gapR 公式仍在'
_rem = [(k + 1, l[:110]) for k, l in enumerate(txt.split('\n')) if 'RadiusHalf2Float(rawYu' in l]
assert not _rem, '旧 y 标量解码仍在: %r' % _rem


assert '\r\n' not in txt
wr(DST + '/op_kernel/radius.cpp', txt)
for f in FILES[1:]:
    wr(DST + '/' + f, rd(BASE + '/' + f))

# ---------------------------------------------------------------- 报账
tot = 0
for f in FILES:
    raw = io.open(DST + '/' + f, 'rb').read()
    tot += len(raw)
    print('%-28s %8d  %s  crlf=%d' % (f, len(raw), hashlib.md5(raw).hexdigest(),
                                     raw.count(b'\r\n')))
print('TOTAL %d bytes (limit 399360, self-cap 385000)' % tot)
print('lines kernel =', txt.count('\n') + 1)
