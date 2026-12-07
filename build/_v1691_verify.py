# -*- coding: utf-8 -*-
"""v1691-wsprobe2 的等价性 + 引用逐字 + 预登记算术 体检（只读、只打印）。

门禁只编 `[CORE-BEGIN]..[CORE-END]`，两条新 API 行都在 CORE 之外 ⇒ **本地没有任何编译证据**。
本脚本能证明的只有四件事：
  ① CORE 段与血统（v1690 与它的血统 v940）逐字节相同 ⇒ 输出等价性的可本地证明部分；
  ② 相对 v1690 的改动**只有一个连续 hunk、且在 CORE-END 之后**（没有第二处被动过）；
  ③ 两条新 API 的拼写与 `refs/others/code/*/linalg_pinv.cpp` 的**逐字子串**一致（含文件:行号）；
  ④ 预登记算术（0.133 / 0.057 / 斜率 / RTE 窗口偏移）是算出来的，不是抄的。

用法: python -X utf8 -B build/_v1691_verify.py
"""
import difflib
import hashlib
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
BASE940 = 'ops/radius/v940-c2vec/op_kernel/radius.cpp'
P1690 = 'ops/radius/v1690-wsprobe/op_kernel/radius.cpp'
NEWK = 'ops/radius/v1691-wsprobe2/op_kernel/radius.cpp'
NEWH = 'ops/radius/v1691-wsprobe2/op_host/radius.cpp'
NEWT = 'ops/radius/v1691-wsprobe2/op_kernel/radius_tiling.h'
NEWKEY = 'ops/radius/v1691-wsprobe2/op_kernel/tiling_key_radius.h'
REFH = 'refs/others/code/op_host/linalg_pinv.cpp'
REFK = 'refs/others/code/op_kernel/linalg_pinv.cpp'
B0 = '// ======== [CORE-BEGIN] ========'
B1 = '// ======== [CORE-END] ========'
FAIL = []


def ok(cond, msg):
    print('  [%s] %s' % ('OK ' if cond else 'BAD', msg))
    if not cond:
        FAIL.append(msg)


def txt(p):
    return io.open(p, encoding='utf-8', newline='').read()


def core(p):
    t = txt(p)
    i, j = t.index(B0), t.index(B1) + len(B1)
    return t[i:j], t[:i], t[j:]


print('=== 1. 四个文件（大小 / 换行 / md5） ===')
tot = 0
for p in (NEWT, NEWKEY, NEWH, NEWK):
    b = open(p, 'rb').read()
    tot += len(b)
    crlf = b.count(b'\r\n')
    cr = b.count(b'\r') - crlf
    print('  %-46s %7d B  CRLF=%d 裸CR=%d md5=%s'
          % (p.split('/', 2)[-1], len(b), crlf, cr,
             hashlib.md5(b).hexdigest().upper()))
    ok(crlf == 0 and cr == 0, '换行干净 %s' % p.split('/')[-1])
print('  合计 %d B（门限 399360 B，余 %d B）' % (tot, 399360 - tot))
ok(tot < 390 * 1024, '源码 < 390 KB')

print('\n=== 2. CORE 段逐字节（输出等价性的本地强证据）===')
m = {}
for tag, p in (('v940', BASE940), ('v1690', P1690), ('v1691', NEWK)):
    seg, head, tail = core(p)
    m[tag] = hashlib.md5(seg.encode()).hexdigest().upper()
    print('  %-6s CORE %7d B md5=%s   head=%d B tail=%d B'
          % (tag, len(seg.encode()), m[tag], len(head.encode()), len(tail.encode())))
ok(m['v1691'] == m['v1690'] == m['v940'], 'CORE 段三方逐字节相同（116797 B 级别）')

print('\n=== 3. 相对血统 v1690 的改动位置（应当只有 CORE-END 之后的一个 hunk）===')
a = txt(P1690).split('\n')
b = txt(NEWK).split('\n')
core_end_line = next(i for i, l in enumerate(b, 1) if l.startswith(B1))
hunks = []
for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
    if tag != 'equal':
        hunks.append((tag, i1 + 1, i2, j1 + 1, j2))
for h in hunks:
    print('  %-8s 父 %d-%d 行 → 子 %d-%d 行' % h)
