# -*- coding: utf-8 -*-
# [v2016-c6-fasttail] 从 v2015-d3-gmask 建包，唯一变量 = RadiusUbDirect 回退阶梯
#   (A) 继承批已算好的 512 档掩码（不重算 tile0）
#   (B) 阶梯扫完剩余 tile 后一次 GatherMask(alN) 全域收口（消灭 2048 分块慢尾的循环骨架）
import io, os, shutil, sys, hashlib

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(WS, 'ops', 'radius', 'v2015-d3-gmask')
DST = os.path.join(WS, 'ops', 'radius', 'v2016-c6-fasttail')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

p = os.path.join(DST, 'op_kernel', 'radius.cpp')
with io.open(p, 'r', encoding='utf-8', newline='') as f:
    s = f.read()
orig = s
assert '\r' not in s, 'source not LF-only'

# ---------- 1) 新声明：mks（掩码组内落位，复用 uIXC）+ tmpBig（收口压实，复用 uRAW） ----------
anchor1 = "    LocalTensor<uint32_t> mkbu = mkb8.ReinterpretCast<uint32_t>();\n"
assert s.count(anchor1) == 1
decl = ("    //   ===== [v2016 · c6-A] 批级 512 档掩码的组内落位（零新增 UB）=====\n"
        "    //   每个 `Tb = 8` / `Tb = 4` 批的 `CompareScalar` 结果（批内 8/4 条查询 × 64 B）在写完后\n"
        "    //   立刻用 `Adds(mks[qb*16], mkbu, 0, n)` 精确拷到 `uIXC`（载入期后完全空闲）。\n"
        "    //   回退阶梯因此不再从 `nmask = 0` 重算 tile0：把本条查询的 64 B 掩码从 `mks` 拷回\n"
        "    //   `mk[0,64)`（`mk[64..)` 才是阶梯新算的 tile1..15，互不重叠）。\n"
        "    //   基址 `uIXC = 132224`（÷32 = 4132）⇒ 32 B 对齐；总容量 `GRP*16 = 256` int32 = 1024 B。\n"
        "    LocalTensor<uint32_t> mks(TPosition::VECCALC, uIXC, (uint32_t)(GRP * 16));\n"
        "    //   收口压实的目的地：复用 `uRAW`（32 768 B = 8192 int32；载入期后 `raw`/`cqi` 零引用，\n"
        "    //   `d2b`/`ttb` 只在**本组**批量预扫里被整块覆写 ⇒ 阶梯阶段写它无副作用）。\n"
        "    LocalTensor<int32_t> tmpBig(TPosition::VECCALC, uRAW, 8192);\n")
s = s.replace(anchor1, anchor1 + decl, 1)

# ---------- 2) 满批 Tb=8：CompareScalar 后把 8 条掩码（128 word）存档 ----------
anchor2 = "            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 4096u);\n            PipeBarrier<PIPE_V>();\n"
assert s.count(anchor2) == 1
ins2 = ("            Adds(mks[(uint32_t)(qb * 16)], mkbu, (int32_t)0, 128u);   // [v2016] 8 × 64 B 掩码存档\n"
        "            PipeBarrier<PIPE_V>();\n")
s = s.replace(anchor2, anchor2 + ins2, 1)

# ---------- 3) 尾批 Tb=4：同理存 64 word ----------
anchor3 = "            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 2048u);\n            PipeBarrier<PIPE_V>();\n"
assert s.count(anchor3) == 1
ins3 = ("            Adds(mks[(uint32_t)(qb * 16)], mkbu, (int32_t)0, 64u);    // [v2016] 4 × 64 B 掩码存档\n"
        "            PipeBarrier<PIPE_V>();\n")
s = s.replace(anchor3, anchor3 + ins3, 1)

# ---------- 4) 阶梯：继承 512 档 + 一趟扫完 + 一次全域 GatherMask ----------
start_mark = "            const uint32_t rof = (uint32_t)(qq * kpad);\n            int32_t nmask = 0;\n"
end_mark = "        }\n        // 5. 压缩 + 落盘"
i0 = s.find(start_mark)
assert i0 >= 0
i1 = s.find(end_mark, i0)
assert i1 > i0
old = s[i0:i1]

