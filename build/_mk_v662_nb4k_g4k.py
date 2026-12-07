# -*- coding: utf-8 -*-
"""v662-nb4k-g4k：块宽 4096 的门从 16000/4000+形状限定，改成**只要每核 k 总量 > 4000**。

为什么是这一刀：
- v659（一律 4096）真机：c5 906→**800 µs（−11.7%）**、c4 −1.8%，但 c7 +885%（UB 越界退标量）、c1 +48.8%、c3 +8.7%；
- v660（门 >16000）没命中 c5（c5 逐格 +3.0% = 窗口）⇒ c5 的 `每核查询数 × k` **落在 4000~16000 之间**；
- v661（门 D=2∧>4000）只覆盖 fp32/D=2 ⇒ c4 +0.0%，说明 c4 这一档要么没命中、要么 4096 对它无益。

本包 = 门只看 `perCore > 4000`，不限 dtype/维度；c6 那条 `k<64 ∧ D=2 ∧ !fp16 → 512` 分支**优先且逐字不动**，
所以 c6 不受影响；c7/c1/c2/c3 的 perCore 都在几百量级（c7 m=77 总、c1 m=75、c2/c8 每核 1 条查询）⇒ 维持原值。
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v648-finegate"
DST = r"ops\radius\v662-nb4k-g4k"
OLD = "3C07DBB271F83C47E8C01EF950782F44"

OLD_NB = """    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                           : (int64_t)GrdChunk<DD>::NB;
"""
NEW_NB = """    // ===== [v662 · 本发唯一变量] 块宽 4096：门 = 每核 k 总量 > 4000（形状无关）=====
    //   真机链：v659 一律 4096 ⇒ c5 −11.7% / c4 −1.8%，但 c7 UB 越界退标量 +885%、c1 +48.8%、c3 +8.7%；
    //   v660 门 16000 ⇒ 没命中 c5（+3.0% = 窗口）⇒ c5 的 perCore 在 4000~16000；
    //   v661 门 = D=2∧>4000 ⇒ c4 逐格不变。本包把 dtype/维度限制去掉，只留 4000。
    //   c6 的 512 分支在前、逐字不动 ⇒ c6 行为与 v648 相同。
    const int64_t perCore = (qs1 - qs0) * a.k;
    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                        : ((perCore > (int64_t)4000) ? (int64_t)4096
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
print("v662-nb4k-g4k md5 =", hashlib.md5(nb).hexdigest().upper(), len(nb), "B (%+d)" % (len(nb) - len(kb)))