# SequenceMatcher 会把新旧块里**逐字相同**的那行（`if (tiling_data.wsProbe != 0u) {`）当 equal，
# 于是同一处改动被切成 2 个 hunk ⇒ 这里按「相邻 hunk 中间的 equal 段也算同一处」合并。
merged = []
for h in hunks:
    if merged and h[3] - merged[-1][4] <= 2:      # 子侧间隔 <=2 行 ⇒ 同一处改动
        merged[-1] = ('replace', merged[-1][1], h[2], merged[-1][3], h[4])
    else:
        merged.append(list(h) if False else h)
merged = [tuple(x) for x in merged]
print('  合并后：%d 处改动（父 %d-%d 行 → 子 %d-%d 行）'
      % (len(merged), merged[0][1], merged[-1][2], merged[0][3], merged[-1][4]))
ok(len(merged) == 1, 'kernel 改动「处」数 == 1（实际 %d）' % len(merged))
if merged:
    ok(merged[0][3] > core_end_line,
       '该处在 CORE-END（L%d）之后：L%d' % (core_end_line, merged[0][3]))
    changed = '\n'.join(b[merged[0][3] - 1:merged[-1][4]])
    ok('GetUserWorkspace(workspace)' in changed, 'hunk 内含 GetUserWorkspace(workspace)')
    ok('reinterpret_cast<__gm__ uint8_t *>(workspace)' not in changed,
       'hunk 内已无「裸形参偏移 0」的旧写点')
    ok(changed.count('wsv[') == 4, 'hunk 内 4 条 int32 标量存（实际 %d）' % changed.count('wsv['))

print('\n=== 4. 两条 API 行与 refs 的逐字对照（含文件:行号）===')
refk = txt(REFK).split('\n')
refh = txt(REFH).split('\n')
line_k = refk[193]      # L194
line_h = refh[42]       # L43
line_h2 = refh[43]      # L44
print('  %s:194  |%s' % (REFK, line_k))
print('  %s:203  |%s' % (REFK, refk[202]))
print('  %s:204  |%s' % (REFK, refk[203]))
print('  %s:43   |%s' % (REFH, line_h))
print('  %s:44   |%s' % (REFH, line_h2))
ok(line_k.strip() == 'GM_ADDR work=GetUserWorkspace(workspace);', 'refs kernel:194 逐字')
ok('platform.GetLibApiWorkSpaceSize()' in line_h2 and line_h2.strip().startswith('ws[0]='),
   'refs host:44 逐字含 platform.GetLibApiWorkSpaceSize()')
ok(line_h.strip() == 'auto ws=context->GetWorkspaceSizes(1);', 'refs host:43 逐字')
ok('GM_ADDR work=nullptr;' in refk[202], 'refs kernel:203 零 workspace 分支不解引用（反面证据）')
ok('using namespace AscendC;' in '\n'.join(refk[:20]), 'refs kernel 同用 using namespace AscendC（免限定名）')

def code_of(s):
    """去掉行内注释后的正文（本仓约定：`//` 之后一律算注释）。"""
    return '\n'.join(l.split('//')[0] for l in s.split('\n'))


h = txt(NEWH)
k = txt(NEWK)
hc, kc = code_of(h), code_of(k)
ok(hc.count('platform.GetLibApiWorkSpaceSize()') == 1,
   'host **正文**里 platform.GetLibApiWorkSpaceSize() 恰 1 次（实际 %d）'
   % hc.count('platform.GetLibApiWorkSpaceSize()'))
ok(kc.count('GetUserWorkspace(workspace)') == 1,
   'kernel **正文**里 GetUserWorkspace(workspace) 恰 1 次（实际 %d）'
   % kc.count('GetUserWorkspace(workspace)'))
ok('GetUserWorkspace' not in code_of(txt(P1690)),
   'v1690 **正文**里没有该符号（本包才引入）')
ok(kc.count('reinterpret_cast<__gm__ uint8_t *>(workspace)') == 0,
   'kernel 正文里已无「裸形参偏移 0」写点')
ok('kernel_operator.h' in k, 'kernel 已 include kernel_operator.h（无新增头文件）')

print('\n=== 5. 预登记算术（全部现算）===')
# 本仓「我们的 µs」真源：build/cb01/root/ALLROADS.md §0（v940 读数）
base = {'c1': 8.850, 'c2': 7.240, 'c3': 69.754, 'c4': 584.988,
        'c5': 266.638, 'c6': 385.774, 'c7': 8.983, 'c8': 7.297}