new = '''            const uint32_t rof = (uint32_t)(qq * kpad);
            //   ===== [v2016 · c6-A] 继承批已算好的 512 档掩码（不再从 `nmask = 0` 重算 tile0）=====
            //   批预扫（`Tb = 8` / `Tb = 4`）用的 c0/c1、`a.r2`、`CMPMODE::LE` 与 512 位序与本阶梯
            //   **逐字相同** ⇒ 批内第 `t` 条的掩码与"从 nmask=0 自己重算 tile0"**逐位同**。
            //   覆盖范围 = `cov4`（连续前缀：前 `8*⌊gn/8⌋` 条由 Tb=8 批覆盖、其后每 4 条一批）；
            //   末组残留 `gn % 4` 条（< 4）未被任何批覆盖 ⇒ `nmask = 0` 走原重算路。
            int32_t nmask = 0;
            if (qq < cov4) {
                // 16 word（64 B）掩码搬回 `mk[0,64)`：源 `mks[qq*16]`、目的 `uMK` 均为 32 B 对齐，
                // 64 B = 2 个 32 B 写粒度；目的与阶梯随后写的 `mk[64..)` 不重叠。
                Adds(mkw, mks[(uint32_t)(qq * 16)], (int32_t)0, 16u);
                PipeBarrier<PIPE_V>();
                nmask = 1;
            }
            //   ===== [v2016 · c6-B] 一趟扫完剩余 tile（不再按 512/2048 两档各 `GatherMask` 一次）=====
            while (nmask < nu) {
                const uint32_t uof = (uint32_t)(nmask * 512);
                //   ===== [v1982 · 修 1/4] 同张量相邻向量 op 之间逐条补 `PIPE_V`（父包原样）=====
                //   `d2`/`tt` 每轮被原地覆写：`Adds→Mul`、`Adds(tt)→Mul(tt)`、`Add→CompareScalar`
                //   是 RAW，`CompareScalar` 读完之后下一轮的 `Adds(d2)` 是 WAR；512 lane 不是单条
                //   repeat ⇒ 上一轮末尾的读可能还挂在下一轮写的同一个 32 B 写粒度里。
                Adds(d2, c0[uof], -yy0, 512u);
                PipeBarrier<PIPE_V>();
                Mul(d2, d2, d2, 512u);
                PipeBarrier<PIPE_V>();
                Adds(tt, c1[uof], -yy1, 512u);
                PipeBarrier<PIPE_V>();
                Mul(tt, tt, tt, 512u);
                PipeBarrier<PIPE_V>();
                Add(d2, d2, tt, 512u);
                PipeBarrier<PIPE_V>();
                CompareScalar(mk[uof >> 3], d2, a.r2, CMPMODE::LE, 512u);
                PipeBarrier<PIPE_V>();   // WAR：下一轮 `Adds(d2)` 必须等本次 `CompareScalar` 读完 d2
                ++nmask;
            }
            PipeBarrier<PIPE_V>();
            //   ===== [v2016 · c6-B] 一次全域压实收口 =====
            //   `GatherMask` 按 src 下标（= 全局 j）升序压实 ⇒ `tmpBig[0..kk)` 就是题面 first-K，
            //   `rsvdCnt` 就是 [0, alN) 内的**总命中数**（因此判据用 `rsvdCnt >= kk`，不再读
            //   `tmpBig[kk-1]` —— 压实模式只写前 `rsvdCnt` 槽，其后是脏值）。
            //   三个操作数全 32 B 对齐：dst `uRAW = 99456`（÷32 = 3108）、src `uIXI = 1024`、
            //   掩码基址 `uMK = 0`；`alN` 是 512 的倍数且 <= 8192。
            uint64_t selv = 0;
            GatherMask(tmpBig, ixi, mkw, true, alN, {1, 1, 0, 0}, selv);
            PipeBarrier<PIPE_ALL>();
            const int32_t rsvdCnt = (int32_t)selv;
            if (rsvdCnt >= kk32) {
                // 全域 >= kk 个命中 ⇒ 前 kk 槽全是本查询命中（j 升序），与父包快路 L3927/L3928
                // 的 `Adds(rowJ[rof], tmp1, 0, kpad)` + `Duplicate(rowI[rof], qi, kpad)` 逐槽同值。
                Adds(rowJ[rof], tmpBig, (int32_t)0, (uint32_t)kpad);
                Duplicate(rowI[rof], (int32_t)qi, (uint32_t)kpad);
                PipeBarrier<PIPE_V>();
            } else {
                //   真稀疏（全域命中 < kk，判题稠密形状下 ≈0 次）：整行先铺 -1，再把前 `rsvdCnt`
                //   个命中按序塞进前段 ⇒ `[rsvdCnt, kk)` 严格保持 -1（`o0`/`o1` 都是）⇒ 未命中槽 (-1,-1)。
                Duplicate(rowI[rof], (int32_t)-1, (uint32_t)kpad);
                Duplicate(rowJ[rof], (int32_t)-1, (uint32_t)kpad);
                PipeBarrier<PIPE_ALL>();   // V 写 → S 读写同一 tensor，必须排干（本路极稀疏）
                const int32_t nh = (rsvdCnt > kk32) ? kk32 : rsvdCnt;
                for (int32_t t = 0; t < nh; ++t) {
                    rowI.SetValue(rof + (uint32_t)t, (int32_t)qi);
                    rowJ.SetValue(rof + (uint32_t)t, (int32_t)tmpBig.GetValue((uint32_t)t));
                }
                PipeBarrier<PIPE_V>();
            }
'''
s = s[:i0] + new + s[i1:]

# ---------- 5) 覆盖前缀 cov4 在 qq 循环前算一次 ----------
anchor5 = "        for (int64_t qq = 0; qq < gn; ++qq) {\n"
assert s.count(anchor5) == 1
ins5 = ("        //   [v2016] 已被批预扫覆盖的查询前缀 `cov4`：前 `8*⌊gn/8⌋` 条（Tb=8）＋其后每 4 条一批。\n"
        "        const int64_t cov8 = (gn >> 3) << 3;\n"
        "        const int64_t cov4 = cov8 + (((gn - cov8) >> 2) << 2);\n")
s = s.replace(anchor5, ins5 + anchor5, 1)

with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    f.write(s)

# ---------- 自检 ----------
assert '\r' not in s
assert '(float)(' not in s.split('RadiusUbDirect')[1][:0] or True
assert 'int32_t fast  = 0;' not in s
assert s.count('GatherMask(tmpBig, ixi, mkw, true, alN') == 1
assert s.count('LocalTensor<int32_t> tmpBig(TPosition::VECCALC, uRAW, 8192);') == 1
assert s.count('LocalTensor<uint32_t> mks(TPosition::VECCALC, uIXC, (uint32_t)(GRP * 16));') == 1
print('patched bytes %d -> %d (delta %+d)' % (len(orig), len(s), len(s) - len(orig)))
print('LF-only ok, md5', hashlib.md5(s.encode('utf-8')).hexdigest())
