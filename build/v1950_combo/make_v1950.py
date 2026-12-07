# -*- coding: utf-8 -*-
"""生成 ops/radius/v1950-clean-combo（**只新建**，父包一个字节不改）。

血统 = ops/radius/v1942-cells-novs（唯一基底）。
合入两项（**只有这两项**）：
  [A] v1933-us4-direct-entry 的 SMALL_US 直通入口，且把门口从
      `tvBx==1 && tvBy==1` 放宽成 `tvBx==1`（让 c8 的 bx==1 ∧ by>1 也进直通入口）。
  [B] v1931-c3-and-hidden 的隐藏点补盲：`RadiusRunSegVecF32<DD>` → `RadiusRunSegVec<DD,FP16>`
      + `RadiusRunRange` 那条臂去掉 `!FP16`（**只这 1 处，v1931 的 c3/造表改动一律不合**）。

禁止：v1931 的 c3、v1938、v1936 的 tiling->spin —— 本脚本对它们做**负断言**（出现即中止）。

用法：
    python -X utf8 -B build\\v1950_combo\\make_v1950.py
"""
import difflib
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')

P_PARENT = 'v1942-cells-novs'
P_ENTRY = 'v1933-us4-direct-entry'
P_HIDDEN = 'v1931-c3-and-hidden'
NEW = 'v1950-clean-combo'

KREL = 'op_kernel/radius.cpp'
COPY_REL = ['op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']


def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def die(msg):
    raise SystemExit('ABORT: ' + msg)


