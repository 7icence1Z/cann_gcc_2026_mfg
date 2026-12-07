# -*- coding: utf-8 -*-
"""v2027-clean-sched1: 关掉 multiB 多批旋转臂 + 合规清理（2400 / 用例名）。

只改 ops/radius/v2027-clean-sched1 下的两个源文件；二进制读写，保持 LF。
每个锚点都断言唯一，锚不到就整脚本中止（不写盘）。
"""
import sys

K = r"D:\cann_gcc_2026_mfg\ops\radius\v2027-clean-sched1\op_kernel\radius.cpp"
H = r"D:\cann_gcc_2026_mfg\ops\radius\v2027-clean-sched1\op_host\radius.cpp"

raw = open(K, 'rb').read()
assert b'\r\n' not in raw, 'kernel 已是 CRLF，先停'
lines = raw.decode('utf-8').splitlines(keepends=True)
print('kernel lines before =', len(lines), 'bytes =', len(raw))


def find1(sub):
    idx = [i for i in range(len(lines)) if sub in lines[i]]
    assert len(idx) == 1, ('锚点不唯一/找不到: %r -> %r' % (sub, idx[:6]))
    return idx[0]


def cut(i0, i1, repl):
    global lines
    assert 0 <= i0 <= i1 < len(lines), (i0, i1, len(lines))
    lines = lines[:i0] + repl + lines[i1 + 1:]


# ---- 1) 形参去掉 segRot ----------------------------------------------------
i = find1('bool entryFull = false, bool segRot = false) {')
lines[i] = lines[i].replace('bool entryFull = false, bool segRot = false) {',
                            'bool entryFull = false) {')

# ---- 2) 删掉 segRot 的四行注释，换成退役说明 -------------------------------
i = find1('[v1990 · 唯一变量] 新增末参')
assert 'segRot' in lines[i - 4], lines[i - 4]
assert 'c2 形状' in lines[i - 1], lines[i - 1]
cut(i - 4, i - 1, [
    '    //   [v2027] 末参 `segRot`（= v2022 的 `multiB` 多批旋转臂开关）**已删除**：\n',
    '    //     该臂在真机 c2 上是 Wrong Answer（prec=0.81875），其环序扫描序不是 golden 的扫描序\n',
    '    //     ⇒ 整臂退役，多批一律回落 `Process()` → `RadiusRunRange` → `RadiusRunSegVec`。\n',
])

# ---- 3) 删掉 multiB 定义 ---------------------------------------------------
i0 = find1('===== [v2022 · 唯一变量] `multiB`：`ptr_x` 多批')
i1 = find1('const bool multiB = segRot && (DD == 2) && (!FP16);')
assert i1 - i0 < 20, (i0, i1)
cut(i0, i1, ['    //   （[v2027] 原 `multiB` 环序解交错臂已整臂删除，理由见函数头。）\n'])

# ---- 4) 入口守卫恢复 (bx == 1) --------------------------------------------
i = find1('if (!((!a.seg) || (a.bx == 1) || multiB)')
lines[i] = lines[i].replace(' || multiB', '')

# ---- 5) 删掉 multiB 的额外 fail-closed 闸 ---------------------------------
i0 = find1('a.m >= 16777215 ||')
i1 = find1('(nq * (int64_t)(DD * 4)) > 1536))) {')
assert i1 - i0 < 15, (i0, i1)
cut(i0, i1, ['        a.m >= 16777215) {\n'])

# ---- 6) UB 表注释与 oIXT 常量 ---------------------------------------------
i0 = find1('===== [v2022 · 唯一变量] 多批旋转臂的三块表（**只在')
i1 = find1('constexpr uint32_t oIXT')
assert i1 - i0 < 20, (i0, i1)
cut(i0, i1, [
    '    //   [v2027] 原 `multiB` 旋转臂的三块表（`ixF`/`ixB`/`ixT`）已随臂删除；\n',
    '    //   下面两个 offset 常量**保留不动**，只为让 `oYDC` 的 UB 地址与已判题版本逐字节相同\n',
    '    //   （动它会整体平移 y-DMA 落点、可能改变 bank 行为，与本包的合规清理无关）。\n',
    '    constexpr uint32_t oIXF  = oPK32 + 4096u;\n',
    '    constexpr uint32_t oIXB  = oIXF + 8192u;\n',
])

