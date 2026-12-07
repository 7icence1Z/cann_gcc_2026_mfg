import hashlib
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2516-tplshape')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2521-tpshape-defma')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST, ignore=shutil.ignore_patterns('.git', '__pycache__'))

KP = os.path.join(DST, 'op_kernel', 'radius.cpp')
raw = open(KP, 'rb').read().decode('utf-8')
t = raw.replace('\r\n', '\n')
lines = t.split('\n')

i0 = [i for i, l in enumerate(lines) if 'v2335-us4-fma' in l and '唯一变量' in l]
assert len(i0) == 1, i0
start = i0[0]
j = start
while 'if (DD == 3) {' not in lines[j]:
    j += 1
    assert j < start + 40, 'DD==3 not found'
k = j
while lines[k].strip() != '}':
    k += 1
    assert k < j + 20, 'close brace not found'
end = k

print('replacing v2516 L%d..L%d (inclusive), %d lines' % (start + 1, end + 1, end - start + 1))
for i in range(start, end + 1):
    print('  %5d | %s' % (i + 1, lines[i][:130]))

NEW = [
    '        //   ===== [v2521 · 第二层] 撤掉 [v2335-us4-fma]，退回 `Mul + Add` 两次舍入 =====',
    '        //   这一层与 [v2516-tplshape] 正交：tplshape 动的是入口（两次 GM 往返合一），',
    '        //   这一层动的是 `RadiusSmallDirect` 的 D=3 距离链（8 条向量 op + 6 道屏障 → 6 条 + 4 道）。',
    '        //   依据（判题读数，两个独立发，6/6 同向）：',
    '        //     带 FMA：c1 7.024 / 7.170 · c7 7.177 / 7.250 · c8 6.917 / 7.267',
    '        //     无 FMA：c1 6.890      · c7 7.057      · c8 6.817       （纪录提交 v2202-c5-cidfold）',
    '        //   ⇒ 融合把 8 条压到 6 条、还少 2 道 `PipeBarrier<PIPE_V>`，却让三个格子各慢 0.1~0.3 µs。',
    '        //   这个负结果被并进了 t4tab 这条栈底，此后每个变体都在替它付钱。',
    '        //   `v2517-us4defma` 单独撤过它，但那一发撞上 +11 % 的 c3 坏窗口，读数不可归因；',
    '        //   这一发把它叠在 tplshape 上，若两者都兑现则应看到 c1 < 6.20 且 c7 < 6.40。',
    '        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }',
    '        PipeBarrier<PIPE_V>();',
    '        Mul(d2, d2, d2, (uint32_t)tl);',
    '        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }',
    '        PipeBarrier<PIPE_V>();',
    '        Mul(tt, tt, tt, (uint32_t)tl);',
    '        PipeBarrier<PIPE_V>();',
    '        Add(d2, d2, tt, (uint32_t)tl);',
    '        if (DD == 3) {',
    '            PipeBarrier<PIPE_V>();',
    '            for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c2, -yy2[t], al); }',
    '            PipeBarrier<PIPE_V>();',
    '            Mul(tt, tt, tt, (uint32_t)tl);',
    '            PipeBarrier<PIPE_V>();',
    '            Add(d2, d2, tt, (uint32_t)tl);',
    '        }',
]

out = lines[:start] + NEW + lines[end + 1:]
txt = '\n'.join(out)
open(KP, 'wb').write(txt.encode('utf-8'))

b = open(KP, 'rb').read()
s = b.decode('utf-8')
crlf = s.count('\r\n')
cr = s.count('\r') - crlf
ctrl = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('--- self-check ---')
print('bytes %d  lines %d' % (len(b), s.count('\n')))
print('crlf %d  bare-cr %d  ctrl %d  fffd %d' % (crlf, cr, len(ctrl), s.count('\ufffd')))
print('md5 %s' % hashlib.md5(b).hexdigest())
assert crlf == 0 and cr == 0 and len(ctrl) == 0 and s.count('\ufffd') == 0
assert 'MulAddDst(d' not in s, 'MulAddDst call still present'
print('MulAddDst call sites: 0 (L1247 的本地门禁 shim 定义保留，FPGATE_LAND 闸内、真机不编译)')
print('PipeBarrier<PIPE_V> count: %d' % s.count('PipeBarrier<PIPE_V>'))

