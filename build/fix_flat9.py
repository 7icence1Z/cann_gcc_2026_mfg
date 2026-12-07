# -*- coding: utf-8 -*-
"""v2293-flat-idx-unblock 补丁驱动（从 v2292 整目录复制后跑这一支）。

唯一变量：**打开 ignore_same_index 通路**（c4 = D2/f32/ignSame=1 在 v2292 被 L5649 整格拒）。

四个子改动，逐条论证为什么不能拆：
  A. L5649 闸门去掉 `a.ignSame`（唯一变量本体）。
  B. 自身剔除：d2==0 的道用**纯 float 链**毒成 +inf（Muls/Mins/Adds/Muls/Muls/Add），
     不进掩码 —— 因为 `RadiusFlatAnd4` 是 64-bit 标量字循环（1024 lane = 16 字 × 5 次 UB
     标量访问 ≈ 600 cycle/查询），而两个本地 shim 都**没有** `And`（uint8 掩码与）⇒ 掩码与
     在本机既编不过也验不了。float 链只用仓里已在用的 op（Muls/Mins/Adds/Add）。
     毒成 +inf 而不是 3.4e38：r2 允许取到 FLT_MAX（host 闸 `r*r <= 3.402823466e38f`），
     3.4e38 会与 r2 撞在 `<=` 上 ⇒ 一次 `Muls(3.4e38f)` 让 FLT_MAX 溢出到 inf，稳。
  C. 重对数守卫：坐标完全相同的两点会让"零距剔除"多于一格 ⇒ 先数零距道数 zv，zv>1 就
     `over=true` 整体回落父路径（正确性优先，代价只是那格不快）。
     zv==0（自身点不在本池，理论上不该发生）也算安全：无毒可下。
  D. 四个硬闸改前缀截断：RCAP(4096) / PP(1024) 超限不再整格回退，而是保留**前缀**；
     分配是按 id 升序压实进 res/pool ⇒ 截断保留的正是"最小 id 的前缀"，只要命中数
     `nhv >= kk` 前 K 个答案就与全量一致（first-K = 最小 K 个 id）。命中数不够才 `over`。
  E. m 上限 65536 -> 1048576（host `csr_shaped` 允许到 131072，c4 的 m 只测到下限 12288，
     上限未知；核内窗口比 host 松，避免"host 放行、核内秒退"的哑火）。

闸门额外一条：`a.ignSame && m != n` 仍拒。题面 ignore_same_index 的"自身对"只在同一点集
里存在于坐标中；m != n 时父路径按 id 相等剔除，核内按坐标剔除不是同一件事。

用法：
  python -B build/fix_flat9.py            # DRY-RUN（只核对每个 hunk 命中 1 次）
  python -B build/fix_flat9.py --apply    # 写回
"""
import io
import sys

P = r'ops\radius\v2293-flat-idx-unblock\op_kernel\radius.cpp'
DRY = '--apply' not in sys.argv

HUNKS = []


def h(name, old, new):
    HUNKS.append((name, old, new))


# ---------------- A: 入口闸门 ----------------
h('A-gate',
  """    if (a.ignSame || a.seg || a.bx > 1 || a.by > 1) { return false; }\n""",
  """    if (a.seg || a.bx > 1 || a.by > 1) { return false; }\n""")

# ---------------- E: n/m 上限 + B: ignSame 的 m==n 前置 ----------------
h('E-nm-cap',
  """    if (n < 4096 || n > 65536 || m < 512 || m > 65536) { return false; }\n""",
  """    if (n < 4096 || n > 1048576 || m < 512 || m > 1048576) { return false; }\n"""
  """    // [v2293] ignore_same_index 的"自身对"只在同一点集里存在（m==n）；否则父路径按 id 相等\n"""
  """    //   剔除，核内按坐标剔除不是同一件事 ⇒ 仍拒。\n"""
  """    if (a.ignSame && m != n) { return false; }\n""")

# ---------------- D1: P2 候选溢出 -> 前缀截断 ----------------
h('D1-resTrunc-decl',
  """    int32_t nRes = 0;\n""",
  """    int32_t nRes = 0;\n"""
  """    bool resTrunc = false;   // [v2293] 候选按 id 升序压实 ⇒ 超 RCAP 截断的是前缀\n""")

h('D2-resTrunc-body',
  """        if (nRes + got + 8 > RCAP) { over = true; continue; }\n""",
  """        if (nRes + got + 8 > RCAP) { resTrunc = true; break; }\n""")

