# -*- coding: utf-8 -*-
"""记 v646-segather 复现炮（第 304 炮）：用户下令立刻重发，确定性复现 WA。"""
import io

SID = "6b04278f85ad43bbe0a562e0"
ROW = "\t".join([
    "304", "2026-11-23 19:47:30", "v646-segather(复现)", SID,
    "用户令「立刻发646」⇒ 同一二进制（内核 md5 逐字节相同 `30E69D71701EDB0982ABB780B3557FE1`）重发，验证 WA 是否偶发",
    "11.280", "—（c1 WA 即全格 Skipped）",
    "c1 Wrong Answer prec=0.950（19:18 那发是 0.953），c1 11.280 µs；**确定性复现 ⇒ 不是偶发、是判错**。"
    "根因定为 `WholeReduceMax` 结果落点：v639 L513/L657-658 自述「落点 2 还是 8 未定、两种都读」，本包只读 `gg[r*8]` ⇒ 门读垃圾 ⇒ 跳掉真有命中的段。"
    "⇒ **该指令单落点写法永久禁用**；分段门改用掩码字标量读（v647，已 8/8 Pass 且新纪录 32.23）",
])
assert "\r" not in ROW
p = r"build\shotlog.tsv"
old = io.open(p, encoding="utf-8", newline="").read()
assert old.endswith("\n")
io.open(p, "w", encoding="utf-8", newline="").write(old + ROW + "\n")
print("shotlog += 1 行（v646 复现）")

N = r"ops\radius\v646-segather\NOTES.md"
ns = io.open(N, encoding="utf-8", newline="").read()
ns += """
## 6. 判题机读数：**两发两 WA，确定性判错**

| 炮 | 时刻 | sid | c1 结果 | c1 µs | 后面 7 格 |
|---|---|---|---|---|---|
| 302 之前一炮 | 19:18:22 | `6b04212485ad43bbe092f160` | **Wrong Answer prec 0.953** | 10.877 | 全 Skipped |
| 用户令复现 | 19:47:30 | `6b04278f85ad43bbe0a562e0` | **Wrong Answer prec 0.950** | 11.280 | 全 Skipped |

**同一二进制（md5 `30E69D71701EDB0982ABB780B3557FE1`）两次都错 ⇒ 不是偶发、是判错。**

### 6.1 根因（已定）

门用 `WholeReduceMax` 出「每 64 lane 最大值」，只读 `gg[s*8]`。而本仓 `v639`（8/8 Pass）在
**L513 / L642-658 自己写着**：

> 「门控读法（**与排布无关**）：`WholeReduceMax` 每次 repeat 落 2 个元素」
> `g00 = gg.GetValue(gb + rb*2)`、`g08 = gg.GetValue(gb + rb*8)` —— **两种都读**。

⇒ 该指令结果落点（`dstRepStride=1` 是按 32 B 块 = 8 元素，还是 dense 逐元素 = 2 元素）**在真机上从未定过**，
v639 靠"两种都读"绕开它。本包只读一种 ⇒ 门读垃圾 ⇒ 随机跳掉真有命中的段 ⇒ 丢命中 ⇒ WA。
本地 shim 把落点固定实现成 8 ⇒ **本地 29 用例全绿对这件事零信息**（AGENTS §7 那条）。

### 6.2 结论（写进纪律）

- **`WholeReduceMax` 单落点写法永久禁用**；要用就必须像 v639 那样两种都读。
- 分段门改用「标量读 32 位掩码字判全零」（与位序无关、无规约指令）⇒ 见 `v647-seggate`：
  **8/8 Pass、prec 全 1、均分 32.23（现纪录）**。
"""
assert not [c for c in ns if ord(c) < 0x20 and c not in "\n\t"]
io.open(N, "w", encoding="utf-8", newline="").write(ns)
print("v646 NOTES §6 已写")
