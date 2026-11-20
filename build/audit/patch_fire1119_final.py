# -*- coding: utf-8 -*-
"""FIRE_1119.md：订正 v279 kernel md5 + 追加 §4.60 收尾；v279 NOTES 的 "四条 CMake" 核对。"""
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'


def rd(rel):
    p = os.path.join(ROOT, rel.replace('/', os.sep))
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return p, f.read()


def wr(p, t, rel):
    assert '\r' not in t, rel
    bad = [c for c in t if ord(c) < 0x20 and c != '\n']
    assert not bad, (rel, bad[:5])
    assert t.endswith('\n'), rel
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    print('  %-42s %6d B' % (rel, len(t.encode('utf-8'))))


# ---- 0. 先数清 CMakeLists，别凭记忆写 ----
n278 = sum(1 for dp, _, fs in os.walk(os.path.join(ROOT, 'ops', 'radius', 'v278-portfolio'))
           for f in fs if f == 'CMakeLists.txt')
n279 = sum(1 for dp, _, fs in os.walk(os.path.join(ROOT, 'ops', 'radius', 'v279-halfsplit'))
           for f in fs if f == 'CMakeLists.txt')
print('v278 CMakeLists=%d  v279 CMakeLists=%d' % (n278, n279))

# ---- 1. FIRE_1119：md5 订正 ----
p, t = rd('build/overnight/FIRE_1119.md')
OLD = '门禁 `PASS`（S1–S6 全 OK，包 27,562 B，kernel `a95ddaab`）。'
NEW = ('门禁 `PASS`（S1–S6 全 OK，包 27,562 B —— 不含 `NOTES.md`；kernel md5 '
       '`e713c3f9c5f7baa9fad28376740f9a64`）。')
assert t.count(OLD) == 1, t.count(OLD)
t = t.replace(OLD, NEW)

SECTION = """
## §4.60 收尾（11-19 00:2x）：**停止发炮，转文档阶段**

用户 00:1x：「不再做下一发了，做完这发然后总结，全面修改文档，注意检查所有文档」。

**额度**：11-19 用了 2 发（第 93、94 炮），**剩 48**；不再花。11-18 已用尽 50/50。

**本轮文档校准**（明细 [`build/audit/DOC_AUDIT_1119.md`](../audit/DOC_AUDIT_1119.md) §4，体检工具 [`docs_check_final.py`](../audit/docs_check_final.py)，现**全绿**）：

- [`README.md`](../../README.md) §0 整块重写：94 炮；死区连续带 → **`row0` 错误按查询成块 + `c1 = 9`**；`v256` 降级。
- `AGENTS.md` 顶部新增 🆕 块；🟢 14:5x 死区几何**整段归档**到 [`ARCHIVE_AGENTS_1119.md`](ARCHIVE_AGENTS_1119.md) §A（原文一字未删）；
  §0.0 / §0.1 / §0.4 四处**仍在按旧结论说话**的自相矛盾已消。终态 **60,947 B，余 4,194 B**（上限 65,141）。
- **断链 47 处全修** —— 含 `SHOTS.md` / `LEDGER.md` 里**原生就写错**的 `../AGENTS.md`（从 `ops/radius/` 出发要 `../../`）。
  修法：[`fix_links.py`](../audit/fix_links.py) 只在目标于仓库里**唯一存在**时才改写，歧义/找不到一律只报告，零猜测。
- 文档卫生：BOM **19** 个文件、CRLF **24** 个、缺末尾换行 **48** 个，全部统一为 UTF-8 + LF；
  `v10` / `v11` 两处当年反引号事故（`` `b `` → `0x08` 吃掉 "`b"）**精确还原**成 `` `build/patch_v*.py` ``。
- [`build/asks/`](../asks/README.md) 四份**标记永久作废**（询问通道与选手交流已关闭）；
  [`NOTES_UT.md`](../remote/ut/NOTES_UT.md) 标记**实例已关机 / UT 暂停 / 重启由用户决定**。
- [`LEDGER.md`](../../ops/radius/LEDGER.md) 与 [`RETRO_1118.md`](../retro/RETRO_1118.md) 里「**任何用例非 Pass ⇒ 后面全部 Skipped**」
  这条**判题误解就地更正**：8 个用例每次都跑完，`Skipped` 只是显示标记。
- 本文件 §4.59 的 kernel md5 修正为 `e713c3f9c5f7baa9fad28376740f9a64`（草稿期的 `a95ddaab` 对不上 v278/v279 任何一个包）。

**下一步（都要用户点头）**：

1. **不发炮也能推进的唯一通路**：恢复 CANNLab CPU 实例 → `bash /mnt/workspace/radius_ut/run.sh`，
   先把 `yb` / `xb` 的真实内容钉死（`AGENTS.md` 🆕 块 §二那三个出口，本地 CPU UT 能逐个排掉）。
2. 若哪天恢复发炮，**第一发**：同一个探针打到**后一半**查询（`p = c2/40`）——`c2 ≈ 9` ⇒ H-B 上位；`c2 ≈ 0` ⇒ H-A 上位。
"""

if '## §4.60 收尾' not in t:
    t = t.rstrip('\n') + '\n' + SECTION
wr(p, t, 'build/overnight/FIRE_1119.md')

# ---- 2. v279 NOTES：CMake 计数核对 ----
p, t = rd('ops/radius/v279-halfsplit/NOTES.md')
bad = '四条 CMake'
if bad in t:
    new = '三份 `CMakeLists.txt`' if n279 == 3 else ('%d 份 CMakeLists.txt' % n279)
    assert t.count(bad) == 1
    t = t.replace(bad, new)
    wr(p, t, 'ops/radius/v279-halfsplit/NOTES.md')
else:
    print('  v279 NOTES 无 "四条 CMake"，跳过')
