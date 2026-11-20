# -*- coding: utf-8 -*-
# [v326] 把真机专用段的条件编译从 RADIUS_IOMODE 换成「RADIUS_IOMODE 或 __aicore__ 任一存在即排除」。
#   原因：tools/radius_hostsim.py 有 3 个构建臂（io / half / 主 sim），只有 io 臂打了 -DRADIUS_IOMODE；
#   而三臂的 PRELUDE 都把 `__aicore__` 定义成空宏（L65），真机构建里它是 ccec 关键字、不是宏
#   ⇒ `defined(__aicore__)` 恰好只在宿主模拟里为真。这样不必改共享工具，也不会让真机构建失效。
import io, sys
sys.stdout.reconfigure(encoding='utf-8')

P = r'ops\radius\v326-vecgate\op_kernel\radius.cpp'
raw = io.open(P, 'rb').read()
assert b'\r\n' not in raw, 'CRLF!'
txt = raw.decode('utf-8')

OLD_OPEN = '#ifndef RADIUS_IOMODE\n'
NEW_OPEN = ('// [v326] 宿主模拟判别：`RADIUS_IOMODE`（radius_hostsim 的 io 臂）或 `__aicore__`\n'
            '//   （radius_hostsim 的 PRELUDE 把它 #define 成空宏，L65）任一存在 ⇒ 这是本地模拟、整段排除；\n'
            '//   真机构建里 `__aicore__` 是 ccec 关键字而不是宏 ⇒ 本段才编进来。\n'
            '#if !defined(RADIUS_IOMODE) && !defined(__aicore__)\n')
OLD_CLOSE = '#endif  // RADIUS_IOMODE\n'
NEW_CLOSE = '#endif  // !RADIUS_IOMODE && !__aicore__（= 真机构建）\n'

assert txt.count(OLD_OPEN) == 2, txt.count(OLD_OPEN)
assert txt.count(OLD_CLOSE) == 1
assert txt.count('#endif\n') >= 1
# 第二处 #endif（分派那段）是无注释形态，单独换
assert '\n#endif\n    // [v325] 单批' in txt
txt = txt.replace(OLD_OPEN, NEW_OPEN)
txt = txt.replace(OLD_CLOSE, NEW_CLOSE)
txt = txt.replace('\n#endif\n    // [v325] 单批',
                  '\n#endif  // !RADIUS_IOMODE && !__aicore__（= 真机构建）\n    // [v325] 单批')

out = txt.encode('utf-8')
assert b'\r\n' not in out
io.open(P, 'wb').write(out)
print('已改；字节数 =', len(out), ' 行数 =', txt.count('\n') + 1)
for i, ln in enumerate(txt.split('\n'), 1):
    if 'RADIUS_IOMODE' in ln or '__aicore__' in ln and ln.lstrip().startswith('#if'):
        print(' ', i, ln[:100])