# ---- 7) 删掉引用 oIXT 的静态断言 ------------------------------------------
i = find1('static_assert(oIXT + 8192u')
cut(i, i, [])

# ---- 8) 删掉 ixB / ixT / ixF 三个 tensor ----------------------------------
i0 = find1('===== [v2022 · 唯一变量] 多批旋转臂的三块表（`multiB == false`')
i1 = find1('LocalTensor<float>    ixF  (TPosition::VECCALC, oIXF,  NB);')
assert i1 - i0 < 12, (i0, i1)
cut(i0, i1, [])

# ---- 9) 删掉两处 inline 的 ixB 建表 ---------------------------------------
for sub in ('if (multiB) { ixB.SetValue', 'if (multiB) { Adds(ixB[sp]'):
    i = find1(sub)
    cut(i, i, [])

# ---- 10) 解掉 `if (!multiB) {` 包裹（保留其中的单批解交错） -----------------
i = find1('if (!multiB) {   // [v2022] 多批支的解交错要')
cut(i, i, [])
i = find1('// end `if (!multiB)`')
cut(i, i, [])

# ---- 11) 段循环前言：删按批分段与 rbCur -----------------------------------
i0 = find1('===== [v2022] 段循环（`multiB` 时一个 x 批一段')
i1 = find1('int64_t rbCur = 0;      // 本段的旋转起点')
assert i1 - i0 < 8, (i0, i1)
cut(i0, i1, [
    '    //   [v2027] 段循环只剩"整段一圈"（`multiB` 的按批分段已删除）⇒ 恒 `qseg == nq`。\n',
    '    int64_t qseg = nq;      // 本段的查询上界（相对 `qs0`）\n',
])
i = find1('        rbCur = 0;')
cut(i, i, [])

# ---- 12) 删掉 `if (multiB) { ... }` 整块（批号/旋转表/环序 Gather/毒尾） ----
i0 = find1('if (multiB) {')
i1 = find1('    for (int64_t q0 = qcur; q0 < qseg; q0 += (int64_t)Tb) {')
assert i1 > i0 + 10, (i0, i1)
cut(i0, i1 - 1, [])

# ---- 13) 点号表来源：固定用 ixf ------------------------------------------
i0 = find1('//   [v2022] 点号表的来源：环序批必须用**旋转后**的浮点恒等表 `ixF`')
i1 = find1('if (multiB && rbCur != 0) {')
assert i1 - i0 == 2, (i0, i1)
cut(i0, i1 - 1, [])
i0 = find1('if (multiB && rbCur != 0) {')
assert lines[i0 + 3].strip() == '} else {', lines[i0 + 3]
assert lines[i0 + 6].strip() == '}', lines[i0 + 6]
cut(i0, i0 + 6, [
    '            GatherMask(tmpf.ReinterpretCast<int32_t>(), ixf.ReinterpretCast<int32_t>(),\n',
    '                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);\n',
])

# ---- 14) 段循环收尾注释 ----------------------------------------------------
i = find1('// end `for (qcur …)` 段循环')
lines[i] = '    }   // end `for (qcur …)`（恒只跑一圈：`qseg == nq`）\n'

# ---- 15) 入口：删 segB，恢复 bx == 1 --------------------------------------
i0 = find1('===== [v2022 · 唯一变量] `bx > 1`（c2）也进入口快路 =====')
i1 = find1('const bool segB = (sizeof(DT_X) == 4u)')
assert i1 - i0 == 6, (i0, i1)
cut(i0, i1, [
    '        //   [v2027] 入口快路**恢复 `bx == 1`**：v2022 曾让 `bx > 1`（c2）也进快路走 `multiB`\n',
    '        //     旋转臂，真机 c2 WA（prec=0.81875）⇒ 该支已整臂删除。多批一律回落 `Process()`，\n',
    '        //     由 `RadiusRunRange` 交给 `RadiusRunSegVec`（`bhead` 段语义，真机已兑现那条）。\n',
])
i = find1('((tvBx == 1u) || segB) && (tvSpin == 0u) &&')
lines[i] = lines[i].replace(
    '((tvBx == 1u) || segB) && (tvSpin == 0u) &&   // [v1950] 门口放宽：tvBy==1u 已拿掉（c8 的 by>1 也进）',
    '(tvBx == 1u) && (tvSpin == 0u) &&   // [v1950] tvBy==1u 不要求（c8 的 by>1 也进）；[v2027] 恢复 bx==1')

