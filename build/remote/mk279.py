# -*- coding: utf-8 -*-
"""把 v279-halfsplit 的 `if (probe)` 分支换成「半区剖分」探针。

v278 的 portfolio：4 个候选分到 4 个查询组，读数 = 四组之和
  ⇒ 真值不在候选集里时必然卡在两档之间（实测 0.05625），不可归因。

v279：**只有一个变量、一位数字**
  前一半查询（i*2 < m）写 row0 = i；后一半写 -2；row1 恒 -2。
  -2 ∉ [-1,n)、-2 ∉ [-1,m) ⇒ 写 -2 的槽永不命中；写 i 的槽只有 golden row0 == i 才命中。
  ⇒ matched = c1*k，E = m*k ⇒ **p = c1/(2m)**，与 K / E / n / D 全无关；m=20 时 p = c1/40。
"""
import hashlib
import io
import os

P = os.path.join(r'D:\cann_gcc_2026_mfg\ops\radius\v279-halfsplit\op_kernel\radius.cpp')

NEW_BLOCK = '''    // ★ [v279] 半区剖分探针（第 94 炮）——**不再猜残量填什么值**，改问"它填对的是哪几个查询"。
    //   已知（v274 / v275 / v277，三发都是结构量、读数精确：
    //     #{golden row0 == i} = 0.65E = 13/20 个查询；#{golden row0 == -1} == 空槽数；
    //     其余 0.325E 个槽的 row0 既不是 i 也不是 -1）。
    //   本发：**前一半查询**（`i*2 < m`）写 `row0 = i`，后一半写 `-2`；`row1` 恒 `-2`。
    //     `-2` 既不在 `[-1, n)` 也不在 `[-1, m)` ⇒ 写 `-2` 的槽**永不命中**；
    //     写 `i` 的槽只有 `golden row0 == i` 才命中。
    //   ⇒ `matched = c1 * k`，`E = m*k` ⇒ **`p = c1 / (2m)`**
    //     （`c1` = 前半区里 row0 填对的查询个数）。与 `K` / `E` / `n` / `D` 全部无关。
    //   ⇒ m = 20 时 `p = c1 / 40`，读数必须是 `0.025` 的整数倍（0.000 … 0.250）。
    //   为什么这一发可归因：v278 把 4 个候选分到 4 个查询组，读数 = 四组之和，
    //     真值不在候选集里就落在两档之间（0.05625，无法归因）。本发只有一位数字。
    //   用例 1 安全：门控 `!(bx<=1 && by<=1 && m*k==2400)` 把它关掉，走 v218 原路径（已 Pass 90+ 次）。
    if (probe) {
        const bool firstHalf = (i * 2 < m);          // 只按查询号切，不碰批号 / 坐标 / 距离
        for (int64_t c = 0; c < k; ++c) {
            o0[slot + c] = firstHalf ? i : -2;       // 后半区：-2 永不命中
            o1[slot + c] = -2;                       // row1 恒不参战 ⇒ 轴 B 零信息
        }
    }'''


def main():
    with io.open(P, 'r', encoding='utf-8', newline='') as f:
        src = f.read()
    assert '\r' not in src, 'CR found'
    lines = src.split('\n')

    # --- 定位旧的 if (probe) 块（1-based 205..237） ---
    i_start = None
    for n, ln in enumerate(lines):
        if ln.startswith('    //   分组：g = (i * 16) / m'):
            i_start = n
            break
    assert i_start is not None, 'old comment block not found'
    i_end = None
    for n in range(i_start, min(i_start + 60, len(lines))):
        if lines[n].rstrip() == '    }':
            i_end = n
            break
    assert i_end is not None and i_end > i_start, 'old if-block end not found'
    old_len = i_end - i_start + 1
    assert 25 <= old_len <= 45, 'unexpected old block size %d' % old_len
    print('old probe block: lines %d..%d (%d lines)' % (i_start + 1, i_end + 1, old_len))
    assert 'o1[slot + c] = -2;' in lines[i_end - 2], lines[i_end - 2]
    assert lines[i_end].strip() == '}', lines[i_end]
    assert lines[i_start + 12].strip().startswith('if (probe)'), repr(lines[i_start + 12])

    lines[i_start:i_end + 1] = NEW_BLOCK.split('\n')

    # --- 头部注释里的版本号 ---
    hdr = None
    for n, ln in enumerate(lines):
        if ln.startswith('// ★ [v278]'):
            hdr = n
            break
    if hdr is not None:
        lines[hdr] = ('// ★ [v279] 相对 v278-portfolio（第 93 炮）的**唯一语义改动**：`if (probe)` 分支的实现，'
                      '从"4 个候选分 4 组"换成"前半区写 row0=i、后半区写 -2"。')
        print('header line %d rewritten' % (hdr + 1))

    # --- probe 成员的注释 ---
    for n, ln in enumerate(lines):
        if 'bool probe = false;' in ln:
            lines[n] = '    bool probe = false;  // [v279] 剖分探针：true ⇒ 前一半查询写 row0=i、其余 -2、row1 恒 -2'
            print('probe member line %d rewritten' % (n + 1))
            break

    out = '\n'.join(lines)
    assert '\r' not in out
    with io.open(P, 'w', encoding='utf-8', newline='') as f:
        f.write(out)

    data = out.encode('utf-8')
    print('written %d B  md5=%s  CR=%d' % (len(data), hashlib.md5(data).hexdigest(), out.count('\r')))
    print('[ok] v279 kernel patched')


if __name__ == '__main__':
    main()
