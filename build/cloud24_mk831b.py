# -*- coding: utf-8 -*-
"""cloud24_mk831b.py —— 生成 **破坏性反证包** `v831b-sabotage`。

用途（FACTS §12.5 协议）：`v831-c6` 的 `_suite_vec` PASS 只有在"把这条新量化故意改坏、
门禁必须 FAIL"的前提下才算真读数 —— 否则无法排除"分支根本没跑到"。

唯一变量（相对血统 `v810-rowdma2-nof2`）：c6 档常数 **512 -> 32**（32 不是 64 的整数倍、
不足一个向量 repeat）⇒ `al = ceil(valid/64)*64 = 64 > NB = 32`
⇒ 尾部投毒作用域 `[pf, al) = [0,64)` **把刚载入的 32 个点整段覆盖成 1e30**
⇒ 该块内命中数恒 0 ⇒ c6 形状的输出必然与 A 列（标量链）不一致 ⇒ **门禁必须 FAIL**。

用法：python -X utf8 -B build/cloud24_mk831b.py
"""
import hashlib
import os
import shutil
import sys

SRC = os.path.join("ops", "radius", "v810-rowdma2-nof2")
DST = os.path.join("ops", "radius", "v831b-sabotage")
KERNEL = os.path.join("op_kernel", "radius.cpp")

OLD_ONE = "? (int64_t)512\n"
NEW_ONE = "? (int64_t)32\n"
ANCHOR_NB = "    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64))"
COMMENT = """\
    // ===== [v831b · 破坏性反证，**故意改坏**] c6 档块宽 512 -> 32 ==============
    //   32 < 64（不是一个向量 repeat）⇒ `al = ((valid+63)/64)*64 = 64` 而 `NB = 32`
    //   ⇒ 投毒作用域 `[pf, al) = [0,64)` 覆盖掉刚载入的 [0,32) ⇒ 该块命中恒 0
    //   ⇒ 输出必然错。**本包不许发炮**，它只用来证明 v831-c6 的 PASS 走过了这条分支。
"""