# ---------------- D3: 池溢出 -> 前缀截断 ----------------
h('D3-poolTrunc-decl',
  """        int32_t nPool = 0;\n        bool poolOver = false;\n""",
  """        int32_t nPool = 0;\n        bool poolTrunc = false;\n""")

h('D4-poolTrunc-body',
  """                if (nPool + gc8 > PP) { poolOver = true; break; }\n""",
  """                if (nPool + gc8 > PP) { poolTrunc = true; break; }\n""")

h('D5-poolTrunc-proceed',
  """        if (poolOver) { over = true; continue; }\n""",
  """        // [v2293] 池超 PP 不再整格回退：池是 id 前缀，命中数够 kk 时逐查询校验即可（见内层）。\n"""
  """        const bool trunc = resTrunc || poolTrunc;\n""")

# ---------------- B/C: 内层 自身剔除 + 重对数守卫 ----------------
h('B-ignSame-poison',
  """                CompareScalar(u.msk, ddx[q * PP], a.r2, CMPMODE::LE, (uint32_t)PP);\n"""
  """                PipeBarrier<PIPE_V>();\n"""
  """                Duplicate(gathJ, (int32_t)-1, PP);\n""",
  """                if (a.ignSame) {\n"""
  """                    // [v2293] 自身点 d2 恒 == 0 ⇒ 纯 float 链毒成 +inf（不改掩码、不改 id 序）：\n"""
  """                    //   0 -> 0 -> 0 -> -1 -> -3.4e38 -> -inf 号 -> 再乘一次得 +inf；非自身恒 0。\n"""
  """                    CompareScalar(u.msk, ddx[q * PP], 0.0f, CMPMODE::EQ, (uint32_t)PP);\n"""
  """                    PipeBarrier<PIPE_V>();\n"""
  """                    uint64_t zv = 0;\n"""
  """                    RADIUS_RGM(tA, ddx[q * PP], PP, zv);   // 零距道数（自身点 + 可能的重复点）\n"""
  """                    PipeBarrier<PIPE_V>();\n"""
  """                    Muls(tB, ddx[q * PP], 3.4e38f, (uint32_t)PP);\n"""
  """                    PipeBarrier<PIPE_V>();\n"""
  """                    Mins(tB, tB, 1.0f, (uint32_t)PP);\n"""
  """                    PipeBarrier<PIPE_V>();\n"""
  """                    Adds(tB, tB, -1.0f, (uint32_t)PP);\n"""
  """                    PipeBarrier<PIPE_V>();\n"""
  """                    Muls(tB, tB, -3.4e38f, (uint32_t)PP);\n"""
  """                    PipeBarrier<PIPE_V>();\n"""
  """                    Muls(tB, tB, 3.4e38f, (uint32_t)PP);\n"""
  """                    PipeBarrier<PIPE_V>();\n"""
  """                    Add(ddx[q * PP], ddx[q * PP], tB, (uint32_t)PP);\n"""
  """                    PipeBarrier<PIPE_V>();\n"""
  """                    if ((int32_t)zv > 1) { over = true; continue; }   // 坐标重对 ⇒ 交给父路径\n"""
  """                }\n"""
  """                CompareScalar(u.msk, ddx[q * PP], a.r2, CMPMODE::LE, (uint32_t)PP);\n"""
  """                PipeBarrier<PIPE_V>();\n"""
  """                Duplicate(gathJ, (int32_t)-1, PP);\n""")

h('C-trunc-guard',
  """                int32_t nh = (int32_t)nhv;\n""",
  """                int32_t nh = (int32_t)nhv;\n"""
  """                if (trunc && nh < kk) { over = true; }   // [v2293] 截断后命中够 kk 才等于 first-K\n""")

# ---------------------------------------------------------------- 执行
s = io.open(P, encoding='utf-8', newline='').read()
buf = s.encode('utf-8')
print('before: %d B / %d 行' % (len(buf), s.count('\n') + 1))
for name, old, new in HUNKS:
    n = s.count(old)
    print('  %-22s hit=%d' % (name, n))
    assert n == 1, 'hunk %s 命中 %d 次（要求恰好 1）' % (name, n)
    s = s.replace(old, new, 1)

nb = s.encode('utf-8')
print('after : %d B (+%d)' % (len(nb), len(nb) - len(buf)))
assert '\r' not in s, 'CRLF 出现'
assert not nb.startswith(b'\xef\xbb\xbf'), 'BOM 出现'
if DRY:
    print('DRY-RUN（加 --apply 才写）')
    sys.exit(0)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
chk = io.open(P, 'rb').read()
assert chk == nb
print('WROTE', len(chk), 'CRLF', chk.count(b'\r\n'), 'BOM', chk[:3] == b'\xef\xbb\xbf')
