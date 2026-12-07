# -*- coding: utf-8 -*-
"""[v794-cellsfill2] cells 档：全体协作整段预填 `(-1,-1)` + 一次 `SyncAll`，各臂只写命中。

## 为什么 v793 错（真机读数，不是推理）

`v793-cellsfill` 把预填放在 `RadiusQueryCells` 里、范围用 `[qs0,qs1)`：
真机 `ab24_c4_*` **384.8 → 212.8 µs（−44.7%）** 但 `verify=FAIL 34990/768000`。
原因（读码确认）：cells 臂的**写属主不是 `[qs0,qs1)`** —— 格子按
`ticket = cell*a.m/nc ∈ [qs0,qs1)` 分给核（L2194-2195），而一个格子的查询**散布在整个 id 空间**
⇒ 本核预填的区间会盖掉别的核已写的命中。**收益是真的，范围是错的。**

## 本包唯一变量

`Process` 顶层（早于 fast/slow 分路，所有核必然都到达）在 **cells 档门**内做：

1. 全体协作把整张输出 `[0, e)`（`e = m*k`，两平面）用 512 槽 int64(-1) 图案 + `DataCopyPad` 填 -1，
   每核负责 `e/8` 个 64 B 单元中的 1/bn 段（连续、对齐）；尾部 <8 槽由末核标量收（< 64 B）。
2. `SyncAll()` 一次（**最外层作用域，所有核各执行一次**）。
3. 删掉 `RadiusCellGroup` 的逐槽尾写（行内 `[count,k)` 已全是 -1）⇒ 写回只剩命中。

**门（全部取自 tiling，逐核同值 ⇒ 不会有人不进 SyncAll）**：
`bx==1 && by==1 && m∈[512,65536] && k%8==0 && n∈[1024,0x1000000] && r>0 && r2 有限 && o0 64B 对齐`
`&& (armWorth 判据逐字相同)` —— 最后一条保证 **c3（m≈1500,n≈16384）不进**，
不然它要白付 ~3 µs 预填 + 屏障（`[机]` armWorth 对 c3 为 `-1012 < 0`，v725 已证 c3 会被它踢出）。

## 代价 / 预期（全部可复算）

- 预填量 = `m*k*8*2 B`。c4（m≈6e3,k=64）= 6.1 MB / 40 核 = **153 KB/核**，≈20 次 2 KB DMA ⇒ ~5 µs + 屏障 ~1 µs。
- 省下 = 尾槽标量存：判题密度下 **88 次存/查询**（`[机]` DECOMP 56% 写回、`[机]` 同 run A/B/A 383.5 vs 171.4 µs）
  ⇒ c4 383.5 → **预期 ~215 µs**（−44%）。
- 预登记判据：① `_suite_vec` 29/29；② `ab24_c4_*` `verify=PASS 0/768000` 且 **< 260 µs**；
  ③ `ab24_c5_*`(fp16 D3) / `ab24_c6b_*` 同样 PASS 且下降；④ 判题 8/8 Pass、precision 全 1，c4/c5/c6 同降 ≥20%，
  且 c1/c2/c3/c7/c8 **逐格不动**（不进门的构造性保证）。

用法: python -X utf8 -B build/cloud24_mk794.py
"""
import hashlib
import pathlib
import shutil

BASE = "v735-qcells-ncby-n"
NEW = "v794-cellsfill2"

TAIL_OLD = """    for (int q=0; q<nq; ++q) {
        int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;
        for (int64_t j=u.counts.GetValue(q); j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }
    }
}"""

TAIL_NEW = """    // [v794] 尾槽不再逐槽标量存：`Process` 顶层已把整张输出两平面预填 (-1,-1)（全体协作 + 一次 SyncAll）。
    (void)epoch; (void)first; (void)nq;
}"""

ANCHOR = """    RadiusSeg s0;
    RadiusSeg s1;"""