def main():
    raw = open(os.path.join(SRC, KERNEL), "rb").read()
    if b"\r\n" in raw:
        raise SystemExit("SRC 含 CRLF")
    text = raw.decode("utf-8")
    src_md5 = hashlib.md5(raw).hexdigest().upper()
    if text.count(OLD_ONE) != 1:
        raise SystemExit("anchor[one] 命中 %d 次" % text.count(OLD_ONE))
    if text.count(ANCHOR_NB) != 1:
        raise SystemExit("anchor[nb] 命中 %d 次" % text.count(ANCHOR_NB))

    out = text.replace(OLD_ONE, NEW_ONE, 1)
    out = out.replace(ANCHOR_NB, COMMENT + ANCHOR_NB, 1)
    blob = out.encode("utf-8")
    if b"\r\n" in blob:
        raise SystemExit("产物含 CRLF")
    if out == text:
        raise SystemExit("没改到东西")

    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    with open(os.path.join(DST, KERNEL), "wb") as f:
        f.write(blob)
    back = open(os.path.join(DST, KERNEL), "rb").read()
    if back != blob:
        raise SystemExit("回读不一致")

    dst_md5 = hashlib.md5(back).hexdigest().upper()
    notes = """# v831b-sabotage —— 破坏性反证包（**故意让门禁 FAIL**，不许发炮）

## 0. 指纹

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v810-rowdma2-nof2`（只读） |
| 血统内核 md5 | `@@SRC_MD5@@` |
| 本包内核 md5 / 字节 | `@@DST_MD5@@` / @@DST_BYTES@@ B |
| 生成器 | `build/cloud24_mk831b.py` |
| 判题 sid | **未发炮（永不发）** |

## 1. 唯一变量

`op_kernel/radius.cpp` L992 同位置：`(int64_t)512` → **`(int64_t)32`**（其余逐字节同血统）。

## 2. 为什么它 FAIL（**实测机制，不是推演**）

实测（下面 §3 的原始输出）：`_suite_vec` **1/29 FAIL**（`ign-d2-n1025`），
`cloud24_mk831_c6ab.py` 的 4 个 c6 形状用例里 **3/4 FAIL**（全是 `segGate` 为真的那三个）。
真实机制：

1. `NB = 32` ⇒ `mkw = LocalTensor<uint32_t>(oMK, NB>>5)` = **0 个字**（L1321），
   而 `al = ((valid+63)/64)*64 = 64` ⇒ `nseg = al>>5 = 2` 段 ⇒ 分段压实按 2 段读掩码，
   **读的是零长度张量** ⇒ 段内命中丢失 ⇒ 分段压实路（判题 c6 若 `m` 大就是它）**必错**。
2. "整块压实"路（`segGate` 假，本地 29 例中 `m ≤ 97` 全是它）**对块宽逐位不敏感**：
   毒值 `Duplicate(c0[pf], 1e30, pfl)` 写在 `Gather` **之前**、且 `GatherMask` 按 `maskCount = nvu` 截断
   ⇒ `pfl = al - pf = 64` 只是把 `[nvu, 64)` 铺成毒值（正是 lsc 的本意），`[0,32)` 随后被 `Gather` 写回真值
   ⇒ 该路仍**逐字节正确**，28 例 PASS。
3. 为什么 `ign-d2-n1025` 例外：它是 29 例里**唯一**同时 `ign=True ∧ same=True`（`m = n`）的用例，
   自剔除路径把整块压实的边界情形压到最紧 ⇒ 掩码/计数一错就立刻在落盘上显形。

⇒ **结论（收窄的口径）**：本反证证明"c6 档分支在本地确实被跑到"（这是 v831-c6 那两条 PASS 有价值的前提），
同时证明"块宽在 ≥64 且 64 对齐时语义自由"（所以 v831-c6 的 512→256 是安全的）。
它**不**证明"任何错常数都会 FAIL" —— 恰恰相反，把一个 64 对齐、≥64 的常数改错，本机门禁**看不见**。

## 3. 判据与原始输出（预登记）

- 判据：`_suite_vec.py v831b-sabotage` 必须 `RESULT: FAIL`，且不一致用例必须属于
  `d=2 / fp32 / k<64 / n≥256 / 单批`（c6 档在本地套件里的替身）⇒ **满足**（`ign-d2-n1025`: d=2, k=16, n=1025）。
- 若它反而 PASS ⇒ 说明 c6 档分支在本地根本到不了 ⇒ v831-c6 的 PASS 必须判为**无效证据**。

```
python -X utf8 -B build\\_suite_vec.py v831b-sabotage
  ign-d2-n1025           A==B: False  首个差异 @ offset 1101
  RESULT: FAIL   (1 个用例不一致 / 共 29)

python -X utf8 -B build/cloud24_mk831_c6ab.py
  A==B（包内 标量链 vs 向量臂） : FAIL  (3/12 不一致  v831b-sabotage: c6like-seg-sparse,c6like-seg-dense,c6like-seg-tail1)
  B==B（跨包 与 v810-rowdma2-nof2 逐字节）   : FAIL  (3/8 不一致  ...同上)
```
""" .replace("@@SRC_MD5@@", src_md5).replace("@@DST_MD5@@", dst_md5).replace(
        "@@DST_BYTES@@", str(len(back)))
    with open(os.path.join(DST, "NOTES.md"), "wb") as f:
        f.write(notes.encode("utf-8"))

    print("SRC  %s  %s  %d B" % (SRC, src_md5, len(raw)))
    print("DST  %s  %s  %d B" % (DST, dst_md5, len(back)))
    print("CRLF in dst = %d" % back.count(b"\r\n"))
    print("RESULT: WROTE v831b-sabotage (NB 512 -> 32, MUST FAIL the gate)")


if __name__ == "__main__":
    sys.exit(main())
