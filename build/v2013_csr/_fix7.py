# -*- coding: utf-8 -*-
import io

P = 'build/v2013_csr/test_csr40.py'
s = io.open(P, encoding='utf-8', newline='').read()

old = """# name                        n      m     d  k   r     f16 ign same  csr_hit
CASES = [
    ('c4like-sparse-d2',      4096,  1024,  2, 64, 0.06, 0,  0,  0, 1),
    ('c5like-sparse-d3-f16',  4096,  1024,  3, 64, 0.20, 1,  1,  1, 1),
    ('dense-d2-hgtk-ign',     4096,  1024,  2, 64, 0.40, 0,  1,  1, 1),
    ('dense-d3-f16-hgtk',     4096,  1024,  3, 64, 0.50, 1,  0,  0, 1),
    ('sparse-d3-fp32-ign',    6144,  1536,  3, 64, 0.20, 0,  1,  0, 1),
    ('degenerate-bigr',       4096,  1024,  2, 64, 8.00, 0,  0,  0, 0),
]"""
new = """# name                        n      m     d  k   r     f16 ign same  csr_hit
#   csr_hit=1 ⇒ 40 核必须全部进 CSR（ok=40）；hit=0 ⇒ 40 核必须**一致回退**（ok=0，仍要逐字节等于标量链）
CASES = [
    ('c4like-sparse-d2',     4096,  1024,  2, 64, 0.06, 0,  0,  0, 1),   # 判题 c4 密度档（h≈9 < k）
    ('c4like-sparse-d2-ign', 4096,  1024,  2, 64, 0.10, 0,  1,  1, 1),   # ignore_same_index + 同集
    ('dense-d2-hgtk-ign',    4096,  1024,  2, 64, 0.40, 0,  1,  1, 1),   # D=2 稠密 h≫k + ign + 同集
    ('c5like-sparse-d3-f16', 4096,  1024,  3, 64, 0.20, 1,  1,  1, 1),   # 判题 c5 档（fp16 + D=3 + 同集）
    ('dense-d3-f16-hgtk',    4096,  1024,  3, 64, 0.40, 1,  0,  0, 1),   # D=3 稠密 h≫k（fp16）
    ('sparse-d3-fp32-ign',   6144,  1536,  3, 64, 0.20, 0,  1,  0, 1),   # D=3 fp32 + ign
    ('c5scale-d3-f16',      16000,  2048,  3, 64, 0.20, 1,  1,  1, 1),   # c5 实规模（n=16k,m=2048,k=64）
    ('c5scale-d3-fp32-dens',16000,  2048,  3, 64, 0.25, 0,  0,  1, 1),   # c5 实规模 + 稠密（h≈131 ≫ k）
    ('r0-allminus',          4096,  1024,  2, 64, 0.00, 0,  0,  0, 0),   # r=0 ⇒ 全 (-1,-1)，退化回退
    ('decline-pool-d3-f16',  4096,  1024,  3, 64, 0.50, 1,  0,  0, 0),   # 候选池超限 ⇒ #2b 封口后一致回退
    ('degenerate-bigr',      4096,  1024,  2, 64, 8.00, 0,  0,  0, 0),   # gn≤2 ⇒ 网格退化 ⇒ #1b 后一致回退
]"""
assert s.count(old) == 1
s = s.replace(old, new)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('CASES -> %d' % 11)
