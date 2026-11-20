# -*- coding: utf-8 -*-
"""AGENTS.md 头部 🟣 块：① 撤回 20:2x 的过度声明 ② 登记第 48 炮。按整行替换，安全。"""
import io

P = 'AGENTS.md'
LIMIT = 65141
lines = io.open(P, encoding='utf-8', newline='').read().split('\n')

H_OLD_PREFIX = '# 🟣 19:5x 反证轮 + 20:3x 复核轮 + 20:2x **`v274-hoccupied`'
S_OLD_PREFIX = '> **⑥ 已发：`v274-hoccupied`（第 47 炮'

H_NEW = ('# 🟣 19:5x 反证轮 + 21:2x **`v274`/`v275` 两发探针（第 47/48 炮，额度剩 2）**：'
         '**缺口在 `D0` —— 两边都填的槽里 golden 的 `row0` 不是 `i`，既不是占用、也不是 `row1`**'
         '（[`build/cov275/REPORT.md`](build/cov275/REPORT.md)、[`build/after273/REPORT.md`](build/after273/REPORT.md)）')

S_NEW = ('> **⑥ `v274-hoccupied`（第 47 炮，sid `6afd981485ad43bbe02e7940`）**：`row1` 全写 `-2` '
         '⇒ `p = A/(2E)`；实测用例 1 `Pass 47.444 µs`、用例 2 `0.325`'
         '（本机 7/7 逐槽校验，[`build/after273/val_occupied.py`](build/after273/val_occupied.py)）。')
S_ADD = ('> **⑦ 已发 `v275-zprobe`（第 48 炮，sid `6afda77585ad43bbe04d1a1b`）**：每槽两行全写 `-1` ⇒ `p = Z_g/E`；'
         '用例 1 `Pass 48.137 µs`、用例 2 **`0.025 = 1/40`** ⇒ golden 填 97.5%、`N11 ≈ 0.975E` ⇒ **`D0 ≥ 0.3E`**'
         '（跨抽签，方向值）；「golden 只填 85%/65%」两支被否（间隔 ≥24 槽 ≫ 4 槽精度）。'
         '**⚠️ 撤回「占用一致 65%、`Σ|n−g| = 0.35E`、`G ≤ 0.65E`」**：`E − A = FL + GL + D0` 是三项之和，'
         '`A` 只是 `row0` 一致率。槽覆盖/输出确定性两轴已零额度闭掉（1224 格）。')

i_h = [k for k, l in enumerate(lines) if l.startswith(H_OLD_PREFIX)]
i_s = [k for k, l in enumerate(lines) if l.startswith(S_OLD_PREFIX)]
assert len(i_h) == 1, i_h
assert len(i_s) == 1, i_s
assert i_s[0] == i_h[0] + 7, (i_h, i_s)   # 头部行后 7 行是 ⑥

before = len('\n'.join(lines).encode('utf-8'))
lines[i_h[0]] = H_NEW
lines[i_s[0]] = S_NEW
lines.insert(i_s[0] + 1, S_ADD)
text = '\n'.join(lines)
after = len(text.encode('utf-8'))
print('before=%d after=%d delta=%+d limit=%d headroom=%d' % (before, after, after - before, LIMIT, LIMIT - after))
assert after <= LIMIT, 'over budget'
bad = [c for c in text if ord(c) < 0x20 and c not in '\n\t']
assert not bad and '\r' not in text
io.open(P, 'w', encoding='utf-8', newline='').write(text)
chk = io.open(P, encoding='utf-8', newline='').read()
assert chk.count('6afda77585ad43bbe04d1a1b') == 1
assert chk.count('**⑦') == 1 and chk.count('**⑥') == 1
print('OK bytes=%d CRLF=%d ctrl=0' % (len(chk.encode('utf-8')), chk.count('\r')))
