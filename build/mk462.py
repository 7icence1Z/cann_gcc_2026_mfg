# -*- coding: utf-8 -*-
"""v462-probe-nohit —— 仪器：只删「逐命中标量取出 + 写槽」，命中数改由 GatherMask 出参给。

血统 = v431-pairnb 整目录复制，唯一变量 = L1217-1225 那个 `for (r < nh ...)` 循环整段删掉，
换成 `cntq += nh`。**保留**：d2 五趟、CompareScalar、GatherMask（selv 出参就是命中数）、
qct/qfl 记账（⇒ 块循环的提前退出与基线同）、空槽收尾（⇒ 写端总量与基线同）。

读数含义：Δt = 「nh 次 `sel.GetValue` 标量读 + nh 次 `RadiusPut` 标量 GM 写」的钱。
c4/c5/c6 判题噪声只有 ±0.02%/±0.27%/±0.40% ⇒ 这一发能给出干净的上界。

注意：`ignore_same_index` 开着时，基线会跳过自身命中、本包不跳 ⇒ cntq 可偏大 1/(查询,块)，
提前退出略早。这是已知偏差方向（只会让本包看起来更快），读上界时要记住。
"""
import hashlib
import io
import os
import shutil

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "ops", "radius", "v431-pairnb")
DST = os.path.join(REPO, "ops", "radius", "v462-probe-nohit")

OLD = """                for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                    // [v427] sel 的语义从「块内下标」变成「块内字节偏移」⇒ 除以 `DD*4`（模板常量）
                    const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                    // [v350 · E] ignore_same_index = 取出时逐槽跳过（与 v332 标量内层逐位同口径）
                    if (!(a.ignSame && g == qbase + q)) {
                        RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                        ++cntq;
                    }
                }"""

NEW = """                // ===== [v462 仪器] 唯一变量：逐命中「标量取出 + 写槽」整段删除 =====
                //   命中数直接取 GatherMask 出参 `selv`（= 掩码里 1 的个数，与基线 `nh` 逐位同值）。
                //   ⇒ d2 / CompareScalar / GatherMask / 记账 / 空槽收尾 全部与 v431 逐字相同，
                //     被删掉的只有 nh 次 `sel.GetValue` 与 nh 次 `RadiusPut`。
                (void)sel;
                cntq += nh;
                if (cntq > kk) { cntq = kk; }"""


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
kp = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(kp, encoding="utf-8", newline="").read()
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)
io.open(kp, "w", encoding="utf-8", newline="").write(s)
print("v462-probe-nohit  kernel md5 =", md5(kp).upper(), os.path.getsize(kp), "B")
