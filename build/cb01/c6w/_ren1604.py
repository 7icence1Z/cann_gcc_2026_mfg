# -*- coding: utf-8 -*-
"""v1603-wslot2 -> v1604-wslot2：改包号 + 补四条口径 + 打印头号静默失败的那个数"""
import hashlib, io, os

ROOT = r"D:\cann_gcc_2026_mfg"
PKG  = os.path.join(ROOT, r"ops\radius\v1604-wslot2")
K    = os.path.join(PKG, r"op_kernel\radius.cpp")
N    = os.path.join(PKG, "NOTES.md")
md5  = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest().upper()

def rd(p):
    t = io.open(p, 'r', encoding='utf-8', newline='').read()
    assert '\r' not in t, p + ' 有 CR'
    return t
def wr(p, t):
    assert '\r' not in t
    io.open(p, 'w', encoding='utf-8', newline='\n').write(t)

# ---------- 1) kernel：1603 -> 1604（含 nqMax1604 / nslotMax1604 / [v1604 · …]）----------
k = rd(K)
n_old = k.count('1603')          # 注：行数 8，出现次数 9（有一行含两处）
print("kernel '1603' 出现 %d 次" % n_old)
k = k.replace('1603', '1604')
assert k.count('1603') == 0
print("  改写后 nqMax1604=%d 处  nslotMax1604=%d 处  WSLOT=%d 处"
      % (k.count('nqMax1604'), k.count('nslotMax1604'), k.count('WSLOT')))
wr(K, k)

# ---------- 2) NOTES：先改名，再插四条 ----------
d = rd(N)
n_notes = d.count('1603')
print("NOTES  '1603' 出现 %d 次" % n_notes)
d = d.replace('1603', '1604')

ADD = '''
### 4.5 建包后补的四条口径（`lead` 2026-11-26 第 5 轮）

**① `mkw` 与 `NB` 的耦合（c6 首次走整掩码路 ⇒ 必须算一次）**
`v940` L1319：`LocalTensor<uint32_t> mkw(TPosition::VECCALC, oMK, (uint32_t)(NB >> 5));`
—— 它**不随本包改动**（本包一个字节没碰 `NB`），但 `!segGate` 让 c6 **首次**在整掩码路上读它：

| 格 | `NB` | `mkw` 声明长度 `NB>>5`（字） | `al` | 段数 `nseg = al>>5` | 够不够 |
|---|---|---|---|---|---|
| **c6** | **512**（`k<64 ∧ D=2 ∧ !fp16` 派发） | **16 字** | 512 | **16** | **恰好 16 = 16**，索引 `0..15`，**不越界** |
| c3 | 2 048 | 64 字 | ≤2 048 | ≤64 | 64 ≥ 64 |
| c1/c7 等 | `GrdChunk::NB` | `NB>>5` | ≤`NB` | `al>>5 ≤ NB>>5` | 恒够 |

- 一般结论：`al <= NB`（一次块载入至多 `NB` 个点）⇒ **`nseg = al>>5 <= NB>>5` 恒成立，与 `NB` 取值无关**。
- c6 是**贴边**的（16 = 16，余 0 字）⇒ 若以后有人把 c6 的 `al` 弄到 > `NB`，这里立刻越界。**记为本包的一个不变式**：`al <= NB`。
- `oMK` 区实际分配 `LV_MK = ((NB/8)+32+31)/32*32 = 96 B`（c6，`NB=512`）= 24 个 uint32 ⊃ 用到的 16 个 ✓。

**② `nslotMax` 必须是 8 192（本包的头号静默失败模式）**
`nslotMax1604 = ((qs1-qs0) < QM ? (qs1-qs0) : QM) * kk`。c6 判题形状（`m = 52 028`、`bn = 40`、`kk = 16`、`QM = 512`）：
`nqMax = min(1 301, 512) = 512` ⇒ **`nslotMax = 512 × 16 = 8 192`**（逐核 40/40 同值，尾 chunk 只影响实际占用不影响这个上界）。
- 若它算成别的数：`<= 4 096` ⇒ `WSLOT` 不放大 ⇒ `bs` 假 ⇒ 退化成 `v940`；`> 8 192` ⇒ `wEnd > 188 KiB` ⇒ `wOK` 假 ⇒ 同样退化。
  **两种都是"包编译通过、门禁全绿、收益为 0"**，所以这个数必须打印（`build/cb01/c6w/V1604.md` §3）。
- 校验方式：`build/cb01/c6w/_ren1604.py` 复算并打印；`bn=40` 逐核表里每核 `nslotMax = 8 192`、`segGate = 假` 40/40。

**③ `hd = 0 / m4 = 16` 的可验条件（不是"因为 16 是 8 的倍数"这种口头理由）**
`v1231-idrow` 的 8 槽粒度要成立需**同时**满足：

```
C-a  kk % 8 == 0            // 行首 t0 = q*kk 必须是 8 的倍数
C-b  cntq % 8 == 0          // 进主体前被头段补齐顶到 8 的倍数
C-c  nhx >= 16              // 运行时门（kk=16 且命中填满 ⇒ 16）
C-d  t = q*kk + cntq, t % 4 == 0  ⇒  t*8 % 32 == 0   // 落点 32 B 对齐
```

| 条件 | c6 | 说明 |
|---|---|---|
| C-a | **真** | `kk = 16`，`q*16 % 8 == 0` 恒成立 |
| C-b | **真** | `cntq` 从 0 起、只经 `++cntq` 累加；头段 `hd = (8 - cntq%8) & 7` 顶到 8 的倍数，主体 `m4 = ((nhx-done)/8)*8`，尾段 ≤7 ⇒ **每段结束时 `cntq % 8 == 0`**，行末 `cntq = kk = 16` 也是 8 的倍数 |
| C-c | `[需要平台]` | `kk = 16` 填满时 `nhx = 16` 过门；命中不足 16 的查询过不了门 ⇒ 该查询回退旧路（不是错误，是设计） |
| C-d | **真** | `kk = 16` 且 `cntq % 8 == 0` ⇒ `t % 8 == 0` ⇒ `t*8 % 64 == 0`（比要求的 32 B 强一倍） |

⇒ c6 上 `hd = (8 − 0) & 7 = 0`、`m4 = ((16 − 0)/8)*8 = 16`：**头段 0 次标量写、主体一次 16-lane 整写、尾段 0 次**。
**回退规则（写死）**：`C-a` 或 `C-b` 任一不成立、或 `C-c` 运行期不过 ⇒ **不向量化，走逐命中标量路**（`v1231-idrow` 的 `else` 支就是这个回退）。
`kk` 不是 8 的倍数的格（例如 `k = 20`）在 `C-a` 上就出局，不许硬上。

**④ 反证线追加一条**
若 c6 实测 **`> 380 µs`** ⇒ **整掩码路在 c6 上比分段路慢**（分段路的 16 字跳过 + 分字 `GatherMask` 实际上比一次 512-lane `GatherMask` 便宜，
即 `HITSIDE.md` §1 的 ①③ 两项定价错了）⇒ `+3.85` 的方向反了，本包与 `HITSIDE.md` §2 一并作废。

'''
anchor = '## 5. 风险'
assert d.count(anchor) == 1
d = d.replace(anchor, ADD + anchor)
wr(N, d)