# v1690 那一发的判题窗口（c1~c6 Pass、c7 ACL 507015、c8 Skipped）
rte = {'c1': 9.380, 'c2': 7.287, 'c3': 70.344, 'c4': 597.918,
       'c5': 265.432, 'c6': 387.298}
d7 = round(base['c7'] - base['c1'], 3)
d8 = round(base['c8'] - base['c2'], 3)
print('  c7−c1 = %.3f − %.3f = %+.3f  (µs)' % (base['c7'], base['c1'], d7))
print('  c8−c2 = %.3f − %.3f = %+.3f  (µs)' % (base['c8'], base['c2'], d8))
ok(abs(d7 - 0.133) < 1e-9, 'Δ 预登记常数 0.133 与 ALLROADS 逐格 µs 自洽')
ok(abs(d8 - 0.057) < 1e-9, 'Δ 预登记常数 0.057 与 ALLROADS 逐格 µs 自洽')
print('  RTE 窗口 vs ALLROADS 基线（同为 ws=0 的格子不可能有机制差）：')
for c in ('c1', 'c2', 'c3', 'c4', 'c5', 'c6'):
    pct = (rte[c] - base[c]) / base[c] * 100.0
    print('    %s  %8.3f → %8.3f  %+7.2f %% (2%% 带内=%s)' % (c, base[c], rte[c], pct, abs(pct) <= 2.0))
mb4 = 4.0
mb2 = 0.25
print('  斜率 = (Δ₄ − Δ₂) / (%.2f − %.2f) MB = (Δ₄ − Δ₂)/%.2f MB' % (mb4, mb2, mb4 - mb2))
ok(abs((mb4 - mb2) - 3.75) < 1e-12, '4 MB − 256 KB = 3.75 MB')
for R in (0.0, 16.0):
    print('    若 R = %.1f MB ⇒ 两档实际申请 %.2f MB / %.2f MB，差 %.2f MB（R 抵消）'
          % (R, R + mb4, R + mb2, (R + mb4) - (R + mb2)))
print('  阈值换算：Δ₄ = 10 µs ⇒ %.3f µs/MB；100 µs ⇒ %.3f µs/MB'
      % (10.0 / 3.75, 100.0 / 3.75))

print('\n=== 6. 红线扫描（新增行）===')
bad = []
for ln in k.split('\n') + h.split('\n'):
    code = ln.split('//')[0]
    for tok in ('PRINTF', 'getenv'):
        if tok in code:
            bad.append((tok, ln.strip()[:60]))
    if '(float)(' in code:
        bad.append(('float-cast', ln.strip()[:60]))
ok(not bad, '无 PRINTF / getenv / (float)(...)（实际 %d 处）' % len(bad))
for t in bad:
    print('    ', t)

print('\n=== 7. 这一炮的「价格」上限（四步法：比值 → ÷0.405465 → +1 → 100÷）===')
LN15 = 0.405465
TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]   # ALLROADS §0 tbest
T = [base['c%d' % i] for i in range(1, 9)]                           # v940 逐格 µs


def sc(t, tb):
    return 100.0 / (1.0 + __import__('math').log(t / tb) / LN15)


s0 = [sc(t, b) for t, b in zip(T, TB)]
print('  v940 逐格分：' + ' '.join('%.2f' % x for x in s0))
print('  v940 均分 = %.3f（台账写 33.595，差 %+.3f ⇒ 公式与逐格 µs 自洽）'
      % (sum(s0) / 8, sum(s0) / 8 - 33.595))
for D in (10.0, 100.0):
    for tag, d8 in (('比例（Δ₂=Δ₄/16）', D / 16.0), ('同价（Δ₂=Δ₄）', D)):
        t7, t8 = T[6] + D, T[7] + d8
        s7, s8 = sc(t7, TB[6]), sc(t8, TB[7])
        print('  Δ₄=%5.1f µs、c8 %-14s c7 %.3f→%.3f µs = %.2f 分（%+.2f）  '
              'c8 %.3f→%.3f µs = %.2f 分（%+.2f）  均分 %+.3f'
              % (D, tag, T[6], t7, s7, s7 - s0[6], T[7], t8, s8, s8 - s0[7],
                 ((s7 - s0[6]) + (s8 - s0[7])) / 8))

print('\nRESULT:', 'FAIL ' + str(len(FAIL)) if FAIL else 'ALL OK')
sys.exit(1 if FAIL else 0)
