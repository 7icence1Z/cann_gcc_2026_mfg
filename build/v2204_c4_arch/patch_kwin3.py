#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2204-c4-kwin 补丁第三段：
  F) `az` 提到 qp 循环**外面** —— 否则 `qp>0` 的查询块会退回 `az = al`（窗口只覆盖第一个块）。
     探针仍只在 `qp == 0` 跑（每格一次）。
  G) 两处注释错字（压稦 -> 压紧、拄自 -> 抄自）。
"""
import hashlib
import os
import sys

KP = os.path.join(r"D:\cann_gcc_2026_mfg", "ops", "radius",
                  "v2204-c4-kwin", "op_kernel", "radius.cpp")
with open(KP, "r", encoding="utf-8", newline="") as f:
    s = f.read()
print("[read] %d B md5=%s CRLF=%d" % (len(s.encode("utf-8")),
                                      hashlib.md5(s.encode("utf-8")).hexdigest(), s.count("\r\n")))

# ---- F1: 把 `int32_t az = (int32_t)al;` 从 qp 循环内提到循环外
F1_OLD = ('            const bool kwOk = (!f16s) && (!kW) && (!useHalo) && spOK && (al >= 128u)\n'
          '                              && (kk > 0) && ((int32_t)kk <= 512);\n'
          '            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {\n')
F1_NEW = ('            const bool kwOk = (!f16s) && (!kW) && (!useHalo) && spOK && (al >= 128u)\n'
          '                              && (kk > 0) && ((int32_t)kk <= 512);\n'
          '            int32_t az = (int32_t)al;   // [v2204 \u00b7 KWIN] \u626b\u63cf\u7a97\u53e3\uff08\u6574\u683c\u4e00\u4e2a\uff0c'
          '\u8de8\u67e5\u8be2\u5757\u590d\u7528\uff09\n'
          '            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {\n')

# ---- F2: 删掉循环内那句重复声明
F2_OLD = ('                int32_t az = (int32_t)al;\n'
          '                if (kwOk && (qp == 0)) {\n')
F2_NEW = ('                if (kwOk && (qp == 0)) {\n')

G_OLD1 = '\u53ea\u538b\u7a26\u7a97\u53e3\u5185\u7684\u547d\u4e2d'      # 压稦
G_NEW1 = '\u53ea\u538b\u7d27\u7a97\u53e3\u5185\u7684\u547d\u4e2d'      # 压紧
G_OLD2 = '\u9010\u5b57\u62c4\u81ea'                                     # 拄自
G_NEW2 = '\u9010\u5b57\u6284\u81ea'                                     # 抄自

out = s
for tag, old, new in (("F1", F1_OLD, F1_NEW), ("F2", F2_OLD, F2_NEW),
                      ("G1", G_OLD1, G_NEW1), ("G2", G_OLD2, G_NEW2)):
    c = out.count(old)
    if c != 1:
        print("FATAL: patch %s anchor count = %d (expect 1)" % (tag, c))
        sys.exit(1)
    out = out.replace(old, new)
    print("[patch %s] ok" % tag)

assert "\r\n" not in out
with open(KP, "w", encoding="utf-8", newline="\n") as f:
    f.write(out)
print("[write] %d B  (+%d)  md5=%s"
      % (len(out.encode("utf-8")), len(out.encode("utf-8")) - len(s.encode("utf-8")),
         hashlib.md5(out.encode("utf-8")).hexdigest()))