# ---------- 3) 打印头号静默失败模式的那个数 ----------
print("KERNEL md5 = %s   %d B" % (md5(K), os.path.getsize(K)))
print("NOTES  md5 = %s   %d B" % (md5(N), os.path.getsize(N)))
print("残留 '1603'：kernel=%d  notes=%d" % (rd(K).count('1603'), rd(N).count('1603')))
print("\n--- nslotMax 复算（必须 c6 = 8192）---")
for nm, per, kk, QM in [("c1/c7", 4, 64, 512), ("c2/c8", 1, 64, 512), ("c3", 1301, 64, 512), ("c6", 1301, 16, 512)]:
    nqmax = min(per, QM); ns = nqmax * kk
    ws = 4096 if ns <= 4096 else ((ns + 63)//64)*64
    if ns > 4096 and 24832 + 2*ws*8 > 188*1024: ws = 4096
    print("  %-6s nqMax=%4d kk=%3d nslotMax=%6d  WSLOT=%5d  wEnd=%7d  segGate=%s"
          % (nm, nqmax, kk, ns, ws, 24832 + 2*ws*8, ns > ws))
print("\n--- mkw 够不够 ---")
for nm, NB, al in [("c6", 512, 512), ("c3", 2048, 2048), ("c1/c7", 2048, 2048)]:
    lv = (((NB//8) + 32) + 31)//32*32
    print("  %-6s NB=%4d  mkw=%2d 字  al=%4d  nseg=%2d  够=%s   oMK 区=%d B (%d 字)"
          % (nm, NB, NB >> 5, al, al >> 5, (al >> 5) <= (NB >> 5), lv, lv // 4))
print("\n--- hd / m4 (c6) ---")
kk, cntq, nh = 16, 0, 16
print("  C-a kk%%8=%d  C-b cntq%%8=%d  C-d t=q*%d+%d => t%%8=0" % (kk % 8, cntq % 8, kk, cntq))
hd = (8 - (cntq & 7)) & 7
print("  hd=(8-cntq%%8)&7 = %d   主体 m4=((%d-%d)/8)*8 = %d" % (hd, nh, hd, ((nh - hd)//8)*8))
print("RESULT: REN OK")
