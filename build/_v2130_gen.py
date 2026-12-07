# -*- coding: utf-8 -*-
"""[v2130] 生成 ops/radius/v2130-clean-slim-us4 的 4 个文件。

阶段 1：v2122 -> v2125 的 17 个 us4 hunk（逐 opcode 精确套用，套完与 v2125 逐字节自检）
阶段 2：slim（删 halo 死码 / kAny 死门 / kW 扩展搜索 / qInO0 溢出平面），逐条带断言
阶段 3：去 `noinline`（RadiusGridScan / RadiusTile4Scan）
阶段 4：写出（LF-only）并打印字节账
"""
import io
import os
import re
import difflib
import hashlib
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = 'D:/cann_gcc_2026_mfg/ops/radius'
SRC = ROOT + '/v2122-t32-clean-c3c4c5'
V2125 = ROOT + '/v2125-us4-c8unlock-div32'
DST = ROOT + '/v2130-clean-slim-us4'


def load(p):
    return io.open(p, encoding='utf-8', newline='').read()


def wlines(lines):
    return '\n'.join(lines)


def find(lines, needle, start=0, count=1):
    """返回 needle 出现在第几个元素（必须是 str 完全相等或子串包含，见 use_substr）。
    默认按「strip 后完全相等」匹配。"""
    hits = [i for i in range(start, len(lines)) if lines[i].strip() == needle.strip()]
    assert len(hits) >= count, 'anchor not found (%d hits): %r' % (len(hits), needle[:80])
    return hits


def brace_end(lines, i):
    """从第 i 行起做花括号配平，返回闭合行下标（注释里的花括号不算）。"""
    depth = 0
    seen = False
    for k in range(i, len(lines)):
        s = lines[k]
        # 去掉 // 注释（本文件无字符串里含 // 的情况）
        p = s.find('//')
        if p >= 0:
            s = s[:p]
        for ch in s:
            if ch == '{':
                depth += 1
                seen = True
            elif ch == '}':
                depth -= 1
                if seen and depth == 0:
                    return k
    raise AssertionError('unbalanced braces from line %d' % (i + 1))


DEL = []          # (name, bytes_before, bytes_after)


def note(tag, before, after):
    DEL.append((tag, len(before.encode('utf-8')), len(after.encode('utf-8'))))


def rep1(lines, old, new, tag):
    """整段文本替换（old/new 都是 list[str]），要求唯一匹配。"""
    text = '\n'.join(lines)
    o = '\n'.join(old)
    n = '\n'.join(new)
    c = text.count(o)
    assert c == 1, '[%s] old occurs %d times' % (tag, c)
    note(tag, o, n)
    return text.replace(o, n).split('\n')


# ---------------------------------------------------------------- 阶段 0
k2122 = load(SRC + '/op_kernel/radius.cpp').split('\n')
k2125 = load(V2125 + '/op_kernel/radius.cpp').split('\n')
k = list(k2122)

# ---------------------------------------------------------------- 阶段 1：us4
sm = difflib.SequenceMatcher(None, k2122, k2125, autojunk=False)
ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
assert len(ops) == 17, len(ops)
out = []
prev = 0
for tag, i1, i2, j1, j2 in ops:
    out.extend(k2122[prev:i1])
    out.extend(k2125[j1:j2])
    prev = i2
out.extend(k2122[prev:])
assert out == k2125, 'us4 套用后与 v2125 不逐字节相同'
k = out
print('[1] us4 17 hunks 套用完成，与 v2125 kernel 逐字节相同（%d 行）' % len(k))

# ---------------------------------------------------------------- 阶段 2：slim
# ---- S1 kAny：删 decl + 说明，拆闸 ----
k = rep1(k, [
    '    // [v2114] 已把 n<=8192 / m<=163840 内联进 kAny 本身：kAny 是**附加**许可，',
    '    //   绝不能遮蔽父包的旧门（v2114 早期版本把 k>=32 且 n>8192 的形状挤掉了：',
    '    //   rg-c4-k32-m8k 从 hit=1 退化成 ok=0，40 线程回归集当场抓到）。',
    '    // [v2122 · T32 止损] 临时关闭 kAny (c6 新放行)，回退至 T26 (v2102) 已验证的 CSR 准入门控，',
    '    //   先将 T31 已验证的 c3 (-12.8%) / c4 (-8.1%) / c5 (-2.9%) 8/8 Pass 落袋；',
    '    //   c6 kW / C6-2 的 507015 对齐越界问题在下一发单独修复。',
    '    const bool kAny = false;',
], [
    '    // [v2130] v2114 的 `kAny` 附加许可已被 v2122 关死（`kAny = false`）⇒ 整块删除，',
    '    //   形状门恢复成 v2102/T26 的唯一一版（下面那组 `if`，语义逐条不变）。',
], 'S1 kAny 声明')

