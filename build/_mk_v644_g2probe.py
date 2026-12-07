# -*- coding: utf-8 -*-
"""v644-g2probe：在逐查询内层把 GatherMask 再压一遍（结果丢到死区），测量压实单价。

- 输出逐字节不变 ⇒ 应当 8/8 Pass（第二份结果没人读）。
- 读数口径：Δ = t(v644) − t(v639) = 一次 GatherMask 的单价 × (query × chunk) 对数。
- fail-closed：bs == true 时 [oW0, wEnd) 是攒批槽，探针整体跳过。
- tensor 构造形态逐字来自 v641-qtile（真机 8/8 Pass 已证）。
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v639-duptail"
DST = r"ops\radius\v644-g2probe"

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, "NOTES.md"))

K = os.path.join(DST, r"op_kernel\radius.cpp")
kb = io.open(K, "rb").read()
assert hashlib.md5(kb).hexdigest().upper() == "148948B55F0B883E26BCDBD7E89A7F83"
print("base md5 =", hashlib.md5(kb).hexdigest().upper(), len(kb), "B")

s = io.open(K, encoding="utf-8", newline="").read()
assert "\r" not in s

# ---- 锚点：GatherMask 之后那条 PIPE_ALL + 紧跟的 cntq 读（唯一）----
ANCH = """                PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 → 标量读 sel（与 v355 同位同形态）
                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
"""
assert s.count(ANCH) == 1, s.count(ANCH)

INS = """                PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 → 标量读 sel（与 v355 同位同形态）
                // ===== [v644 · 本发唯一变量] 压实单价探针：同一份入参再压一次，结果丢进死区 =====
                //   为什么：c4/c5/c6 现在 11~14× 落后，而「修空间索引」只有在**压实/扫描**占大头时才划算；
                //   历史上三个内层变体（query-tile / 写端攒批 / 屏障换旗）都只动到 1% ⇒ 必须先量出压实占比。
                //   死区：[oW0, wEnd) 这 64 KB 攒批双槽，bs == false 时整段是空的（v641 同口径）；
                //   bs == true（小 m 格）时它是攒批槽 ⇒ 探针整段跳过（fail-closed，行为与 v639 逐字节相同）。
                //   输出不变：selvx 与 selx 从不被读 ⇒ 8/8 Pass 前提。
                if (!bs) {
                    const uint32_t gxOff = (uint32_t)wEnd - (uint32_t)(NB * (int64_t)4);
                    LocalTensor<int32_t> selx(TPosition::VECCALC, gxOff, (uint32_t)NB);
                    uint64_t selvx = 0;
                    GatherMask(selx, ix.ReinterpretCast<int32_t>(), mk8.ReinterpretCast<uint32_t>(), true,
                               (uint32_t)nvu, {1, 1, 0, 0}, selvx);
                }
                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
"""
s = s.replace(ANCH, INS)
assert s.count("v644 · 本发唯一变量") == 1
assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
io.open(K, "w", encoding="utf-8", newline="").write(s)
nb = io.open(K, "rb").read()
print("new md5 =", hashlib.md5(nb).hexdigest().upper(), len(nb), "B  (+%d B)" % (len(nb) - len(kb)))