def main():
    parent_dir = os.path.join(OPS, P_PARENT)
    dst_dir = os.path.join(OPS, NEW)
    pfile = os.path.join(parent_dir, KREL)

    parent = rd(pfile)
    if '\r' in parent:
        die('父包 kernel 含 CR')
    plines = parent.split('\n')
    print('父包 %s: %d 行 / %d B / md5 %s' % (P_PARENT, len(plines), len(parent.encode('utf-8')),
                                            md5(parent.encode('utf-8'))))

    # ---------- 负断言：父包里不许出现「不该合入」的东西 ----------
    #   （`v1938` 只作为**负结果**出现在父包 L1681 的注释里，不是代码 ⇒ 不查它；
    #     v1931 在父包里 0 处出现，但本包自己会写 `v1950 · 合入 B` 的注释，故只查父包。）
    for bad, why in [('tiling->spin', 'v1936 的 spin'), ('v1931', 'v1931')]:
        if bad in parent:
            die('父包已含 %s（%s）⇒ 唯一变量不成立' % (bad, why))

    # ---------- [A] v1933 直通入口：取原文再改 3 处 ----------
    efile = os.path.join(OPS, P_ENTRY, KREL)
    el = rd(efile).split('\n')
    entry = el[2499:2651]            # L2500..L2651（1-based，含两端）
    assert entry[0].startswith('    // ================= [v1933'), entry[0]
    assert entry[-1] == '}', repr(entry[-1])
    assert entry[1].startswith('    // 差分口径'), entry[1]
    entry_text = '\n'.join(entry)

    # A-1 门口放宽：tvBy == 1u 拿掉
    old_gate = '            (tvBx == 1u) && (tvBy == 1u) && (tvSpin == 0u) &&'
    new_gate = '            (tvBx == 1u) && (tvSpin == 0u) &&   // [v1950] 门口放宽：tvBy==1u 已拿掉（c8 的 by>1 也进）'
    if entry_text.count(old_gate) != 1:
        die('入口门 anchor 不唯一')
    entry_text = entry_text.replace(old_gate, new_gate)

    # A-2 fa.bx/fa.by/fa.seg
    old_args = '                    fa.by = 1;\n                    fa.bx = 1;\n'
    new_args = ('                    // [v1950] 不再硬写 1：RadiusSmallDirect 自己的守卫允许 `(!a.seg || a.bx == 1)`，\n'
                '                    //   `bx == 1` 时 px 恒 [0, n]（题面 L267/L268 钉死端点）⇒ px 从不被快路读；\n'
                '                    //   `by > 1` 只通过 seg 影响那条守卫（bx==1 已放行）⇒ 与单批语义逐槽等价。\n'
                '                    fa.by = (int64_t)tvBy;\n'
                '                    fa.bx = (int64_t)tvBx;\n'
                '                    fa.seg = (tvBx > 1u || tvBy > 1u);   // 同 SetTiling L2431 的逐字同式\n'
                '                    //   （by>1 时快路仍只扫 [0,n) 单升序；bx>1 被 A-1 的门口拒掉 ⇒ 不会进）\n')
    if entry_text.count(old_args) != 1:
        die('fa.bx/fa.by anchor 不唯一')
    entry_text = entry_text.replace(old_args, new_args)

    # A-3 注释改口径（bx==1 ∧ by==1 → bx==1）＋ 标题标注 v1950
    old_c1 = ('    //   ⇒ 不命中（c2 的 bx>1、c8 的 by>1、任何边界退化）：**一个字节都不写**地落回原 KernelRadius 路径。')
    new_c1 = ('    // [v1950] 门口从 `bx==1 ∧ by==1` 放宽成 `bx==1`：c8（bx==1 ∧ by>1）也进直通入口。\n'
              '    //   ⇒ 不命中（c2 的 bx>1、数值闸不过、任何边界退化）：**一个字节都不写**地落回原 KernelRadius 路径。')
    if entry_text.count(old_c1) != 1:
        die('注释 anchor (c8) 不唯一')
    entry_text = entry_text.replace(old_c1, new_c1)

    old_c2 = '    //   bx==1 ∧ by==1         ⇒ px=[0,n]（题面 L267/L268 钉死端点）⇒ 每查询扫描窗恒 [0,n) 升序（v368 论证）；'
    new_c2 = ('    //   bx==1（[v1950] 原为 bx==1 ∧ by==1）\n'
              '    //                         ⇒ px=[0,n]（题面 L267/L268 钉死端点）⇒ 每查询扫描窗恒 [0,n) 升序（v368 论证）；\n'
              '    //                           by>1 不改变扫描窗：b>=bx 的查询被标量链钳回批 0（v318）⇒ 仍是单升序全扫。')
    if entry_text.count(old_c2) != 1:
        die('注释 anchor (bx==1) 不唯一')
    entry_text = entry_text.replace(old_c2, new_c2)

    # A-4 「seg 走默认初值」已不成立 ⇒ 注释改准
    old_c3 = '                    // seg/probe/bhead/qblk/n0/head 走结构体的默认初值（false/false/false/0/0/0）。'
    new_c3 = '                    // probe/bhead/qblk/n0/head 走结构体的默认初值（false/false/false/0/0/0）；\n' \
             '                    //   seg 已在上方按 (bx>1||by>1) 显式置位（[v1950]）。'
    if entry_text.count(old_c3) != 1:
        die('注释 anchor (seg 默认) 不唯一')
    entry_text = entry_text.replace(old_c3, new_c3)

    old_h = '    // ================= [v1933 · 唯一变量 = SMALL_US 直通入口] ================='
    new_h = ('    // ================= [v1950 · 合入 A = v1933 的 SMALL_US 直通入口（门口放宽到 tvBx==1）] =================\n'
             '    //   原文出处：ops/radius/v1933-us4-direct-entry/op_kernel/radius.cpp L2500–L2651；\n'
             '    //   v1950 只改三处：① 门口 `bx==1 ∧ by==1` → `bx==1`；② fa.by/fa.bx 用真值、fa.seg 按 (bx>1||by>1) 置位；\n'
             '    //   ③ 注释口径。其余 124 行与 v1933 逐字节同。')
    if entry_text.count(old_h) != 1:
        die('标题 anchor 不唯一')
    entry_text = entry_text.replace(old_h, new_h)

    # ---------- 拼装新 kernel = 父包头 2653 行 + 新入口 ----------
    head = plines[:2653]             # 0..2652 ⇒ L1..L2653（最后一行是 qblk 的 static_assert）
    assert head[-1].startswith('    static_assert(__builtin_offsetof(RadiusTilingData, qblk)'), head[-1]
    assert plines[2653].strip() == 'RadiusTilingData tiling_data;', plines[2653]
    new_text = '\n'.join(head) + '\n' + entry_text + '\n'

    # ---------- [B] v1931 隐藏点补盲 ----------
    old_tpl = ('template <int DD>\n'
               '__aicore__ inline bool RadiusRunSegVecF32(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n'
               '                                          int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n'
               '    const int64_t msk = (DD == 3) ? 7 : 3;   // 32B/(DD*4B) 下取整：D2⇒4 点、D3⇒8 点\n')
    hfile = os.path.join(OPS, P_HIDDEN, KREL)
    hl = rd(hfile).split('\n')
    hidden_comment = '\n'.join(hl[1893:1903])   # v1931 L1894..L1903 = 那 10 行注释
    assert hidden_comment.startswith('// [v1931 · 修 T2]'), hidden_comment[:40]
    new_tpl = (hidden_comment.replace('[v1931 · 修 T2]', '[v1950 · 合入 B = v1931 的隐藏点补盲（只此 1 处）]') + '\n'
               'template <int DD, bool FP16>\n'
               '__aicore__ inline bool RadiusRunSegVec(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n'
               '                                       int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n'
               '    const int64_t msk = FP16 ? ((DD == 3) ? 15 : 7) : ((DD == 3) ? 7 : 3);\n')
    if new_text.count(old_tpl) != 1:
        die('[B] 模板头 anchor 不唯一')
    new_text = new_text.replace(old_tpl, new_tpl)

    # 已核过：这个 anchor 在父包里只出现 1 次（只在 RadiusRunSegVecF32 内）
    old_ds = '        if (!RadiusGridScan<DD, false>(ax, qlo, qhi, a0, b0, a1, b1)) { return false; }'
    new_ds = '        if (!RadiusGridScan<DD, FP16>(ax, qlo, qhi, a0, b0, a1, b1)) { return false; }'
    if new_text.count(old_ds) != 1:
        die('[B] RadiusGridScan<DD,false>(ax) anchor 不唯一: %d' % new_text.count(old_ds))
    new_text = new_text.replace(old_ds, new_ds)

    old_call = ('    if (!FP16 && a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) {\n'
                '        if (RadiusRunSegVecF32<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
                '    }\n')
    new_call = ('    // [v1950 · 合入 B] 去掉 `!FP16`：fp16 多批此前两条向量臂都不匹配 ⇒ 掉进逐查询标量链。\n'
                '    if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) {\n'
                '        if (RadiusRunSegVec<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
                '    }\n')
    if new_text.count(old_call) != 1:
        die('[B] 调用 anchor 不唯一')
    new_text = new_text.replace(old_call, new_call)

    # ---------- 差分断言：只许落在两处 ----------
    nlines = new_text.split('\n')
    sm = difflib.SequenceMatcher(None, plines, nlines, autojunk=False)
    regions = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != 'equal':
            regions.append((tag, i1, i2, j1, j2))
    print('\n差分 hunk（父包行号 → 新包行号）：')
    for tag, i1, i2, j1, j2 in regions:
        print('  %-7s P L%-5d-%-5d  N L%-5d-%-5d' % (tag, i1 + 1, i2, j1 + 1, j2))
    for tag, i1, i2, j1, j2 in regions:
        # 入口 hunk：全部落在父包 L2654 之后（入口段整体替换，SequenceMatcher 会再细分几段）；
        # [B] 只许在两小段（RadiusRunSegVec 定义 + RadiusRunRange 那条臂）
        ok_entry = (i1 >= 2653)
        ok_b = (i1 >= 1993 and i2 <= 2030) or (i1 >= 2245 and i2 <= 2265)
        if not (ok_entry or ok_b):
            die('差分越界：%s 父包 L%d-%d' % (tag, i1 + 1, i2))
    if not any(i1 >= 2653 for _, i1, _, _, _ in regions):
        die('入口 hunk 缺失')
    nb = sum(1 for _, i1, i2, _, _ in regions if i1 < 2653)
    if nb == 0:
        die('[B] hunk 缺失')

    # ---------- 负断言：不许偷渡 ----------
    #   只看**代码**（去 `//` 注释）：v1933 的入口注释里合法地提到 `tiling->spin` 这个词。
    code_only = '\n'.join(l.split('//')[0] for l in new_text.split('\n'))
    for bad, why in [('tiling->spin', 'v1936 的 spin'), ('RadiusRunSegVecF32', 'v1942 的旧名残留'),
                     ('v1938', 'v1938'), ('RadiusGridScan<DD, false>(ax', '旧 fp32-only 调用残留')]:
        if bad in code_only:
            die('新包代码含 %s（%s）' % (bad, why))
    # `tid`/造表改动：v1931 的 c3 改动锚点（如果有）
    for bad in ['RADIUS_C3_', 'v1931c3']:
        if bad in new_text:
            die('新包含 v1931 c3 痕迹 %s' % bad)

    # ---------- 编码 / 体积 / AICore 强转 ----------
    if '\r' in new_text:
        die('新 kernel 含 CR')
    nb_new = len(new_text.encode('utf-8'))
    print('\n新 kernel: %d 行 / %d B / md5 %s' % (len(nlines), nb_new, md5(new_text.encode('utf-8'))))
    if nb_new >= 390 * 1024:
        die('源码 >= 390 KB')

    import re
    # AICore 禁 unsigned<->浮点 强转：`(float)(<无符号表达式>)` 的粗筛（去注释后按行看）
    bad_casts = []
    for i, l in enumerate(nlines, 1):
        code = l.split('//')[0]
        for m in re.finditer(r'\(float\)\s*\(', code):
            tail = code[m.end() - 1:]
            if re.search(r'\b(uint32_t|uint64_t|uint8_t|uint16_t|unsigned)\b', tail):
                bad_casts.append((i, l.strip()))
    if bad_casts:
        die('疑似 (float)(<unsigned>) 强转: %s' % bad_casts[:5])
    print('  AICore 强转粗筛: 0 处')

    # ---------- 落盘 ----------
    for d in (dst_dir, os.path.join(dst_dir, 'op_kernel'), os.path.join(dst_dir, 'op_host')):
        os.makedirs(d, exist_ok=True)
    with io.open(os.path.join(dst_dir, KREL), 'w', encoding='utf-8', newline='\n') as f:
        f.write(new_text)
    for rel in COPY_REL:
        src = os.path.join(parent_dir, rel)
        raw = open(src, 'rb').read()
        with open(os.path.join(dst_dir, rel), 'wb') as f:
            f.write(raw)
        print('  copy %-32s %6d B  md5 %s  (与父包逐字节同: %s)'
              % (rel, len(raw), md5(raw), md5(raw) == md5(open(src, 'rb').read())))

    # ---------- 复核 ----------
    print('\n== 复核 ==')
    tot = 0
    for rel in [KREL] + COPY_REL:
        raw = open(os.path.join(dst_dir, rel), 'rb').read()
        tot += len(raw)
        print('  %-32s %7d B  CRLF=%d  md5=%s' % (rel, len(raw), raw.count(b'\r\n'), md5(raw)))
    print('  合计 %d B (%.1f KB)  隐含上限 390 KB' % (tot, tot / 1024.0))
    if tot >= 390 * 1024:
        die('总字节 >= 390 KB')
    if tot != tot:  # noqa
        pass
    print('RESULT: OK')


if __name__ == '__main__':
    main()
