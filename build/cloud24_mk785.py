# -*- coding: utf-8 -*-
"""[v785-o0pipe] v782 的 `o0` 整行填充加 **1 深流水**（双缓冲 + 等待推到下一轮）。

v782 的教训（真机，`cloud24_ab2.py`，`driver2`，40 reps）：
  pipe_sparse 206（v780）-> **250 µs**，pipe_dense 550 -> 555 µs ⇒ 逐查询
  `DataCopyPad` 后**立刻** `WaitFlag<MTE3_S>` 把写端锁成串行链，省下的 64 次存全被等待吃掉。

本包唯一变量：把 v782 的 `o0` 填充改成 1 深流水 ——
  双缓冲 `buf[q&1]`（int32 `[0,2k)` / `[2k,4k)`）、模板挪到 `[4k,6k)`、`o1` 铺底挪到 int32 `[6k,8k)`；
  每轮先在**另一个**缓冲上做 `Muls`/`Duplicate`/补槽（与上一发 DMA 重叠），**然后**才 `WaitFlag<MTE3_S>`
  等上一发把它的源读完 ⇒ DMA 有一整轮时间跑完。
  `8k <= 2048` ⇒ `k <= 256`，与现有入口闸 `a.k>256` 正好对齐，**不新增闸**。

用法: python -X utf8 -B build/cloud24_mk785.py
"""
import hashlib
import pathlib
import shutil

BASE = "v780-cellsfill"
NEW = "v785-o0pipe"

A_PAIR = ("            if (id >= 0 && !(a.ignSame && id == i)) "
          "{ a.o0[base+count]=i; a.o1[base+count]=id; ++count; }\n")
S_PAIR = ("            if (id >= 0 && !(a.ignSame && id == i)) "
          "{ a.o1[base+count]=id; ++count; }\n")

A_ONE = ("            if (id < 0 || (a.ignSame && id == i)) { continue; }\n"
         "            a.o0[base+count]=i; a.o1[base+count]=id; ++count;\n")
S_ONE = ("            if (id < 0 || (a.ignSame && id == i)) { continue; }\n"
         "            a.o1[base+count]=id; ++count;\n")

# v780 铺底：o0 行不再预铺；o1 行的暂存区挪到 int32 [6k, 8k)（给 o0 的双缓冲+模板腾地方）
A_GLINE = """            DataCopyPad(gw0[slot], stg,      cr);
            DataCopyPad(gw1[slot], stg[512], cr);
"""
S_GLINE = """            // [v785] o0 行不预铺（本函数末尾整行重建）；o1 行暂存区在 int32 [6k,8k)
            DataCopyPad(gw1[slot], stg[(uint32_t)(3 * a.k)], cr);
"""

