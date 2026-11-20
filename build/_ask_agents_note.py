# -*- coding: utf-8 -*-
"""在 AGENTS.md 顶部 18:0x 块之后插入 18:5x 撤回块（幂等，LF 保持）。"""
from pathlib import Path

P = Path("AGENTS.md")
raw = P.read_bytes()
print("before: bytes=%d CRLF=%d" % (len(raw), raw.count(b"\r\n")))
t = raw.decode("utf-8")

if "撤回 `v272-ptrend`" in t:
    print("SKIP: 已插入过")
    raise SystemExit(0)

anchor = "\n# 🕐 2026-11-18 10:06"
i = t.find(anchor)
print("anchor at", i)
if i < 0:
    raise SystemExit("anchor not found")

block = """
# 🔵 2026-11-18 18:5x **撤回 `v272-ptrend`：这发不花，改直询两问（[`build/asks/`](build/asks/README.md)）**
>
> 用户判据（已复核，成立）：`v272` 把 `N/M` 的来源从张量 shape 换成 `ptr` 末项，而题面 **L267** 要求 `ptr_x[Bx] = N`、`ptr_y[By] = M`
> ⇒ **输入合规时该替换恒等（no-op）**；同字节两发已读 `0.7125` / `0.53125`（Δ 0.18125）⇒ 升、降、持平 **三者都无法归因**。
> 且 `M` 在 kernel 里身兼两职：[`op_kernel/radius.cpp:288`](ops/radius/v218-wrapscan/op_kernel/radius.cpp) `o1 = o0 + m*k`（**必须永远用输出 shape 的 `m`**）
> 与 [`L309-310`](ops/radius/v218-wrapscan/op_kernel/radius.cpp) `q0 = m*bid/bn`（**只有这里**可以换成 `ptr` 界）⇒ 两处一起换会让 `row1` 相对 `row0` 错位 `K`；
> 只换一处则两套 `M` 并用；`ptr_x[Bx] > N` 时还会越界读。⇒ 收到的 WA 无法区分「原语义问题」与「探针自造错位」。
>
> **改为两问（页已写好、可整段贴出，期望输出逐槽用 `tools/radius_ref.py` 复算过，`build/_ask_assert.py` = PASS）**
> ① [`ASK_1_ptr_endpoints.md`](build/asks/ASK_1_ptr_endpoints.md)：同一次 TP2 执行内 `Dim(0,x)==ptr_x[Bx]`、`Dim(0,y)==ptr_y[By]` **两个布尔**（不涉点坐标）。
> ② [`ASK_2_semantic_replay.md`](build/asks/ASK_2_semantic_replay.md)：8×2 / 3×2 固定输入（`r=7`、`K=4`、`ptr_x=[0,5,7,8]`、`ptr_y=[0,1,2,3]`），
>    只需回传 `(2,12)` 的 **24 个 `int64`**；四种候选（闭窗/后缀/环绕/全量）**两两不同**；另一例只把 `ptr_x` 改 `[0,5,8]`（`by>bx`）
>    把「越界批整段留空」与「钳到末批」分开（q2 差 8 元素且 `row0` 从 `-1` 变 `2`）—— 这是哨兵窗族 17 炮始终没裁决的 D3。
>
> **顺带复算确认**：golden 的空槽**两行都写 `(-1,-1)`**（`closed` 例查询 1 的 `row0 = 1,1,-1,-1`），与用例 1 的 `v180 = 4218 = 2×2109` 一致
> ⇒ **「`row0` 恒为查询号」只在填满的槽上成立**，引用时不要写成全槽恒真。
>
> **额度：11-18 当日 45/50，剩 5；本轮不发炮。** 若拿不到回放：不要再发哨兵窗（18:0x 已判不可裁决）、不要再发 `v272`；
> `v225`（`<=`→`<`）也不建议 —— 用例 1 一旦被打掉，用例 2 的 `precision` 就不回传，那一发读数为空。
"""

t2 = t[:i] + block + t[i:]
P.write_bytes(t2.encode("utf-8"))
raw2 = P.read_bytes()
bad = [c for c in t2 if ord(c) < 0x20 and c not in "\n\t"]
print("after : bytes=%d lines=%d CRLF=%d ctrl=%d" % (len(raw2), t2.count("\n"), raw2.count(b"\r\n"), len(bad)))
