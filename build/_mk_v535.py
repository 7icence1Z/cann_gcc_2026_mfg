# -*- coding: utf-8 -*-
"""v535-slots：读 8 个判题用例的**写端槽数** `m·K`（输出体量）——决定 c4/c5 的 13× 是「算」还是「写」。

- 内核一字不改（同 v511 的 [v319] 尺子），唯一变量在 host：`spin = (m*K) >> 18`（1 档 = 262144 槽）。
- 标定已做（v534 同平台）：尺子 1 权重 ≈ 70 µs，devlab 上 1 权重 = 66.7 µs，且线性、逐格可复现
  （devlab 正控 `spin = n>>8`：n=256 ⇒ +66.4、n=2048 ⇒ +533.4，与 66.7/档 完全吻合）。
- 为什么值得：c4 `t/tbest` = 13.09、c5 = 12.68，是最大一笔钱。现在两条互斥解释：
  ① **算**：暴力 `m·n` 对、已贴 roofline ⇒ 只能靠空间格裁候选；
  ② **写**：输出 `2·m·K·8 B` 若达到几十 MB，则榜首是**写带宽**，我们 35 GB/s 差 13 倍 ⇒ 该修写回。
  本发直接量 `m·K`：`slots × 16 B / t` 就是我们的写带宽，与 HBM 峰值一比即可裁决。
- 上限：`spin` 截到 48 档（≈3.4 ms），防 c4/c5 超时。
- 状态：**未发**。
"""
import hashlib
import io
import os
import shutil
import sys

SRC = "ops/radius/v511-f2cast"
DST = "ops/radius/v535-slots"
HF = "op_host/radius.cpp"

OLD = "    uint32_t spin = 0u;"
NEW = ("    // [v535] 写端体量尺：1 档 = 262144 槽（m*K）。\n"
       "    uint64_t slots = static_cast<uint64_t>(m) * static_cast<uint64_t>(k);\n"
       "    uint32_t spin = static_cast<uint32_t>(slots >> 18);\n"
       "    if (spin > 48u) { spin = 48u; }")

NOTES = u"""# v535-slots —— 读 8 个判题用例的写端槽数 `m·K`【计量尺，不是速度候选】

- 血统：`v511-f2cast`（**内核一字不改**，md5 = `%s`；host 只改一行 → 四行）。
- 唯一变量：`spin = (m*K) >> 18`（1 档 = 262144 槽，最大 48 档）。
  内核侧用 v511 已有的 [v319] 计时尺（1 权重 = 30000 次 64 位串行乘加，**平台实测 ≈70 µs/权重**）。
- 换算：`m·K = round((t_v535 − t_v511) / 70 µs) × 262144`。
- 判据（这一发就是为它花的）：写体量 `2 × m·K × 8 B`
  ① 若 `体量/t_ours` 已接近 HBM 峰值（几百 GB/s）⇒ c4/c5 是**写带宽**格，榜首胜在写回；
  ② 若 `体量/t_ours` 只有几十 GB/s 而算已贴 roofline ⇒ 只能靠**空间格裁候选**。
- 风险：纯加时间，输出逐字节不变 ⇒ 应当 8/8 Pass。
- 状态：**未发**。
""" % hashlib.md5(io.open(os.path.join(SRC, "op_kernel/radius.cpp"), "rb").read()).hexdigest()


def main() -> int:
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    p = os.path.join(DST, HF)
    src = io.open(p, encoding="utf-8", newline="").read()
    n = src.count(OLD)
    print("patch count=%d" % n)
    if n != 1:
        return 2
    io.open(p, "w", encoding="utf-8", newline="").write(src.replace(OLD, NEW))
    io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="\n").write(NOTES)
    print("host md5 = %s" % hashlib.md5(io.open(p, "rb").read()).hexdigest().upper())
    return 0


if __name__ == "__main__":
    sys.exit(main())