k = rep1(k, [
    '    if (!kAny) {',
    '        if (a.n < 4096) { return false; }',
    '        if (a.m > 131072) { return false; }',
    '        if (kW) {',
    '            if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; }',
    '        } else if (((((DD == 2) && FP16) ? (a.k < 16) : (a.k < 32))) || a.k > 2048) {',
    '            return false;',
    '        }',
    '    }',
], [
    '    if (a.n < 4096) { return false; }',
    '    if (a.m > 131072) { return false; }',
    '    if (kW) {',
    '        if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; }',
    '    } else if (((((DD == 2) && FP16) ? (a.k < 16) : (a.k < 32))) || a.k > 2048) {',
    '        return false;',
    '    }',
], 'S1 kAny 拆闸')

# ---- S2 冗余 n 上界（被 8388608 完全覆盖）----
k = rep1(k, ['    if (a.n > 16777216) { return false; }'], [], 'S2 subsumed n<=16777216')

# ---- S3 halo 声明 ----
k = rep1(k, ['    constexpr int HALO_GP = 1361;                 // padded 格数上界 40*34+1'], [],
         'S3 HALO_GP')
k = rep1(k, ['    const uint64_t pSH = (36ull * (uint64_t)n + 31ull) & ~31ull;      // 9n lane * 4 B'], [],
         'S3 pSH')
k = rep1(k, ['    const uint64_t htB = ((uint64_t)HALO_GP * 4ull + 31ull) & ~31ull;'], [], 'S3 htB')
k = rep1(k, [
    '    bool haloG = false;                                               // [v2065 T9] 关闭 2D Halo（9n scatter 税）',
    '    uint64_t pSE = haloG ? pSH : pStep;',
], [
    '    // [v2130] `haloG` 自 v2065 T9 起恒为 false（`9n` scatter 税），其全部分支/声明已删。',
], 'S3 haloG/pSE')
k = rep1(k, ['    bool kScal = false;        // [v2114] 无垫存区 => o1 行逐命中标量写（不受 32 B 规则约束）'], [],
         'S3 kScal 声明')
k = rep1(k, [
    '    //   `&& !haloG`：halo 档的池装填/标量兜底按 fp32 面读（本包不搬那两条），两档互斥',
    '    const bool f16s = F16P && !kW && !haloG;                      // 半精度 X/Y 面 + H 组搬 o1',
], [
    '    const bool f16s = F16P && !kW;                                // 半精度 X/Y 面 + H 组搬 o1',
], 'S3 f16s')
k = rep1(k, ['    int32_t qInO0 = (DD == 2) ? 4 : 5;           // [v2121 C6-2] o0 中放置的查询平面数（仅 kW && !kScal 可拆分到 o1）                                           // H 组是否搬到 o1'], [],
         'S3 qInO0')

# ---- S4 放置搜索：kW 回退 T26 单发式（删 hi/si/qs 三层扩展）----
k = rep1(k, [
    '        if ((DD == 2) && (kk <= 64)) {',
    '            //   [v2114] 三态搜索，顺序 = 先零代价（垫存区），再大网格，最后无垫存区：',
    '            //     垫存区 stB（逐命中零代价，只对 kW 有意义） -> hInO1（H 组搬 o1）-> kScal（小 k 才现实）。',
    '            //   ⚠️ 顺序一旦改成先试 hO1，c3/c4 的选中值就会变 => 与父包不再逐位同形。',
], [
    '        if ((DD == 2) && (kk <= 64)) {',
    '            //   [v2130] 搜索退回 v2102/T26 的**单发式**：每档网格只试一次（H 组落 o0、垫存区按 kW 预算、',
    '            //   查询平面全在 o0）。v2122 的三层扩展（hInO1 / 无垫存区 kScal / 查询平面拆到 o1）',
    '            //   已随 `kScal`/`qInO0` 一并删除 ⇒ kW 档与 T26 逐位同形。',
], 'S4 搜索注释')

