"""2026-11-19 21:1x：把「复盘接线 + 台账第 7 列 + 补回 §4.98」追加成一节对账 G。

为什么单独写成脚本：本段要写大量反引号 Markdown，PowerShell 双引号串会把 ` 当转义符静默毁掉文件
（见 AGENTS.md §7 坑 1c）。一律用 Python 写、写完体检。
"""
import io

P = 'ops/radius/LEDGER.md'

ADD = """
## 2026-11-19 21:1x 对账 K：复盘落盘 + 台账补「用例 3–8」列 + 补回第 128 炮正本

> 触发：用户「复盘的 subagent 已完工，请你认真参考」。复盘正本 =
> [`docs/05-radius-复盘-1of8到7of8-20261120.md`](../../docs/05-radius-复盘-1of8到7of8-20261120.md)（499 行 / 8 节 / 炮 1–129）。

1. **复盘接线**：`docs/05` 已进 [`docs/README.md`](../../docs/README.md) §0 选读表、§1 主文档表（`00 → 05`）与 §5 已知问题；
   [`README.md`](../../README.md) §0（下一步 + 顺序）、§3 目录树；[`AGENTS.md`](../../AGENTS.md) 顶部 🚀 块（下一发 = `v319-spinmeter`）。
2. **台账新增第 7 列 `cases3to8`**（`tools/shots.py` 里的 `_fmt_tail()`，由 `table --tsv --md` 生成）：
   写法 `3-7=PPPPP 8=W0.5@36.291us` —— `P` = Pass、`W<prec>` = WA、`S` = 首败后没回传、其它取状态名前 3 字母，用例 8 另附耗时。
   原因 = 复盘 §8.2 第 2 条 / §8.3 矛盾④：三要素只有「sid + 用例 1 + 用例 2」，于是 **7/8 那一炮在唯一权威表里只显示
   `Pass / Pass`**，而用例 2 Pass 之后每次发射的新信息**全部**落在用例 3–8 上。
   **必须加在最后一列**（不能插在中间）：`tools/semlib.py` 的 `shot_rows()` / `case_readings()` 硬取 `f[:6]` 并把第 6 个字段当 `note`，
   插中间会静默改掉全部下游读数。
   已验：`shots_verify` 仍 `129 / 129`；`semlib` 129 行 / 258 条读数且 `note` 字段仍是 `Wrong Answer`；`decode_shape.py --tsv` 正常。
3. **补回正本与包台账**（复盘 §8.3 矛盾②）：
   - `FIRE_1119.md` 新增 §4.98 = 第 128 炮 `v317-singlex`（sid `6afee84285ad43bbe05c52b2`，`20:14:58`，
     用例 1–7 全 `1`、用例 8 `WA 0.5 36.844 µs`；用例 1 `59.898`、用例 2 `17.353`、用例 3 `4423.595`、用例 4 `135026.827`、
     用例 5 `105274.180`、用例 6 `3392.611`、用例 7 `81.531` µs）。此前这一炮在正本里**零 prose**。
   - [`v316-beyondplain/NOTES.md`](../../ops/radius/v316-beyondplain/NOTES.md) §8 与
     [`v317-singlex/NOTES.md`](../../ops/radius/v317-singlex/NOTES.md) §9 由「待填」补成实数。
4. **下一发（已构建 / 门禁 PASS / 未发射）= [`v319-spinmeter`](../../ops/radius/v319-spinmeter/NOTES.md)**。
   与复盘 §7.4「投毒尺」的先后关系写在该包 NOTES §9：**先普查、再投毒** —— 投毒一旦误中用例 1–7 就会重演第 126 炮的截断。
"""


def main():
    t = io.open(P, encoding='utf-8', newline='').read()
    assert '\r' not in t, 'LEDGER 含 CR'
    assert '对账 K' not in t, '对账 K 已存在，别重复追加'
    out = t.rstrip('\n') + '\n' + ADD
    assert not out.endswith('\n\n')
    io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
    bad = [c for c in out if ord(c) < 0x20 and c not in '\n\t']
    print('bytes %d lines %d crlf %d ctrl %d' % (len(out.encode()), out.count('\n'), out.count('\r'), len(bad)))
    print('tail:', out.splitlines()[-1][:60])


if __name__ == '__main__':
    main()
