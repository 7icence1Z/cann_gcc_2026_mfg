# -*- coding: utf-8 -*-
"""v379 收紧：源码字节必须 <= +8 KB（lead 的硬门）。
   ① 固定槽 ⇒ 段号可整除直接算出，命中侧不必要单调指针（删循环）
   ② 注释瘦身（设计理由搬 NOTES.md，源码只留"会咬人"的那几句）
"""
import io
import sys
sys.stdout.reconfigure(encoding='utf-8')

P = r'ops\radius\v379-c3pack\op_kernel\radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()


def sub1(old, new, tag):
    global t
    n = t.count(old)
    assert n == 1, '%s: 锚点 %d 次' % (tag, n)
    d = len(new) - len(old)
    t = t.replace(old, new)
    print('OK  %-22s %+7d B' % (tag, d))


# ---- 1) 段号改为整除（固定槽的直接推论），删掉单调指针
OLD = """        uint32_t fsg = 0u;                                                        \\
        for (int64_t fr = 0; fr < fnh; ++fr) {                                    \\
            const int64_t fi2 = (int64_t)((uint32_t)sel.GetValue((uint32_t)fr) >> 2); \\
            while (((fsg + 1u) < pnseg) && (fi2 >= (int64_t)((fsg + 1u) * 128u))) { ++fsg; } \\
"""
NEW = """        for (int64_t fr = 0; fr < fnh; ++fr) {                                    \\
            const int64_t fi2 = (int64_t)((uint32_t)sel.GetValue((uint32_t)fr) >> 2); \\
            const uint32_t fsg = (uint32_t)(fi2 >> 7);   /* 槽宽 128 ⇒ 段号 = lane/128，无歧义 */ \\
"""
sub1(OLD, NEW, '1 段号整除')

# ---- 2) UB 槽位注释瘦身
OLD = """    // ===== [v379 · 本炮唯一变量] 批打包的 5 块平板 + 段元数据 =====
    //   **只在 DD == 2 实体化**（DD == 3 各占 1 个元素 ⇒ D=3 的 ubEnd 与 v373 逐字节相同，
    //   不给 c1/c5/c7 加任何布局税 —— AGENTS §5 第 5 条）。
    //   px0/px1：打包后的 x 平面（pad lane 每批冲刷后毒化成 GRID_FAR）
    //   py0/py1：打包后的 **(-y)** 平面（存负号 ⇒ 冲刷时用 Add 就能做 (x-y)，
    //            与基链的 `Adds(d2, c0, -yy0)` 是同一次 fp32 加法、逐位相同；本仓从无 `Sub` 形态）
    //   pj    ：每 lane 的块内下标（= j*(DD*4)，与 `ix` 同标度 ⇒ 除回去即 j）
    //   mta   ：每段 {q, nbase, cnt}，stride 4（16 段 x 4 x 4 B = 256 B）"""
NEW = """    // [v379] 批打包平板。**只在 DD == 2 实体化** ⇒ D=3 的 ubEnd 与 v373 逐字节相同（无布局税）。
    //   py 存的是 **-y**：冲刷时 `Add(px, py)` 与基链 `Adds(d2, c0, -yy0)` 是同一次 fp32 加法，
    //   逐位相同（本仓从无 `Sub` 形态，也没有 `GetWithOffset`）。pj = j*(DD*4)（与 `ix` 同标度）。"""
sub1(OLD, NEW, '2 UB 注释')

# ---- 3) 宏前导注释瘦身
OLD = """// ===== [v379 · 本炮唯一变量] 批打包的两条宏 =====
// 为什么要宏而不是循环：`Gather`/`Duplicate` 的**目的**落点必须是对编译期常量偏移
//   （`LocalTensor<T>(TPosition::VECCALC, oPX0 + S*512u, 128u)` —— 与本函数开头那些声明同形）；
//   运行时 `for (s...)` 的 `s*512` 恰恰就是那个"真机从未跑过"的运行时目的偏移，故必须展开成 16 个 case。
//   写成宏则**源码只占一份**（编译时间悬崖看源码字节）。
//
// 每条 Gather 的偏移张量 = `sel`（字节偏移 4j，指向 fp32 的 c0/c1 平面）⇒ 与
// `Gather(c0, raw, ix, 0u, nvu)` 是**同一个形态**，只是 src 换成已实体化的平面、标度换成 4。
"""
NEW = """// ===== [v379 · 本炮唯一变量] 批打包的两条宏 =====
// ⚠️ 目的落点必须是**编译期常量偏移**（与本函数开头那些 `LocalTensor<T>(pos, oXXX, len)` 同形）：
//    运行时 `for (s...)` 的 `s*512` 正是那个"真机从未跑过"的运行时目的偏移 ⇒ 必须展开成 16 个 case。
//    写成宏则源码只占一份（编译时间悬崖看源码字节）。偏移张量 `sel` 是字节偏移 4j，
//    与 `Gather(c0, raw, ix, 0u, nvu)` 同形态，只是 src 换成已实体化的平面、标度 4。
"""
sub1(OLD, NEW, '3 宏前导')

