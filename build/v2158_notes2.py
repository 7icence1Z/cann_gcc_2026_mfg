# -*- coding: utf-8 -*-
"""更新 NOTES.md：刀 2 改成「对齐门 + 兜底」的真实口径（第二稿）。"""
import io

P = r"ops\radius\v2158-us4-deep\NOTES.md"
s = io.open(P, encoding="utf-8").read()
assert "\r" not in s

OLD_HEAD = u"""### 刀 2 · `segA`（c2 判题支、c8 的 `by>1` 支）发布：逐槽标量写 → 3 条向量拷贝"""
NEW_HEAD = u"""### 刀 2 · `segA`（c2 判题支、c8 的 `by>1` 支）发布：预填合并 + 对齐门内的向量区段搬"""
assert s.count(OLD_HEAD) == 1
s = s.replace(OLD_HEAD, NEW_HEAD)

OLD = s[s.index(u"- **位置**：L2624"):s.index(u"### 刀 3 ·")]
NEW = u"""- **位置**：L2624（`d2i` int32 视图声明）、L2767–2782（**预填合并 + `V_S`**）、L2840–2880（发布段）。
- **父包**（`v2154` 的 `segA` 发布）：查询循环里**每查询**一条 `Duplicate(o1i[rowOff], -1, kk8)` 预填，
  然后 3 段 `SetValue` 循环按 wrap 顺序逐槽写命中下标 + 逐槽 `d2.GetValue` 取源
  ⇒ 每查询 `nq` 条预填向量指令 + ≤ kk 次 UB 标量写 + ≤ kk 次 UB 标量读。
- **本包两件事**：
  1. **预填合并（深 2a）**：`Duplicate(o1i[q0*kk8], -1, rem*kk8i)` —— `rem` 条逐查询降成 **1 条/tile**，
     外面补一道 `V_S` 排干预填后再进标量发布。
     ⚠️ **不能**提到 tile 循环外一次整段覆盖 `[0, nq*kk8)`：`q0` 是 tile 基址，外面预填会在第二个 tile
     把**上一个 tile 已发布的行**刷回 `-1`（本包第一稿的真实 bug：实测 `bn=20`/`nq=8` 全挂、
     `bn=40`/`nq=4` 全过，分界恰好是 tile 数 2 vs 1 —— 这是"tile 局部性"的强制证据）。
  2. **发布段（深 2b）**：源改为 `d2i`（`d2` 的 int32 视图，父包那批 `ReinterpretCast<int32_t>` 收敛到它）；
     按 `s0 = (xbe>xb)?nAC:nA` / `nb = clamp(H-s0,0,kk-ch)` / `nc = min(nA, kk-ch-nb)` 算三段，
     `ch`/`nb`/`nc`/`s0` **各自都是 8 的倍数**时（`alOK`）用 1–3 条 `Adds(o1i[rowOff+…], d2i[base+…], 0, …)`
     整段搬；**否则退回父包的逐槽 `SetValue`**（含 `d2i.GetValue` 取源）。
     空槽一律吃深 2a 的预填 ⇒ `alOK` 分支不需要尾补 `Duplicate`，兜底分支也不需要逐槽写 `-1`。
- **🔴 为什么必须加 `alOK` 门（第一稿是硬故障，不是性能问题）**：
  910B 向量写按 **32 B 粒度**落盘（AGENTS §4.1）⇒ `Adds`/`Duplicate` 的**基址与长度都必须是 8 的倍数**，
  否则真机 `ACL error 507035`（该格 = Runtime Error = 0 分），而**本地 shim 不查对齐 ⇒ 100% 全绿**。
  `ch`/`s0`/`nb`/`nc` 全是**数据相关的任意整数**；更糟的是段起点不对齐时会**覆写上一段已写对的槽**
  （不只是行尾脏值）⇒ 第一稿那句"尾部 `Duplicate` 会覆盖脏值，32 B 约束结构性满足"**只覆盖行尾、不覆盖段首**，
  是错的。结构上恒对齐的只有：`rowOff = (q0+t)*kk8`（`kk8 = ceil8(kk)`）、`base = t*asw`（`as = ceil256(al)`）、
  `q0*kk8`、`rem*kk8i`、`tot8i`。
- **为什么不是已闭方向**：`v2143-us4-lowb/NOTES.md` §3 的 3-`Adds` 方案**从未进过 `v2136 → v2154` 这条血统**；
  它替换的是**标量 UB 写**，不是被闭过的「写端攒批」。
- **本地实测计数（`build/v2158_verify.py`，机械事实、不是时间）**：
  | 行 | `vec` | `set`（UB 标量写） | `get`（UB 标量读） |
  |---|---|---|---|
  | `c2-de-k32-bx4by4`（窗饱和，`ch==kk` ⇒ `alOK` 命中） | 1200 → **1160** | 25760 → **20640（−5120 = `m·k`，逐槽写全删）** | 38176 → **33056（−5120）** |
  | `c2-sp-k32-bx4by4`（低密度，`alOK` 不成立 ⇒ 兜底） | 1200 → **1000** | 20759 → **20759（±0）** | 31293 → 31293 |
  | `mask-c2-k25-bx4by4` | 1260 → **1060** | 18662 → **18502（−160）** | 29025 → 29025 |
- **预期（`[UNVERIFIED]`）**：**只有 `ch == kk`（x 窗内已填满 `K` 个命中）的行才吃到标量删除**；
  低密度档兑现的是预填合并（`vec` −17%）。若判题 c2 的 x 窗饱和（`n/4 ≫ K` 且命中率不太低 ⇒ 很可能饱和），
  则 c2 每查询省 **2·kk = 64** 条 UB 标量访问，`scalar_time` 应下降；若不饱和，则 c2 只拿到预填合并的
  小收益，**+3.4% 另有其因**（结构线索：c2 与 c8 **都是 `D == 2`**，而 `!segA` 的 c8 也在 `scalar_time` 上 +4%
  ⇒ 共同嫌疑是**刀 3b 的 `mkp` 掩码字构造**（`DD == 2` 支），不是 `segA` 发布）。
- **反证条件**：平台 `c2` 的 `scalar_time` 不降（仍在 7.5 µs 附近），或 c2 µs 仍 ≥ 父包 +0.2 µs ⇒ 刀 2 认负；
  若 c2 与 c8 的 `scalar_time` **同向同幅**变化，则把因归给刀 3b（`DD == 2` 公共支），刀 2 保持交付。

"""
s = s.replace(OLD, NEW)

assert "\r" not in s
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("NOTES ok,", len(s.encode("utf-8")), "B")
