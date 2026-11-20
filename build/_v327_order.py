# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\ops\radius\v327-vecgate3\op_kernel\radius.cpp'
t = io.open(P, 'rb').read().decode('utf-8')
assert '\r' not in t
old = (
 "            // [v327] 尾块**先**处理（v133 形态）：最后一个满块的残留不会影响尾块判定\n"
 "            const int64_t base = (hasTail && it == 0) ? fullEnd\n"
 "                                                      : (it - (hasTail ? 1 : 0)) * VEC_CH;\n"
)
new = (
 "            // [v327-fix] 块序**必须升序**（尾块最后）：本包是\"边搬边扫\"，若把尾块提到最前，\n"
 "            //   命中列表的写入次序就变成 [fullEnd,n) ++ [0,fullEnd)，而 `!seg` 的语义是 [0,n)\n"
 "            //   **一次升序**（v325 已证）⇒ 会按 j 降序装槽 ⇒ 逐字节不等 ⇒ 用例 1/4/6 必 WA。\n"
 "            //   尾块\"残留通道\"的风险改用每块 `Duplicate(VEC_FAR)` 兜住（见下），与次序无关。\n"
 "            const int64_t base = it * VEC_CH;\n"
)
n = t.count(old)
print('命中', n)
assert n == 1
t = t.replace(old, new)
io.open(P, 'wb').write(t.encode('utf-8'))
print('字节', len(t.encode('utf-8')))
print('base 行:', [i for i, l in enumerate(t.split('\n'), 1) if 'const int64_t base = it * VEC_CH;' in l])
