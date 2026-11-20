# -*- coding: utf-8 -*-
import io

p = 'build/research/secgate/mk_notes.py'
s = io.open(p, encoding='utf-8', newline='').read()

Q = '\u201c'   # 左双引号
R = '\u201d'   # 右双引号

# 1) §4 风险注释补一条尾巴
old = "w('* 若 §3.2 的**分解乙**成立（`arm = 1.46`），三格会落在 **1.0–1.46×** 变慢区 ⇒ 见 §7.9。')"
new = ("w('* 若 §3.2 的**分解乙**成立（`arm = 1.46`），三格会落在 **1.0–1.46×** 变慢区 ⇒ 见 §7.9。')\n"
       "w('* **c2/c8 的下行尾巴**：若它们其实是" + Q + "小 K + 早退" + R + "（`P/visits ≈ 13`），真机 `arm` 下会到 **4–5×**')\n"
       "w('  （§6.3/§7.2）。`[0.85, 1.25]` 是**主押注**，`> 2.0` 明确算**落空** ⇒ 走 §5 B3 的工作量门。')")
print('1:', s.count(old))
if s.count(old) != 1:
    raise SystemExit('MISS 1')
s = s.replace(old, new)

# 2) §4.1 第 3 条补落空阈值
old2 = ("w('3. **风险押注**：c2/c8 两格 `[0.85, 1.25]`。它们若进新路径、且形状是" + Q + "小 K + 稠密命中" + R + "，')\n"
        "w('   可能出现 §7.2 的整块过扫（本地成本模型实测最坏 1.19×）⇒ 允许到 1.25×。')")
new2 = ("w('3. **风险押注**：c2/c8 两格 `[0.85, 1.25]`。它们若进新路径、且形状是" + Q + "小 K + 稠密命中" + R + "，')\n"
        "w('   会出现 §7.2 的整块过扫 ⇒ 允许到 1.25×；**`> 2.0` 算押注落空**（那是 `P/visits` 到我')\n"
        "w('   没算到的一支），此后不许再拿" + Q + "深坑变快了" + R + "盖过它。')")
print('2:', s.count(old2))
if s.count(old2) != 1:
    raise SystemExit('MISS 2')
s = s.replace(old2, new2)

# 3) §5 B3 触发条件
old3 = ("w('| **B3** | c3/c5/c6 快了，但 c2/c8 变慢 > 25% | 深坑赢了、小格被固定开销"
        "（`idx` 表 1024 次 `SetValue` + 整块过扫）咬了 |")
new3 = ("w('| **B3** | c3/c5/c6 快了，但 c2/c8 变慢 `> 25%`（尤其 `> 2.0×`） | 深坑赢了、小格被"
        + Q + "小 K 早退 + 整块过扫" + R + "咬了（`P/visits` 13–19，§7.2） |")
print('3:', s.count(old3))
if s.count(old3) != 1:
    raise SystemExit('MISS 3')
s = s.replace(old3, new3)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok')
