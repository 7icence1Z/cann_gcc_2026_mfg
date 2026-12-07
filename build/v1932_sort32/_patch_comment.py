# -*- coding: utf-8 -*-
"""v1932：把"一个字节没写过 GM"这句**假话**改成准确的失败语义描述。

为什么不改代码只改话：`return false` 之后的语义是安全的（原路对每个槽位都重写，已由
OFF 列 == golden、mat 112/112、frozen 72/72 实测），但本臂**在查询循环内**就可能回退
（容量闸 G13 / 窗口闸 G15 / §9b 自检），此时**前面若干查询的输出行已经落过 GM** ⇒
"一个字节没写过"与实现矛盾，留着会让后续读者据此推出错误的"可以先写 GM"结论。
"""
import io

p = 'build/v1932_sort32/arm1932.inc'
t = io.open(p, encoding='utf-8', newline='').read()

OLD = ('//   失败语义：任何闸门 / 容量 / 自检不过 ⇒ return false 且**一个字节都没写过 GM**\n'
       '//            ⇒ 原路回落（cells 臂 / 网格臂 / 标量链），语义与基线逐字节相同。')
NEW = ('//   失败语义（**两段，别混**）：\n'
       '//     ① 查前闸（臂入口到查询循环之前：几何/容量/§9b 自检）不过 ⇒ return false，GM 一个字节没写过；\n'
       '//     ② 查中闸（逐查询循环内的 G13 行/格容量、G15 窗口车道、§9b 失配）不过 ⇒ return false，\n'
       '//        但**前面若干查询的输出行已经落过 GM**。安全性不靠"没写"，靠"原路逐槽位重写"：\n'
       '//        回落链（cells 臂 / 网格臂 / 标量链）对每个槽位都写满 k 个值，先写的旧内容必被覆盖。\n'
       '//        ⇒ 实测：OFF 列 == golden 逐字节、mat 112/112、frozen 72/72。')
if t.count(OLD) != 1:
    raise SystemExit('anchor count %d' % t.count(OLD))
t = t.replace(OLD, NEW)

OLD2 = '    //   fail-closed：闸门/容量/自检任一不过 ⇒ return false 且一个字节没写过 GM ⇒ 原路继续。'
NEW2 = ('    //   fail-closed：查前闸不过 ⇒ return false（GM 未写）；查中闸不过 ⇒ return false（已写的行\n'
        '    //   由原路逐槽位重写覆盖）⇒ 两种情形都原路继续，语义与基线逐字节相同。')
if t.count(OLD2) == 1:
    t = t.replace(OLD2, NEW2)   # 派发注释在 splice_v1932.py 的 CALL 模板里，另行修改

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('fail-semantics comment corrected')
