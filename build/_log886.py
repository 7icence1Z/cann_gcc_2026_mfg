# -*- coding: utf-8 -*-
"""把 v886-probe-chain2x 写进台账（唯一写入口）。"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
P = ROOT / 'build' / 'shotlog.tsv'

ROW = ('2026-11-25 12:26\tv886-probe-chain2x\t6b06638685ad43bbe0b5a3bf\t'
       '9.017 / 7.157 / 70.146 / 722.872 / 315.999 / 386.268 / 9.223 / 7.810\t'
       '[探针] 把 RadiusCellExact L1519 算术段 Adds/Mul/Add 幂等多跑一遍，测「向量原语固定开销」是否为 c4/c5 的主账。'
       '**判据命中靶心**：**c4 600.029 -> 722.872（+20.4%）、c5 260.158 -> 315.999（+21.6%）**，'
       '落在预登记的 +20~30% 区间 ⇒ **算术延迟真实存在、交错发射立即该做**。'
       '定价：多一遍链让 c4 贵 122.8 µs，c4 每核 650 条查询 ⇒ **0.189 µs/查询/链**；'
       '而 RadiusCellExact 是 5 条指令串行、每条之间一个 PipeBarrier<PIPE_V> ⇒ 光等就 ≈0.94 µs/查询，'
       '与 open-e 反解的 1662 cycle（≈0.9 µs）吻合 ⇒ 三路（spatial-a 2链 / open-e 8查询同片 / open-d QT≥16 满宽）'
       '**共用的那个致命假设成立，三个设计一起活**。'
       'c3 70.146（-6.6%）属 grid 臂未改区的噪声/字节；c2 -3.7%、c7 -2.4% 在噪声内。'
       '净字节 -2014，md5 8A8617F035722F2E17BD77EE8E2A571D。本发是探针，本身不是候选（加了工作量）。')

t = P.read_text(encoding='utf-8')
if not t.endswith('\n'):
    t += '\n'
body = [l for l in t.split('\n') if l.strip() != '']
assert not any('v886-probe-chain2x' in l for l in body), '已记过'
out = '\n'.join(body) + '\n' + ROW + '\n'
assert '\r' not in out
P.write_text(out, encoding='utf-8', newline='\n')
print('appended; today rows =',
      len([l for l in P.read_text(encoding='utf-8').split('\n')
           if l.startswith('2026-11-25')]))
