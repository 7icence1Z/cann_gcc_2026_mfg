# -*- coding: utf-8 -*-
import io

p = r'ops\radius\v724-qcells-cells256\NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read()
ban = ("> ⛔ **本包已撤回，未发射、永不发射。**\n"
       "> 它的 D=2 width 用了 `{32,8,1}`，而内核里 `int b=pos>=width[d]?width[d]-1:(int)pos; ++freq[b];`\n"
       "> 的 `freq` 只有 **16** 项 ⇒ **栈越界**。256 格必须写成 `{16,16,1}`（见 `v725-qcells-ngate`）。\n"
       "> 保留此目录只为记录这次建模错误（成本模型与格数方向本身是对的，错在 width 上限）。\n\n")
if not t.startswith('> ⛔'):
    io.open(p, 'w', encoding='utf-8', newline='').write(ban + t)
print('v724 已加撤回横幅')

p2 = r'ops\radius\v725x-probe256\NOTES.md'
io.open(p2, 'w', encoding='utf-8', newline='').write(
    '# v725x-probe256 —— 探针包（**永不发射**）\n\n'
    '- 血统：`v725-qcells-ngate`（`2B2BAE825627DC45738A387CB70CBB77`）\n'
    '- 探针 md5 `07043E5FD92F5E6FF6A5801CC85D5A96`，158 921 B\n'
    '- 唯一改动：`nc` 强制 `256`、门 `a.n >= 12288` 去掉\n'
    '- 目的：29 用例最大 `m=4097`，够不到 `a.m>=16384` 那档 ⇒ 把 256 格分支在常规尺寸上跑一遍，\n'
    '  用 A/B 逐字节相等证明 `width=16` 不撑爆 `freq[16]`、`cuts[3][16]`/`bin`/ticket 自洽。\n'
    '- 结果：`_suite_vec.py` ⇒ **PASS 29/29**（02:24）\n'
    '- **不发射**：它自身没有任何性能收益，只用来给 c4 的 256 格分支背书。\n')
print('探针 NOTES 写好')

# 台账：v723 一发
LOG = 'build/shotlog.tsv'
sid = '6b0483b785ad43bbe0998572'
txt = io.open(LOG, encoding='utf-8', errors='replace', newline='').read()
nl = '\r\n' if '\r\n' in txt else '\n'
assert sid not in txt, 'sid 已在台账'
if not txt.endswith(nl):
    txt += nl
row = ('2026-11-24 02:19:35', 'v723-qcells-nofp16d2', sid,
       '8.930 / 6.983 / 170.427 / 1134.773 / 545.957 / 414.697 / 9.290 / 7.747',
       '**8/8 Pass**；门 `!(FP16 && DD == 2)` **没排除到 c3**（c3 仍是 170.427，基线 67.969）'
       '⇒ 证明 c3 与 c4/c6 同族（fp32/D=2），只是 n 小；其余全部符合预期：'
       'c4 1134.773（前 1301.435）、c5 545.957（前 905.759，-40%）、c6 414.697。均分 30.21。'
       '⇒ 门的判据应是 n（每查询固定价 F≈1400 cycle 靠 n 摊薄），见 v725-qcells-ngate',
       '同窗对照 v722(01:49)；窗口比 v722 好 3~5%')
txt += '\t'.join(row) + nl
io.open(LOG, 'w', encoding='utf-8', newline='').write(txt)
print('台账追加 v723')