# ---- 4) 冲刷宏前导瘦身
OLD = """// 冲刷：把 pnseg 段拼好的缓冲区**跑一遍链**，再按段把命中写回。
//   链与基链五步逐字同序（Add->Mul->Add->Mul->Add），py 里存 -y ⇒ `Add(px, py)` 与
//   `Adds(d, c0, -yy)` 是同一次 fp32 加法 ⇒ 逐位相同（超集性另行成立，见 pack.md §4.3）。
//   毒化放在**冲刷之后**（给下一批用）：pad lane 的 px = GRID_FAR、py 是有限值
//   ⇒ (FAR-y)^2 溢出成 inf ⇒ 永不命中（与 L1133-1137 官方同形态的挡法一致）。
"""
NEW = """// 冲刷：把 pnseg 段拼好的缓冲区跑一遍链，再按段写回命中。链与基链五步同序 ⇒ 逐位相同。
//   毒化放在冲刷**之后**（留给下一批）：pad lane 的 px=GRID_FAR、py 有限 ⇒ (FAR-y)^2 = inf ⇒ 不命中。
"""
sub1(OLD, NEW, '4 冲刷前导')

# ---- 5) 打包块注释瘦身
OLD = """                // ===== [v379 · 本炮唯一变量] D=2：x0 预筛 -> 候选拼进批 =====
                // 为什么这样绕开 L4：链的 repeat 数不变（还是 32 = 满宽、issue-bound），
                //   但这一次它覆盖 **Q 个对** ⇒ 每对只摊到 链/Q（推导见 pack.md §4.6）。
                // 每对只付：预筛 3 条(96) + GatherMask(32) + 3 Gather + 2 Duplicate + 3 元数据 ≈ 142 cycle。
                // `nvu >= 1024` 是第一道门：小块（尾块、以及 c1/c7 那种 n<2048 的形状）**零代价**直落基链。
"""
NEW = """                // ===== [v379] D=2：x0 预筛 -> 候选拼进批（"变宽"而不是"缩短"，见 pack.md §4）=====
                // 链仍是 32 repeat（满宽、issue-bound），但一次覆盖 Q 个对 ⇒ 每对只摊 链/Q。
                // `nvu >= 1024` 是第一道门：小块（尾块 / c1·c7 那种 n<2048）零代价直落基链。
"""
sub1(OLD, NEW, '5 打包块注释')

# ---- 6) 槽位处的两行注释瘦身
OLD = """                        // 槽宽 128（= 512 B，32 B 写粒度的整数倍）：c_q 的期望 51、sd 7 ⇒ 8 倍余量
"""
NEW = """                        // 槽宽 128 = 512 B（32 B 写粒度整数倍）；c_q 期望 51/sd 7 ⇒ 8 倍余量
"""
sub1(OLD, NEW, '6 槽宽注释')

OLD = """                        continue;   // 命中写回延到冲刷（段序 = 块升序 + 查询升序 ⇒ 仍是全局 j 升序）"""
NEW = """                        continue;   // 写回延到冲刷；段序 = 块升序+查询升序 ⇒ 仍是全局 j 升序"""
sub1(OLD, NEW, '7 continue 注释')

OLD = """                    // cw > 槽宽（r 极大的退化：每对的候选装不进一个槽）：
                    //   先冲掉挂起的批，**保证写序**，然后这一对走下面的基链。
"""
NEW = """                    // cw > 槽宽（r 极大的退化）：先冲掉挂起的批**保证写序**，再走下面的基链。
"""
sub1(OLD, NEW, '8 cw>W 注释')

t = t.replace('\r\n', '\n')
assert '\r' not in t
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
b = t.encode('utf-8')
base = 98056
print('\nbytes = %d  lines = %d  vs v373 %+d B' % (len(b), t.count('\n'), len(b) - base))
