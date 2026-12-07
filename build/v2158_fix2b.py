# -*- coding: utf-8 -*-
"""v2158 刀 2 第二稿：整段预填（结构对齐）+（对齐门内向量区段搬 | 父包标量兜底）。

(a) segA 分支进循环前插入一条 `Duplicate(o1i, -1, tot8i)` + 一道 `V_S`
    —— 取代父包**每查询**一条预填（L2704），且起址 0 / 长度=`tot8i=nq*kk8` ⇒ 32 B 对齐结构性成立；
(b) `alOK` 分支里**删掉**尾补 `Duplicate`（预填已覆盖空槽）；
(c) 兜底分支里**删掉**逐槽写 `-1` 的尾巴（同理），只写命中槽 ⇒ 与父包逐位同成本、不再多写。
"""
import io
import os
import sys

P = os.path.join("ops", "radius", "v2158-us4-deep", "op_kernel", "radius.cpp")
raw = io.open(P, "rb").read()
assert b"\r" not in raw
s = raw.decode("utf-8")


def rep(old, new, n=1):
    global s
    got = s.count(old)
    assert got == n, "锚点命中 %d 次（期望 %d）: %r" % (got, n, old[:70])
    s = s.replace(old, new)


# ---------------- (a) 整段预填 + V_S ----------------
A_OLD = u"""        uint64_t svA[4] = {0, 0, 0, 0};"""
A_NEW = u"""        //   ===== [v2158 · 深 2a] `o1i` 预填：`nq` 条逐查询 ⇒ 1 条整段（**结构对齐**）=====
        //   父包 v2154 在查询循环里**每查询**一条 `Duplicate(o1i[rowOff], -1, kk8)`。
        //   本包改成**每 tile 一次**覆盖本 tile 负责的那几行 `[q0*kk8, (q0+rem)*kk8)`：
        //     ① 起址 = `q0*kk8`、长度 = `rem*kk8`（`kk8 = ceil8(kk)` 恒为 8 的倍数）
        //        ⇒ **基址与长度都是 8 的倍数 = 32 B 对齐结构性成立**（AGENTS §4.1，
        //        这条正是真机 `ACL error 507035` 的判据；本地 shim 不查 ⇒ 只能靠构造保证）；
        //     ② `rem` 条逐查询向量指令降成 **1** 条（`rem` 可达 `nq`）；
        //        注意**不能**提到 tile 循环外做一次整段：`q0` 是 tile 基址，外面一次预填会在
        //        第二个 tile 把**上一个 tile 已发布的行**重新刷成 `-1`（本包第一稿的真 bug）。
        //     ③ 后面无论走"对齐门内的向量区段搬"（`Adds`，同 V pipe 保序、无需屏障）
        //        还是"标量兜底"（下面的 `V_S` 已排干预填），都建立在"整行已经是 -1"之上
        //        ⇒ 空槽不需要任何额外写入。
        Duplicate(o1i[(uint32_t)(q0 * kk8)], (int32_t)-1, (uint32_t)(rem * kk8i));
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);                 // V(整段预填) → S(`segA` 发布的标量槽写)
        uint64_t svA[4] = {0, 0, 0, 0};"""
rep(A_OLD, A_NEW)

# ---------------- (b) alOK 分支：删尾补 ----------------
B_OLD = u"""                if (tot2 < kk8) {
                    Duplicate(o1i[rowOff + (uint32_t)tot2], (int32_t)-1, (uint32_t)(kk8 - tot2));
                }
            } else {"""
B_NEW = u"""                // 空槽已由上面的整段预填铺好 `-1` ⇒ 这里**不需要**尾补
                // （也就没有"尾补起址 `tot2` 非 8 倍数"这条对齐风险）
            } else {"""
rep(B_OLD, B_NEW)

# ---------------- (c) 兜底分支：删逐槽 -1 ----------------
C_OLD = u"""                for (int64_t s = nSl; s < kk8; ++s) {     // 空槽：父包同样逐槽写 -1
                    o1i.SetValue(rowOff + (uint32_t)s, (int32_t)-1);
                }
            }"""
C_NEW = u"""                // 空槽 `[nSl, kk8)` 由整段预填铺好的 `-1` 保持 ⇒ 与父包**逐位同成本**
                (void)nSl;
            }"""
rep(C_OLD, C_NEW)

# ---------------- (d) 修正段首注释里"不再需要预填"的错误说法 ----------------
D_OLD = u"""            //     ③ 否则退回父包的逐槽标量（含空槽补 `-1`，与 v2154 的 `while` 计数逐位等价）
            //        —— c2 崩一次就是 0 分，快 0.2 µs 不值得赌。"""
D_NEW = u"""            //     ③ 否则退回父包的逐槽标量（只写命中槽 `ch+nb+nc` 个，空槽吃整段预填）
            //        —— c2 崩一次就是 0 分，快 0.2 µs 不值得赌。"""
rep(D_OLD, D_NEW)

assert b"\r" not in s.encode("utf-8")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
n = len(io.open(P, "rb").read())
print("新字节 = %d / 行数 = %d" % (n, s.count("\n") + 1))
assert n < 390000
