# -*- coding: utf-8 -*-
"""向 FIRE_1118.md 追加 §4.49（复打 v267 / 第 38 炮）。用 write 工具生成本脚本是为了避免
PowerShell 反引号转义毁 Markdown（AGENTS.md §7 1c）。"""
import io

BLOCK = u"""
### §4.49 第 38 炮 `v267-onecorerep`（2026-11-18 16:47:19，sid `6afd661785ad43bbe0cdce1e`）——**TLE，整表被清空；单核复打路线作废**

**预登记**（发炮前写在包 `NOTES.md` §3）：与第 32 炮 `v247-onecore`（`6afd1247…`，10:49:43）
**8 个文件逐字节相同**，`blockDim = 1`，判据是二元：用例 2 再读 `0.81875` ⇒ 输入每炮重抽；
读别的 ⇒ 输入不重抽（摆动出自我方/设备）。

**结果**：`case5 Time Limit Exceeded`，`case1/2/3/4/6/7/8` 全部 `Skipped`（读数被抹掉）。
⇒ **判据没执行，这一发对 §3 的二分零信息。**

**两个新事实（都要改纪律）**：

1. **判题确实会跑到 `case5`。** 第 32 炮同字节在 `case2` 就 WA，`case3–8` 显示 `Skipped`；
   本炮同字节却在 `case5` 超时 ⇒ `Skipped` 是**显示层**给失败之后的用例打的标，**不是"没跑"**。
   ⇒ 不许再用"反正只跑到用例 2"论证某包不会被后面的用例判死。
2. **一个用例 TLE ⇒ 整张用例表清空**（第二次实证；第一次是 §4.35 的 `v249-localone`）。
   ⇒ **`blockDim = 1` 的整包单核设计不能用于测量**：同字节两发，一发读出 `0.81875`、一发全空。
   要单核只能**规模门控**（`n` 与 `n*m` 双阈值），方案见 `build/retro/CORRECTION_1118_16xx.md` §5。

**操作教训**：`cannjudge.py submit --wait` 的 `URLError 10060` 是在**提交成功之后**抛的
（抛在 `query(sid)`），⇒ 断线**不要重发**，先 `shots.py sync` 看新 sid 是否落库（本炮就是这样救回来的）。

**台账**：`build/shotlog.tsv` 已记；包 `NOTES.md` §5 已记；`shots_verify.py` 83/83。
"""


def main():
    p = 'build/overnight/FIRE_1118.md'
    t = io.open(p, encoding='utf-8').read()
    if '§4.49 第 38 炮' in t:
        print('已存在，跳过')
        return
    if not t.endswith('\n'):
        t += '\n'
    io.open(p, 'w', encoding='utf-8', newline='\n').write(t + BLOCK)
    print('已追加 §4.49（%d 字节）' % len(BLOCK))


if __name__ == '__main__':
    main()
