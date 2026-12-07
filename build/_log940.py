# -*- coding: utf-8 -*-
"""把 v940-c2vec 写进台账（唯一写入口）。"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
P = ROOT / 'build' / 'shotlog.tsv'

ROW = ('2026-11-25 13:10\tv940-c2vec\t6b066db385ad43bbe0cd380c\t'
       '8.850 / 7.240 / 69.754 / 584.988 / 266.638 / 385.774 / 8.983 / 7.297\t'
       '[向量臂扩到 bx>1 · 意图失败但副作用暴涨] 机制：把稠密臂块序旋转成与标量链同一个环序'
       '（seg 的 px[b] 是环起点、非区间端点；段1 [n0,n) + 段2 [0,n0+head)，头部 <=7 点用 d2=1e30 毒掉，'
       '由段2 正常入列，名次不变），逐批拷 ax.n0=px[b]&~msk 后调 RadiusGridScan。'
       '**预登记判据失败**：c2 7.430 -> 7.240（-2.6%），未达 <=6.0，按判据该机制作废。'
       '**但同发全局上涨**：c3 75.121 -> 69.754（-7.1%）、c7 9.450 -> 8.983（-4.9%）、'
       'c8 7.683 -> 7.297（-5.0%）、c1 8.997 -> 8.850（-1.6%）、c4 600.029 -> 584.988（-2.5%），'
       '仅 c5 +2.5%。归因：RadiusCoreArgs 加 n0/head 两字段（+8 B）⇒ 参数/UB 布局整体挪位。'
       '**⇒ 布局扰动可以是正号，一次值 +1.1 分；AGENTS §5.5 只记了它的负号。这是新维度。**'
       '衍生均分 32.50 -> 33.60（+1.10），过 #6（33.15）。净字节 +2747，'
       'md5 3FDCDA816CE866E4E122719D2524F237，134 063 B。8/8 Pass prec=1。'
       '**派生结论①**：c2 进向量臂本身不值钱（每核 1 条查询，臂固定开销摊不掉）。'
       '**派生结论②**：下一批必须先做"布局扰动扫描"——同一机制、只挪结构体/UB 槽位，成本近零。')

t = P.read_text(encoding='utf-8')
if not t.endswith('\n'):
    t += '\n'
body = [l for l in t.split('\n') if l.strip() != '']
assert not any('v940-c2vec' in l for l in body), '已记过'
out = '\n'.join(body) + '\n' + ROW + '\n'
assert '\r' not in out
P.write_text(out, encoding='utf-8', newline='\n')
print('appended; today rows =',
      len([l for l in P.read_text(encoding='utf-8').split('\n')
           if l.startswith('2026-11-25')]))