FILL = """    // ===== [v794 · 本包唯一变量] cells 档整段预填 + 一次 SyncAll =====
    //   依据（真机读数，不是模型）：
    //   ① 同 run A/B/A `ab24_c4_fp32_20000_6000_64_0.126`：v735 **383.5 µs** vs v743-probe-nostore **171.4 µs**
    //      ⇒ 写回占 **55.3%**，与 DECOMP_1124 的 56% 吻合；
    //   ② cells 臂写回是**纯标量 GM 存**（命中 `a.o0[i*a.k+count]`，尾槽 `for j=counts[q]..a.k`），
    //      判题密度下 20 命中×2 + (k−20) 尾槽×2 ⇒ **88/128 次存是尾槽**；
    //   ③ v793 把预填范围写成 `[qs0,qs1)` 已实测 −44.7% 但写坏了别的核的行（34990/768000）
    //      ⇒ 写属主是「格子 ticket ∈ [qs0,qs1)」，不是查询区间 ⇒ 必须全体协作 + 屏障。
    //   门全部取自 tiling ⇒ 逐核同值 ⇒ 不存在「有人不进 SyncAll」的死锁。
    //   `armWorth` 逐字相同 ⇒ c3（m≈1500,n≈16384）不进（否则白付预填 + 屏障）。
    {
        const bool cellFill =
            (args_.bx == 1 && args_.by == 1 && m >= 512 && m <= 65536 && (kk & 7) == 0 &&
             args_.n >= 1024 && args_.n <= 0x1000000 && args_.r > 0.0f &&
             args_.r2 <= 3.402823466e38f &&
             (reinterpret_cast<uint64_t>(args_.o0) & 63u) == 0 &&
             ((float)args_.n * (0.156f - 6.0f / 128.0f) - 1400.0f
              - (float)args_.n * 128.0f / (float)m) > 0.0f);
        if (cellFill) {
            LocalTensor<int64_t> neg(TPosition::VECCALC, 0, 512);
            auto neg32 = neg.ReinterpretCast<int32_t>();
            Duplicate(neg32, (int32_t)-1, 1024);
            PipeBarrier<PIPE_V>();
            GlobalTensor<int64_t> gf0;
            GlobalTensor<int64_t> gf1;
            gf0.SetGlobalBuffer(args_.o0);
            gf1.SetGlobalBuffer(args_.o1);
            DataCopyExtParams cp;
            cp.blockCount = (uint16_t)1u;
            cp.srcStride  = 0u;
            cp.dstStride  = 0u;
            cp.rsv        = 0u;
            const int64_t units = e >> 3;               // 64 B 单元数
            const int64_t per = (units + bn - 1) / bn;  // 每核单元数（连续切）
            int64_t u0 = per * bid;
            int64_t u1 = u0 + per;
            if (u0 > units) { u0 = units; }
            if (u1 > units) { u1 = units; }
            for (int64_t uu = u0; uu < u1; uu += 32) {   // 32 单元 = 256 槽 = 2 KB
                const int64_t nu = (u1 - uu < 32) ? (u1 - uu) : 32;
                cp.blockLen = (uint32_t)(nu * 64);
                SetFlag<HardEvent::S_MTE3>(0);
                WaitFlag<HardEvent::S_MTE3>(0);
                DataCopyPad(gf0[uu << 3], neg, cp);
                DataCopyPad(gf1[uu << 3], neg, cp);
                SetFlag<HardEvent::MTE3_S>(0);
                WaitFlag<HardEvent::MTE3_S>(0);
            }
            if (bid == bn - 1) {                          // e 不是 8 的倍数时的 <8 个尾槽
                for (int64_t s = units << 3; s < e; ++s) {
                    args_.o0[s] = -1;
                    args_.o1[s] = -1;
                }
            }
            SyncAll();
        }
    }

"""


def main():
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")

    assert text.count(TAIL_OLD) == 1, text.count(TAIL_OLD)
    text = text.replace(TAIL_OLD, TAIL_NEW, 1)

    assert text.count(ANCHOR) == 1, text.count(ANCHOR)
    text = text.replace(ANCHOR, FILL + ANCHOR, 1)

    out = text.encode("utf-8")
    kp.write_bytes(out)
    assert out.count(b"\r\n") == 0
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(
        f"# {NEW}\n\n"
        f"- 血统：`{BASE}`（kernel md5 `1E4C94B33E72944ED468D35C0991F6EA` → 本包 `{md5}`，{len(out) - len(raw):+d} B），"
        f"host / tiling 一字未动。\n"
        f"- **唯一变量**：`Process` 顶层（早于 fast/slow 分路）在 cells 档门内**全体协作整段预填**整张输出 `[0,m·k)` "
        f"两平面为 `(-1,-1)`（512 槽 int32 `Duplicate` 图案 + `DataCopyPad`，每核 1/bn 连续段），一次 `SyncAll`，"
        f"并删掉 `RadiusCellGroup` 的逐槽尾写。\n"
        f"- v793 的教训（真机）：把范围写成 `[qs0,qs1)` ⇒ **384.8 → 212.8 µs（−44.7%）但 34990/768000 错**，"
        f"因为写属主是「格子 ticket ∈ [qs0,qs1)」而不是查询区间。收益方向已证，本包只改“范围”。\n"
        f"- 门（逐核同值，防死锁）：`bx==1 && by==1 && m∈[512,65536] && k%8==0 && n∈[1024,1<<24] && r>0 && r2 有限 "
        f"&& o0 64B 对齐 && armWorth` ⇒ c1/c2/c7/c8 构造性不进；c3（m≈1500）被 `armWorth` 踢出（v725 已证）。\n"
        f"- 预登记判据：① `_suite_vec` 29/29；② 真机 `ab24_c4_*` `verify=PASS 0/768000` 且 **< 260 µs**；"
        f"③ `ab24_c5_*`/`ab24_c6b_*` 同样 PASS 且下降；④ 判题 8/8 Pass、precision 全 1、c4/c5/c6 同降 ≥20%。\n"
        f"- 未发（等发炮）。\n",
        encoding="utf-8", newline="\n")
    print(f"kernel md5 {md5} {len(out) - len(raw):+d} B")


if __name__ == "__main__":
    main()
