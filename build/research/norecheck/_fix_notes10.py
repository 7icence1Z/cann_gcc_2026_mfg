import io

p = 'ops/radius/v340-gridgm/NOTES.md'
s = io.open(p, 'r', encoding='utf-8').read()
i = s.index('* **门禁**（`python -B tools/pre_submit.py')
j = s.index('## 11. 候选')

new = """* **门禁**：`python -B tools/pre_submit.py ops/radius/v340-gridgm --base ops/radius/v332-gridtile-fp32` ⇒ **`RESULT: PASS 可以提交`**
  ```
  OK [S1] pack_gate PASS（--strict-warn）
  OK [S2] 8 文件齐备，合计 104620 B
  OK [S3] 相对 v332-gridtile-fp32 变化 2 个文件: NOTES.md, op_kernel/radius.cpp
  OK [S6] 实现语义 = wrap-attr-global-scan-beyondclamp
  OK [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 wrap-attr-global-scan-beyondclamp ⇒ 不阻断
  ```
  `S4` 的 64/519 与 v332 **逐项相同**（那 64 项是 hostsim 内置参考的"题面字面窗"假设与定案语义的已知分歧，由 S6 精确格豁免）。

---

## 10. ⚠️ 门禁的 `S4` 有一个**控制台码页陷阱**（与本包无关，但会假报失败）

在 **GBK 码页（cp936）** 下直接跑门禁，`S4` 会打印 **`FAIL [S4] 本地模拟器没有输出汇总（编译失败？）`**。
**这不是编译失败**：`pre_submit.py` 用文本模式抓子进程 stdout，而模拟器输出是 UTF-8，
在 cp936 控制台下被解成乱码 ⇒ 汇总行正则 `[0-9]+ 用例, [0-9]+ 处不一致` 匹配不到。
**同一现象在我从没碰过的只读包上一样复现**（`ops/radius/v336-norecheck` ⇒ 也是 `FAIL [S4]`，S1/S2/S3/S6 全 OK）⇒ 与本包无关。

**绕过办法（不改任何文件，两条环境变量）**：
```
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
python -B tools/pre_submit.py ops/radius/v340-gridgm --base ops/radius/v332-gridtile-fp32    # ⇒ RESULT: PASS
```
（等价：`chcp 65001` 后再跑。我这边 `chcp` = 936，所以第一次跑假挂了；带 UTF-8 模式复跑即 PASS。）

"""
s = s[:i] + new + s[j:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
d = io.open(p, 'rb').read()
print('bytes', len(d), 'crlf', d.count(b'\r\n'))
