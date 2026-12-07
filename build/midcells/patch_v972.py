# -*- coding: utf-8 -*-
# v972-nbk8: c6 档 NB 512 -> 64*ceil(k/8)。逐字节替换，保持 LF。
import io, sys, hashlib

P = r'ops\radius\v972-nbk8\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()

OLD = (
"    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512\n"
"                                                           : (int64_t)GrdChunk<DD>::NB;\n"
)
NEW = (
"    //   [v972 · 本包唯一变量] c6 档块宽 512 -> 64*ceil(k/8)（k<64 ⇒ 恒落在 [64,512] 内）：\n"
"    //     块宽的作用量是 lanes(q) = ceil(F_q/NB)*NB（F_q = 该查询第 k 个命中所在的下标），\n"
"    //     判题密度 p≈10~20% ⇒ F_q ≈ k/p = 5k~10k，而 8k 正好是 p=12.5% 那档。\n"
"    //     v381 已实测同方向（2048 -> 512 让 c6 −20.9%），本包是它沿同一根轴的下一步。\n"
"    const int64_t NBK = ((((int64_t)a.k + 7) >> 3) << 6);\n"
"    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? ((NBK < 64) ? (int64_t)64 : NBK)\n"
"                                                           : (int64_t)GrdChunk<DD>::NB;\n"
)
assert s.count(OLD) == 1, 'anchor count %d' % s.count(OLD)
s2 = s.replace(OLD, NEW)

data = s2.encode('utf-8')
assert b'\r\n' not in data, 'CRLF!'
io.open(P, 'wb').write(data)
print('WROTE', P)
print('size', len(data), 'md5', hashlib.md5(data).hexdigest().upper())
print('NB uses', s2.count('NB'))
