# -*- coding: utf-8 -*-
"""NOTES.md §2 反解 / §3b nc 审计 / §4b cells 折项的复算脚本。"""
import math

F, B = 1.803e9, 40
M, TB, T = 52028, 38.860, 385.774
L15 = math.log(1.5)
sc = lambda t: 100.0 / (1.0 + math.log(t / TB) / L15)
cq = lambda t: t * 1e-6 * B * F / M
BASE = cq(T)

print("== §2 用 v381 反解 (lane 价 c, 掩码字价 m) ==")
d = cq(592.768) - cq(469.0)
print(f"  v381 增量 = {d:.1f} cycle/查询")
print(f"  212 -> 512 块: 6 条算术少 {6*(2048-512)} lane 槽, 掩码少 {2048//32-512//32} 字")
print(f"  若 m=8.5: 掩码项 = {48*8.5:.0f} = 实测增量的 {48*8.5/d:.2f} 倍  -> 矛盾, 故 m <= {d/48:.2f}")
for m in (0.8, 1.0, 3.0):
    c = (d - 48 * m) / 9216
    print(f"  m={m:4.1f} -> c={c:.4f} cycle/lane;  6 条@512 = {6*512*c:5.1f};"
          f"  余量 = {BASE - 6*512*c - 16*m:6.1f} (逐命中链)")
print(f"  逐命中链交叉校验: 16 槽x2 存 @8.5 = {16*2*8.5:.0f}, + 每命中 11 x 16 = 176  => {16*2*8.5+176:.0f}")

print("\n== §2 全扫算术表 ==")
for n in (4097, 6144, 8192):
    nb = math.ceil(n / 512)
    row = [nb * 6 * 512 * p for p in (0.029, 0.035, 0.048, 0.0156)]
    print(f"  n={n:5d}/{nb:2d} 块: " + "  ".join(f"{v:7.1f}" for v in row) + f"   机身 {BASE:.1f}")

print("\n== §3b nc 审计 ==")
for name, m_, n_, nc, g, used_meas in (("c4", 25757, 16385, 80, 2.46, 504),
                                       ("c5", 5148, 57345, 40, 1.43, 2056),
                                       ("c6", M, 8192, 80, 2.46, None)):
    print(f"  {name}: g*n/nc = {g*n_/nc:7.0f} (实测 used {used_meas});  n/nc = {n_/nc:6.0f}")
    print(f"       nc* = sqrt(g*m*pc/cb) = {math.sqrt(g*m_*0.71/2.2):.0f}")
c4b = 1301.4 * (1635 - 70) / 1635
_c4 = lambda t: 100.0 / (1.0 + math.log(t / 94.263) / L15)   # c4 用自己的 tbest
print(f"  c4 nc 80->143: 1301.4 -> {c4b:.1f} us, score {_c4(1301.4):.2f} -> {_c4(c4b):.2f},"
      f" 均分 {(_c4(c4b)-_c4(1301.4))/8:+.3f}")

print("\n== §4b cells 折项 ==")
c4 = dict(vec=367, cmp=80, msk=88, hit=39, row=140, dma=110, look=68, ids=43, build=112, un=588)
print(f"  c4 合计 = {sum(c4.values())}  (目标 1635)")
k6 = dict(vec=92, cmp=20, msk=22, hit=17, row=35, dma=27, look=68, ids=43, build=64)
fixed = sum(k6.values())
lo = fixed + c4["un"] * 110 / 504
hi = fixed + c4["un"]
print(f"  c6 = {fixed} + 未归因(128..588) = {lo:.0f}..{hi:.0f}  ->  {lo/BASE:.2f}..{hi/BASE:.2f}x grid")
print(f"  若打平(={BASE:.0f}): t={T*BASE/BASE:.1f} -> 分 {sc(T):.2f} (不变)")

print("\n== §6 天花板（取对剪枝最有利的 0.029） ==")
for cand in (250, 64):
    al = math.ceil(cand / 64) * 64
    save = (512 - al) * 6 * 0.029 + (512 // 32 - al // 32) * 0.8
    t = T * (BASE - save) / BASE
    print(f"  候选{cand:4d} al={al:4d}: 省{save:5.1f} cyc/q -> t={t:6.1f} 分 {sc(t):5.2f}"
          f" 均分 {(sc(t)-sc(T))/8:+.3f}")
print(f"  +0.5 均分所需 t = {TB*1.5**((100/(sc(T)+4.0)-1)*1):.1f}  (用两端算: ", end="")
lo_t, hi_t = 100.0, 2000.0
for _ in range(200):
    mid = (lo_t + hi_t) / 2
    if (sc(mid) - sc(T)) / 8 > 0.5: lo_t = mid
    else: hi_t = mid
print(f"t={lo_t:.1f}, 分 {sc(lo_t):.2f}, 删 {BASE*(1-lo_t/T):.0f} cyc/q)")
