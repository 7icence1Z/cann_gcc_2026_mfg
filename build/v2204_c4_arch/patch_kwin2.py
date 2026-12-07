#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2204-c4-kwin 补丁第二段：把批内 `al` 的两处**计数**改成窗口 `az`。

第一段只改了槽宽 `as`；批内还有两处按 `al` 计数：
  D) 距离链 `Adds(tgt[ts*as], src, -y, al)`  —— 不改会**写穿下一个槽**（as=az<al 时越界）
  E) `GatherMask(..., true, (uint32_t)al, ...)` —— 不改就仍扫整池（窗口机制不生效）
"""
import hashlib
import os
import sys

KP = os.path.join(r"D:\cann_gcc_2026_mfg", "ops", "radius",
                  "v2204-c4-kwin", "op_kernel", "radius.cpp")

with open(KP, "r", encoding="utf-8", newline="") as f:
    s = f.read()
print("[read] %d B  md5=%s  CRLF=%d" % (len(s.encode("utf-8")),
                                        hashlib.md5(s.encode("utf-8")).hexdigest(),
                                        s.count("\r\n")))

D_OLD = "                            Adds(tgt[ts * as], src, -y, al);\n"
D_NEW = ("                            Adds(tgt[ts * as], src, -y, (uint32_t)az);"
         "   // [v2204 \u00b7 KWIN] \u8ba1\u6570\u7528\u7a97\u53e3 `az`\uff08\u4e0e `as = az` \u540c\u5bbd\uff0c"
         "\u4e0d\u4f1a\u5199\u7a7f\u4e0b\u4e00\u69fd\uff09\n")

E_OLD = "                                       true, (uint32_t)al, {1, 1, 0, 0}, nhv[tq]);\n"
E_NEW = ("                                       true, (uint32_t)az, {1, 1, 0, 0}, nhv[tq]);"
         "   // [v2204 \u00b7 KWIN] \u53ea\u538b\u7a26\u7a97\u53e3\u5185\u7684\u547d\u4e2d\n")

# 顺手把 `[v2041] 查询维批处理` 注释挪到它真正描述的那一行前面（纯注释顺序整理）
M_OLD = ('                // ===== [v2041] \u67e5\u8be2\u7ef4\u6279\u5904\u7406\uff1a`Tb` \u6761\u67e5\u8be2'
         '\u94fa\u8fdb\u540c\u4e00\u8f6e\u5bbd op\uff08\u5bf9\u9f50 `RadiusCellExactFast`\uff09=====\n'
         '                // ===== [v2204 \u00b7 KWIN] \u7a97\u53e3\u957f\u5ea6 `az`\uff1a'
         '\u6bcf\u683c\u4e00\u6b21\u5355\u67e5\u8be2\u63a2\u9488 =====\n')
M_NEW = ('                // ===== [v2204 \u00b7 KWIN] \u7a97\u53e3\u957f\u5ea6 `az`\uff1a'
         '\u6bcf\u683c\u4e00\u6b21\u5355\u67e5\u8be2\u63a2\u9488 =====\n')

out = s
for tag, old, new in (("D", D_OLD, D_NEW), ("E", E_OLD, E_NEW), ("M", M_OLD, M_NEW)):
    c = out.count(old)
    if c != 1:
        print("FATAL: patch %s anchor count = %d (expect 1)" % (tag, c))
        sys.exit(1)
    out = out.replace(old, new)
    print("[patch %s] ok" % tag)

# `[v2041]` 注释补回到 `laneB` 那行前面
L_OLD = ("                const int32_t as = (az > 0) ? az : 256;"
         "   // [v2204 \u00b7 KWIN] `as = az`\uff08az \u6052 64 lane \u5bf9\u9f50 \u21d2 \u4ecd 32 B \u5bf9\u9f50\uff09\n"
         "                const int32_t laneB = (int32_t)RadiusCsrUB<DD>::pcap;\n")
L_NEW = ("                const int32_t as = (az > 0) ? az : 256;"
         "   // [v2204 \u00b7 KWIN] `as = az`\uff08az \u6052 64 lane \u5bf9\u9f50 \u21d2 \u4ecd 32 B \u5bf9\u9f50\uff09\n"
         "                // ===== [v2041] \u67e5\u8be2\u7ef4\u6279\u5904\u7406\uff1a`Tb` \u6761\u67e5\u8be2\u94fa\u8fdb"
         "\u540c\u4e00\u8f6e\u5bbd op\uff08\u5bf9\u9f50 `RadiusCellExactFast`\uff09=====\n"
         "                const int32_t laneB = (int32_t)RadiusCsrUB<DD>::pcap;\n")
c = out.count(L_OLD)
if c != 1:
    print("FATAL: patch L anchor count = %d" % c)
    sys.exit(1)
out = out.replace(L_OLD, L_NEW)
print("[patch L] ok")

assert "\r\n" not in out
with open(KP, "w", encoding="utf-8", newline="\n") as f:
    f.write(out)
print("[write] %d B  (+%d)  md5=%s"
      % (len(out.encode("utf-8")), len(out.encode("utf-8")) - len(s.encode("utf-8")),
         hashlib.md5(out.encode("utf-8")).hexdigest()))
