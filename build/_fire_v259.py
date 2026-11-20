# -*- coding: utf-8 -*-
"""第 35 炮 v259-q2head：定位中段带的左边缘 / 确认形态。

唯一变量（相对 v258）：有效锚点区 `i < m/4` → `m/4 <= i < 3m/8`（Q2 的前一半）。
预测（标记槽数 = 0.125E，golden 非空 0.99375）：
  C1b 洞 = [0.35m, 0.50m)（右端卡 m/2）  ⇒ 标记区里 [0.25,0.35) 活 ⇒ 0.10E  ⇒ p ≈ 0.0497（16/320）
  C1a 洞 = [0.25m, 0.40m)（左端卡 m/4）  ⇒ 标记区整体在洞里   ⇒ 0     ⇒ p = 0
  C2  洞散落（Q2 只有 40% 活）           ⇒ 0.40 × 0.125E      ⇒ 0.05E ⇒ p ≈ 0.025 (8/320)
  C3  洞 = [3m/8, m/2)                   ⇒ 标记区整体活       ⇒ 0.125E ⇒ p ≈ 0.0625 (20/320)
"""
import datetime
import hashlib
import io
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SRC = ROOT / 'ops/radius/v258-quartermark'
DST = ROOT / 'ops/radius/v259-q2head'
FLOOR = 630


def md5(x):
    return hashlib.md5(Path(x).read_bytes()).hexdigest().upper()


if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
(DST / 'NOTES.md').unlink()
pk = DST / 'op_kernel/radius.cpp'
txt = pk.read_bytes().decode('utf-8')
assert '\r\n' not in txt

old = "            o0[slot + c] = (i < imark) ? i : -3;"
new = "            o0[slot + c] = (i >= imark && i < imark + (imark >> 1)) ? i : -3;"
assert txt.count(old) == 1
txt = txt.replace(old, new)

old = "            // [v258] 前四分之一标记：只有 i < m/4 的槽写有效锚点 i，其余写 -3（永不匹配）"
new = ("            // [v259] Q2 前半标记：只有 [m/4, m/4 + m/8) 的槽写有效锚点 i，其余写 -3（永不匹配）\n"
       "            //   imark = m >> 2 ⇒ 标记区 = [m/4, 3m/8)")
assert txt.count(old) == 1
txt = txt.replace(old, new)
pk.write_bytes(txt.encode('utf-8'))
assert pk.read_bytes().count(b'\r\n') == 0

note = """# v259-q2head —— 定位中段带：只标记 `[m/4, 3m/8)`

> 第 34 炮（`v258-quartermark`）读 `0.125` ⇒ **Q1 `[0,m/4)` 100% 活**；第 33 炮读 `0.25` ⇒ **后半程 100% 活**；
> 第 31 炮读 `0.425` ⇒ 总活 `0.85E`。三者联立 ⇒ **只有 Q2 `[m/4, m/2)` 是 40% 活**，缺口全在这一格。
> 既有的两个候选都自洽：**C1a 洞 = `[0.25m, 0.40m)`**（左端卡 Q2 边界）与 **C1b 洞 = `[0.35m, 0.50m)`**（右端卡 `m/2`）。
> 本炮把标记区放在 **Q2 的前一半**，正好能把两者分开。

| 文件 | md5 | 字节 |
|---|---|---|
| `op_kernel/radius.cpp` | **`__MD5__`** | __SIZE__ |
| `op_kernel/radius_tiling.h` | `500DA3238C8F7E409D1BE9A6F48967DA` | 975 |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | 322 |
| `op_host/radius.cpp` | `F7C2757B5FD9BF91AF56F943F950F74E` | 6165 |

## §1 唯一变量（相对第 34 炮，一处条件）

```
(i < imark)                                    →  (i >= imark && i < imark + (imark >> 1))
调用点   a.m >> 2  不变  ⇒  imark = m/4  ⇒  标记区 = [m/4, 3m/8)
```

`kcap = 0`（一次距离都不算）、`row1` 恒 `-2`、用例 1 门控照旧关着，全部不变。

## §2 读数表（标记槽数 = `0.125E`）

| 读数 | 判定 | 含义 |
|---|---|---|
| **`0`** | **C1a** | 洞从 `m/4` 起，标记区整体在洞里 ⇒ 中段带左端**卡在 Q2 边界** |
| **`≈0.0497`**（`16/320`） | **C1b** | 洞到 `m/2` 止，标记区的 `[0.25,0.35)` 是活的 |
| **`≈0.025`**（`8/320`） | **C2** | Q2 里 40% 活、散落（不是一条连续带） |
| **`≈0.0625`**（`20/320`） | **C3** | 洞 = `[3m/8, m/2)`，与 `0.15m` 宽不符（sanity 支） |

⚠️ 若读出 `0`：**先查包**（用例 1 是否仍 Pass、耗时是否正常带内），排除"写入整体失效"这种包级事故，再认领 C1a。

## §5 门禁
"""

