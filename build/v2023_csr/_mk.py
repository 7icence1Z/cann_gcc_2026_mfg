# -*- coding: utf-8 -*-
"""从 build/v2020_csr/test_csr40.py 生成 build/v2023_csr/test_csr40.py：
   ① PKG 指向 v2023-csr-turbo；② 追加 4 条针对本包 4 条向量写回/铺池的用例。
（用 write 工具落盘后 python 执行，避免 PowerShell 引号/反引号毁文件 —— AGENTS §7 1c）"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v2020_csr', 'test_csr40.py')
DST = os.path.join(HERE, 'test_csr40.py')

src = io.open(SRC, encoding='utf-8').read()
assert "PKG = 'v2020-csr-fast'" in src
src = src.replace("PKG = 'v2020-csr-fast'", "PKG = 'v2023-csr-turbo'")

old = ("    ('degenerate-bigr',       4096,  1024,  2, 64,  8.00, 0,  0,  0,  0, 0),"
       "   # gn\u22642 \u21d2 \u7f51\u683c\u9000\u5316 \u21d2 #1b \u540e\u4e00\u81f4\u56de\u9000\n]")
assert old in src, 'CASES anchor missing'
new = old[:-2] + (
    "    # ==== [v2023] \u65b0\u589e 4 \u6761\uff1a\u6b63\u5bf9\u672c\u5305\u7684\u6574\u884c\u5199\u56de / \u94fa\u6c60\u5e76\u884c\u5316 ====\n"
    "    ('nhx0-d2-tinyr',         4096,  1024,  2, 64,  0.002,0,  0,  0,  0, 1),"
    "   # \u2605real>0 \u4f46 nhx==0 \u21d2 o1 \u6574\u884c -1 \u5feb\u8def\uff08\u96f6\u63d2\u5165\uff09\n"
    "    ('nhx0-d3-f16-tinyr',     4096,  1024,  3, 64,  0.01, 1,  1,  1,  0, 1),"
    "   # \u2605D=3 fp16 + ign + \u540c\u96c6 + nhx==0\n"
    "    ('fullk32-d2',            4096,  1024,  2, 32,  0.45, 0,  0,  0,  0, 1),"
    "   # \u2605cnt>=kk \u5feb\u8def\uff08\u9636\u6bb5 6 \u53ea\u53d1 1 \u6b21 Duplicate\uff09+ k=32 \u4e0b\u754c\n"
    "    ('k128-d3-f16',           4096,  1024,  3, 128, 0.40, 1,  0,  0,  0, 1),"
    "   # \u2605K=128 + D=3 fp16\uff08kk=128 \u6574\u884c\u843d\u76d8\u8fb9\u754c\uff09\n"
    "]\n")
src = src.replace(old, new)

src = src.replace('"""v2020 \u00b7 40', '"""v2023 \u00b7 40')
src = src.replace('python -B build\\\\v2020_csr\\\\test_csr40.py',
                  'python -B build\\\\v2023_csr\\\\test_csr40.py')

io.open(DST, 'w', encoding='utf-8', newline='\n').write(src)
print('written %s (%d B)' % (DST, len(src)))