i = find(k, '            bool picked = false;')[0]
e = find(k, '            if (!picked) { return false; }                        // 判据与核号无关 ⇒ 40 核一致回退')[0]
old_body = k[i:e + 1]
new_body = [
    '            bool picked = false;',
    '            const int32_t ciEnd = kW ? 1 : 5;              // [v2130] kW 档只试 Gs=32 / Cp=1024（T26 单发式）',
    '            for (int32_t ci = ci0; ci < ciEnd && !picked; ++ci) {',
    '                const int32_t cp = (gsC[ci] * gsC[ci] + 7) & ~7;               // ∈ {1024,576,256,144,64}',
    '                const uint64_t hB = 40ull * 8ull * 4ull + 2ull * 40ull * (uint64_t)cp * 4ull;',
    '                const uint64_t plA = f16s ? (2ull * pHB + pSE) : ((uint64_t)npA * pSE);',
    '                const uint64_t a0 = (uint64_t)nqA * qStep + plA + (f16s ? 0ull : hB) + stB;',
    '                const uint64_t a1 = f16s ? hB : 0ull;',
    '                if ((a0 + 32ull <= gO) && (a1 + 32ull <= gO)) {',
    '                    G = gsC[ci]; C = cp; hInO1 = f16s; picked = true;',
    '                }',
    '            }',
    '            if (!picked) { return false; }                        // 判据与核号无关 ⇒ 40 核一致回退',
]
k = rep1(k, old_body, new_body, 'S4 单发式搜索')

# ---- S5 偏移：删 o1 / qInO1 四态 / haloC 偏移区 ----
k = rep1(k, [
    '    uint64_t o = hInO1 ? 0ull : (phOff + 2ull * histB);   // H 组在 o1 ⇒ o0 平面从 0 起',
    '    const uint64_t sxOff = o; o += planeXY;',
    '    const uint64_t syOff = o; o += planeXY;',
    '    const uint64_t szOff = o; if (DD == 3) { o += pSE; }',
    '    const uint64_t sjOff = o; o += pSE;',
    '    uint64_t o1 = hInO1 ? (phOff + 2ull * histB) : 0ull;  // [v2121 C6-2] o1 溢出查询平面起点（仅 DD==2 && kW && !kScal）',
    '    const bool qxInO1 = (DD == 2) && (qInO0 < 1);',
    '    const bool qyInO1 = (DD == 2) && (qInO0 < 2);',
    '    const bool qjInO1 = (DD == 2) && (qInO0 < 3);',
    '    const bool cnInO1 = (DD == 2) && (qInO0 < 4);',
    '    const uint64_t qxOff = qxInO1 ? o1 : o; if (qxInO1) { o1 += qStep; } else { o += qStep; }',
    '    const uint64_t qyOff = qyInO1 ? o1 : o; if (qyInO1) { o1 += qStep; } else { o += qStep; }',
    '    const uint64_t qzOff = o; if (DD == 3) { o += qStep; }',
    '    const uint64_t qjOff = qjInO1 ? o1 : o; if (qjInO1) { o1 += qStep; } else { o += qStep; }',
    '    const uint64_t cnOff = cnInO1 ? o1 : o; if (cnInO1) { o1 += qStep; } else { o += qStep; }',
    '    const uint64_t hoOff = o; if (haloG) { o += htB; }',
    '    const uint64_t hcOff = o; if (haloG) { o += htB; }',
    '    const uint64_t stOff = o; if (!kScal) { o += stB; }   // [v2114] kScal 不占垫存区（!kW 时 stB=0）',
], [
    '    uint64_t o = hInO1 ? 0ull : (phOff + 2ull * histB);   // H 组在 o1 ⇒ o0 平面从 0 起',
    '    const uint64_t sxOff = o; o += planeXY;',
    '    const uint64_t syOff = o; o += planeXY;',
    '    const uint64_t szOff = o; if (DD == 3) { o += pSE; }',
    '    const uint64_t sjOff = o; o += pSE;',
    '    const uint64_t qxOff = o; o += qStep;',
    '    const uint64_t qyOff = o; o += qStep;',
    '    const uint64_t qzOff = o; if (DD == 3) { o += qStep; }',
    '    const uint64_t qjOff = o; o += qStep;',
    '    const uint64_t cnOff = o; o += qStep;',
    '    const uint64_t stOff = o; if (kW) { o += stB; }   // 垫存区只在 kW 档占位（!kW 时 stB == 0）',
], 'S5 偏移布局')

