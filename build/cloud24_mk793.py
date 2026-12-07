# -*- coding: utf-8 -*-
"""[v793-cellsfill] cells 臂的写回：尾槽逐槽标量存 → 整段向量预填 + `DataCopyPad`。

## 依据（全部真机/判题读数，不是模型）

- `[机]` 判题同型 fixture（m=6000, n=20000, k=64, fp32, D=2, 命中率 19%）同 run A/B/A：
  `v735` **383.5 µs** vs `v743-probe-nostore`（删掉写回）**171.4 µs** ⇒ **写回 55.3%**，
  与 `[机]` DECOMP_1124 的 56% 吻合。
- `[码]` cells 臂的写回是**纯标量 GM 存**：命中 `a.o0[i*a.k+count]=i`（L2056/2057），
  尾槽 `for (j=counts[q]; j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }`（L2125）。
  稀疏档（20 命中 / k=64）= 40 次命中存 + **88 次尾槽存**/查询 ⇒ 尾槽占 69%。
- `[码]` `v649-outprefill` / `v650-coldprefill`（11-23 判题负结果）是 **grid 臂时代**的预填，
  那时写回走 `sk.burst` 攒批 + `DataCopyPad`（本包 L1889-1909 仍在），预填是纯加流量；
  **cells 臂（11-24 v722 起）从来没有攒批路径** ⇒ 那两条读数不覆盖本包。

## 唯一变量

`RadiusQueryCells` 入口处把本核负责的整段 `[qs0,qs1) × k` 两个平面用 **512 槽 int64(-1) 图案 +
`DataCopyPad`** 预填一次，然后删掉 `RadiusCellGroup` 的逐槽尾写（L2123-2126）。
命中写保持标量不变（顺序、值、槽位一字不差）。

安全性：① 行区间严格属于本核（`a0==0 && b0>=slots` 已是进臂条件；`u.rows` 只含本核查询）；
② `k % 8 == 0` 是进臂条件 ⇒ 每段字节数都是 64 的倍数 ⇒ `DataCopyPad` 的 32 B 写粒度不会越界；
③ 预填在任何命中写之前，且同一段 UB 图案只读。

## 预登记判据

① `_suite_vec` 29/29；② 真机 `ab24_c4_*` fixture `verify=PASS mismatches=0/768000`（现基线 PASS），
且 µs 从 383.5 → **< 290**；③ `ab24_c5_*`（fp16 D3）与 `ab24_c6b_*` 同样 PASS 且下降；
④ 判题 8/8 Pass、precision 全 1，c4/c5/c6 三格同时下降 ≥20%。

用法: python -X utf8 -B build/cloud24_mk793.py
"""
import hashlib
import pathlib
import shutil

BASE = "v735-qcells-ncby-n"
NEW = "v793-cellsfill"

UB_OLD = """    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};
};
static_assert(170*1024+6144+512*4 <= 192512, "query-cell UB end");"""

UB_NEW = """    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};
    // [v793] 整段预填图案：512 槽 int64 = -1（4 KB）。按 int32 视图 `Duplicate` 写入，
    //   每 32 位半都是 0xFFFFFFFF ⇒ int64 恰为 -1。
    LocalTensor<int64_t> neg{TPosition::VECCALC, 178*1024, 512};
};
static_assert(178*1024+512*8 <= 192512, "query-cell UB end");"""

TAIL_OLD = """    for (int q=0; q<nq; ++q) {
        int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;
        for (int64_t j=u.counts.GetValue(q); j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }
    }
}"""

TAIL_NEW = """    // [v793] 尾槽不再逐槽标量存：`RadiusQueryCells` 入口已把本核整段 [qs0,qs1)×k 两平面预填 (-1,-1)。
    (void)epoch; (void)first; (void)nq;
}"""

ANCHOR = """    for (int64_t epoch=0; epoch<a.m; epoch+=65536) {"""

