# -*- coding: utf-8 -*-
"""v1932 修 bug：分块窗口的 4j 常量为 `4·sr + (lo−wr)`，应为 `4·(sr + lo − wr)`。

为什么只有多块路径炸：第一块 base=0 ⇒ lo=wr ⇒ (lo−wr)=0，两种写法同值 ⇒ 单块用例全绿；
  一旦 ltot>128（第二块起 base>0，而 lo 是**全局**车窗下标），元素号就偏了 3·(lo−wr)
  ⇒ Gather 读到错点 ⇒ 稠密档 / n=4096 / n=8192 的 gold 全塌（本轮 `--phase mat` 实测 fail=27）。
"""
import io

p = 'build/v1932_sort32/arm1932.inc'
t = io.open(p, encoding='utf-8', newline='').read()

PAIRS = [
    ('            //   off1i[lo-base+i] = (i + lo - wr) + 4·sr   ⇒ Adds 的常量 = 4·sr + (lo - wr)',
     '            //   off1i[lo-base+i] = 4·(sr + (lo - wr) + i)  ⇒ Adds 的常量 = 4·(sr + (lo - wr))\n'
     '            //   ⚠️ 曾写成 `4·sr + (lo - wr)`：只有 base=0（lo==wr）时两者同值 ⇒ 单块用例全绿、\n'
     '            //      多块用例整批 gold 塌（元素号偏 3·(lo−wr)）。'),
    ('                Adds(off1i[lo - base], rmp4, (int32_t)(4 * sr + (lo - wr)), (uint32_t)(hi - lo));',
     '                Adds(off1i[lo - base], rmp4, (int32_t)(4 * (sr + (lo - wr))), (uint32_t)(hi - lo));'),
]

for a, b in PAIRS:
    if t.count(a) != 1:
        raise SystemExit('anchor (%d): %r' % (t.count(a), a[:80]))
    t = t.replace(a, b)

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched chunk offset constant')
