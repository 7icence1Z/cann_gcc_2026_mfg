# -*- coding: utf-8 -*-
"""Second (final) pass: shave ~200 B off the 🟣 block so AGENTS.md sits below the
smallest observed injection cap (65,141 B). Only rewords my own 19:5x block."""
import io, re, sys

P = 'AGENTS.md'
SUBS = [
    (
        '在 91,936 点上**七项不变量全 0**（漏槽/重复写/共享行/越界/逐位差/单核漏槽/单核偏移）；同一网格 `v202-faithful` 报出 **35,930 个共享行点**（真实入口 240 点里 7,642 条）⇒ **装置有分辨力**，这条不变量由"88 行抽样"升级为"45,968×2 穷举 + 阳性对照"。',
        '在 91,936 点上**七项不变量全 0**；同一网格 `v202-faithful` 报出 **35,930 个共享行点**（真实入口 240 点里 7,642 条）⇒ **装置有分辨力**，45,968×2 穷举 + 阳性对照撑起这条不变量。',
    ),
    (
        '，与实测逐核对齐）：切点 = 查询网格点',
        '）：切点 = 查询网格点',
    ),
    (
        '**④ 我写错过的三条判据**（报告 §4）：`ALLSCAN`/`QUOTA` 是"两行分开计扫"的恒真；`LOWPAR` 的下界 `min(bn,m)` 在"全表 1–2 行"时**不可达**。⇒ **先证明判据可达，再判 FAIL。**',
        '**④ 我写错的三条判据**（§4）：`ALLSCAN`/`QUOTA` 是"两行分开计扫"的恒真；`LOWPAR` 下界 `min(bn,m)` 在"全表 1–2 行"时**不可达**。⇒ **先证明判据可达，再判 FAIL。**',
    ),
    (
        '**⑤ 额度未动：11-18 仍 46/50，剩 4；本轮 0 炮。** 待确认：`(40,4)`/`(41,5)` 是**点名的验收形状**，与 `E₁=2400` 推出的 `(75,32)` 不是一件事。',
        '**⑤ 额度未动：仍 46/50，剩 4；本轮 0 炮。** 待确认：`(40,4)`/`(41,5)` 是**点名的验收形状**，与 `E₁=2400` 的 `(75,32)` 不是一件事。',
    ),
]

raw = open(P, 'rb').read()
t = raw.decode('utf-8')
orig = len(raw)
for old, new in SUBS:
    if t.count(old) != 1:
        sys.exit('MISS(%d): %s' % (t.count(old), old[:50]))
    t = t.replace(old, new)
assert t.count('\r\n') == 0
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
new = len(open(P, 'rb').read())
print('bytes %d -> %d (delta %+d)' % (orig, new, new - orig))
print('headroom vs 65536:', 65536 - new, '| headroom vs 65141:', 65141 - new)
print('sid24', len(re.findall(r'\b[0-9a-f]{24}\b', t)), '| sec10', '# 10. 上届 28 条纪律在哪' in t)
print('tail_ok', t.rstrip().endswith('每一条都对应一次真机失败或一整夜白干**。'))
