# -*- coding: utf-8 -*-
"""c3（`n=16385 m=512 k=64 D=2 f16`）逐阶段执行面 → cycle 折价表（数据源 = `_anatomy_c3.log` 第 1 块）。

价（`build/OPLAW.md` §2，本仓实测）：
  vec 14.6+0.036·al（取 al≈400 ⇒ 29，档内统一按 30 记）   bar 1.04   GM→UB 元素 1/231 + 每次 45
  ubR/ubW 7.4   gmR 73   Gather 45   GatherMask 60   Sort32 16(32 lane×0.5)   MrgSort 0.5/proposal + 10/call
唯一不自洽处：GM 标量存（阶段 4 的点/查询散点写、阶段 6 的行写）**没有计数器**，本表按 22/次另行补账。
"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
LOG = os.path.join(ROOT, 'build', 'v2243_c3fast', '_anatomy_c3.log')

CN = ['vec', 'bar', 'dc', 'dcc', 'ubR', 'ubW', 'gmR', 'gath',
      'cmp', 'gmsk', 'cvi', 'sf', 'wait', 's32', 'mrg', 'mrgP']
STAGE = {1: '入口+阶段1（bbox/装点）', 2: '阶段2（点直方图）', 3: '阶段3（40 核 reduce+格表+点散点）',
         4: '阶段4（查询散点+池排序）', 5: '阶段5（按格装池/距离/掩码/压实/行写）', 6: '阶段6（cnt→out0）+尾部'}


def price(c):
    """16 类计数（40 核合计）→ 40 核合计 cycle。"""
    tot = 0.0
    tot += c['vec'] * 30.0
    tot += c['bar'] * 1.04
    tot += c['dc'] / 231.0 + c['dcc'] * 45.0
    tot += c['ubR'] * 7.4 + c['ubW'] * 7.4
    tot += c['gmR'] * 73.0
    tot += c['gath'] * 45.0
    tot += c['cmp'] * 30.0
    tot += c['gmsk'] * 60.0
    tot += c['cvi'] * 20.0
    tot += c['s32'] * 16.0
    tot += c['mrg'] * 10.0 + c['mrgP'] * 0.5
    return tot


def parse():
    blocks = []
    cur = None
    for ln in io.open(LOG, encoding='utf-8'):
        ln = ln.strip()
        if ln.startswith('META'):
            cur = {'meta': ln, 'rows': {}}
            blocks.append(cur)
        elif ln.startswith('SC'):
            cur[ln.split()[0]] = ln
        elif ln.startswith('R'):
            p = ln.split()
            cur['rows'][int(p[0][1:])] = dict(zip(CN, [float(x) for x in p[1:]]))
    return blocks


def main():
    bs = parse()
    b = bs[0]                                   # n=16385 m=512 r=6 f16=1 = 判题 c3 同形
    print(b['meta'])
    print(b['SC2'])
    print(b['SC3'])
    hdr = '| 阶段 | vec | bar | ubR | ubW | gath | gmsk | mrg(calls/prop) | **cycle/核** | µs | 占比 |'
    print(hdr)
    print('|---|---|---|---|---|---|---|---|---|---|---|')
    tot = 0.0
    rows = []
    for k in range(1, 7):
        c = b['rows'][k]
        cy = price(c) / 40.0                   # 40 核合计 → 每核
        rows.append((k, c, cy))
        tot += cy
        print('| R%d %s | %.0f | %.0f | %.0f | %.0f | %.0f | %.0f | %.0f/%.0f | **%.0f** | %.2f | %.1f%% |' % (
            k, STAGE[k], c['vec'] / 40, c['bar'] / 40, c['ubR'] / 40, c['ubW'] / 40,
            c['gath'] / 40, c['gmsk'] / 40, c['mrg'] / 40, c['mrgP'] / 40, cy, cy * 0.5556 / 1000.0, 0.0))
    print()
    print('机身合计 %.0f cycle/核 = %.2f µs' % (tot, tot * 0.5556 / 1000.0))
    print('+ 启动 t0(40)=12.357 + prep=1.381 ⇒ 模型 %.2f µs   vs 实测 61.400 ⇒ 对账 %.1f%%'
          % (tot * 0.5556 / 1000.0 + 13.738, 100.0 * (tot * 0.5556 / 1000.0 + 13.738) / 61.4))
    ub = sum(b['rows'][k]['ubR'] + b['rows'][k]['ubW'] for k in range(1, 7)) / 40.0
    print('UB 标量访问合计 %.0f 次/核 = %.0f cycle = %.2f µs = %.1f%% 的机身、%.1f%% 的实测'
          % (ub, ub * 7.4, ub * 7.4 * 0.5556 / 1000, 100.0 * ub * 7.4 / tot,
             100.0 * ub * 7.4 * 0.5556 / 1000 / 61.4))
    print()
    print('—— 占比（按机身）——')
    for k, c, cy in rows:
        print('  R%d %-34s %6.0f cyc  %5.2f µs  %4.1f%%' % (k, STAGE[k], cy, cy * 0.5556 / 1000.0, 100.0 * cy / tot))
    print()
    print('—— 后三块形状对照（每核 cycle）——')
    for b2 in bs[1:]:
        t2 = sum(price(b2['rows'][k]) for k in range(1, 7)) / 40.0
        print('  %-46s 机身 %6.0f cyc = %5.2f µs' % (b2['meta'], t2, t2 * 0.5556 / 1000.0))


if __name__ == '__main__':
    main()
