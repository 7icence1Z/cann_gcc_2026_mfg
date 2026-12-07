#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2204-c4-kwin: 从 v2202-c5-cidfold 复制并打 KWIN 补丁（k-截断扫描窗口）。

只改 op_kernel/radius.cpp 的 RadiusGlobalCSR 阶段 5 `spOK` 臂：
  A) 在 qp 循环前插入适用门 `kwOk`；
  B) 在 `as` 定义处插入「每格一次单查询探针」求窗口长度 `az`，并令 `as = az`；
  C) 在 spOK 臂的逐查询收尾处插入「窗口内命中不足 kk 时的精确标量补尾」。
其余 3 个上传文件逐字节复制。
"""
import hashlib
import os
import shutil
import sys

ROOT = r"D:\cann_gcc_2026_mfg"
SRC = os.path.join(ROOT, "ops", "radius", "v2202-c5-cidfold")
DST = os.path.join(ROOT, "ops", "radius", "v2204-c4-kwin")

FILES = [
    "NOTES.md",
    "op_host/radius.cpp",
    "op_kernel/radius.cpp",
    "op_kernel/radius_tiling.h",
    "op_kernel/tiling_key_radius.h",
]


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


# ---------------------------------------------------------------- 复制
if os.path.isdir(DST):
    shutil.rmtree(DST)
for rel in FILES:
    s = os.path.join(SRC, rel)
    d = os.path.join(DST, rel)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(s, d)
    assert md5(s) == md5(d), rel
print("[copy] %s -> %s  (%d files)" % (SRC, DST, len(FILES)))

KP = os.path.join(DST, "op_kernel", "radius.cpp")
with open(KP, "r", encoding="utf-8", newline="") as f:
    src = f.read()
src_md5 = hashlib.md5(src.encode("utf-8")).hexdigest()
print("[read] op_kernel/radius.cpp  %d B  md5=%s  CRLF=%d"
      % (len(src.encode("utf-8")), src_md5, src.count("\r\n")))
assert "\r\n" not in src, "源文件不是 LF-only，先查清楚"

# ---------------------------------------------------------------- 补丁 A
A_OLD = (
    '            if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }'
    '   // [v2045] 任意长度整池排好\n'
    '            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {\n'
)
A_NEW = (
    '            if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }'
    '   // [v2045] 任意长度整池排好\n'
    '            // ===== [v2204 \u00b7 KWIN] k-\u622a\u65ad\u626b\u63cf\u7a97\u53e3\u7684**\u9002\u7528\u95e8** =====\n'
    '            //   \u5951\u7ea6\uff1a\u8f93\u51fa\u884c = \u8be5\u67e5\u8be2\u5728\u90bb\u57df\u6c60\u91cc\u6309 j \u5347\u5e8f\u7684\u524d `kk` \u4e2a\u547d\u4e2d\uff1b'
    '\u6c60\u5df2\u7531 `RadiusSortPoolG` \u6309 j \u5347\u5e8f\u6392\u597d\uff08\u586b\u5145\u69fd\u5728\u5c3e\u90e8\uff09\u3002\n'
    '            //   \u21d2 \u626b\u63cf\u53ea\u9700\u8986\u76d6\u5230\u300c\u7b2c kk \u4e2a\u547d\u4e2d\u300d\u4e3a\u6b62\u3002\u6c60\u957f `al` \u5e38'
    '\u8fdc\u5927\u4e8e\u8be5\u70b9\uff08c4\uff1a`al`=512\u3001\u5168\u6c60\u547d\u4e2d\u2248161\u3001\u524d 64 \u4e2a\u547d\u4e2d\u5e73\u5747\u843d\u5728\u524d'
    ' ~200 lane\uff09\u21d2 \u5c11\u626b\u7684\u90a3\u4e00\u6bb5\u662f**\u767d\u626b**\uff08c4 \u8fc7\u626b\u6bd4 2.86\u00d7\uff09\u3002\n'
    '            //   \u95e8\uff1a\u4ec5\u5f53\u6574\u6c60\u5df2\u6392\u597d\uff08`spOK`\uff09\u3001fp32 \u6c60\uff08`f16s` \u662f\u534a\u7cbe\u5ea6'
    '\u88c5\u586b\u8def\u5f84\uff09\u3001\u884c\u65e0\u57ab\u5b58\uff08`!kW` \u21d2 `kk8==kk`\uff09\u3001\n'
    '            //   \u975e halo \u81c2\u3001\u6c60\u957f \u2265 128\uff08\u592a\u77ed\u4e0d\u503c\u5f97\u63a2\u9488\uff09\u3001`kk` \u6709\u9650'
    '\uff08\u2264512\uff09\u65f6\u542f\u7528\u3002\u4efb\u4e00\u6761\u4e0d\u6ee1\u8db3 \u21d2 `az = al`\uff0c\u4e0e\u7236\u5305**\u9010\u5b57\u8282\u540c\u6784**\u3002\n'
    '            const bool kwOk = (!f16s) && (!kW) && (!useHalo) && spOK && (al >= 128u)\n'
    '                              && (kk > 0) && ((int32_t)kk <= 512);\n'
    '            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {\n'
)

# ---------------------------------------------------------------- 补丁 B
B_OLD = (
    '                const int32_t as = (al > 0u) ? (int32_t)al : 256;'
    '   // [v2177] `as = al`\uff08al64 \u6052 64 lane \u5bf9\u9f50 \u21d2 \u4ecd 32 B \u5bf9\u9f50\uff09\n'
)
B_NEW = (
    '                // ===== [v2204 \u00b7 KWIN] \u7a97\u53e3\u957f\u5ea6 `az`\uff1a\u6bcf\u683c\u4e00\u6b21\u5355\u67e5\u8be2\u63a2\u9488 =====\n'
    '                //   \u4e09\u4e2a\u91cf\uff1a`nhF` = \u5168\u6c60\u547d\u4e2d\u6570\uff08\u7b2c\u4e8c\u6b21 GatherMask count=al\uff09\uff1b\n'
    '                //   `nhH` = \u524d `alb` lane \u7684\u547d\u4e2d\u6570\uff08count=alb\uff09\uff1b`alb = round64(al/2)`\u3002\n'
    '                //   \u5b9a\u7a97\u53e3\uff1a\u8ba9\u7a97\u53e3\u5185**\u671f\u671b\u547d\u4e2d** = 1.5\u00b7kk \u21d2 az = al\u00b7(3kk)/(2\u00b7nhF)\uff0c'
    '\u5411\u4e0a\u5bf9\u9f50\u5230 64\u3002\n'
    '                //   \u75c5\u6001\u5e8f\u5b88\u536b\uff1a\u82e5\u524d\u4e00\u534a\u7684\u547d\u4e2d\u5bc6\u5ea6 < \u5168\u6c60\u5bc6\u5ea6\u7684 70%\uff0c'
    '\u8bf4\u660e\u6c60\u4e0d\u662f\u300c\u7a7a\u95f4\u968f\u673a\u5e8f\u300d\u800c\u662f\u6309\u7a7a\u95f4\u6709\u5e8f \u21d2 \u7a97\u53e3\u524d\u7f00\u4f1a\u504f\u7a00\uff0c'
    '\u76f4\u63a5\u9000\u56de `az = al`\u3002\n'
    '                int32_t az = (int32_t)al;\n'
    '                if (kwOk && (qp == 0)) {\n'
    '                    const float qwx = u.qcb.GetValue(0u);\n'
    '                    const float qwy = u.qcb.GetValue((uint32_t)RadiusCsrUB<DD>::qblk);\n'
    '                    const float qwz = (DD == 3) ? u.qcb.GetValue((uint32_t)(2 * RadiusCsrUB<DD>::qblk)) : 0.0f;\n'
    '                    LocalTensor<float> pw = u.dd;\n'
    '                    LocalTensor<float> tw = u.tmp;\n'
    '                    PipeBarrier<PIPE_V>();                  // \u6392\u6c60(V) -> \u63a2\u9488(V) \u8bfb\u540c\u4e00\u6bb5\u6c60\n'
    '                    for (int32_t d = 0; d < DD; ++d) {\n'
    '                        auto srcP = (d == 0) ? u.ppx : ((d == 1) ? u.ppy : u.ppz);\n'
    '                        auto tgtP = (d == 0) ? pw : tw;\n'
    '                        const float yc = (d == 0) ? qwx : ((d == 1) ? qwy : qwz);\n'
    '                        Adds(tgtP, srcP, -yc, al);\n'
    '                        PipeBarrier<PIPE_V>();\n'
    '                        Mul(tgtP, tgtP, tgtP, (uint32_t)al);\n'
    '                        PipeBarrier<PIPE_V>();\n'
    '                        if (d) { Add(pw, pw, tw, (uint32_t)al); PipeBarrier<PIPE_V>(); }\n'
    '                    }\n'
    '                    CompareScalar(u.msk, pw, a.r2, CMPMODE::LE, (uint32_t)al);\n'
    '                    PipeBarrier<PIPE_V>();\n'
    '                    int32_t alb = (((int32_t)al >> 1) + 63) & ~63;\n'
    '                    if (alb < 64) { alb = 64; }\n'
    '                    if (alb > (int32_t)al) { alb = (int32_t)al; }\n'
    '                    LocalTensor<int32_t> dwI = u.dd.template ReinterpretCast<int32_t>();\n'
    '                    LocalTensor<int32_t> pjI = u.ppj.template ReinterpretCast<int32_t>();\n'
    '                    LocalTensor<uint32_t> mkI = u.msk.template ReinterpretCast<uint32_t>();\n'
    '                    uint64_t nhH = 0;\n'
    '                    GatherMask(dwI, pjI, mkI[0], true, (uint32_t)alb, {1, 1, 0, 0}, nhH);\n'
    '                    PipeBarrier<PIPE_V>();\n'
    '                    uint64_t nhF = 0;\n'
    '                    GatherMask(dwI, pjI, mkI[0], true, (uint32_t)al, {1, 1, 0, 0}, nhF);\n'
    '                    PipeBarrier<PIPE_ALL>();                // \u6574\u683c**\u4e00\u6b21** V->S\uff1anhH / nhF \u53ef\u89c1\n'
    '                    const int32_t nhFx = (int32_t)nhF;\n'
    '                    int32_t azT = (int32_t)al;\n'
    '                    if (nhFx > (int32_t)kk) {\n'
    '                        int64_t need = ((int64_t)al) * 3 * kk;\n'
    '                        azT = (int32_t)(need / (2 * (int64_t)nhFx));\n'
    '                        if (azT < 64) { azT = 64; }\n'
    '                        azT = (azT + 63) & ~63;\n'
    '                        if (azT > (int32_t)al) { azT = (int32_t)al; }\n'
    '                        // \u5bc6\u5ea6\u4e00\u81f4\u6027\uff1a\u524d alb \u6bb5\u547d\u4e2d/\u5168\u6c60\u547d\u4e2d \u2248 alb/al\uff08\u5141\u8bb8 30% \u504f\u7a00\uff09\n'
    '                        if (((int64_t)nhH) * (int64_t)al * 10 < ((int64_t)nhFx) * (int64_t)alb * 7) {\n'
    '                            azT = (int32_t)al;\n'
    '                        }\n'
    '                    }\n'
    '                    az = azT;\n'
    '#ifdef RADIUS_PROBE\n'
    '                    RadiusProbeHook(31, (int32_t)nhFx);\n'
    '                    RadiusProbeHook(32, az);\n'
    '#endif\n'
    '                }\n'
    '                const int32_t as = (az > 0) ? az : 256;'
    '   // [v2204 \u00b7 KWIN] `as = az`\uff08az \u6052 64 lane \u5bf9\u9f50 \u21d2 \u4ecd 32 B \u5bf9\u9f50\uff09\n'
)

# ---------------------------------------------------------------- 补丁 C
C_OLD = (
    '                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;\n'
    '                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }\n'
    '                        }\n'
    '                    } else {\n'
)
C_NEW = (
    '                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;\n'
    '                            // ===== [v2204 \u00b7 KWIN] \u7a97\u53e3\u5185\u547d\u4e2d\u4e0d\u8db3 kk \u7684**\u7cbe\u786e\u8865\u5c3e** =====\n'
    '                            //   \u6c60\u6309 j \u5347\u5e8f\uff0c\u6240\u4ee5\u53ea\u9700\u4ece `az` \u7ee7\u7eed\u5f80\u540e\u626b\uff0c\u9047\u5230\u8db3\u591f\u7684\u547d\u4e2d'
    '\u5c31\u505c\u3002\u8bed\u4e49\u4e0e\u7236\u5305\u300c\u626b\u5168\u6c60\u53d6\u524d kk \u4e2a\u547d\u4e2d\u300d**\u9010\u4f4d\u76f8\u540c**\uff1a\n'
    '                            //   \u2460 \u8ddd\u79bb\u8868\u8fbe\u5f0f\u9010\u5b57\u62c4\u81ea `useHalo` \u6807\u91cf\u8def\uff08`dx*dx+dy*dy <= r2`\uff0c\u5df2\u5224\u9898\u8dd1\u8fc7\uff09\uff1b\n'
    '                            //   \u2461 \u81ea\u9009\u8df3\u8fc7\u4e0e `a.ignSame` \u7684 -1e30 \u60e9\u7f5a\u9879\u7b49\u4ef7\uff1b\u2462 `rw[cnt, kk8)` \u4ecd\u4e3a\u6279\u9996 '
    '`Duplicate(u.row32,-1,...)` \u7684 -1\u3002\n'
    '                            //   c4 \u5b9e\u6d4b\u89e6\u53d1\u7387 ~1e-4/\u67e5\u8be2\uff08\u7a97\u53e3\u5b9a\u4f4d\u5df2\u7559 1.5\u00d7 \u4f59\u91cf\uff09\u3002\n'
    '                            if ((az < (int32_t)al) && (nhx < (int32_t)kk)) {\n'
    '                                const float tqx = u.qcb.GetValue((uint32_t)(q + tq));\n'
    '                                const float tqy = u.qcb.GetValue((uint32_t)(RadiusCsrUB<DD>::qblk + q + tq));\n'
    '                                const float tqz = (DD == 3)\n'
    '                                    ? u.qcb.GetValue((uint32_t)(2 * RadiusCsrUB<DD>::qblk + q + tq)) : 0.0f;\n'
    '                                int32_t cnt2 = cnt;\n'
    '                                for (int32_t t5 = az; (t5 < (int32_t)al) && (cnt2 < (int32_t)kk); ++t5) {\n'
    '                                    const int32_t jj5 = (int32_t)u.ppj.GetValue((uint32_t)t5);\n'
    '                                    if (a.ignSame && ((int64_t)jj5 == qi)) { continue; }\n'
    '                                    const float dx5 = u.ppx.GetValue((uint32_t)t5) - tqx;\n'
    '                                    const float dy5 = u.ppy.GetValue((uint32_t)t5) - tqy;\n'
    '                                    float dd5 = dx5 * dx5 + dy5 * dy5;\n'
    '                                    if (DD == 3) {\n'
    '                                        const float dz5 = u.ppz.GetValue((uint32_t)t5) - tqz;\n'
    '                                        dd5 += dz5 * dz5;\n'
    '                                    }\n'
    '                                    if (dd5 <= a.r2) { rw.SetValue((uint32_t)cnt2, jj5); ++cnt2; }\n'
    '                                }\n'
    '                                pCN[(uint32_t)qi] = (float)(int32_t)cnt2;\n'
    '#ifdef RADIUS_PROBE\n'
    '                                RadiusProbeHook(33, (int32_t)cnt2);\n'
    '#endif\n'
    '                            }\n'
    '                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }\n'
    '                        }\n'
    '                    } else {\n'
)

out = src
for tag, old, new in (("A", A_OLD, A_NEW), ("B", B_OLD, B_NEW), ("C", C_OLD, C_NEW)):
    cnt = out.count(old)
    if cnt != 1:
        print("FATAL: patch %s anchor count = %d (expect 1)" % (tag, cnt))
        sys.exit(1)
    out = out.replace(old, new)
    print("[patch %s] ok" % tag)

assert "\r\n" not in out
with open(KP, "w", encoding="utf-8", newline="\n") as f:
    f.write(out)

new_md5 = hashlib.md5(out.encode("utf-8")).hexdigest()
print("[write] op_kernel/radius.cpp  %d B  (+%d)  md5=%s  lines=%d"
      % (len(out.encode("utf-8")), len(out.encode("utf-8")) - len(src.encode("utf-8")),
         new_md5, out.count("\n")))

# 4 个上传文件体积
tot = 0
for rel in ("op_host/radius.cpp", "op_kernel/radius.cpp",
            "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
    p = os.path.join(DST, rel)
    sz = os.path.getsize(p)
    tot += sz
    print("  %8d B  %s" % (sz, rel))
print("[size] upload total = %d B  (limit 390000)  %s"
      % (tot, "OK" if tot < 390000 else "TOO BIG"))
