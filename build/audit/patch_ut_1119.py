# -*- coding: utf-8 -*-
"""NOTES_UT.md 顶部加状态横幅：实例已关机、UT 暂停、重启由用户决定。"""
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
P = os.path.join(ROOT, 'build', 'remote', 'ut', 'NOTES_UT.md')

BANNER = """
> ## 🛑 状态（2026-11-19 00:1x）：**实例已关机，UT 暂停**
> 用户 11-18 23:5x「真机我也关了」⇒ CANNLab CPU 实例已停，**核时表已停**；
> `/mnt/workspace/radius_ut/` 与 `/home` 都还在盘上，下次开机直接能用。
> **重启要花核时，由用户决定 —— 不要自作主张开机。**
>
> **它的价值没变**：这是目前唯一能在本地看见 `if (a.seg)` 与 `if (probe)` 两条分支的仪器
> （`tools/radius_hostsim.py` 两者都看不见，见 [`AGENTS.md`](../../../AGENTS.md) 17:1x 块 ①）。
> 悬而未决的那条 —— `AGENTS.md` 🆕 块 §二：**`yb = py[b]` 到底是不是题面的 `ptr` 偏移量、`py[0]` 是不是 0**
> —— 只能靠它钉死。它一旦恢复，那三个出口（`py[0] ≠ 0` / `seg` 其实关着 / `py` 不是题面的 `ptr`）
> 可以在**不发炮**的情况下逐个排掉。
>
> 恢复步骤：`build/remote/launch_cannlab.ps1` → 控制台点开 CPU 实例 → `bash /mnt/workspace/radius_ut/run.sh`。
"""

with io.open(P, 'r', encoding='utf-8', newline='') as f:
    t = f.read()
assert '\r' not in t
if '实例已关机，UT 暂停' in t:
    print('已有横幅，跳过')
else:
    lines = t.split('\n')
    assert lines[0].startswith('# CPU UT'), lines[0][:40]
    out = lines[0] + '\n' + BANNER + '\n'.join(lines[1:])
    bad = [c for c in out if ord(c) < 0x20 and c != '\n']
    assert not bad, bad[:5]
    with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    print('NOTES_UT.md 加横幅 +%d B（总 %d B）' % (len(BANNER.encode('utf-8')), len(out.encode('utf-8'))))
