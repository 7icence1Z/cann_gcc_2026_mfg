# -*- coding: utf-8 -*-
"""把 NOTES.md 里的行号引用同步到 noinline 改动之后的真实行号。"""
import io

P = 'ops/radius/v1830-c6bin2/NOTES.md'
s = io.open(P, encoding='utf-8', newline='').read()

PAIRS = [
    # §2 唯一变量
    ('**L2378**，路由在 **L2698**', '**L2383**，路由在 **L2704**'),
    ('**L2384 的 `#define V1830_NB1 64`**', '**L2390 的 `#define V1830_NB1 64`**'),
    # §5.3 静态证据
    ('（L2378–2700）只有 **6 条** `Gather(`：L2474/2475（点解交错）、\nL2581/2589（物化 `Sx0`/`Sx1`）、L2608/2609（查询 y0/y1 平面，**在窗口循环之外**）',
     '（L2383–2710）只有 **6 条** `Gather(`：L2480/2481（点解交错）、\nL2587/2595（物化 `Sx0`/`Sx1`）、L2614/2615（查询 y0/y1 平面，**在窗口循环之外**）'),
    # §6 闸表
    ('| 11 | `a.seg` | L2392 |', '| 11 | `a.seg` | L2398 |'),
    ('| 12 | `!(a.r > 0)` | L2393 |', '| 12 | `!(a.r > 0)` | L2399 |'),
    ('| 13 | `k ∉ [1, 63]`（`KMAX=64` ⇒ `best[]` 放在 UB，不是寄存器） | L2394 |',
     '| 13 | `k ∉ [1, 63]`（`KMAX=64` ⇒ `best[]` 放在 UB，不是寄存器） | L2400 |'),
    ('| 14 | `nq ≤ 0 ∨ n < 256 ∨ n > 8192` | L2395 |', '| 14 | `nq ≤ 0 ∨ n < 256 ∨ n > 8192` | L2401 |'),
    ('| 15 | `nmem > 16384` | L2401 |', '| 15 | `nmem > 16384` | L2407 |'),
    ('| 16 | UB 预算 `ubEnd > 188 KB` | L2422 |', '| 16 | UB 预算 `ubEnd > 188 KB` | L2428 |'),
    ('（容量自洽） | L2544/2545 |', '（容量自洽） | L2550/2551 |'),
]

for old, new in PAIRS:
    n = s.count(old)
    assert n == 1, '命中 %d 次: %r' % (n, old[:60])
    s = s.replace(old, new)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('行号同步完成，%d 处；crlf=%d' % (len(PAIRS), open(P, 'rb').read().count(b'\r\n')))
