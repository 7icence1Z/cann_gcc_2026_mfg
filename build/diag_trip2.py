# -*- coding: utf-8 -*-
# 判定实验：第二处 qidx 校验（Cast 之后那次重读）只跳过该行、不置 over。
#   若套件转绿 => 那次重读是伪警报（第一处已校验同值），可整段去掉；
#   若出现 424242 未写行 => selI 在这两次读之间真的被覆盖了，得继续查写者。
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
old = ('                const int32_t qidx = (int32_t)selI.GetValue((uint32_t)(b + q));\n'
       '                if (qidx < 0 || qidx >= (int32_t)m) { over = true; continue; }   // tripwire\n')
new = ('                const int32_t qidx = (int32_t)selI.GetValue((uint32_t)(b + q));\n'
       '                if (qidx < 0 || qidx >= (int32_t)m) { continue; }\n')
assert s.count(old) == 1, s.count(old)
s = s.replace(old, new, 1)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('tripwire2 relaxed, %d B' % len(s.encode()))
