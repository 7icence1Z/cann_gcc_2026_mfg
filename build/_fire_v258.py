# -*- coding: utf-8 -*-
"""第 34 炮 v258-quartermark：定位前半程那 30% 缺口的形态。

唯一变量（相对 v257）：哨兵锚点从 `i >= m/2` 改成 `i < m/4`（只标记**第一个四分之一**）。
预测（E 单位，标记槽数 = 0.25E，golden 非空 0.99375）：
  A 前缀洞 15%   ⇒ 只剩 [0.15E, 0.25E) 有效       ⇒ matched ≈ 0.10E  ⇒ p ≈ 0.05
  B 前半程散落30% ⇒ 0.70 × 0.25E                   ⇒ matched ≈ 0.175E ⇒ p ≈ 0.0875
  C 缺口在 Q2     ⇒ [0,0.25E) 全有效                ⇒ matched = 0.25E  ⇒ p = 0.125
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
SRC = ROOT / 'ops/radius/v257-halfmark'
DST = ROOT / 'ops/radius/v258-quartermark'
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

# 唯一变量：标记区间 [m/2, m) → [0, m/4)
old = "            o0[slot + c] = (i >= imark) ? i : -3;"
new = "            o0[slot + c] = (i < imark) ? i : -3;"
assert txt.count(old) == 1
txt = txt.replace(old, new)

old = "                                  a.probe ? 0 : a.k, a.ignSame, a.probe, (a.m >> 1),"
new = "                                  a.probe ? 0 : a.k, a.ignSame, a.probe, (a.m >> 2),"
assert txt.count(old) == 1
txt = txt.replace(old, new)

# 注释同步（避免留下与代码不符的话）
old = """            // [v257] 后半程标记：只有 i >= m/2 的槽写有效锚点 i，前半程写 -3（永不匹配）"""
new = """            // [v258] 前四分之一标记：只有 i < m/4 的槽写有效锚点 i，其余写 -3（永不匹配）"""
assert txt.count(old) == 1
txt = txt.replace(old, new)
pk.write_bytes(txt.encode('utf-8'))
assert pk.read_bytes().count(b'\r\n') == 0

note = """# v258-quartermark —— 定位那 30% 缺口：只标记**第一个四分之一** `[0, m/4)`

> 第 33 炮（`v257-halfmark`）读 `0.25`，**精确等于标记槽数 / `2E`** ⇒ 后半程 `[m/2, m)` 的槽全部对上
> ⇒ `row0 = i` 正向确证，缺口 **100% 在前半程** `[0, m/2)`，且前半程只有 **70%** 有效。
> 本炮把标记区缩到 `[0, m/4)`，用来区分"前缀整段洞"与"前半程散落洞"。

| 文件 | md5 | 字节 |
|---|---|---|
| `op_kernel/radius.cpp` | **`__MD5__`** | __SIZE__ |
| `op_kernel/radius_tiling.h` | `500DA3238C8F7E409D1BE9A6F48967DA` | 975 |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | 322 |
| `op_host/radius.cpp` | `F7C2757B5FD9BF91AF56F943F950F74E` | 6165 |

## §1 唯一变量（相对第 33 炮，两处字符串）

```
o0[slot + c] = (i >= imark) ? i : -3;   →   (i < imark) ? i : -3;
调用点        (a.m >> 1)               →   (a.m >> 2)
```

即：有效锚点区间由 **后半程** 改成 **第一个四分之一**。`kcap = 0`（一次距离都不算）、`row1` 恒 `-2` 不变。
用例 1 门控仍关着（`m*k = 2400` 且 `bx = by = 1`）⇒ 走老路。

## §2 读数表（标记槽数 = `0.25E`）

| 读数 | 判定 | 后果 |
|---|---|---|
| **`≈0.05`**（`16/320`） | **A 前缀洞**：前 15% 的查询整段不可达 | 位置确定 ⇒ 查块覆盖 / 写越界 |
| **`≈0.0875`**（`28/320`） | **B 散落洞**：前半程里 30% 的槽随机不可达 | 查 32 B 写粒度 / 缓冲边界 |
| **`≈0.125`**（`40/320`） | **C**：缺口在 `[m/4, m/2)`，第一个四分之一完好 | 再做一次二分 |

三者互差 ≥ 6 个槽（`1/320` 一格），单发可判。
副产物：任何读数都同时给出"这一段的命中率"，可用来验证"后半程 = 100%"是否稳定复现。

## §5 门禁
"""

note = note.replace('__MD5__', md5(pk)).replace('__SIZE__', str(pk.stat().st_size))
(DST / 'NOTES.md').write_bytes(note.encode('utf-8'))

for f in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
          'op_host/radius.cpp'):
    print('%-30s md5 = %s  %d B' % (f, md5(DST / f), (DST / f).stat().st_size))

r = subprocess.run([sys.executable, str(ROOT / 'tools/pre_submit.py'), 'ops/radius/v258-quartermark',
                    '--base', 'ops/radius/v255-row0', '--cell', 'wrap-attrlocal-global-scan'],
                   cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace')
log = (r.stdout or '') + (r.stderr or '')
(ROOT / 'build/gate_v258.log').write_bytes(log.encode('utf-8'))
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

# 间隔判定：先 sync + 重写台账，再用真实发射时刻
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