FILL = """    // ===== [v793 · 本包唯一变量] 整段向量预填：本核负责的 [qs0,qs1)×k 两平面先全部写 (-1,-1) =====
    //   依据：真机判题同型 fixture 同 run A/B/A —— v735 383.5 µs vs v743-probe-nostore 171.4 µs
    //   ⇒ 写回 55.3%；cells 臂写回是纯标量 GM 存（命中 40 + 尾槽 88 / 查询）。
    //   `k%8==0` ⇒ 每段字节数都是 64 的倍数 ⇒ 32 B 写粒度不越界到邻核。
    {
        auto neg32 = u.neg.ReinterpretCast<int32_t>();
        Duplicate(neg32, (int32_t)-1, 1024);
        PipeBarrier<PIPE_V>();
        GlobalTensor<int64_t> g0;
        GlobalTensor<int64_t> g1;
        g0.SetGlobalBuffer(a.o0);
        g1.SetGlobalBuffer(a.o1);
        DataCopyExtParams cp;
        cp.blockCount = (uint16_t)1u;
        cp.srcStride  = 0u;
        cp.dstStride  = 0u;
        cp.rsv        = 0u;
        const int64_t tot = (qs1 - qs0) * a.k;
        for (int64_t o = 0; o < tot; o += 512) {
            const int64_t nslot = (tot - o < 512) ? (tot - o) : 512;
            cp.blockLen = (uint32_t)(nslot * 8);
            SetFlag<HardEvent::S_MTE3>(0);
            WaitFlag<HardEvent::S_MTE3>(0);
            DataCopyPad(g0[qs0 * a.k + o], u.neg, cp);
            DataCopyPad(g1[qs0 * a.k + o], u.neg, cp);
            SetFlag<HardEvent::MTE3_S>(0);
            WaitFlag<HardEvent::MTE3_S>(0);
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

    for old, new in ((UB_OLD, UB_NEW), (TAIL_OLD, TAIL_NEW)):
        assert text.count(old) == 1, (old[:40], text.count(old))
        text = text.replace(old, new, 1)

    assert text.count(ANCHOR) == 1, text.count(ANCHOR)
    text = text.replace(ANCHOR, FILL + ANCHOR, 1)

    out = text.encode("utf-8")
    kp.write_bytes(out)
    assert out.count(b"\r\n") == 0
    (dst / "NOTES.md").write_text(
        f"# {NEW}\n\n"
        f"- 血统：`{BASE}`（kernel md5 `1E4C94B33E72944ED468D35C0991F6EA` → 本包 `{hashlib.md5(out).hexdigest().upper()}`，"
        f"{len(out) - len(raw):+d} B），host / tiling 一字未动。\n"
        f"- **唯一变量**：`RadiusQueryCells` 入口整段向量预填本核 `[qs0,qs1)×k` 两平面为 `(-1,-1)`"
        f"（512 槽 int32 `Duplicate` 图案 + `DataCopyPad`），并删掉 `RadiusCellGroup` 的逐槽尾写。\n"
        f"- 依据：`[机]` 同 run A/B/A v735 **383.5 µs** vs v743-probe-nostore **171.4 µs** ⇒ 写回 55.3%；"
        f"`[码]` cells 臂写回是纯标量 GM 存（稀疏档 40 命中存 + 88 尾槽存/查询）；"
        f"`v649/v650` 的预填负结果是 grid 臂（有 `sk.burst` 攒批）时代，不覆盖 cells 臂。\n"
        f"- 预登记判据：① `_suite_vec` 29/29；② 真机 `ab24_c4_*` `verify=PASS 0/768000` 且 383.5 → **< 290 µs**；"
        f"③ `ab24_c5_*`/`ab24_c6b_*` 同样 PASS 且下降；④ 判题 8/8 Pass、precision 全 1，c4/c5/c6 同时 −20% 以上。\n"
        f"- 未发（等发炮）。\n",
        encoding="utf-8", newline="\n")
    print(f"kernel md5 {hashlib.md5(out).hexdigest().upper()} {len(out) - len(raw):+d} B")


if __name__ == "__main__":
    main()
