# -*- coding: utf-8 -*-
# [v326r] 真机专用段开关改成「文件内在 [CORE-BEGIN] 之外 #define」
#   第 137 炮实证：`!defined(__aicore__)` 在真机上也成立（CANN 头把 `__aicore__` 定义成了宏）
#   ⇒ 向量码整段被排除，8 格耗时与 v325 逐格几乎相同（c4 100162 vs 100310）。这是决定性读数。
#   新判据不依赖任何工具/编译器宏：开关定义在 [CORE-BEGIN] **之上**，
#   而 tools/radius_hostsim.py 只抽取 [CORE-BEGIN]..[CORE-END] 之间的原文 ⇒ 本地看不到这个 #define。
import io, sys
sys.stdout.reconfigure(encoding='utf-8')

P = r'ops\radius\v326-vecgate\op_kernel\radius.cpp'
raw = io.open(P, 'rb').read()
assert b'\r\n' not in raw
txt = raw.decode('utf-8')
lines = txt.split('\n')

# 1) 在 [CORE-BEGIN] 之前插入开关（找标记行）
mark = [i for i, ln in enumerate(lines) if '======== [CORE-BEGIN] ========' in ln]
assert len(mark) == 1, mark
mi = mark[0]
# 往前找到 #include 之后的空行位置：直接插在标记行上一行
sw = [
    '// [v326] 真机专用段开关：本 #define 位于 [CORE-BEGIN] **之外**，',
    '//   而 tools/radius_hostsim.py 只抽取 [CORE-BEGIN]..[CORE-END] 之间的原文（L43-44、extract_core）',
    '//   ⇒ 本地宿主模拟永远看不到它 ⇒ 本地跑标量路径做回归；真机构建编译整文件 ⇒ 向量码才进来。',
    '//   （第 137 炮用 `!defined(__aicore__)` 判据失败：CANN 头里 `__aicore__` 本身就是宏 ⇒ 真机也被排除。）',
    '#define RADIUS_HAVE_VEC 1',
    '',
]
lines[mi:mi] = sw
txt = '\n'.join(lines)

# 2) 换掉两处开符与两处闭符
OLD_OPEN_C = ('// [v326] 宿主模拟判别：`RADIUS_IOMODE`（radius_hostsim 的 io 臂）或 `__aicore__`\n'
              '//   （radius_hostsim 的 PRELUDE 把它 #define 成空宏，L65）任一存在 ⇒ 这是本地模拟、整段排除；\n'
              '//   真机构建里 `__aicore__` 是 ccec 关键字而不是宏 ⇒ 本段才编进来。\n'
              '#if !defined(RADIUS_IOMODE) && !defined(__aicore__)')
NEW_OPEN_C = '#ifdef RADIUS_HAVE_VEC'
assert txt.count(OLD_OPEN_C) == 2, txt.count(OLD_OPEN_C)
txt = txt.replace(OLD_OPEN_C, NEW_OPEN_C)
txt = txt.replace('#endif  // !RADIUS_IOMODE && !__aicore__（= 真机构建）', '#endif  // RADIUS_HAVE_VEC')

out = txt.encode('utf-8')
assert b'\r\n' not in out
io.open(P, 'wb').write(out)

t2 = out.decode('utf-8')
print('字节 =', len(out), '行数 =', t2.count('\n') + 1)
pre, post = t2.split('// ======== [CORE-BEGIN] ========')
print('CORE 之前有 #define RADIUS_HAVE_VEC :', '#define RADIUS_HAVE_VEC' in pre)
print('CORE 段内 #define RADIUS_HAVE_VEC :', '#define RADIUS_HAVE_VEC' in post)
for i, ln in enumerate(t2.split('\n'), 1):
    if 'RADIUS_HAVE_VEC' in ln:
        print('  %4d %s' % (i, ln.strip()[:90]))
