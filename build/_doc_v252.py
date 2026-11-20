# -*- coding: utf-8 -*-
"""写 v252 NOTES §1–§6 + 跑门禁（目标格 wrap-global-global-scan）。"""
import io
import subprocess
import sys
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
PKG = ROOT / 'ops/radius/v252-probe0gexcl'

note = """# v252-probe0gexcl —— 单槽探针 + **题面字面的全局号剔除 `j == i`**（替掉底座的批内局部号）

> 用途：在**与判题数据无关**的探针读数（基线 `1/160`）上，单变量判"自身剔除的基准"这一维。
> 底座 `v218`/`v248` 的剔除写的是 `(j − xb) == (i − yb)`（批内局部号）；
> 题面 **L279** 原文是「跳过 `j == i` 的索引对」⇒ **全局号**。`px[b] ≠ py[b]` 的批里两式不是同一个点。

| 文件 | md5 | 字节 |
|---|---|---|
| `op_kernel/radius.cpp` | **`92574C49E60CD9D707AD44CAEE9D70AB`** | 15947 |
| `op_kernel/radius_tiling.h` | `500DA3238C8F7E409D1BE9A6F48967DA` | 975 |
| `op_kernel/tiling_key_radius.h` | `617ECDA0A215F355F7493123EB2FEFC3` | 322 |
| `op_host/radius.cpp` | `F7C2757B5FD9BF91AF56F943F950F74E` | 6165 |

## §1 唯一变量

相对 `v248-probe0`，`op_kernel/radius.cpp` 只有 5 行（host 一字未动）：

```
!(ignSame && ((j+c) - xb) == (i - yb))   →   !(ignSame && (j+c) == i)      c = 0,1,2,3
!(ignSame && (j   - xb) == (i - yb))     →   !(ignSame && j == i)
```

## §2 为什么先验高（三条独立事实汇到同一个点）

1. **题面字面**：L279「`ignore_same_index` … 跳过 `j == i` 的索引对」。题目没有"扣掉 `ptr_x[b]`"这种说法，
   反而是 L254 的括号「同一 batch 内即 `j = i - ptr_x[b]`」容易被误读 —— 而它被 L279 钉死成**全局号**（`data/STATEMENT_MAP.md` 已记）。
2. **第 26 炮的读数**：`f/K = 0.35625`。若 `K₂ = 2` 则 `f = 0.7125`（71% 的查询第 0 槽对上）。
   在"起点 `px[b]` / `row1` 全局号 / `<= r²` / 扫描序"都不动的前提下，
   唯一的候选病灶就是剔除：`px[b] ≠ py[b]` 的批里，我们会把**自配对 `j == i` 当成合法邻居**（还额外剔错一个点）
   ⇒ 这些批的**第 0 槽整条错** ⇒ `f` 恰好等于"`px[b] == py[b]` 的批的查询占比"。
3. **第 27 炮的反证**：`v251` 把 `row1` 换成局部号后读数 `0.31875`（比全局号的 `0.3625` 还低 7‰档）
   ⇒ **`row1` 是全局号**这条定了 ⇒ 剩下的只能是剔除（或起点）。

## §3 预测（又是一种"要么满分、要么不动"的对照）

| 场景 | `f` | 预测读数 |
|---|---|---|
| **剔除确实是病灶**（golden 用全局号） | `1.0` ⇒ `p = 1/K + 0.00625` | `K=2` 时 **`0.50625`** |
| 剔除不是病灶 | `f ≈ f₀` | 仍 `≈0.36` |

⇒ 若读到 `0.50625`，则"第 0 槽全对"这件事被钉死 ⇒ **下一炮直接把同一处改动套到完整包上（`kcap = k`）就是 `1.0` 的头号候选**。

## §5 门禁
"""

(PKG / 'NOTES.md').write_bytes(note.encode('utf-8'))

r = subprocess.run([sys.executable, str(ROOT / 'tools/pre_submit.py'), 'ops/radius/v252-probe0gexcl',
                    '--base', 'ops/radius/v248-probe0', '--cell', 'wrap-global-global-scan'],
                   cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace')
log = (r.stdout or '') + (r.stderr or '')
(ROOT / 'build/gate_v252.log').write_bytes(log.encode('utf-8'))
print('gate rc =', r.returncode)
keep = [ln for ln in log.splitlines()
        if ln.startswith('  FAIL') or ln.startswith('  OK') or 'RESULT' in ln]
print('\n'.join(keep))

t = io.open(PKG / 'NOTES.md', encoding='utf-8', newline='').read()
t += '\n```\n' + '\n'.join(keep) + '\n```\n\n## §6 真机读数\n\n> 待填。\n'
(PKG / 'NOTES.md').write_bytes(t.encode('utf-8'))
b = (PKG / 'NOTES.md').read_bytes()
assert b.count(b'\r\n') == 0
bad = sorted({hex(ord(c)) for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t'})
assert not bad, bad
print('OK NOTES %d B crlf=0 ctrl=0' % len(b))
