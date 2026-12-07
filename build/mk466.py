# -*- coding: utf-8 -*-
"""v466-tabvec 生成器：从 v464-burstgrid 整目录复制，然后做**唯一变量**替换。

唯一变量 = 字节偏移表 `ix` 的**造表方式**：
  标量 `ntab/2` 次 int64 `SetValue`（v429 的 64 位并写） → `CreateVecIndex` + `Muls(int32)`，
  表本体搬到 `ubEnd` 之后的**新槽**（64 B 对齐），旧槽 `oIXB` 原样保留但不再有消费者。

依据（都是真机读数，不是推断）：
  * 第 157/159/160 炮在本函数里用向量原语造表，三次 case 1 即 Runtime Error；
  * 第 219 炮 v465 在本函数**同一个模板**里用 `Muls(LocalTensor<int32_t>, LocalTensor<int32_t>, int32_t, int32_t)`
    写 `ubEnd` 之后的新槽，8/8 Pass ⇒ 原语可用，位置才是可疑项；
  * `CreateVecIndex(dst, (int32_t)0, (int32_t)n)` 的真机 8/8 证据见 v344/v326 的向量臂。
"""
import hashlib
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS = os.path.join(ROOT, 'ops', 'radius')
SRC = os.path.join(OPS, 'v464-burstgrid')
DST = os.path.join(OPS, 'v466-tabvec')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

p = os.path.join(DST, 'op_kernel', 'radius.cpp')
s = io.open(p, encoding='utf-8', newline='').read()
orig_len = len(s)


def rep(old, new, tag):
    assert s.count(old) == 1, '%s: anchor count = %d' % (tag, s.count(old))
    return s.replace(old, new)


# ------------------------------------------------------------------ H1: 头注释
s = rep(
    '// ===================== [v464 · 本包唯一变量] 写端攒批：槽值先进 UB，再按 chunk 一次 DataCopyPad =====================',
    '// ===================== [v466 · 本包唯一变量] 字节偏移表改成向量造表（CreateVecIndex + Muls，槽位搬到 ubEnd 之后）=====',
    'H1')

# ------------------------------------------------------------------ R1: 新槽（wEnd 之后，16 KB）
OLD_R1 = """    // [v464] 攒批缓冲的静态闸：放不下就**只关掉攒批**（绝不因为缓冲而把整条向量臂关掉）
    const bool wOK = (wEnd <= (188u * 1024u));
    (void)wOK;
"""
NEW_R1 = """    // [v464] 攒批缓冲的静态闸：放不下就**只关掉攒批**（绝不因为缓冲而把整条向量臂关掉）
    const bool wOK = (wEnd <= (188u * 1024u));
    (void)wOK;
    // ===== [v466 · 本包唯一变量] 向量造表的两块新槽（**排在 wEnd 之后**，既有偏移一个不动）=====
    //   oIX2 : 表本体 NB 项 uint32（8 KB，64 B 对齐）
    //   oIXS : CreateVecIndex 的 scratch（8 KB，64 B 对齐）
    const uint32_t oIX2 = (wEnd + 63u) & ~63u;
    const uint32_t oIXS = oIX2 + (uint32_t)(NB * 4);
    const uint32_t tEnd = oIXS + (uint32_t)(NB * 4);
    if (tEnd > (188u * 1024u)) { return false; }     // **在任何写之前**；真机 8 格最大 186 700 B
"""
s = rep(OLD_R1, NEW_R1, 'R1')

# ------------------------------------------------------------------ R2: 表指针改指新槽
OLD_R2 = """    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIXB, (uint32_t)NB);   // 字节偏移 e*(DD*4)（Gather 用；uint32 是第 140/144 炮证过的形态）
    LocalTensor<int64_t>  ix64(TPosition::VECCALC, oIXB, (uint32_t)(NB / 2));  // [v429] 同址 64 位视图：一次写两个相邻表项
"""
NEW_R2 = """    (void)oIXB;   // [v466] 旧表槽不再有消费者（槽位保留不删 ⇒ 其余槽地址逐字节不变）
    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIX2, (uint32_t)NB);   // 字节偏移 e*(DD*4)（Gather 用；uint32 是第 140/144 炮证过的形态）
"""
s = rep(OLD_R2, NEW_R2, 'R2')

# ------------------------------------------------------------------ R3: 造表本体
OLD_R3 = """    {
        const uint32_t st = (uint32_t)(DD * 4);
        uint32_t e = 0;
        for (; e + 1u < ntab; e += 2u) {
            const uint64_t lo = (uint64_t)(e * st);
            const uint64_t hi = (uint64_t)((e + 1u) * st);
            ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));
        }
        if (e < ntab) { ix.SetValue(e, e * st); }
    }
"""
NEW_R3 = """    {
        // ===== [v466 · 本包唯一变量] 向量造表：`CreateVecIndex` 出 0..nb8-1 的阶梯，
        //   再 `Muls` 一次乘成字节偏移 `e * (DD*4)`
        //   —— 可证性：两个原语的名字/签名/参数类型**逐字**取自本仓真机跑过的形态
        //      (`CreateVecIndex(dst,(int32_t)0,(int32_t)n)` = v344 向量臂；
        //       `Muls(LocalTensor<int32_t>, LocalTensor<int32_t>, int32_t, int32_t)` = v465 的预铺 L1208，
        //       第 219 炮 8/8 Pass)；表值与标量版逐字节相同（乘的是同一个 `DD*4`）。
        //   —— 计数向上取 8 的倍数（int32 的 32 B 对齐要求；多造的尾项 = 更大的偏移，消费者只读 < ntab ⇒ 无影响）。
        //   —— 同步：紧随其后的 `PipeBarrier<PIPE_ALL>()` 既覆盖 V→V（Gather/GatherMask 同 pipe）也覆盖跨 pipe。
        const uint32_t nb8 = (ntab + 7u) & ~7u;
        LocalTensor<int32_t> tw(TPosition::VECCALC, oIXS, (uint32_t)NB);
        LocalTensor<int32_t> iw(TPosition::VECCALC, oIX2, (uint32_t)NB);
        CreateVecIndex(tw, (int32_t)0, (int32_t)nb8);
        Muls(iw, tw, (int32_t)(DD * 4), (int32_t)nb8);
    }
"""
s = rep(OLD_R3, NEW_R3, 'R3')

io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('wrote', p, len(s), 'bytes (v464 was', orig_len, ')')
print('kernel md5', hashlib.md5(s.encode('utf-8')).hexdigest().upper(), len(s))
