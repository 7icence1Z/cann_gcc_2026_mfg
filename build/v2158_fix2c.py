# -*- coding: utf-8 -*-
"""把（a）步的预填从「tile 循环外一次整段」改成「每 tile 一次本 tile 行段」。

原因：`uint64_t svA[4]` 在 **tile 循环体内**，第一个 tile 的预填会覆盖 `[0, nq*kk8)`，
第二个 tile 再预填一次 ⇒ 把**上一个 tile 已发布的行**刷回 `-1` ⇒ `PAR-DIFF`
（实测 bn=20/nq=8 全挂、bn=40/nq=4 全过，正是"tile 数 1 vs 2"的分界）。
"""
import io
import os

P = os.path.join("ops", "radius", "v2158-us4-deep", "op_kernel", "radius.cpp")
raw = io.open(P, "rb").read()
assert b"\r" not in raw
s = raw.decode("utf-8")


def rep(old, new):
    global s
    assert s.count(old) == 1, "锚点 %d 次: %r" % (s.count(old), old[:70])
    s = s.replace(old, new)


rep(u"""        //   ===== [v2158 · 深 2a] `o1i` 预填：`nq` 条逐查询 ⇒ 1 条整段（**结构对齐**）=====
        //   父包 v2154 在查询循环里**每查询**一条 `Duplicate(o1i[rowOff], -1, kk8)`。
        //   本包改成进循环前**一次**覆盖 `[0, nq*kk8)`：""",
    u"""        //   ===== [v2158 · 深 2a] `o1i` 预填：`rem` 条逐查询 ⇒ 1 条本 tile 行段（**结构对齐**）=====
        //   父包 v2154 在查询循环里**每查询**一条 `Duplicate(o1i[rowOff], -1, kk8)`。
        //   本包改成**每 tile 一次**覆盖本 tile 负责的那几行 `[q0*kk8, (q0+rem)*kk8)`：
        //   ⚠️ **不能**提到 tile 循环外做一次整段：`q0` 是 tile 基址，外面一次预填会在第二个
        //   tile 把**上一个 tile 已发布的行**重新刷成 `-1`（本包第一稿的真 bug，实测 bn=20
        //   全挂 / bn=40 全过 —— 差别就是 tile 数 2 vs 1）。""")

rep(u"""        //     ① 起址 = 0、长度 = `tot8i = nq*kk8`（`kk8 = ceil8(kk)` 恒为 8 的倍数）""",
    u"""        //     ① 起址 = `q0*kk8`、长度 = `rem*kk8`（`kk8 = ceil8(kk)` 恒为 8 的倍数）""")

rep(u"""        //     ② `nq` 条向量指令降成 1 条；""",
    u"""        //     ② `rem` 条逐查询向量指令降成 **1** 条（`rem` 可达 `nq`）；""")

rep(u"""        Duplicate(o1i, (int32_t)-1, (uint32_t)tot8i);""",
    u"""        Duplicate(o1i[(uint32_t)(q0 * kk8)], (int32_t)-1, (uint32_t)(rem * kk8i));""")

assert b"\r" not in s.encode("utf-8")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("bytes =", os.path.getsize(P))
