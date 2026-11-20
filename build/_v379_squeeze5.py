# -*- coding: utf-8 -*-
"""v379 第五轮瘦身：把本轮新增的注释压到必需信息量，给铺毒腾出字节预算。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = r'build/_v379_gen.py'
t = io.open(P, encoding='utf-8').read()

R = []
R.append((
    '// ===== [v379] 批打包两条宏 =====\n'
    '// ⚠️ 目的落点必须是**编译期常量偏移**（运行时 `for` 的 `s*512` 就是"真机从未跑过"的运行时\n'
    '//    目的偏移）⇒ 必须展开 16 个 case；写成宏则源码只占一份。`sel` = 字节偏移 4j。',
    '// ===== [v379] 批打包：目的偏移必须是编译期常量 ⇒ 16 个 case 展开成宏 =====\n'
    '// `sel` = 字节偏移 4j。⚠️ 假命中必须先毒掉（见打包块），否则 n<2048 时 ixs 尾段未填 ⇒ sel 取 0。'))

R.append((
    '// 冲刷：整批跑一遍链（Mul/Mul/Add，与基链五个 fp32 运算逐个相同 ⇒ 逐位相同），再按段写回。\n'
    '//   固定槽 ⇒ 段号 = lane>>7；pad lane 用地段 `ofs` 精确过滤（32 B 写粒度可能把尾部写脏）。',
    '// 冲刷：整批跑一遍链（与基链 fp32 运算逐个相同 ⇒ 逐位相同），再按段写回；段号 = lane>>7。'))

R.append((
    '                // 每对 预筛3条+GatherMask+3Gather+2Adds+3元数据 ≈ 145 cycle；每批 链3条+CompareScalar\n'
    '                // +GatherMask = 160 cycle（被 Q 除）。`nvu >= 1024` 是第一道门：尾块与 c1/c7 零代价直落基链。',
    '                // 每对 ≈145 cycle；每批 链3+CompareScalar+GatherMask = 160 cycle（被 Q 除）。\n'
    '                // `nvu >= 1024` 是第一道门：尾块与 c1/c7 零代价直落基链。'))

R.append((
    '                        // [v379] 批首给 px1 铺毒（判据是像素和 ⇒ 一个平面铺满即够）：\n'
    '                        //   ① 假命中归零 —— 否则 pad lane 的 d2=0 会被判命中，n<2048 时\n'
    '                        //      ixs[min(NB,n)..] 未填 ⇒ sel 取到 0 ⇒ 反复写第 0 个命中；\n'
    '                        //   ② 冲刷里的命中循环只跑真命中（基链每对铺两遍，这里 Q 对铺一遍）。',
    '                        // [v379] 批首铺毒（判据是像素和 ⇒ 一个平面够）：假命中归零，否则 pad lane 的\n'
    '                        //   d2=0 被判命中，n<2048 时 ixs[min(NB,n)..] 未填 ⇒ sel 取 0、反复写第 0 个命中。'))

for a, b in R:
    assert t.count(a) == 1, ('miss', a[:50])
    t = t.replace(a, b)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('patched %d' % len(R))
