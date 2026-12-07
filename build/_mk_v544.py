# -*- coding: utf-8 -*-
"""v544-cvidx: the two per-core byte-offset table loops in the two vector gate-scan arms
    (`RadiusVecGateScan` fp32 @L565-567, `RadiusVecGateScanHalf` fp16 @L751-753) are rebuilt
    with vector primitives instead of `VEC_CH` (=1024) scalar `idx.SetValue(e, e*(DD*4))` writes.

UNIQUE VARIABLE = **only the construction method of those two table loops**. Table content must
stay element-identical (`e * (DD*4)` for e in [0, VEC_CH)), the tensor type stays
`LocalTensor<uint32_t>`, and nothing else (UB offsets / VEC_CH / chunk loop / Gather form /
write side) is touched.

Priority order demanded by the brief (cheapest-risk first, fall through only if it will not compile):
  PATH 1 = all-float: CreateVecIndex -> Cast(float) -> Muls(float DD*4) -> Cast(back to int32)
  PATH 2 = int32:     ReinterpretCast<int32_t> -> CreateVecIndex -> Muls(int32_t DD*4)
  PATH 3 = copy verbatim from the real-machine-proven site in `RadiusVecGateScan` (v326/v344)

`PATH` below records which one actually produced this package (see NOTES.md).
"""
import hashlib
import io
import os
import shutil
import sys

SRC = "ops/radius/v511-f2cast"
DST = "ops/radius/v544-cvidx"

PATH = 2   # 1 = all-float Cast route; 2 = int32 Muls route (== the v326-vecgate proven form)

# ---------------------------------------------------------------- unique anchors
# fp32 arm: carriage of the [v327] "scalar SetValue" rationale + the loop itself (L560-L567)
A32 = (
    "    // \u5757\u5185\u5b57\u8282\u504f\u79fb\u8868\uff08`Gather` \u7684 `srcOffset`/`srcBaseAddr` **\u90fd\u662f\u5b57\u8282\u57df**\uff1a\n"
    "    //   refs/others/code/op_kernel/linalg_pinv.cpp:63/67\uff0cpinv_pipeline.h:339 \u4e09\u5904\u4e92\u8bc1\uff09\u3002\n"
    "    // [v327] \u7528**\u6807\u91cf SetValue** \u9020\u8868\uff08v133 \u7684\u771f\u673a\u5f62\u6001\uff09\u3002`CreateVecIndex`+`Muls` \u7248\u672c\u5728\n"
    "    //   127.0.0.1 \u4e4b\u5916\u65e0\u5904\u53ef\u9a8c\uff0c\u672c\u53d1\u4e0d\u8d4c\uff1b\u5b83\u662f\u7eaf\u7701\u65f6\u9879\uff081024 \u6b21\u6807\u91cf\u5199 \u2248 \u51e0 \u00b5s\uff09\uff0c\n"
    "    //   \u7b49\u5411\u91cf\u8def\u5f84\u5728\u771f\u673a\u4e0a\u8dd1\u901a\u540e\u518d\u5355\u72ec\u4e00\u53d1\u9a8c\u8bc1\u3002\n"
    "    for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) {\n"
    "        idx.SetValue(e, e * (uint32_t)(DD * 4));\n"
    "    }\n"
)
# fp16 arm: the one-line comment + the same loop (L750-L753)
A16 = (
    "    // \u5757\u5185\u5b57\u8282\u504f\u79fb\u8868\uff1a\u7d22\u5f15 rawF\uff08fp32 \u5e73\u9762\uff09\u21d2 \u6b65\u957f\u4e0e fp32 \u7248**\u5b8c\u5168\u76f8\u540c**\uff08DD*4 \u5b57\u8282\uff09\u3002\n"
    "    for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) {\n"
    "        idx.SetValue(e, e * (uint32_t)(DD * 4));\n"
    "    }\n"
)

