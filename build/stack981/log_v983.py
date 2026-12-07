# -*- coding: utf-8 -*-
"""Log v983-kt and print the three-way paired table (all at one tbest snapshot)."""
import io
import math

LN15 = 0.405465
TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
V940 = [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297]   # 在榜
V982 = [8.730, 7.627, 68.591, 585.741, 262.725, 392.158, 9.123, 7.510]   # 同内核，无 KERNEL_TYPE_SEL
V983 = [8.720, 7.487, 67.768, 589.032, 265.035, 393.550, 9.190, 7.597]   # 同内核 + AIV_ONLY


def sc(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


def mean(xs):
    return sum(sc(t, tb) for t, tb in zip(xs, TB)) / 8.0


print("| 格 | v982(无类型行) | v983(AIV_ONLY) | Δµs | Δ% | 重复性 | tbest | t/tbest |")
print("|---|---|---|---|---|---|---|---|")
NOISE = [0.05, 0.18, 0.15, 6.0, 3.0, 4.0, 0.15, 0.05]
for i in range(8):
    a, b, tb = V982[i], V983[i], TB[i]
    d = b - a
    print("| c%d | %.3f | %.3f | **%+.3f** | %+.2f%% | ±%.2f | %.3f | %.2f× |"
          % (i + 1, a, b, d, 100.0 * d / a, NOISE[i], tb, b / tb))
print()
print("AIV_ONLY 判据（预登记：c1/c7/c8 三格同向 >= -0.25 µs 才算通道成立）")
for i in (0, 6, 7):
    d = V983[i] - V982[i]
    print("  c%d Δ = %+.3f µs  (%s)" % (i + 1, d, "省了" if d <= -0.25 else "噪声内"))
print()
for n, xs in (("v940-c2vec (在榜)", V940), ("v982-tabpair", V982), ("v983-kt (本发)", V983)):
    print("%-20s 衍生均分 = %.2f" % (n, mean(xs)))
print()
print("Δ(均分) v983 vs 在榜 = %+.2f ； v983 vs v982 = %+.2f"
      % (mean(V983) - mean(V940), mean(V983) - mean(V982)))

ROW = ("2026-11-25 14:56\tv983-kt\t6b06862f85ad43bbe00853d3\t"
       "8.720 / 7.487 / 67.768 / 589.032 / 265.035 / 393.550 / 9.190 / 7.597\t"
       "[内核字节与 v982 完全相同，唯一变量 = tiling_key 加 ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY)，+59 B] "
       "8/8 Pass prec=1，衍生均分 **33.18 < 在榜 33.59（-0.41）** ⇒ **AIV_ONLY 通道判死**。"
       "对照 v982（同内核、无类型行）：c1 -0.010、c7 +0.067、c8 +0.087 ⇒ 三格全在重复性噪声内（±0.05/±0.15/±0.05），"
       "预登记「三格同向 >=0.25 µs」不成立；c2 -0.140（< ±0.18）、c4 +0.6%/c5 +0.9%/c6 +0.4%（ms 侧全在窗口内）；"
       "唯一动的是 c3 -0.823 µs(-1.2%)，无法与窗口分离。⇒ **判题机上「空 Cube 核头开销」≈0**，"
       "最可能解释是纯 Vector 算子的自动识别本来就已经选了 AIV-only（或该头开销 <0.05 µs）。"
       "⇒ 官方 §4(f) 那条「纯 Vector 被 1:2 混合下发白起 Cube 核」在我们这份内核上**不生效**，别再为发射/核类型花额度；"
       "**发射侧杠杆至此全部测完并关闭**（blockDim 四扫、p00entry、单枚举、KERNEL_TASK_TYPE 死门、AIV_ONLY）。"
       "⇒ µs 四格 1.6~1.8× 的差距 100% 在机身（每查询 ~1240 cycle），c4/c5 的 6.9× 在算法族，与发射无关。"
       "md5 BC0A84D9EBC20706AC8F5D0DC5C83BF4 / crc32 6A4CA301 / 381 B；kernel md5 0D4312D48AC29782C3A1D51BC3DD1B5A。")

p = "build/shotlog.tsv"
s = io.open(p, encoding="utf-8", newline="").read()
if "6b06862f85ad43bbe00853d3" in s:
    print("\n[shotlog] sid already present, skip")
else:
    if not s.endswith("\n"):
        s += "\n"
    with io.open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(s + ROW + "\n")
    s2 = io.open(p, encoding="utf-8", newline="").read()
    print("\n[shotlog] appended  %d B  CRLF=%d" % (len(s2.encode()), s2.count("\r\n")))
