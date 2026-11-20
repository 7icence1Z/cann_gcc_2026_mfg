# -*- coding: utf-8 -*-
"""用文件传 commit message（避免 PowerShell 引号截断）。"""
import io
from pathlib import Path

msg = """radius: v18-v23 逼出 TP2 残差的结构（切批是对的，剔除不该有）

真机逐变体读数（用例 1 / 用例 2 precision）：
- v18 全用例切批        : WA 0.9585 / Skipped    <- 非 ign 分支不能切批
- v19 host 填 r 不平方  : WA 0.734375 / Skipped  <- 反证判据是 r*r，且用例 1 的 r != 1
- v21 ign 为真才切批    : Pass 1.0 / 0.525       <- TP2 首次超过 0.49375
- v22 切批 + 不剔除     : Pass 1.0 / 0.56875     <- 目前 TP2 最好
- v23 切批 + 全局 j==i  : 见 ledger

三条结构性结论：
1. 非 ign 分支 = 全量窗 [0,N)、r*r 判据、firstK（v12 全对）。用例 1 的 batch 在空间上分得开，
   对窗口只有约 4% 敏感 => 之前"用例 1 证明 golden 全量扫"属于过度解读，真正的判别数据来自 v18。
2. ignore_same_index 为真的分支确实切批：只加这一步，TP2 从 0.49375 到 0.525，
   而用例 1 逐位不动 => 增益来自 ign 用例本身，不是 tbest 噪声。
3. 切批下剔除越少越好：0.56875（不剔除）> 0.525（批内对角线）> 0.49375（全量+不剔除）
   => golden 的 ign 分支大幅缩小了候选集，但几乎没有剔除自配对；残差还有一个正交因素，
   最可能是"每批各自 firstK 再拼接"导致的槽位布局差异。

时间读数（同夜、同 tbest 时刻，可直比）：
用例 1：v12 52.145 -> v21 47.170 -> v22 47.187 µs
用例 2：v12 11.133 -> v21 11.290 -> v22 10.660 µs
（v18 的 38.724 µs 是切批带来的副产物，但它 WA，不可用。）

工具：pre_submit 增加 --hostsim 指定权威参考实现；S5 认 NOTES.md 里的「预期/读法」；
新增 v20 dtype 探针（fp32/fp16 以外整段 -1）备用。
"""
Path(r'build\commitmsg.txt').write_text(msg, encoding='utf-8', newline='\n')
print('msg written')