# ---------------------------------------------------------------- replacements
# PATH 2: verbatim the form that is already real-machine 8/8 on this very site
#   (v326-vecgate, shotlog 2026-11-20 00:37:05) and that `pinv_pipeline.h:339-343` documents.
BODY2 = (
    "    // [v544-cvidx] **\u672c\u5305\u552f\u4e00\u53d8\u91cf**\uff1a\u8fd9\u5f20\u5b57\u8282\u504f\u79fb\u8868\u4e0d\u518d\u7528 `VEC_CH`(=1024) \u6b21\u6807\u91cf `SetValue`\uff0c\n"
    "    //   \u6539\u6210\u5411\u91cf\u9020\u8868\uff08`refs/others/code/op_kernel/pinv_pipeline.h:339-343`\uff0c\u4e0e `linalg_pinv.cpp:63/67` \u540c\u5f62\uff09\u3002\n"
    "    //   \u8fd9\u4e00\u5f62\u6001\u5728**\u672c\u4f4d\u7f6e\u3001\u672c\u51fd\u6570\u3001\u672c\u5f20\u91cf\u7c7b\u578b**\u4e0a\u771f\u673a 8/8 Pass \u5df2\u8bc1\uff08\u7b2c 138 \u70ae `v326-vecgate`\uff09\uff1a\n"
    "    //   `idx` \u4ecd\u662f `LocalTensor<uint32_t>`\uff08\u4f4d\u5bbd\u4e0d\u53d8\uff09\uff0c`ReinterpretCast<int32_t>` \u53ea\u6539\u89c6\u56fe\u53c2\u8003\u3002\n"
    "    //   \u8bed\u4e49\u9010\u9879\u76f8\u540c\uff1a`off32[e] = 0 + e`\uff0c`Muls` \u540e = `e*(DD*4)`\uff08DD\u2208{2,3} \u21d2 \u6b65\u957f 8/12 \u5b57\u8282\uff09\u3002\n"
    "    {\n"
    "        LocalTensor<int32_t> off32 = idx.ReinterpretCast<int32_t>();\n"
    "        CreateVecIndex(off32, int32_t(0), (int32_t)VEC_CH);\n"
    "        PipeBarrier<PIPE_V>();\n"
    "        Muls(off32, off32, (int32_t)(DD * 4), (int32_t)VEC_CH);\n"
    "        PipeBarrier<PIPE_V>();\n"
    "    }\n"
)
# PATH 1: all-float (int32 -> float -> scale -> int32), the brief's first choice.
#   Kept in the file so the attempt is auditable (it does not compile: see NOTES.md).
BODY1 = (
    "    // [v544-cvidx] PATH 1\uff08\u5168 float\uff09\uff1a`CreateVecIndex` \u2192 `Cast` \u5230 float \u2192 `Muls`(DD*4) \u2192 `Cast` \u56de int32\u3002\n"
    "    //   \u7559\u4f5c\u8bb0\u5f55\uff1a\u672c\u4ed3 shim \u4e0e\u771f\u673a\u5747\u65e0 float\u2194int32 `Cast` \u5148\u4f8b\uff08\u7b2c 159 \u70ae int\u2194float `Cast` \u5728\u771f\u673a\u4e0a RE\uff09\u3002\n"
    "    {\n"
    "        LocalTensor<int32_t> vi = idx.ReinterpretCast<int32_t>();\n"
    "        LocalTensor<float>   vf = idx.ReinterpretCast<float>();\n"
    "        CreateVecIndex(vi, int32_t(0), (int32_t)VEC_CH);\n"
    "        PipeBarrier<PIPE_V>();\n"
    "        Cast(vf, vi, RoundMode::CAST_NONE, (int32_t)VEC_CH);\n"
    "        PipeBarrier<PIPE_V>();\n"
    "        Muls(vf, vf, (float)(DD * 4), (int32_t)VEC_CH);\n"
    "        PipeBarrier<PIPE_V>();\n"
    "        Cast(vi, vf, RoundMode::CAST_ROUND, (int32_t)VEC_CH);\n"
    "        PipeBarrier<PIPE_V>();\n"
    "    }\n"
)

BODY = BODY1 if PATH == 1 else BODY2


def once(s, a, b, tag):
    n = s.count(a)
    assert n == 1, "[%s] hits %d (need 1)" % (tag, n)
    return s.replace(a, b)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    os.chdir(os.path.dirname(here))
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)

    p = DST + "/op_kernel/radius.cpp"
    t = io.open(p, encoding="utf-8", newline="").read()

    # the two loops are byte-identical -> each anchor must carry its own unique comment header
    t = once(t, A32, BODY, "tbl-fp32")
    t = once(t, A16, BODY, "tbl-fp16")

    assert t.count("idx.SetValue(e") == 0, "a scalar table loop survived"
    assert t.count("CreateVecIndex(off32, int32_t(0), (int32_t)VEC_CH)") == (2 if PATH == 2 else 0)

    io.open(p, "w", encoding="utf-8", newline="").write(t)
    print("PATH = %d" % PATH)
    print("KERNEL_MD5=%s" % hashlib.md5(t.encode("utf-8")).hexdigest().upper())
    print("lines = %d  bytes = %d" % (t.count("\n"), len(t.encode("utf-8"))))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