k = rep1(k, [
    '    __gm__ float *pQX = reinterpret_cast<__gm__ float *>((qxInO1 ? b1 : b0) + qxOff);',
    '    __gm__ float *pQY = reinterpret_cast<__gm__ float *>((qyInO1 ? b1 : b0) + qyOff);',
    '    __gm__ float *pQZ = reinterpret_cast<__gm__ float *>(b0 + qzOff);',
    '    __gm__ float *pQJ = reinterpret_cast<__gm__ float *>((qjInO1 ? b1 : b0) + qjOff);',
    '    __gm__ float *pCN = reinterpret_cast<__gm__ float *>((cnInO1 ? b1 : b0) + cnOff);',
], [
    '    __gm__ float *pQX = reinterpret_cast<__gm__ float *>(b0 + qxOff);',
    '    __gm__ float *pQY = reinterpret_cast<__gm__ float *>(b0 + qyOff);',
    '    __gm__ float *pQZ = reinterpret_cast<__gm__ float *>(b0 + qzOff);',
    '    __gm__ float *pQJ = reinterpret_cast<__gm__ float *>(b0 + qjOff);',
    '    __gm__ float *pCN = reinterpret_cast<__gm__ float *>(b0 + cnOff);',
], 'S5 查询平面指针')
k = rep1(k, [
    '    GlobalTensor<float> gHO, gHC;',
    '    gHO.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(b0 + hoOff));',
    '    gHC.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(b0 + hcOff));',
], [], 'S5 gHO/gHC')

# ---- S5b `pSE` -> `pStep`（halo 档恒 false ⇒ pSE ≡ pStep，别名删除）----
_n = sum(l.count('pSE') for l in k)
assert _n >= 4, _n
k = [re.sub(r'(?<![A-Za-z0-9_])pSE(?![A-Za-z0-9_])', 'pStep', l) for l in k]
print('    S5b pSE -> pStep：%d 处' % _n)

# ---- S6 useHalo 全部折叠 ----
k = rep1(k, [
    '    bool useHalo = haloG;',
    '    int32_t gxa = 0, gyp = 0, gp = 0;',
    '    if (useHalo) {',
    '        gxa = (gx + 9) & ~7;                       // >= gx+2',
    '        gyp = gy + 2;',
    '        gp = gxa * gyp;',
    '        if (gp > HALO_GP) { useHalo = false; gxa = 0; gyp = 0; gp = 0; }',
    '    }',
], [], 'S6 useHalo 初始化')
k = rep1(k, ['    const int32_t cidBase = useHalo ? ((gp + 7) & ~7) : 0;      // 阶段 3 坡道占 [0, cidBase)'],
         ['    const int32_t cidBase = 0;      // [v2130] halo 档已删 ⇒ 坡道区恒从 0 起'], 'S6 cidBase')
k = rep1(k, ['    const bool myf = (c4f || ((DD == 3) || ((DD == 2) && FP16))) && (!useHalo) && (!kW);'],
         ['    const bool myf = (c4f || ((DD == 3) || ((DD == 2) && FP16))) && (!kW);'], 'S6 myf')
k = rep1(k, ['    const bool shHist = (!useHalo) && (C >= 256) && ((C & 7) == 0);'],
         ['    const bool shHist = (C >= 256) && ((C & 7) == 0);'], 'S6 shHist')
k = rep1(k, ['            bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));'],
         ['            bool spOK = ((qn >= 2) && (real >= 64) && (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));'],
         'S6 spOK')
k = rep1(k, ['            const bool qsWant = (qn < 8) && (al64 >= 512) && (!a.ignSame) && (!useHalo);'],
         ['            const bool qsWant = (qn < 8) && (al64 >= 512) && (!a.ignSame);'], 'S6 qsWant')
k = rep1(k, ['            if ((!useHalo) && (spOK || qsWant)) {'],
         ['            if (spOK || qsWant) {'], 'S6 qsArm 闸')
k = rep1(k, ['            if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }   // [v2045] 任意长度整池排好'],
         ['            if (spOK) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }   // [v2045] 任意长度整池排好'],
         'S6 spOK 排序')


def drop_if(lines, anchor, tag):
    """删掉 `anchor` 那一行的 if 块（brace 配平，闭合行必须是纯 `}`）。"""
    idx = find(lines, anchor)[0]
    end = brace_end(lines, idx)
    assert lines[end].strip() == '}', repr(lines[end])
    before = '\n'.join(lines[idx:end + 1])
    note(tag, before, '')
    return lines[:idx] + lines[end + 1:]


