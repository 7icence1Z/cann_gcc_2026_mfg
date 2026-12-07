# -*- coding: utf-8 -*-
"""v663-nb4k-g1k：决定性的一发 —— 块宽 4096 的门压到 `perCore > 1000`。

证据链（全是判题机读数，基准 v648 = 1301.4 / 905.8 / 413.5）：
- v659（一律 4096）：**c5 800 µs（−11.7%）**、c4 1279（−1.8%），但 c1 +48.8%、c3 +8.7%、c7 +885%；
- v660（门 16000）：c5 +3.0%（没命中）⇒ c5 的 perCore < 16000；
- v662（门 4000，形状无关）：c5 +3.0%（仍没命中）⇒ **c5 的 perCore < 4000**；
- 形状普查：c1 m=75、c2/c8 每核 1 条、c7 m=77、c3 m=23 ⇒ 这些格的 perCore 在 **100~200** 量级。

⇒ 1000 这个门是唯一能把「c5/c4 这一档」与「c1/c3/c7 这一档」分开的量级。c6 的 512 分支仍在前、不动。

预登记判据：
- **成立**：c5 < 850 µs 且 c4 ≤ 1301 且 c7 < 8.5 µs 且 c1 < 9.1 µs ⇒ NB 翻倍可用于 ms 档 ms 格，均分 ~33.2。
- **反证**：c5 仍 ≥ 890 µs ⇒ `v659` 的 800 µs 是窗口/其它副作用，**NB 线关闭**（ms 三格只能靠换算法族）。
- **反证**：c7 再 +800% ⇒ 说明 4096 对 fp16∧D=3 的 UB 账不安全，必须整类排除。
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v648-finegate"
DST = r"ops\radius\v663-nb4k-g1k"
OLD = "3C07DBB271F83C47E8C01EF950782F44"

OLD_NB = """    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                           : (int64_t)GrdChunk<DD>::NB;
"""
NEW_NB = """    // ===== [v663 · 本发唯一变量] 块宽 4096：门 = 每核 k 总量 > 1000 =====
    //   v659（一律 4096）真机给出 c5 **−11.7%**（906→800）、c4 −1.8%，但 c1/c3/c7 被连坐
    //   （+48.8% / +8.7% / +885%）。v660 的门 16000 与 v662 的门 4000 **都没命中 c5**
    //   ⇒ c5 的 perCore < 4000；而 c1/c2/c3/c7 的形状普查给出它们的 perCore 只有百量级。
    //   ⇒ 1000 是能把两档分开的量级。c6 的 `k<64 ∧ D=2 ∧ !fp16 → 512` 分支在前、逐字不动。
    const int64_t perCore = (qs1 - qs0) * a.k;
    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                        : ((perCore > (int64_t)1000) ? (int64_t)4096
                                                    : (int64_t)GrdChunk<DD>::NB);
"""

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, "NOTES.md"))
K = os.path.join(DST, r"op_kernel\radius.cpp")
kb = io.open(K, "rb").read()
assert hashlib.md5(kb).hexdigest().upper() == OLD
s = io.open(K, encoding="utf-8", newline="").read()
assert "\r" not in s
assert s.count(OLD_NB) == 1
s = s.replace(OLD_NB, NEW_NB)
assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
io.open(K, "w", encoding="utf-8", newline="").write(s)
nb = io.open(K, "rb").read()
assert b"\r" not in nb
print("v663-nb4k-g1k md5 =", hashlib.md5(nb).hexdigest().upper(), len(nb), "B (%+d)" % (len(nb) - len(kb)))
