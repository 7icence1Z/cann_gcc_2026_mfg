# -*- coding: utf-8 -*-
"""v659-nb4k：把非 c6 形状的块宽 NB 从 2048 抬到 4096（块访问次数减半）。

依据（dig-ref 的 c4 账）：c4 的成本不是「每对多少 cycle」，而是**每次 2048-lane 块访问 ≈1317 cycle**
的固定价 ⇒ 每查询需要的块访问次数直接决定 c4/c5/c6 的量级。块宽翻倍 ⇒ 次数减半。

为什么不是已闭的 NB 线：
- `v381-nb512` 是把 NB **调小**（512），那会让块数翻倍 ⇒ c4 +98%/c5 +111%，方向相反；
- `v645-nbdispatch` 派发到 4096/3072 时判据里还捆了别的改动（30.77，−0.71），**且是在 v639 之前的基线**上跑的；
- 本包只改这一条三元表达式的默认分支，c6 那条 `512` 分支逐字不动。

风险（写进 NOTES）：NB=4096 让 DD=3+fp16 的 UB 账逼近 188 KB ⇒ `wOK` 变假（只是关攒批，不关向量臂），
若 `ubEnd` 也越界则该格**退回逐查询标量链**（会大幅变慢）。判据据此预先登记。
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v648-finegate"
DST = r"ops\radius\v659-nb4k"
OLD = "3C07DBB271F83C47E8C01EF950782F44"
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, "NOTES.md"))
K = os.path.join(DST, r"op_kernel\radius.cpp")
kb = io.open(K, "rb").read()
assert hashlib.md5(kb).hexdigest().upper() == OLD
s = io.open(K, encoding="utf-8", newline="").read()
assert "\r" not in s

OLD_NB = """    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                           : (int64_t)GrdChunk<DD>::NB;
"""
assert s.count(OLD_NB) == 1
s = s.replace(OLD_NB, """    // ===== [v659 · 本发唯一变量] 块宽 2048 → 4096（c6 那条 512 分支逐字不动）=====
    //   dig-ref 复账：c4 的成本是「每次 2048-lane 块访问 ≈1317 cycle」的**固定价** ⇒ 块访问次数即量级。
    //   块宽翻倍 ⇒ 每查询块数减半 ⇒ 若固定价真是瓶颈，c4/c5 该显著下降。
    //   ⚠️ 代价：UB 账随之翻倍（c/d2/tt/ix/iXB/raw 全是 NB 的线性函数）。`ubEnd > 188 KB` 的闸在任何写之前，
    //   越界只会让**那一格**退回逐查询标量链（大幅变慢），不会算错。预登记判据见 NOTES §3。
    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                           : (int64_t)4096;
""")
assert s.count("(int64_t)4096;") == 1 and "GrdChunk<DD>::NB" not in s
assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
io.open(K, "w", encoding="utf-8", newline="").write(s)
nb = io.open(K, "rb").read()
assert b"\r" not in nb
print("v659-nb4k md5 =", hashlib.md5(nb).hexdigest().upper(), len(nb), "B (%+d)" % (len(nb) - len(kb)))