def unwrap_if_else(lines, anchor, tag):
    """`if (X) {...} else {...}` -> `{...}`（保留 else 体，降级为普通作用域块）。"""
    idx = find(lines, anchor)[0]
    e1 = brace_end(lines, idx)
    assert lines[e1].strip() == '} else {', repr(lines[e1])
    before = '\n'.join(lines[idx:e1 + 1]) + '\n'
    note(tag, before, '    {')
    return lines[:idx] + ['    {'] + lines[e1 + 1:]


def unwrap_if_elseif(lines, anchor, tag, keep):
    """`if (X) {...} else if (Y) {...}` -> `if (Y) {...}`。"""
    idx = find(lines, anchor)[0]
    e1 = brace_end(lines, idx)
    want = '} else if (%s) {' % keep
    assert lines[e1].strip() == want, repr(lines[e1])
    ind = lines[e1][:len(lines[e1]) - len(lines[e1].lstrip())]
    before = '\n'.join(lines[idx:e1]) + '\n'
    note(tag, before, '')
    return lines[:idx] + [ind + 'if (%s) {' % keep] + lines[e1 + 1:]


k = drop_if(k, '    if (useHalo) {', 'S6 halo 块#1 (计数 bbox)')
k = unwrap_if_else(k, '    if (useHalo) {', 'S6 halo 块#2 (阶段4 清零) <- else 保留')
k = drop_if(k, '            if (useHalo) {', 'S6 halo 块#3 (9 邻域 scatter)')

# 4485 / 4510 / 4578：按唯一内容定位
i4485 = [i for i, l in enumerate(k) if l.strip() == 'if (useHalo) {' and 'u.spA' in k[i + 2] and 'gHO' in k[i + 2]]
assert len(i4485) == 1, i4485
k = drop_if(k, k[i4485[0]], 'S6 halo 块#4 (HO/HC 加载)')

i4510 = [i for i, l in enumerate(k) if l.strip() == 'if (useHalo) {' and 'gxa' in k[i + 1]]
assert len(i4510) == 1, i4510
k = unwrap_if_else(k, k[i4510[0]], 'S6 halo 块#5 (每格 run) <- else 保留')

i4578 = [i for i, l in enumerate(k) if l.strip() == 'if (useHalo) {' and 'RadiusCsrPoolLoadH' in k[i + 2]]
assert len(i4578) == 1, i4578
k = unwrap_if_elseif(k, k[i4578[0]], 'S6 halo 块#6 (池装填)', 'f16s')

# 4888: `} else if (real > 0 && useHalo) { ... }`
idx = find(k, '        } else if (real > 0 && useHalo) {')[0]
end = brace_end(k, idx)
assert k[end + 1].strip() == '} else if (real > 0) {', k[end + 1]
note('S6 halo 块#7 (标量扫描)', '\n'.join(k[idx:end + 1]) + '\n', '')
k = k[:idx] + k[end + 1:]

# ---- S7 stage5/6 的 kScal 分支 ----
k = rep1(k, [
    '                        if (kW && kScal) {',
    '                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * kk8, kk);',
    '                        } else if (kW) {',
], [
    '                        if (kW) {',
], 'S7 kScal 分支#1')
old2 = ('                    if (kW && kScal) {\n'
        '                        RADIUS_ROWSCAL(a.o1, slot, u.row32, 0, kk);\n'
        '                    } else if (kW) {\n')
txt = '\n'.join(k)
# 注：v2122 里这一形态出现 2 次（逐查询路 + halo 标量路）；后者已随 halo 块#7 一起删掉
assert txt.count(old2) == 1, txt.count(old2)
k = rep1(k, old2.rstrip('\n').split('\n'), ['                    if (kW) {'], 'S7 kScal 分支#2')
k = rep1(k, [
    '                        if (kW && kScal) {',
    '                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)t * kk8, kk);',
    '                        } else if (kW) {',
], [
    '                        if (kW) {',
], 'S7 kScal 分支#4')
k = rep1(k, [
    '    if (kW && kScal) {',
    '        // [v2114] kScal：o1 行已在阶段 5 逐命中标量写回，本阶段无批量可压实',
    '    } else if (kW) {',
], [
    '    if (kW) {',
], 'S7 kScal 分支#5')
k = rep1(k, [
    '        if (kW && kScal) {',
    '            for (int32_t r2 = 0; r2 < nb; ++r2) {',
    '            RADIUS_ROWSCAL(a.o0, (q0 + tb + r2) * kk, u.row32, (int64_t)r2 * kk8, kk);',
    '            }',
    '        } else if (kW) {',
], [
    '        if (kW) {',
], 'S7 kScal 分支#6')

