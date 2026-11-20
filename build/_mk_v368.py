# -*- coding: utf-8 -*-
"""生成 v368-bxone：v361-fp16grid 的**唯一变量** = `RadiusRunRange` 里两条进臂门从
`!a.seg` 松成 `(!a.seg || a.bx == 1)`。

为什么这条等价（写死在注释里，也写死在 NOTES）：
  `a.seg = (bx > 1) || (by > 1)`；c8 是 fp16 + bx == 1 + by > 1 ⇒ 今天 seg=true ⇒ 落逐查询标量链。
  但 `bx == 1` 时 `px = [0, n]`（题面 L267/L268 钉死端点）⇒
    · `i` 落在 y 批 b = 0 之外（b >= bx）⇒ 标量链把 b 钳回 `bx-1 = 0` ⇒ 窗口 `[px[0], px[1]) = [0, n)`；
    · 尾段「从 xbe 回绕」= `[n, n) ++ [0, 0)` = **空** ⇒ 多出来的槽一律 (-1, -1)。
  ⇒ 输出 = 「[0,n) 升序取前 min(c,K) 个命中，其余槽 (-1,-1)」= **单批语义逐槽等价** ⇒
  可以整段交给第 155 炮 8/8 Pass 过的那两条向量臂（fp32 稠密/门控、fp16 稠密/门控）。

零新增代码段（只改两个布尔条件 + 6 行注释）⇒ 不吃 §5.5 的"加代码惩罚没碰的 shape"。
"""
import os
import re
import shutil
import sys

BASE = "ops/radius/v361-fp16grid"
DST = sys.argv[1] if len(sys.argv) > 1 else "ops/radius/v368-bxone"

COND_F32 = "    if (!FP16 && !a.seg && a.n >= 256) {"
COND_F16 = "    if (FP16 && !a.seg && a.n >= 256) {"
COND_F32_NEW = "    if (!FP16 && (!a.seg || a.bx == 1) && a.n >= 256) {"
COND_F16_NEW = "    if (FP16 && (!a.seg || a.bx == 1) && a.n >= 256) {"

ANCHOR = "#ifdef RADIUS_HAVE_VEC\n    if (!FP16 && !a.seg && a.n >= 256) {"

BLOCK = """\
#ifdef RADIUS_HAVE_VEC
    // [v368 · 第 158 炮] **本发唯一变量**：进臂门从 `!a.seg` 松成 `(!a.seg || a.bx == 1)`。
    //   依据：`seg = (bx > 1) || (by > 1)`；而 `bx == 1` 时 `px = [0, n]`（题面 L267/L268 钉死端点）
    //   ⇒ 任何查询的扫描窗恒为 `[0, n)`（`b >= bx` 的查询被标量链钳回批 0），且「从 xbe = n 回绕」
    //   恒为空 ⇒ 头段 + 全空尾 = **单批语义逐槽等价** ⇒ 可整段交给本包已 8/8 的向量臂。
    //   只影响「x 单批 ∧ y 多批」这一类形状（判题里只有 c8，fp16）；其余 7 格的进臂条件一字不变。
    if (!FP16 && (!a.seg || a.bx == 1) && a.n >= 256) {"""


def main():
    src = os.path.join(BASE, "op_kernel", "radius.cpp")
    with open(src, "r", encoding="utf-8", newline="") as f:
        t = f.read()
    assert "\r" not in t, "base 有 CR"

    # 1) 前向断言：两条件各一次
    assert t.count(COND_F32) == 1, ("fp32 cond count", t.count(COND_F32))
    assert t.count(COND_F16) == 1, ("fp16 cond count", t.count(COND_F16))

    # 2) 唯一的锚点（fp32 条件紧跟 #ifdef）
    assert t.count(ANCHOR) == 1, ("anchor count", t.count(ANCHOR))
    t = t.replace(ANCHOR, BLOCK)

    # 3) fp16 条件
    assert t.count(COND_F16) == 1
    t = t.replace(COND_F16, COND_F16_NEW)

    # 4) 自检
    # 注释块里也提到一次该条件 ⇒ 总出现 3 次（1 注释 + 2 活代码），活代码逐条断言
    assert t.count("(!a.seg || a.bx == 1)") == 3, t.count("(!a.seg || a.bx == 1)")
    assert t.count(COND_F32_NEW) == 1, t.count(COND_F32_NEW)
    assert t.count(COND_F16_NEW) == 1, t.count(COND_F16_NEW)
    assert "!a.seg && a.n >= 256" not in t, "还有未松的旧条件"
    assert "a.bx" in t
    assert "PRINTF" not in t and "getenv" not in t
    for ch in t:
        o = ord(ch)
        assert o >= 0x20 or ch in "\n\t", ("ctrl char", hex(o))
    assert "\r" not in t

    # 5) 落盘（全包复制 + 只替换 kernel）
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(BASE, DST)
    out = os.path.join(DST, "op_kernel", "radius.cpp")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(t)

    # 6) 报告
    kb = len(t.encode("utf-8"))
    with open(src, "rb") as f:
        k0 = len(f.read())
    print("dst      = %s" % DST)
    print("kernel   = %d B (base %d B, delta %+d B)" % (kb, k0, kb - k0))
    print("lines    = %d" % t.count("\n"))
    print("cond32   = %s" % COND_F32_NEW.strip())
    print("cond16   = %s" % COND_F16_NEW.strip())


if __name__ == "__main__":
    main()
