# -*- coding: utf-8 -*-
# gathJ 容量 128 < PP=512：GatherMask 最多写 PP 个元素(真机按 32B 粒取整) => 溢出窜进 rowI。
#   改：gathJ 512 int32 @153600（rowI 149504..153600 之后，163328 之前是空闲段）。
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
old = '    LocalTensor<int32_t> gathJ{TPosition::VECCALC, 148992, 128};'
new = '    LocalTensor<int32_t> gathJ{TPosition::VECCALC, 153600, 512};'
assert s.count(old) == 1
s = s.replace(old, new)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('gathJ -> 153600 x512, %d B' % len(s.encode()))
