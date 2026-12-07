# -*- coding: utf-8 -*-
# rowI 原来在 144896 = u.hits 的首地址 => Cast(u.hits, rowI) 自踩自，-1 预填全丢，空槽变 (0,0)。
# 挪到 [149504, 163328) 这段空闲 UB（hits 到 148992 结束，gathJ 占 148992..149504）。
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
old = '    LocalTensor<int32_t> rowI {TPosition::VECCALC, 144896, 1024};'
new = '    LocalTensor<int32_t> rowI {TPosition::VECCALC, 149504, 1024};'
assert s.count(old) == 1
s = s.replace(old, new)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('rowI -> 149504, %d B' % len(s.encode()))
