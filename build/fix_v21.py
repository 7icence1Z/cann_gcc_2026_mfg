# -*- coding: utf-8 -*-
"""修 v21 的 seg 字段默认值，并追加探针声明。"""
import io
from pathlib import Path

k = Path(r'ops\radius\v21\op_kernel\radius.cpp')
s = k.read_text(encoding='utf-8')
old = '    bool seg;        // [v21] ignore_same_index 为真 ⇒ 走"分 batch + 批内对角线剔除"分支'
assert old in s
s = s.replace(old, '    bool seg = false;  // [v21] ignore_same_index 为真 ⇒ 走"分 batch + 批内对角线剔除"分支\n'
                   '                       //   默认 false：本地模拟器不过 SetTiling，必须显式初始化（v21 首次本地就是漏了这个）', 1)
k.write_text(s, encoding='utf-8', newline='\n')

n = Path(r'ops\radius\v21\NOTES.md')
n.write_text(n.read_text(encoding='utf-8') + """

---

## v21 探针声明：ignore_same_index 为真时切批

### 预期

- **用例 1（ign = false）：Pass，逐位不变。** `seg = false` ⇒ 窗口仍是全量 `[0, N)`、剔除仍是 `j == i`，
  与已经 Pass 的 v12 完全同一条代码路径。
- **本地对拍：519 用例里 64 处不一致（与 v12 读数相同）。** 因为本地模拟器直接构造 `RadiusCoreArgs`、
  **不经过 `SetTiling`**，`seg` 恒为默认 false ⇒ 本地根本走不到新分支。
  这 64 处是参考实现用「批内窗口」而 v12/v21 非 ign 分支用「全量窗口」造成的既有差异，不是本变体引入的回归。
- **用例 2（ign = true）：三种可能**
  - **1.0** ⇒ 假设成立（golden 在 ign 分支切批 + 批内对角线剔除），收工；
  - **低于 0.49375** ⇒ 切批切过头（golden 只在剔除上更严，窗口没换回来）⇒ 下一步试「全量窗 + 批内序号剔除」；
  - **高于 0.49375 但 < 1** ⇒ 切批方向对，但剔除判据还需修（下一步试坐标相等 / 全局序号）。

### 读法

1. 先用用例 1 确认没回归（必须 Pass）。若用例 1 掉 WA ⇒ 说明 `seg` 在真机上也被判成真了
   （`td.ignoreSame` 读值不对），立刻回到 v12 基线。
2. 再看用例 2 的 precision 落在上面哪一档，按对应方向走下一步。
   **判据只看 precision 的移动方向，不看分数**（分数受 tbest 波动影响）。
3. 与 v16 的硬数据交叉：golden 在该用例只填 1095/2400 槽。若切批后我的填充数下降并靠近 1095，
   precision 必然上升——这是本假设最直接的旁证。
""", encoding='utf-8')
print('v21 fixed + NOTES.md updated')