note = note.replace('__MD5__', md5(pk)).replace('__SIZE__', str(pk.stat().st_size))
(DST / 'NOTES.md').write_bytes(note.encode('utf-8'))

for f in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
          'op_host/radius.cpp'):
    print('%-30s md5 = %s  %d B' % (f, md5(DST / f), (DST / f).stat().st_size))

r = subprocess.run([sys.executable, str(ROOT / 'tools/pre_submit.py'), 'ops/radius/v259-q2head',
                    '--base', 'ops/radius/v255-row0', '--cell', 'wrap-attrlocal-global-scan'],
                   cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace')
log = (r.stdout or '') + (r.stderr or '')
(ROOT / 'build/gate_v259.log').write_bytes(log.encode('utf-8'))
keep = [ln for ln in log.splitlines() if ln.startswith('  FAIL') or ln.startswith('  OK') or 'RESULT' in ln]
print('gate rc =', r.returncode)
print('\n'.join(keep))

t = io.open(DST / 'NOTES.md', encoding='utf-8', newline='').read().replace('\r\n', '\n')
t = t + '\n```\n' + '\n'.join(keep) + '\n```\n\n## §6 真机读数\n\n> 待填。\n'
io.open(DST / 'NOTES.md', 'w', encoding='utf-8', newline='\n').write(t)
b = (DST / 'NOTES.md').read_bytes()
assert b.count(b'\r\n') == 0
bad = sorted({hex(ord(c)) for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t'})
assert not bad, bad
print('NOTES %d B' % len(b))

if r.returncode != 0:
    print('门禁没过，不发。')
    sys.exit(0)

subprocess.run([sys.executable, str(ROOT / 'tools/shots.py'), 'sync'], cwd=str(ROOT),
               capture_output=True, text=True, errors='replace')
subprocess.run([sys.executable, str(ROOT / 'tools/shots.py'), 'table', '--tsv'], cwd=str(ROOT),
               capture_output=True, text=True, errors='replace')
rows = [l for l in io.open(ROOT / 'build/shotlog.tsv', encoding='utf-8', newline='').read()
        .replace('\r\n', '\n').split('\n') if l.strip() and not l.startswith('#')]
CZ = datetime.timezone(datetime.timedelta(hours=8))
last = datetime.datetime.strptime(rows[-1].split('\t')[0], '%Y-%m-%d %H:%M:%S').replace(tzinfo=CZ)
now = datetime.datetime.now(CZ)
gap = (now - last).total_seconds()
print('台账 %d 行；末行 %s；距现在 %.0f s（下限 %d s）' % (len(rows), rows[-1][:19], gap, FLOOR))
if gap < FLOOR + 25:
    wait = FLOOR + 25 - gap
    print('等 %.0f s ...' % wait)
    time.sleep(wait)

cmd = [sys.executable, str(ROOT / 'tools/cannjudge.py'), 'submit', '--problem',
       '6af1ca066bd0f9be379a6c84', '--dir', str(DST), '--wait', '900']
print('发射时刻', time.strftime('%Y-%m-%d %H:%M:%S'))
rr = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace')
print(rr.stdout[-4000:])
print('[rc=%d]' % rr.returncode)
if rr.returncode != 0:
    print('[stderr]', (rr.stderr or '')[-1500:])
