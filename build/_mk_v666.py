# -*- coding: utf-8 -*-
"""v666 = v663（NB 形状门 4096，已双发复现 c5 -10%）+ v665 的纯删除（L1281 冗余屏障）。

两个变量，但每个都有独立证据：
  (a) NB 门 (qs1-qs0)*a.k > 1000 -> 4096 ：v659 / v663 判题机双发复现 c5 906 -> 800 / 814.7 µs
  (b) 删 CompareScalar 之后的 PipeBarrier<PIPE_V>() ：纯删除 -39 B，29/29 门禁 PASS；
      UB 危险面已逐行核过（qct 是标量 SetValue 的缓冲，L1193/L1344；碰 mk8 之前
      非分段臂 L1300、分段臂 L1322 各有一次屏障）
"""
import hashlib
import io
import os
import shutil

SRC = r"ops\radius\v663-nb4k-g1k"
DST = r"ops\radius\v666-nbg1k-vbar"
SRC_MD5 = "4A1F295EAE05162FE308D79480E13B11"
K = "op_kernel\\radius.cpp"

if os.path.exists(DST):
    raise SystemExit("目标已存在：" + DST)
shutil.copytree(SRC, DST)

p = os.path.join(DST, K)
raw = open(p, "rb").read()
print("源 md5 =", hashlib.md5(raw).hexdigest().upper(), " / 期望", SRC_MD5)
assert hashlib.md5(raw).hexdigest().upper() == SRC_MD5, "血统 md5 不符，停止"
print("源字节 =", len(raw))

text = raw.decode("utf-8")
assert "\r\n" not in text, "源里已经有 CRLF"

OLD = """                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);"""
NEW = """                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
                // [v666] 删掉原来的 PipeBarrier<PIPE_V>()（v665 同址）：
                //   qct 是标量 SetValue 的 UB 缓冲（L1193 清零、L1344 回写）⇒ 这里读它不欠 V→S；
                //   mk8 的下一个消费者（GatherMask）之前，非分段臂 L1300 PipeBarrier<PIPE_V>、
                //   分段臂 L1322 PipeBarrier<PIPE_ALL> 各有一道屏障。
                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);"""
assert text.count(OLD) == 1, text.count(OLD)
text = text.replace(OLD, NEW)

# 其余唯一变量来自 v663 的 NB 门，必须原样在包里
assert "(int64_t)4096" in text, "v663 的 NB 门不在包里"
print("NB 门在包里 : True")

out = text.encode("utf-8")
assert b"\r\n" not in out
open(p, "wb").write(out)
print("新字节 =", len(out), " 差 =", len(out) - len(raw))

notes = u"""# v666-nbg1k-vbar —— NB 形状门（继承 v663）+ 删一处冗余 V 屏障（新增）

## 血统
- 基线：`ops/radius/v663-nb4k-g1k`，`op_kernel/radius.cpp` md5 `4A1F295EAE05162FE308D79480E13B11`（146 377 B），
  判题读数 **30.55**（sid `6b043a4585ad43bbe0dacab3`，c2 = 7.883 的坏窗口）。
- 再上：`ops/radius/v648-finegate` = **纪录 32.61**（sid `6b042bc885ad43bbe0b07c51`，md5 `3C07DBB271F83C47E8C01EF950782F44`，145 732 B）。
- 本包 md5 / 字节写在下单次读数之后（发送时记录）。

## 两个变量（各自都有独立证据，故允许复合）
### (a) 块宽形状门（继承，非本包新增）
`NB = ((DD==2) && (!FP16) && (a.k<64)) ? 512 : (perCore > 1000 ? 4096 : GrdChunk<DD>::NB)`。
证据：`v659-nb4k`（一律 4096）c5 **906 → 799.9 µs（−11.7%）**；`v663-nb4k-g1k`（带门）c5 **814.7 µs（−10.1%）**
⇒ 双发复现，且门必须开（一律 4096 会让 c7 +885%：UB 越 188 KB ⇒ `return false` ⇒ 退回标量链）。

### (b) 删一处冗余屏障（本包新增，同 v665）
`op_kernel/radius.cpp` 里 `CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);` 之后那行 `PipeBarrier<PIPE_V>();` 删除。
安全性论证（逐行核过，不是推测）：
- 紧接其后的标量读 `qct.GetValue(q)` 读的是**标量写**的 UB 缓冲（L1193 清零、L1344 回写）⇒ 不欠 V→S；
- `mk8` 的下一个消费者是 `GatherMask`，之前已有屏障：非分段臂 `PipeBarrier<PIPE_V>`（L1300 附近）、
  分段臂 `PipeBarrier<PIPE_ALL>`（L1322）⇒ 掩码的 V 写 → V 读 hazard 仍被覆盖。
- 门禁 `python -B build\\_suite_vec.py v665-vbar1` = **PASS 29/29**（v665 与 v666 在这一处逐字相同）。

## 为什么不是已封方向
已封的是「屏障**变量扫**（`PipeBarrier<PIPE_ALL>`→flags）」与「依赖深度」，都是**加/换**屏障；
本包是**删**一道被下游覆盖的 `PIPE_V`，属于今夜唯一被证明有回报的形态（纯删除，v648 就是 −27 B）。

## 预期增益 [UNVERIFIED]
- c5：`(a)` 已证 −10%，`(b)` 每次 `(查询, 块)` 少一次 V 队列冲刷 ⇒ c5 期望 **790~810 µs**。
- c4：`(b)` 只影响 ≥ 4096 的分段臂 ⇒ 期望 −1% 内（1290~1301 µs）。
- 其余六格：`(b)` 在 ms 块的循环里，µs 四格每次域都短 ⇒ 期望落在噪声内（±2%）。

## 预登记判据（读数回来照此判，不许事后改）
1. **赢**：c2 ≤ 7.0（窗口正常）且衍生均分 **> 32.61** ⇒ 新纪录。
2. **机制成立但窗口坏**：c2 > 7.4 但 c5 ≤ 815 ⇒ 与 v663 同档，等窗口重发，不算输。
3. **输**：c5 ≥ 880（`(a)` 未兑现）或 c4 ≥ 1340（`(b)` 引入回退）⇒ 拆开重测，`(b)` 单独回滚。
4. **崩溃**：任意格 WA/RE ⇒ 立刻回 v648，并把「删 V 屏障」整族关掉。
"""
io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="\n").write(notes)
print("NOTES.md 写好")