txt = '\n'.join(k)
# ---- S7b 删掉随 kScal 一起死掉的宏（其唯一调用点已全部删除）----
k2 = []
i = 0
while i < len(k):
    if k[i].startswith('// ===== [v2114] 逐命中标量写回'):
        end = i
        while '#define RADIUS_ROWSCAL' not in k[end]:
            end += 1
        while k[end].strip() != '} while (0)':
            end += 1
        note('S7b RADIUS_ROWSCAL 宏', '\n'.join(k[i:end + 1]), '')
        i = end + 1
        continue
    k2.append(k[i])
    i += 1
k = k2
txt = '\n'.join(k)
for i, l in enumerate(k):
    if ('kScal' in l or 'ROWSCAL' in l or 'qInO0' in l) and '//' not in l:
        print('RESIDUE %5d| %s' % (i + 1, l.rstrip()[:150]))
code = '\n'.join([l.split('//')[0] for l in k])
assert 'kScal' not in code, 'kScal 残留'
assert 'qInO0' not in code, 'qInO0 残留'
assert 'InO1' not in code.replace('hInO1', ''), 'o1 溢出平面残留'
assert 'RADIUS_ROWSCAL' not in code, 'ROWSCAL 残留'
assert 'useHalo' not in code and 'haloG' not in code, 'halo 残留'
assert 'htB' not in code and 'HALO_GP' not in code and 'pSH' not in code, 'halo 量残留'
assert 'gHO' not in code and 'gHC' not in code, 'gHO/gHC 残留'
assert 'pSE' not in code, 'pSE 残留'

# ---- S8 noinline ----
k = rep1(k, ['__aicore__ __attribute__((noinline)) bool RadiusGridScan('],
         ['__aicore__ bool RadiusGridScan('], 'S8 noinline GridScan')
k = rep1(k, ['__aicore__ __attribute__((noinline)) bool RadiusTile4Scan('],
         ['__aicore__ bool RadiusTile4Scan('], 'S8 noinline Tile4Scan')

kern = wlines(k)
assert '\r' not in kern
kern_b = kern.encode('utf-8')

# ---------------------------------------------------------------- 阶段 3：host
#   v2122 -> v2125 的 host 差异**只有一处**（spin 死链 -> 显式写 0），整块照抄 v2125 ⇒
#   v2130 的 op_host/radius.cpp 与 v2125 逐字节相同（T34 已验证的 host）。
hA = load(SRC + '/op_host/radius.cpp').split('\n')
hB = load(V2125 + '/op_host/radius.cpp').split('\n')
import difflib as _dl
_hops = [o for o in _dl.SequenceMatcher(None, hA, hB, autojunk=False).get_opcodes() if o[0] != 'equal']
assert len(_hops) == 1 and _hops[0][0] == 'replace', _hops
_t, _i1, _i2, _j1, _j2 = _hops[0]
h = hA[:_i1] + hB[_j1:_j2] + hA[_i2:]
assert h == hB, 'v2130 host 与 v2125 host 不逐字节相同'
note('H1 spin 死链 -> tiling->spin = 0u', '\n'.join(hA[_i1:_i2]), '\n'.join(hB[_j1:_j2]))
h = '\n'.join(h)
assert '\r' not in h
host_b = h.encode('utf-8')

# ---------------------------------------------------------------- 阶段 4：写出
os.makedirs(DST + '/op_host', exist_ok=True)
os.makedirs(DST + '/op_kernel', exist_ok=True)


def dump(path, text):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


dump(DST + '/op_kernel/radius.cpp', kern)
dump(DST + '/op_host/radius.cpp', h)
for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    dump(DST + '/' + rel, load(SRC + '/' + rel))

print()
print('=== 逐条删除账（UTF-8 字节）===')
tot = 0
for tag, b, a in DEL:
    tot += b - a
    print('  %-42s %7d -> %7d  (%+d)' % (tag, b, a, a - b))
print('  %-42s %+d' % ('合计', tot))
print()
print('=== 文件账 ===')
for rel in ('op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h'):
    d = io.open(DST + '/' + rel, 'rb').read()
    s = io.open(SRC + '/' + rel, 'rb').read()
    print('  %-28s %7d B (v2122 %7d B, %+d)  md5=%s  CRLF=%d' % (
        rel, len(d), len(s), len(d) - len(s), hashlib.md5(d).hexdigest(), d.count(b'\r\n')))
print('  kernel 行数 %d（v2122 %d, %+d）' % (len(k), len(k2122), len(k) - len(k2122)))
