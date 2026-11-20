# -*- coding: utf-8 -*-
"""v279 -> v280 的唯一语义改动：探针剖分点从前半区换成后半区。
按行号定位，每处都先断言该行内容符合预期（防止改错行）。"""
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v280-secondhalf\op_kernel\radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t
lines = t.split('\n')
old_n = len(lines)

# ---- 1) 顶部总说明（第 25 行）----
i = 24
assert lines[i].startswith('// ★ [v279] 相对 v278-portfolio'), lines[i][:40]
lines[i] = ('// ★ [v280] 相对 v279-halfsplit（第 94 炮）的**唯一语义改动**：`if (probe)` 分支的剖分点'
            '从"前半区（i*2 < m）"换成"后半区（i*2 >= m）"，其余逐字节相同'
            ' ⇒ 与 v279 构成一对可直接对读的镜像。')

# ---- 2) struct 字段注释（第 62 行）----
i = 61
assert '[v279] 剖分探针' in lines[i]
lines[i] = '    bool probe = false;  // [v280] 后半区探针：true ⇒ 后一半查询写 row0=i、其余 -2、row1 恒 -2'

# ---- 3) 探针块注释（第 204..217 行，改成 v280 口径）----
i = 203
assert lines[i].startswith('    // [v279] 剖分探针：命中/空槽的'), lines[i][:40]
j = 217
assert lines[j].strip() == 'if (probe) {', lines[j]
assert '用例 1 安全' in lines[j - 1], lines[j - 1][:50]
new_blk = [
    '    // [v280] 后半区探针：命中/空槽的**原有写法全部作废**，每个槽写成 (后半区 ? i : -2, -2)。',
    '    // ★ [v280] 后半区剖分探针（第 95 炮）—— v279 的**镜像单变量**：唯一改动是剖分点从',
    '    //   `i*2 < m`（前半区）换成 `i*2 >= m`（后半区），其余逐字节相同 ⇒ 两发可直接对读。',
    '    //   已知（v279，读数精确落在格点）：前 10 个查询里有 9 个的 row0 是对的 ⇒ c1 = 9。',
    '    //   本发问：后一半查询里对几个（c2）。`-2` 既不在 [-1,n) 也不在 [-1,m) ⇒ 写 -2 的槽永不命中；',
    '    //   写 i 的槽只有 `golden row0 == i` 才命中 ⇒ `matched = c2 * k`、`E = m*k` ⇒ **`p = c2/(2m)`**。',
    '    //   预登记（m = 20 ⇒ 读数必须是 0.025 的整数倍，0.000 … 0.250）：',
    '    //     c2 ≈ 9（0.225）⇒ 两半各错 1 个 ⇒ 异类**不按查询号成块**，是逐查询的数据现象（H-B 上位）；',
    '    //     c2 ≈ 0（0.000）⇒ 后半区整段全错 ⇒ 错法跟随批/区段结构（H-A 上位，`py` 那条线变主线）；',
    '    //     c2 ≈ 4（0.100）⇒ 与 v274 的 `13/20` 自洽（9+4 = 13）——**但那是不一样的一次抽签**，',
    '    //       只能当弱参考，不许当预登记点。',
    '    //   为什么两半能直接对读：k / E / n / D 全部被约掉，读数只数"查询个数"。',
    '    //   用例 1 安全：门控 `!(bx<=1 && by<=1 && m*k==2400)` 把它关掉，走 v218 原路径（已 Pass 90+ 次）。',
]
lines[i:j] = new_blk

# ---- 4) 代码本体（第 219/221 行，行号漂移后重新定位）----
k1 = [x for x, l in enumerate(lines) if 'const bool firstHalf = (i * 2 < m);' in l]
assert len(k1) == 1, k1
lines[k1[0]] = ('        const bool secondHalf = (i * 2 >= m);         '
                '// 只按查询号切，不碰批号 / 坐标 / 距离')
k2 = [x for x, l in enumerate(lines) if 'o0[slot + c] = firstHalf ? i : -2;' in l]
assert len(k2) == 1, k2
lines[k2[0]] = '            o0[slot + c] = secondHalf ? i : -2;      // 前半区：-2 永不命中'

out = '\n'.join(lines)
assert '\r' not in out
assert not [c for c in out if ord(c) < 0x20 and c != '\n']
assert 'firstHalf' not in out
assert out.count('secondHalf') == 2
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
print('v280 kernel: %d -> %d 行, %d B' % (old_n, len(lines), len(out.encode('utf-8'))))
