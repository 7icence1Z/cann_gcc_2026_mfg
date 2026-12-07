# -*- coding: utf-8 -*-
import io

LOG = 'build/shotlog.tsv'
sid = '6b048ac085ad43bbe0a700c1'
txt = io.open(LOG, encoding='utf-8', errors='replace', newline='').read()
nl = '\r\n' if '\r\n' in txt else '\n'
assert sid not in txt, 'sid 已在台账'
if not txt.endswith(nl):
    txt += nl
row = ('2026-11-24 02:49:35', 'v725-qcells-ngate', sid,
       '9.440 / 7.223 / 161.896 / 1456.725 / 546.611 / 417.206 / 9.860 / 8.183',
       '**8/8 Pass**；两个变量双双被证伪：①门 `a.n>=12288` **没拦住 c3**（161.896，基线 67.969）'
       '⇒ c3 的 n 其实 ≥12288，两发反解得 m≈1500/n≈16384；②c4 抬到 256 格后 **1134.773→1456.725**（+22%，窗口还更坏 5%）'
       '⇒ 盒扫 ∝cells·n 翻倍压过点对减半 ⇒ 128 格是顶点。c5 546.611/c6 417.206 与 v723 逐格相同（可复现）。'
       '均分 28.95（窗口差：c2=7.223）。把 c3 真实参数代回价差模型 ⇒ 正确预测臂对 c3 必亏 ⇒ v726 用完整价差门',
       '同窗对照 v723(02:19)、v722(01:49)')
txt += '\t'.join(row) + nl
io.open(LOG, 'w', encoding='utf-8', newline='').write(txt)
print('台账追加 v725')
