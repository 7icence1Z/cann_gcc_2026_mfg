# -*- coding: utf-8 -*-
"""v1932：把手臂对 `GRID_FAR` 的依赖换成包内自有的 `V1932_FAR`（逐行替换，幂等）。

为什么必须换（不是洁癖）：
  `GRID_FAR` 定义在 `#ifdef RADIUS_HAVE_VEC` 区里（父包 L858，区域从 L476 起）。本臂挂在
  `!SMALL_US` 的 fp32 分支上、位在 `#ifdef RADIUS_HAVE_VEC` **之外** ⇒ 本地三套冻结门禁
  （它们的 TU 故意不给 RADIUS_HAVE_VEC）编译本臂时 `GRID_FAR` 未声明，且该错误会**级联**
  吞掉整条 `float xmn = GRID_FAR, ...` 声明，凭空多出 ymn/ymx 未声明等一堆假错。
  自带常量后本臂不再依赖任何"只在该区里存在"的符号。
"""
import io

p = 'build/v1932_sort32/arm1932.inc'
s = io.open(p, encoding='utf-8', newline='').read().split('\n')

if any('V1932_FAR' in l for l in s):
    print('already patched')
    raise SystemExit(0)

# 1) 常量定义
for j, l in enumerate(s):
    if l.startswith('constexpr int32_t V1932_NCAP = 8192;'):
        s[j:j + 1] = [
            l,
            '// 哨兵/退化盒用的"远"值。⚠️ 不用父包的 GRID_FAR：它定义在 `#ifdef RADIUS_HAVE_VEC` 区内，',
            '//   而本臂在该区之外 ⇒ 本地冻结门禁（TU 不给 RADIUS_HAVE_VEC）会连锁报"未声明"。',
            'constexpr float   V1932_FAR  = 1.0e30f;',
        ]
        break
else:
    raise SystemExit('NCAP anchor not found')

# 2) 逐行替换（代码 + 注释）
n = 0
for j, l in enumerate(s):
    if 'GRID_FAR' in l:
        s[j] = l.replace('GRID_FAR', 'V1932_FAR')
        n += 1

t = '\n'.join(s)
assert 'GRID_FAR' not in t, [l for l in s if 'GRID_FAR' in l]
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('GRID_FAR -> V1932_FAR: %d lines' % n)
