# -*- coding: utf-8 -*-
import io, os
p = r'D:\cann_gcc_2026_mfg\build\c6own\DIAG.md'
s = io.open(p, encoding='utf-8', newline='').read()
add = u"""

## §8 实现尝试与失败定位（2026-11-25，`ops/radius/v1030-rowvec`）

方案 A 已落成包（父包 v940-c2vec，内核 md5 `670F2B64FD152D76E6DACEDB3107A09F`，+503 B），
唯一变量与逐字位置见该包 `NOTES.md`。当前状态 **本地 A/B 门禁红 4/29**：

- 红的 4 例 `n256-d2-k8` / `n1025-d2-k8` / `n2048-d2-k8` / `ign-d2-n1025` **恰好是本臂的全部形状**
  ⇒ 「本臂确实被执行」这一条已有证据（但 AGENTS §8.5 的变异门仍须补）；
- 症状与已排除项、以及「把行硬编码成 1000+t 也不进 GM」的关键一击，逐条写在该包 `NOTES.md` 末节；
- **不要据此发炮**；也不要据此认为 §2 的分解错了 —— 分解用的是同一份基线的逐段读数（对齐 0.05%），
  红的只是「写端怎么落地」这一层实现细节。

§6 的变异覆盖证明脚本、`golden_cmp` 均未跑（A/B 已红，跑了不产生新信息）。接手指南：
先跑 `python -B build\\c6own\\probe_out.py v1030-rowvec n1025-d2-k8` 看 A/B 两列逐 token，
再按 `NOTES.md` 末节三条顺序排查（冲刷分支是否进入 → 换用 `gw0[sbase+f]` 已验证写法 → 复核 `qrow` 在 burst 通道下的语义）。
"""
if u'## §8 实现尝试与失败定位' in s:
    print('already present, skip')
else:
    s = s.rstrip() + add
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
    print('appended, new bytes =', os.path.getsize(p))
