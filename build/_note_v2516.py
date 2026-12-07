import hashlib

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2516-tplshape\NOTES.md'

ADD = '''
## §9 lead 发炮前的一处复核修正（必读）

**`ASCENDC_TPL_UINT_DECL` 第二个参数由 `ASCENDC_TPL_2_BW` 改为字面量 `4`。**

- 依据：`refs/ascendc-example-celu/submissions/sohnkee/op_kernel/celu_tiling_key.h`
  **L27–L30** 是 `ASCENDC_TPL_UINT_DECL(schMode, 4, ASCENDC_TPL_UI_LIST, ...)`，
  L46–L48 是 `ASCENDC_TPL_UINT_SEL(schMode, ASCENDC_TPL_UI_LIST, ...)` ——
  **这是本仓唯一一个"真的提交过、真的跑过"的 UINT 轴先例，它用的是字面量 `4`，不是 `ASCENDC_TPL_2_BW`。**
- 全仓 grep `ASCENDC_TPL_2_BW` 只有本包两处（注释 + L50），**没有任何文件用过这个宏名**。
- 本仓第二处 UINT 轴 `ops/radius/v570-scratch-grid/op_kernel/tiling_key_radius.h` L21 也是 `4`。
- ⇒ **改成 `4` 后，这一行与真机先例逐字同形**；`ASCENDC_TPL_UI_LIST` 与 `ASCENDC_TPL_UINT_SEL` 的写法、
  三条 `ASCENDC_TPL_ARGS_SEL` 的分组、键覆盖全部不变。

修正后 `op_kernel/tiling_key_radius.h`：**5 043 B / md5 `25861154be718c03a04f435b30a93f36`**，
CRLF 0、裸 CR 0、控制字符 0、`\\ufffd` 0。包内四个源码合计 **381 677 B**。

**⇒ 这是"本地门禁零校验"那一类风险的唯一可做的事：把不可验证的一行，对齐到唯一一个可验证的先例上。**
'''

p = P
t = open(p, 'rb').read().decode('utf-8').replace('\r\n', '\n')
if '§9 lead 发炮前的一处复核修正' in t:
    print('already')
    raise SystemExit(0)
t = t.rstrip('\n') + '\n' + ADD.replace('\r\n', '\n')
open(p, 'wb').write(t.encode('utf-8'))
b = open(p, 'rb').read()
s = b.decode('utf-8')
ctrl = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('bytes %d lines %d crlf %d ctrl %d fffd %d md5 %s'
      % (len(b), s.count('\n'), s.count('\r\n'), len(ctrl), s.count('\ufffd'), hashlib.md5(b).hexdigest()))
import os
tot = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(os.path.dirname(p)) for f in fs)
print('package total %d B' % tot)
