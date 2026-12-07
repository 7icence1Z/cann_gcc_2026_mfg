# -*- coding: utf-8 -*-
"""devlab1: 从 ops/radius/v2335-us4-fma 生成本地测量副本 build/devlab1_p0/。

两个改动（只在本副本，不回写 ops/）：
  1. host: 读环境变量 BD 覆盖 blockDim（照抄 /workspace/entrytax/src_et 的同名探针片段）。
  2. kernel: 在薄路径入口决策点把 (state, nq, q0, q1, okEnt, hit, bn, m) 写进 out 张量尾部的
     GM 槽（正文结束后 16*m*k 字节处，每核 8 个 int32）。测量专用，不提交。
所有替换都 assert 命中次数，避免静默失配。
"""
import hashlib
import os
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "ops" / "radius" / "v2335-us4-fma"
DST = ROOT / "build" / os.environ.get("DEVLAB1_DST", "devlab1_p0")
# DEVLAB1_NOPROBE=1 ⇒ 只做 host 的 BD 覆盖，kernel 逐字节保持原包（用于验证仪器无副作用）
NOPROBE = bool(os.environ.get("DEVLAB1_NOPROBE"))

FILES = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
         "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]


def md5(p):
    return hashlib.md5(pathlib.Path(p).read_bytes()).hexdigest()


def sub1(text, old, new, tag):
    n = text.count(old)
    assert n == 1, "%s: expected 1 match, got %d" % (tag, n)
    return text.replace(old, new)


def main():
    if DST.exists():
        shutil.rmtree(DST)
    for rel in FILES:
        (DST / pathlib.Path(rel).parent).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC / rel, DST / rel)

    # ---------- host: BD 覆盖 blockDim ----------
    hp = DST / "op_host" / "radius.cpp"
    h = hp.read_text(encoding="utf-8", newline="")
    h = sub1(h,
             "context->SetBlockDim(block_dim);",
             "// [devlab1] 探针通道：BD 覆盖 blockDim（本地测量专用，不提交）\n"
             "        {\n"
             "            const char *dV = std::getenv(\"BD\");\n"
             "            if (dV != nullptr) {\n"
             "                int32_t dv = std::atoi(dV);\n"
             "                if (dv < 1) { dv = 1; }\n"
             "                if (dv > 48) { dv = 48; }\n"
             "                block_dim = dv;\n"
             "            }\n"
             "        }\n"
             "        context->SetBlockDim(block_dim);",
             "host BD")
    if "#include <cstdlib>" not in h:
        h = sub1(h, '#include "../op_kernel/radius_tiling.h"',
                 '#include "../op_kernel/radius_tiling.h"\n#include <cstdlib>   // [devlab1] getenv/atoi',
                 "host cstdlib")
    hp.write_text(h, encoding="utf-8", newline="")

    # ---------- kernel: 决策点计数 ----------
    kp = DST / "op_kernel" / "radius.cpp"
    k = kp.read_text(encoding="utf-8", newline="")

    k = sub1(
        k,
        "                const int64_t nq = q1 - q0;\n"
        "                if (okEnt && nq <= 0) {",
        "                const int64_t nq = q1 - q0;\n"
        "                // ===== [devlab1] P0 探针：决策写 out 尾部 GM 槽（本地测量专用）=====\n"
        "                __gm__ int32_t *dl1 = reinterpret_cast<__gm__ int32_t *>(\n"
        "                    out + (size_t)(16 * ze));\n"
        "                __gm__ int32_t *dl1me = dl1 + (int32_t)bid * 8;\n"
        "                dl1me[0] = 1;                       // 1 = 到达决策点（入口闸拒绝）\n"
        "                dl1me[1] = (int32_t)nq;\n"
        "                dl1me[2] = (int32_t)q0;\n"
        "                dl1me[3] = (int32_t)q1;\n"
        "                dl1me[4] = okEnt ? 1 : 0;\n"
        "                dl1me[5] = 0;                       // hit\n"
        "                dl1me[6] = (int32_t)bn;\n"
        "                dl1me[7] = (int32_t)fm;\n"
        "                if (okEnt && nq <= 0) {",
        "kern nq decl")

    k = sub1(
        k,
        "                    RadiusProbeHook(34, 1);   // 探针：本核零槽（nq <= 0）\n#endif\n"
        "                    return;",
        "                    RadiusProbeHook(34, 1);   // 探针：本核零槽（nq <= 0）\n#endif\n"
        "                    dl1me[0] = 2;   // [devlab1] 本核零槽\n"
        "                    return;",
        "kern idle")

    k = sub1(
        k,
        "                    if (hit) {\n#ifdef RADIUS_PROBE",
        "                    if (hit) {\n"
        "                        dl1me[0] = 9; dl1me[5] = 1;   // [devlab1] 薄路径兑现\n"
        "#ifdef RADIUS_PROBE",
        "kern hit")

    k = sub1(
        k,
        "#ifdef RADIUS_PROBE\n                    RadiusProbeHook(36, 1);",
        "                    dl1me[0] = 3;   // [devlab1] 入口放行但 RadiusSmallDirect 自拒\n"
        "#ifdef RADIUS_PROBE\n                    RadiusProbeHook(36, 1);",
        "kern selfreject")

    k = sub1(
        k,
        "    RadiusTilingData tiling_data;\n    tiling_data.n          = tvN;",
        "    {   // ===== [devlab1] P0 探针：走到厚路径（薄路径未兑现）=====\n"
        "        const int64_t dlz = static_cast<int64_t>(tvM) * static_cast<int64_t>(tvK);\n"
        "        __gm__ int32_t *dl0 = reinterpret_cast<__gm__ int32_t *>(\n"
        "            out + (size_t)(16 * dlz));\n"
        "        int32_t dlb = static_cast<int32_t>(GetBlockIdx());\n"
        "        dl0[dlb * 8 + 0] = 0;\n"
        "        dl0[dlb * 8 + 6] = static_cast<int32_t>(GetBlockNum());\n"
        "        dl0[dlb * 8 + 7] = static_cast<int32_t>(tvM);\n"
        "    }\n"
        "    RadiusTilingData tiling_data;\n    tiling_data.n          = tvN;",
        "kern thick")
    kp.write_text(k, encoding="utf-8", newline="")
    if NOPROBE:
        shutil.copyfile(SRC / "op_kernel/radius.cpp", kp)   # 撤销全部 kernel 改动

    print("SRC md5:")
    for rel in FILES:
        print("  %s  %s" % (md5(SRC / rel), rel))
    print("DST md5:")
    for rel in FILES:
        print("  %s  %s" % (md5(DST / rel), rel))
    return 0


if __name__ == "__main__":
    sys.exit(main())
