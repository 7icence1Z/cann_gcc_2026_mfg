# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
R = r'D:\cann_gcc_2026_mfg'
p = R + r'\AGENTS.md'
t = io.open(p, 'rb').read().decode('utf-8')
assert '\r' not in t
n0 = len(t.encode('utf-8'))

# 1) 压缩发炮纪律段，腾出预算
old_fire = '''> **发炮纪律**：过夜窗口相邻两发 **≥ 30 min**，按**上一发真实时刻**算（我曾按一个陈旧时间戳推算窗口、结果在第 143 炮后 13.9 min 就发了第 144 炮——平台未返回 `cooldown` 429，额度按 1 次计、没有浪费，但纪律算破了一次）。**宁可空过窗口，也不发已知会负的机制。**
> 剩余额度约 **42 发**（11-20 已用 8 发：137–144）。报账**逐格列 `t/tbest` 的绝对变化**，不许只报均分。'''
new_fire = '''> **发炮纪律**：过夜窗口相邻两发 **≥ 30 min**，按**上一发真实时刻**算（第 143→144 炮我只隔了 13.9 min，纪律破了一次，额度未浪费）。**宁可空过窗口，也不发已知会负的机制。**
> 剩余额度约 **40 发**（11-20 已用 10 发：137–146）。报账**逐格列 `t/tbest` 的绝对变化**，不许只报均分。'''
assert t.count(old_fire) == 1
t = t.replace(old_fire, new_fire)

# 2) r1 那条改成"门禁失明"这个纪律级事实
old_r1 = '''> - **r1-rivals → `ops/radius/v342-gridbuild/`**：改派为**建格侧向量化**（直方图 `L1164–L1167`、前缀 `L1170–L1176`、稳定散列 `L1199–L1204` 共约 7 次/点标量 UB 访问）。
>   它正好是 **c1 的全部多余开销**（`n=4474 × 7 ≈ 31k` 标量访问 ≈ 25 µs vs 实测 46.2 µs）。r1 已把早退轴写进 `RIVALS.md` §6.5（含"已饱和"修正表）。'''
new_r1 = '''> - **r1-rivals → 交 `build/research/rivals/BUILD_TAX.md`（判断为"不交付"，我已采纳）**：① 早退轴已饱和（见 ③）；② 建格税账本 = **21,249 次标量访问/块（10.4/点）**，不是 7；
>   ③ 三条向量化路径里只有"前缀和对数步"可行且**只值 24%**，`Sort32/Sort/Cumsum/Scatter` 全仓 **0 处** ⇒ 一律 `[不确定]`。
>   ★★ **它带回一条纪律级事实：门禁对网格臂完全失明** —— `#define RADIUS_HAVE_VEC 1` 在 `[CORE-BEGIN]` **之前**（L102 vs L104），
>   hostsim 抽不到这个 define ⇒ `#ifdef RADIUS_HAVE_VEC` 里的 `RadiusGridScan`（L519–1288）被**预处理器整段删掉** ⇒
>   **S6/S4 只验标量段；网格与最近拼进去的 `RadiusVecSegScan` 改动，本地门禁一律给不出裁决。** 不许拿"S6 PASS"当这些段的证据。'''
assert t.count(old_r1) == 1
t = t.replace(old_r1, new_r1)

# 3) m1 那条改成实测结果 + 订正
old_m1 = '''> - **m1-micro → `ops/radius/v343-tinypro/`**：**固定启动开销**（c8 = 13.537 µs 已≈空 kernel 量级、榜首 5.177 ⇒ 我们每次启动多约 8 µs，这 8 µs 加在全部 8 格上，约 +1.4 均分）。'''
new_m1 = '''> - **m1-micro → `ops/radius/v343-tinypro/`（已交付、门禁 PASS、未发）**：把 `ptr_y` 的串行二分改成开扫前一次预取（门 `2≤by≤32`，其余回落原路）。
>   ★ 它**订正了我的估计**：`FLOOR.md` 的 13.283 µs 是**上届 eigh 内核**、且与该文件自己的 10.893 矛盾 ⇒ 不能用"c8 多 8 µs"推理；
>   按 c2/c8 同 shape 只差 dtype 反解 **`L ∈ [4.98, 9.87] µs`**（平台地板 3.6–4.1）⇒ **c2/c8 里扫描仍占 7–12 µs，大头不是固定开销**，
>   本包只值 **+0.5~0.6**，且**不可能**把 c8 打到 5.177。'''
assert t.count(old_m1) == 1
t = t.replace(old_m1, new_m1)

out = t.encode('utf-8')
assert len(out) < 65536, len(out)
io.open(p, 'wb').write(out)
print('AGENTS', n0, '->', len(out), 'headroom', 65536 - len(out))
print('ctrl', [c for c in t if ord(c) < 0x20 and c not in '\n\t'])