NOTES = '''# v2521-tpshape-defma

**血统**：`ops/radius/v2516-tplshape`（kernel `bbefb41c4546dcc086b6734bfaedaca2`，349 056 B，6 205 行）。
**第二层栈**，唯一变量 = 撤掉 `[v2335-us4-fma]`，把 `RadiusSmallDirect` 的 D=3 距离链从
`MulAddDst`（单次舍入）退回 `Mul` + `Add`（两次舍入），与纪录提交 `v2202-c5-cidfold` 逐字相同。

## 为什么这是"叠栈"而不是"回调参"

`v2335-us4-fma` 的负结果已被**两个独立发炮**证实，三个 µs 格 × 两发 = **6/6 同向更慢**：

| | c1 | c7 | c8 |
|---|---|---|---|
| `v2335` 12-03 19:32 | 7.170 | 7.177 | 6.917 |
| `v2335` 12-04 17:31 | 7.024 | 7.250 | 7.267 |
| **`v2202`（无 FMA，纪录 38.85）** | **6.890** | **7.057** | **6.817** |

它把 D=3 链的 8 条向量 op 压到 6 条、屏障 6 道压到 4 道，**却让每格慢 0.1~0.3 µs**。
这个负结果后来被并进了 `v2474-t4tab` 这条栈底，此后每个变体都在替它付钱。

`v2517-us4defma` 单独撤过它（sid `6b131f9f85ad43bbe0f798a4`，8/8 Pass，mean 36.80），
但那一发撞上 **c3 68.005 / c7 7.730 的坏窗口**（同发 c4/c5 接近常态 ⇒ 不是均匀平移），
逐格 c1 −2.0 % / c7 +4.3 % / c8 −3.8 % 符号不一致 ⇒ **那一发不可归因，不是否证。**

## 与 v2516 的正交性

- `v2516-tplshape` 改的是**入口**：把 tiling 的 48 B GM 往返与 `x` 的 DMA 等待并成一次。
- 本包改的是**机身**：`RadiusSmallDirect` 里的 D=3 平方距离链。
- 二者**没有共享代码行**，也没有共享的不变量（前者不碰 `d2/tt/c0/c1/c2`，后者不碰 tiling / tiling key / host）。
- 只影响 D=3 的两格（c1、c7）。c8 是 D=2，`if (DD == 3)` 整块不执行；c2 走厚路径不进这里。

## 预登记（四步法：比值 → ÷0.405465 → +1 → 100÷）

基线 = **纪录提交 `v2202-c5-cidfold`**：c1 `6.890`（单格 **57.888**）、c7 `7.057`（单格 **56.996**）；
`tbest` c1 `5.130`、c7 `5.197`。

| 情形 | c1 µs | c1 单格 | 均分 | c7 µs | c7 单格 | 均分 |
|---|---|---|---|---|---|---|
| A 两层都兑现 | 6.05 | 67.28 | +1.17 | 6.20 | 65.88 | +1.11 |
| B 中线 | 6.25 | 63.86 | +0.75 | 6.40 | 62.45 | +0.68 |
| C 只有 tplshape 兑现 | 6.44 | 61.11 | +0.40 | 6.60 | 59.77 | +0.35 |
| D 只有 de-FMA 兑现 | 6.74 | 59.63 | +0.22 | 6.91 | 58.61 | +0.20 |

**⇒ 本包的价值只有在 A/B 时才成立；若读数落在 C，说明 de-FMA 在 tplshape 之上不再加钱（也合法，两层不必然叠加）。**

## 反证条件（写死）

- `c1 ≥ 6.95` 或 `c7 ≥ 7.15` ⇒ **de-FMA 的负结果不能被推翻，但也不能被兑现**，本层应撤，栈回到 `v2516`。
- 任一 ms 格（c3/c4/c5/c6）比 `v2202` 慢 **> 2 %** ⇒ 入口/机身改动泄漏到 ms 支，整包作废。
- `precision_ratio ≠ 1` 或非 8/8 Pass ⇒ 作废。

## 门禁

见本目录 `NOTES.md` 的 §9（继承自 `v2516`）：本机所有门禁都只覆盖 `[CORE-BEGIN]`…`[CORE-END]`，
**`radius()` 与 `Process` 不在任何本地门的编译范围**，所以 `SPH≠0` 的 4 个键与本次的距离链改动
**本地都无法验证**，只能由判题机回答。已跑：`v2202_suite` 34/34、`harness_uslean32 --bns=40` 102/102。

`workspace_bytes` 严格 = 0。
'''

NP = os.path.join(DST, 'NOTES.md')
open(NP, 'wb').write(NOTES.replace('\r\n', '\n').encode('utf-8'))
nb = open(NP, 'rb').read()
ns = nb.decode('utf-8')
nctrl = [c for c in ns if ord(c) < 0x20 and c not in '\n\t']
print('NOTES bytes %d lines %d crlf %d ctrl %d fffd %d md5 %s'
      % (len(nb), ns.count('\n'), ns.count('\r\n'), len(nctrl), ns.count('\ufffd'),
         hashlib.md5(nb).hexdigest()))
assert ns.count('\r\n') == 0 and len(nctrl) == 0 and ns.count('\ufffd') == 0

tot = sum(os.path.getsize(os.path.join(r_, f)) for r_, _, fs in os.walk(DST) for f in fs)
src = sum(os.path.getsize(os.path.join(r_, f)) for r_, _, fs in os.walk(DST) for f in fs
          if f.endswith(('.cpp', '.h')))
print('package total %d B   source total %d B' % (tot, src))
assert src < 390000, src
print('OK')
