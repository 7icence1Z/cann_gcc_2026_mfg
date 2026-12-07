# -*- coding: utf-8 -*-
"""生成 ops/radius/v2389-c4nosp/ —— 从 v2335-us4-fma 整目录复制，只插一行。幂等。"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v2335-us4-fma"
DST = r"ops\radius\v2389-c4nosp"
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

K = os.path.join(DST, "op_kernel", "radius.cpp")
b = io.open(K, "rb").read()
t = b.decode("utf-8").replace("\r\n", "\n")
L = t.split("\n")

ANCHOR = "                spOK = spCal && (al64 <= spNmax);"
hits = [i for i, s in enumerate(L) if s.rstrip() == ANCHOR]
assert len(hits) == 1, hits
i = hits[0] + 1
INS = [
    "                //   ===== [v2389 · 构造性重构] 关掉 c4 签名的整池排序臂 =====",
    "                //   账：整池排序每格要 ~16-20 条向量指令（5xGather + Sort32 x8 + MrgSort x3），",
    "                //   占每核 ~1150 条指令的 40%；而实测每条指令摊 636 cycle、其中 lane 工作只值 97",
    "                //   （build/laneprobe.py，bn=40）=> 按指令数付费，不是按 lane 数付费。",
    "                //   语义：不新增代码路径。spOK=false 后落进包里本来就天天在跑的 !spOK 兜底",
    "                //   （逐查询 GatherMask + bulk 压实 + 标量插入排序），选择变了，结果不变。",
    "                if (DD == 2 && !FP16 && !kW && !haloG && (a.k >= 64)) { spOK = false; }",
]
L[i:i] = INS
t2 = "\n".join(L)
io.open(K, "w", encoding="utf-8", newline="\n").write(t2)

b2 = io.open(K, "rb").read()
t3 = b2.decode("utf-8")
print("kernel  %d B  (+%d)  CRLF=%d FFFD=%d ctrl=%d  md5=%s"
      % (len(b2), len(b2) - len(b), t3.count("\r\n"), t3.count(u"\ufffd"),
         sum(1 for c in t3 if ord(c) < 32 and c not in "\n\t"),
         hashlib.md5(b2).hexdigest()))
for f in ["op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]:
    p = os.path.join(DST, f.replace("/", os.sep))
    bf = io.open(p, "rb").read()
    print("%-34s %d B  md5=%s (应与 v2335 逐字节相同)" % (f, len(bf), hashlib.md5(bf).hexdigest()))
print("插入点 L%d（锚点 L%d）" % (i + 1, hits[0] + 1))
for j in range(i - 1, i + 8):
    print("%5d | %s" % (j + 1, L[j].rstrip()[:150]))
