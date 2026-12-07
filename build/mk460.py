# -*- coding: utf-8 -*-
"""生成 v460/v461 两个「仪器」包：从 v431-pairnb 整目录复制，只改核函数体。

v460-probe-notch：核函数体 = 立刻 return（**不读 tiling**），host 一字不动（blockDim 仍是基线值）。
v461-probe-bd1  ：同 v460，host 侧 `SetBlockDim(1)`（唯一变量）。

两个包的存在理由：v177-nullkernel 在**取完 tiling 之后** return，读 13.283 µs（c1）。
  v460 −→ 13.283 的差额 = `GET_TILING_DATA_WITH_STRUCT` 那一次 GM→UB DMA 的钱；
  v461 −→ (v460 − v461)/39 = **每个 block 的调度代价**（Ascend 的 block 派发是串行的）。
这两笔钱现在都没量过，而它们决定 c1/c2/c7/c8 四格（合计 +2 均分）该怎么改。
"""
import hashlib
import io
import os
import shutil
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "ops", "radius", "v431-pairnb")

ENTRY_OLD = """template <typename DT_X>
__global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out,
                                 GM_ADDR workspace, GM_ADDR tiling) {
    // 本核形态：纯向量核（不用 cube），显式声明以免框架按 MIX 唤醒 AI Core
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    (void)workspace;
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);
    KernelRadius<DT_X> op;
    op.Init(x, y, ptr_x, ptr_y, out);
    op.SetTiling(tiling_data);
    op.Process();
}"""

ENTRY_NOTIL = """template <typename DT_X>
__global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out,
                                 GM_ADDR workspace, GM_ADDR tiling) {
    // [仪器] 立刻 return：不读 tiling、不初始化、不写 out。
    //   读数含义 = 「launch + block 派发 + 空 kernel」，**不含取 tiling 的那一次 GM→UB DMA**。
    //   与 v177-nullkernel（取完 tiling 后 return，13.283 µs）相减 = 取 tiling 的钱。
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    (void)workspace; (void)tiling; (void)x; (void)y; (void)ptr_x; (void)ptr_y; (void)out;
    (void)sizeof(DT_X);
    return;
}"""


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_pkg(name, set_block_dim=None):
    dst = os.path.join(REPO, "ops", "radius", name)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(SRC, dst)
    # 1) kernel 入口整段替换
    kp = os.path.join(dst, "op_kernel", "radius.cpp")
    src = io.open(kp, encoding="utf-8", newline="").read()
    assert src.count(ENTRY_OLD) == 1, "entry not found exactly once"
    src = src.replace(ENTRY_OLD, ENTRY_NOTIL)
    io.open(kp, "w", encoding="utf-8", newline="").write(src)
    # 2) 可选：host 改 blockDim
    hp = os.path.join(dst, "op_host", "radius.cpp")
    if set_block_dim is not None:
        hsrc = io.open(hp, encoding="utf-8", newline="").read()
        import re
        m = re.search(r"(\n[ \t]*)(\w+)->SetBlockDim\([^;]*\);", hsrc)
        assert m, "SetBlockDim not found"
        old = m.group(0)
        new = "%s// [仪器] 唯一变量：blockDim 强制为 %d（基线是运行时算出来的核数）\n%s%s->SetBlockDim(%d);" % (
            m.group(1), set_block_dim, m.group(1), m.group(2), set_block_dim)
        hsrc = hsrc.replace(old, new, 1)
        io.open(hp, "w", encoding="utf-8", newline="").write(hsrc)
        print("  host SetBlockDim ->", set_block_dim, "| 原行:", old.strip()[:80])
    print("%-22s kernel md5 = %s  (%d B)" % (name, md5(kp).upper(), os.path.getsize(kp)))
    return dst


if __name__ == "__main__":
    build_pkg("v460-probe-notch", None)
    build_pkg("v461-probe-bd1", 1)
    print("OK")