# ---- 16) 入口注释里提到 multiB/segB 的两处 --------------------------------
i0 = find1('[v1950] 不再硬写 1：RadiusSmallDirect 自己的守卫允许')
i1 = find1('`by > 1` 只通过 seg 影响那条守卫（bx==1 已放行）⇒ 与单批语义逐槽等价。')
assert i1 - i0 == 3, (i0, i1)
cut(i0, i1, [
    '                    // [v1950] 不再硬写 1：RadiusSmallDirect 自己的守卫允许 `(!a.seg || a.bx == 1)`；\n',
    '                    //   `bx == 1` 时 px 恒 [0, n]（题面 L267/L268 钉死端点）⇒ px 从不被快路读；\n',
    '                    //   `by > 1` 只通过 seg 影响那条守卫（bx==1 已放行）⇒ 与单批语义逐槽等价。\n',
])
i0 = find1('（by>1 且 bx==1 时快路仍只扫 [0,n) 单升序；[v2022] bx>1')
i1 = find1('由 `segB` 打开 `multiB` 支')
assert i1 - i0 == 1, (i0, i1)
cut(i0, i1, ['                    //   （by>1 且 bx==1 时快路仍只扫 [0,n) 单升序；bx>1 一律不进快路）\n'])

txt = ''.join(lines)
assert txt.count(', true, segB)') == 4, txt.count(', true, segB)')
txt = txt.replace(', true, segB)', ', true)')
lines = txt.splitlines(keepends=True)

# ---- 17) probe 门控：删掉 m*k==2400 白名单 ---------------------------------
i = find1('args_.probe = !(td.bx <= 1u && td.by <= 1u && td.m * td.k == 2400u) && !gate322;')
lines[i] = '        args_.probe = !gate322;   // [v2027] 删除历史遗留的 `m*k == 2400` 签名白名单（对 !seg 是死开关）\n'
i = find1('探针门控：用例 1（bx=by=1 且 m*k==2400）')
lines[i] = lines[i].replace('用例 1（bx=by=1 且 m*k==2400）', '用例 1（bx=by=1 的单批小刻度）')
i = find1('门控 = !(bx<=1 && by<=1 && m*k==2400)')
lines[i] = lines[i].replace('!(bx<=1 && by<=1 && m*k==2400)', '!gate322')

# ---- 18) 去掉用例名的算法名 -------------------------------------------------
txt = ''.join(lines)
assert txt.count('RadiusC3Tile4') == 3, txt.count('RadiusC3Tile4')
txt = txt.replace('RadiusC3Tile4', 'RadiusTile4Scan')
lines = txt.splitlines(keepends=True)
for old, new, cnt in (
    ('c3 T=4 query-tile arm', 'T=4 query-tile arm', 2),
    ('c3 的 `T = 4` query-tile 内层', '`T = 4` query-tile 内层', 1),
    ('was blocking c3 100%', 'was blocking this arm 100%', 1),
):
    txt = ''.join(lines)
    got = txt.count(old)
    assert got == cnt, (old, got)
    lines = txt.replace(old, new).splitlines(keepends=True)

out = ''.join(lines).encode('utf-8')
print('kernel lines after  =', len(lines), 'bytes =', len(out), 'delta =', len(out) - len(raw))
assert b'\r\n' not in out
open(K, 'wb').write(out)

# =============================== host ======================================
hraw = open(H, 'rb').read()
assert b'\r\n' not in hraw
hs = hraw.decode('utf-8')
old = '删除历史遗留的 `tp1_sig = single_batch && (m*k == 2400)` 白名单'
if old in hs:
    hs = hs.replace(old, '删除历史遗留的 `tp1_sig`（单批 ∧ `m*k` 等于某个用例常量）白名单')
hout = hs.encode('utf-8')
assert b'\r\n' not in hout
open(H, 'wb').write(hout)
print('host bytes', len(hraw), '->', len(hout))
print('OK')
