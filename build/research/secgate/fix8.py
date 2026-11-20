# -*- coding: utf-8 -*-
import io

p = 'build/research/secgate/mk_notes.py'
L = io.open(p, encoding='utf-8').read().split('\n')

Q = '\u201c'
R = '\u201d'

# 行 375/376：风险押注（用行号替换，避免引号匹配问题）
i375 = 375 - 1
i376 = 376 - 1
assert L[i375].startswith("w('3. **\u98ce\u9669\u62bc\u6ce8**")
assert L[i376].startswith("w('   \u53ef\u80fd\u51fa\u73b0 \u00a77.2")
L[i375] = ("w('3. **风险押注**：c2/c8 两格 `[0.85, 1.25]`。它们若进新路径、且形状是" + Q + "小 K + 稠密命中" + R + "，')")
L[i376] = ("w('   会出现 §7.2 的整块过扫 ⇒ 允许到 1.25×；**`> 2.0` 算押注落空**（那是 `P/visits` 到我')\n"
           "w('   没算到的那一支），此后不许再拿" + Q + "深坑变快了" + R + "盖过它。')")

# 行 387：B3 触发条件
i387 = 387 - 1
assert L[i387].startswith("w('| **B3**")
L[i387] = ("w('| **B3** | c3/c5/c6 快了，但 c2/c8 变慢 `> 25%`（尤其 `> 2.0×`） | 深坑赢了、小格被"
           + Q + "小 K 早退 + 整块过扫" + R + "咬了（`P/visits` 13–19，§7.2） | 加" + Q + "工作量门" + R
           + "：`a.n * (qs1-qs0) >= 65536` 才进（本发**故意没加**，见 §7.3） |')")

io.open(p, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
print('ok')
