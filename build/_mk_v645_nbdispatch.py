# -*- coding: utf-8 -*-
"""v645-nbdispatch：NB 只在「攒批本来就不开」的格子里变大（4096 / 3072）。

历史：NB 一直被当成一刀切常数 2048；唯一测过的变体是 v381-nb512（**变小**，c6 赢、c4/c5 输一倍）。
**从来没有测过变大**。本包按「攒批是否开」派发：
  - 攒批会开（nq*kk <= WSLOT=4096）⇒ NB 保持 GrdChunk<DD>::NB = 2048 ⇒ 这些格子逐字节不变；
  - 攒批本来就不开（nq*kk > 4096，即 c4/c5 这类大 m 格）⇒ 64 KB 攒批区本来就空着 ⇒
    NB 抬到 D=2 4096 / D=3 3072，页载入/解交错/屏障/压实/写端收尾的**每次调用固定开销减半**。
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v639-duptail"
DST = r"ops\radius\v645-nbdispatch"

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, "NOTES.md"))

K = os.path.join(DST, r"op_kernel\radius.cpp")
kb = io.open(K, "rb").read()
assert hashlib.md5(kb).hexdigest().upper() == "148948B55F0B883E26BCDBD7E89A7F83"
s = io.open(K, encoding="utf-8", newline="").read()
assert "\r" not in s

OLD = """    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                           : (int64_t)GrdChunk<DD>::NB;
"""
assert s.count(OLD) == 1
NEW = """    // ===== [v645 · 本发唯一变量] NB 按「攒批会不会开」派发（只朝**变大**走，历史只测过变小）=====
    //   为什么按攒批派发：nq*kk > WSLOT(4096) 时 `bs` 恒假 ⇒ 那 64 KB 攒批区本来一个字节都不写，
    //   抬 NB 不会挤掉任何在用的缓冲；而页载入 / 解交错 Gather / 每 chunk 的屏障与旗 / 压实 /
    //   写端收尾都是**每次调用一个固定价**，NB 翻倍 ⇒ 这些调用数减半。
    //   为什么不碰其它形状：c1/c3/c6/c7 的 `bs` 可能是开的（m 小、kk 小），抬 NB 会把攒批区挤出去
    //   ⇒ 对它们一律保持 GrdChunk<DD>::NB（2048），逐字节不变。`kk < 64` 的 D=2 格另有 512 专档。
    //   UB 账（按 L1030 的 188 KB 硬闸逐项加过）：D=2/fp32 NB=4096 ⇒ ubEnd≈139 968 B；
    //   D=3/fp16 NB=3072 ⇒ ubEnd≈152 000 B。两者都 < 188 KB，且都不开攒批（wEnd 超闸是**预期**，
    //   只是让 `wOK` 为假，正是本包要的），不会 return false 掉回标量全扫。
    const int64_t nqAll    = qs1 - qs0;
    const bool    willStage = (nqAll * a.k <= (int64_t)4096);
    const bool    bigNB    = (!willStage) && (a.k >= 64) &&
                             (((DD == 2) && (!FP16)) || ((DD == 3) && (FP16)));
    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                      : (bigNB ? (int64_t)((DD == 3) ? 3072 : 4096)
                               : (int64_t)GrdChunk<DD>::NB);
"""
s = s.replace(OLD, NEW)
assert s.count("v645 · 本发唯一变量") == 1
assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
io.open(K, "w", encoding="utf-8", newline="").write(s)
nb = io.open(K, "rb").read()
print("new md5 =", hashlib.md5(nb).hexdigest().upper(), len(nb), "B  (+%d B)" % (len(nb) - len(kb)))