A_TAIL = "    // [v780] 尾部空槽回填已整段删除：本轮查询的行在开跑前已整体铺 -1，命中覆盖 [0,count)。\n"
S_TAIL = """    // ===== [v785 · 本包唯一变量] `o0` 行整行重建 + **1 深流水** =====
    //   v782 是同一件事但逐查询 DMA 后立刻等 ⇒ 串行链，稠密档 0 收益。
    //   这里双缓冲：先在 buf[q&1] 造好 [i,0,i,0,...]（与上一发 DMA 重叠），**再**等上一发读完它的源。
    if (nq > 0) {
        GlobalTensor<int64_t> gw0;
        gw0.SetGlobalBuffer(a.o0);
        LocalTensor<int32_t> st32 = u.stage;
        LocalTensor<int32_t> tmpl = st32[(uint32_t)(4 * a.k)];      // [1,0,1,0,...]
        DataCopyExtParams cr;
        cr.blockCount = (uint16_t)1u;
        cr.blockLen   = (uint32_t)(a.k * 8);
        cr.srcStride  = 0u;
        cr.dstStride  = 0u;
        cr.rsv        = 0u;
        for (uint32_t j = 0u; j < 8u; ++j) { tmpl.SetValue(j, (int32_t)((j & 1u) ? 0 : 1)); }
        PipeBarrier<PIPE_V>();
        for (uint32_t span = 8u; span < (uint32_t)(2 * a.k); span *= 2u) {
            Adds(tmpl[span], tmpl, (int32_t)0, (int32_t)span);      // span 恒偶数 ⇒ 交替相位不变
            PipeBarrier<PIPE_V>();
        }
        for (int q=0; q<nq; ++q) {
            const uint32_t off = ((q & 1) ? (uint32_t)(2 * a.k) : 0u);
            LocalTensor<int32_t> w   = st32[off];
            LocalTensor<int64_t> w64 = w.ReinterpretCast<int64_t>();
            const int64_t i = epoch + u.rows.GetValue(first+q);
            const int64_t slot = i * a.k;
            int cnt = (int)u.counts.GetValue(q);
            if (cnt > (int)a.k) { cnt = (int)a.k; }
            int st = (cnt + 3) & ~3;
            if (st > (int)a.k) { st = (int)a.k; }
            Muls(w, tmpl, (int32_t)i, (int32_t)(2 * a.k));
            if (st < (int)a.k) {
                Duplicate(w[2*st], (int32_t)-1, (uint32_t)(2 * ((int)a.k - st)));
            }
            PipeBarrier<PIPE_V>();
            for (int j=cnt; j<st; ++j) { w.SetValue(2*j,(int32_t)-1); w.SetValue(2*j+1,(int32_t)-1); }
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);
            if (q > 0) { WaitFlag<HardEvent::MTE3_S>(0); }          // 上一发 DMA 已读完**另一个**缓冲
            SetFlag<HardEvent::S_MTE3>(0);
            WaitFlag<HardEvent::S_MTE3>(0);
            DataCopyPad(gw0[slot], w64, cr);
            SetFlag<HardEvent::MTE3_S>(0);
        }
        WaitFlag<HardEvent::MTE3_S>(0);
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
    n = text.count(A_PAIR)
    assert n == 2, f"成对站点 {n}"
    text = text.replace(A_PAIR, S_PAIR)
    for a, b, want in ((A_ONE, S_ONE, 1), (A_GLINE, S_GLINE, 1), (A_TAIL, S_TAIL, 1)):
        got = text.count(a)
        assert got == want, f"锚点命中 {got} != {want}: {a[:44]!r}"
        text = text.replace(a, b, 1)
    assert "a.o0[base+count]" not in text
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    (dst / "NOTES.md").write_text(
        f"# {NEW}\n\n"
        f"- 血统：`{BASE}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`）⇒ 本包 md5 `{hashlib.md5(out).hexdigest().upper()}`，"
        f"{len(out)} B（{len(out)-len(raw):+d}）。\n"
        f"- 唯一变量：`RadiusCellExact` 删掉 3 处 `a.o0[base+count]=i;`（命中路径 −cnt 次 64 位 GM 存）⇒ "
        f"`RadiusCellGroup` 末尾按查询整行重建 `o0` 行，并做 **1 深流水**（双缓冲 `buf[q&1]`、模板 int32 `[4k,6k)`、"
        f"`o1` 铺底暂存区挪到 int32 `[6k,8k)`，`WaitFlag<MTE3_S>` 推到下一轮开始⇒DMA 有一整轮时间跑完）。\n"
        f"- 为什么不是已闭方向：v782 用同一机制但**逐查询等 DMA**，真机 pipe_dense 555 µs / pipe_sparse 250 µs"
        f"（v780 = 206）⇒ 损失全在串行等待上，不是「写端整族无效」。本包只改这一处的流水深度。\n"
        f"- 缓冲账：`8k <= 2048`（k<=256）与现有入口闸 `a.k>256` fail-closed 对齐，**不新增闸**。\n"
        f"- 前置事实：int32 `Muls`/`Adds` 真机可用（`v781-probe-{{muls32,adds32,cast32}}` 三发 `mismatches=0/768000`）。\n"
        f"- 预期：pipe_dense 550 -> **430~470 µs（−15~−20%）**；稀疏档 ≤ 210 µs（不得比 v780 差）。\n"
        f"- 预登记判据：pipe_dense **< 500 µs** 且 pipe_sparse **< 215 µs**，两例 `mismatches=0` ⇒ 才发炮；"
        f"判题机 c4 **< 575 µs** 或 c5 **< 285 µs**，µs 四格劣化 ≤ 3%。\n"
        f"- 未发（等真机 A/B）。\n",
        encoding="utf-8", newline="\n")
    print(f"{NEW}: md5 {hashlib.md5(out).hexdigest().upper()} {len(out)} B ({len(out)-len(raw):+d})")


if __name__ == "__main__":
    main()
