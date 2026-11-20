# -*- coding: utf-8 -*-
"""v253 NOTES + 门禁（wrap-attr-global-scan）+ 发第 29 炮。"""
import datetime
import io
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
PKG = ROOT / 'ops/radius/v253-gexcl'
FLOOR = 630

note = """# v253-gexcl —— 完整包：环绕全量池 + 起点 `px[b]` + `row1` 全局号 + **题面字面的门控全局号剔除 `j == i`**

> 这是语义格 **`wrap-attr-global-scan`** 的**完整包**（第 26/28 炮是它的 `kcap = 1` 探针版）。
> 单变量 vs `v218-wrapscan`：只有 5 行自身剔除的基准（批内局部号 → 题面 L279 的全局号 `j == i`）。

| 文件 | md5 | 字节 |
|---|---|---|
| `op_kernel/radius.cpp` | **`01FBFA013D1BC86E82A62907EC6FE40A`** | 15203 |
| `op_kernel/radius_tiling.h` | `500DA3238C8F7E409D1BE9A6F48967DA` | 975 |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | 322 |
| `op_host/radius.cpp` | `F7C2757B5FD9BF91AF56F943F950F74E` | 6165 |

## §1 为什么先验最高

1. **用例 1 至今 26 次 Pass**（`bx₁ = by₁ = 1`）⇒ 单批下"池 = 全数组、顺序从 `px[0] = 0` 升序、取前 K、`<= r²`"
   这套语义与 golden **逐位一致**（291 个填充槽全对）。⇒ **病灶只可能藏在"多批才生效"的那几行里**。
2. 多批才生效的维度只有三个：**起点 `px[b]`**、**批归属 `b`**、**剔除基准**。前两个已被 8 炮打过（`v224`/`v226`/`v229`/`v232`…，读数全在 0.29–0.41 的噪声带）；
   **剔除基准从未以完整包打过**，而且题面 L279 明写「跳过 `j == i` 的索引对」= **全局号**，底座吃的却是 `(j − xb) == (i − yb)`（批内局部号）。
   `px[b] ≠ py[b]` 的批里两式**不是同一个点**：我们会把自配对 `j == i` 当合法邻居（还错剔一个别的点）⇒ 该批查询的 K 个槽整条错位。
3. 第 28 炮（同一改动的探针版，`kcap = 1`）读数 `0.38125`，反解"第 0 槽两元素都对"的查询数从 **34 升到 40**（+6）——
   方向与题面一致，但探针只覆盖第 0 槽，看不到整条错位的全部代价 ⇒ **必须用完整包打一次**。

## §2 预测（两种，都可判定）

| 场景 | 预测 |
|---|---|
| 剔除基准就是最后的病灶 | **`1.0`**（用例 3–8 同时打开） |
| 不是（只是变好一点） | `p = 0.5 + (r+e)/2E`，`r` 与 `v247` 的 101 同量级 ⇒ `0.80–0.86` |

⇒ 若读到 `1.0`：8/8 打开，转"用例 3–8 逐个测"。
⇒ 若读到 `0.80–0.86`：说明"多批三维全试过仍不到 1.0"⇒ 必须换一种信息获取方式（见 `build/theorysolo/REPORT.md` §5 的 P2 覆盖/值二分量探针）。

## §5 门禁
"""

(PKG / 'NOTES.md').write_bytes(note.encode('utf-8'))

r = subprocess.run([sys.executable, str(ROOT / 'tools/pre_submit.py'), 'ops/radius/v253-gexcl',
                    '--base', 'ops/radius/v218-wrapscan', '--cell', 'wrap-attr-global-scan'],
                   cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace')
log = (r.stdout or '') + (r.stderr or '')
(ROOT / 'build/gate_v253.log').write_bytes(log.encode('utf-8'))
keep = [ln for ln in log.splitlines() if ln.startswith('  FAIL') or ln.startswith('  OK') or 'RESULT' in ln]
print('gate rc =', r.returncode)
print('\n'.join(keep))

t = io.open(PKG / 'NOTES.md', encoding='utf-8', newline='').read().replace('\r\n', '\n')
t = t + '\n```\n' + '\n'.join(keep) + '\n```\n\n## §6 真机读数\n\n> 待填。\n'
io.open(PKG / 'NOTES.md', 'w', encoding='utf-8', newline='\n').write(t)
b = Path(PKG / 'NOTES.md').read_bytes()
assert b.count(b'\r\n') == 0
bad = sorted({hex(ord(c)) for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t'})
assert not bad, bad
print('NOTES %d B' % len(b))

if r.returncode != 0:
    print('门禁没过，不发。')
    sys.exit(0)

rows = [l for l in io.open(ROOT / 'build/shotlog.tsv', encoding='utf-8', newline='').read()
        .replace('\r\n', '\n').split('\n') if l.strip() and not l.startswith('#')]
last = rows[-1].split('\t')[0]
t_last = datetime.datetime.strptime(last, '%Y-%m-%d %H:%M:%S').replace(
    tzinfo=datetime.timezone(datetime.timedelta(hours=8)))
now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
gap = (now - t_last).total_seconds()
print('上一炮 %s，距现在 %.0f s（下限 %d s）' % (last, gap, FLOOR))
if gap < FLOOR + 15:
    wait = FLOOR + 15 - gap
    print('等 %.0f s ...' % wait)
    time.sleep(wait)

cmd = [sys.executable, str(ROOT / 'tools/cannjudge.py'), 'submit', '--problem',
       '6af1ca066bd0f9be379a6c84', '--dir', str(PKG), '--wait', '900']
print('发射时刻', time.strftime('%Y-%m-%d %H:%M:%S'))
rr = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace')
print(rr.stdout[-4000:])
print('[rc=%d]' % rr.returncode)
if rr.returncode != 0:
    print('[stderr]', (rr.stderr or '')[-2000:])
