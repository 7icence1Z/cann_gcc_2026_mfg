# -*- coding: utf-8 -*-
"""[v780-cellsfill] cells 臂空槽回填：末尾逐槽标量 GM 存 -> 开跑前整行 -1 铺底。

血统 `v776-pairgrid`。唯一变量 = `RadiusCellGroup`：
  ① 删掉末尾 `for (q...) for (j=counts[q]; j<k; ++j) o0[..]=-1`（≈54 槽 × 2 = 108 次标量 GM 存/查询）；
  ② 在候选扫描**之前**，把这批查询的两行整体铺 int32 `-1`（一次 `Duplicate` + 每查询 2 次 `DataCopyPad`
     整行落盘），命中随后按 `[0,count)` 覆盖上来。

为什么"开头铺底"成立（比 v779 的"尾部 DMA"干净的地方）：
  · 一个查询按"最近格"分派，**只属于一个 cell**；`counts` 只在**同一次 `RadiusCellGroup` 调用**的候选分包
    之间累积 ⇒ 一个输出行**恰被一次** Group 调用写一次 ⇒ 开头铺底不会被后来者覆盖，末尾回填可以整段删。
  · 整行 = `a.k*8` 字节；入口闸 `a.k%8==0`（且新增 `a.k>512` fail-closed）⇒ 行基址 `i*k*8` 恒 512 B 对齐、
    长度恰为一个 512 B 单位 ⇒ 真机"按 32 B/512 B 上取整落盘"都不会越界（v779 的 32 B 子段写法实测 0.6% 错）。
  · 铺底区 178*1024 = 182272 B（32 B 对齐），2048 int32 = 8 KB，`RadiusCellUB` 上界 190464 <= 192512。

依据：`2_roxy/qianyucloud/DECOMP_1124.md`（千域云 cells 臂实测，判题密度下标量写回 56%，其中 84% 是尾部空槽）。
v649/v650 两次负结果改的是 `RadiusGridScan` 的 `!bs` 回退路径（c4/c5 不走它），从未碰过本函数。

用法: python -X utf8 -B build/cloud24_mk780.py
"""
import hashlib
import pathlib
import shutil

BASE = "v776-pairgrid"
NEW = "v780-cellsfill"

A_STRUCT = """    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};
};
"""
S_STRUCT = """    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};
    // [v780] 整行 `-1` 铺底区：178*1024 = 182272 B（32 B 对齐），2048 int32 = 8 KB。
    LocalTensor<int32_t> stage{TPosition::VECCALC, 178*1024, 2048};
};
"""

A_GATE = "    if (a.m<512 || a.m>65536 || a.n<1024 || a.n>0x1000000 || a.k<=0 || (a.k&7) ||\n"
S_GATE = "    if (a.m<512 || a.m>65536 || a.n<1024 || a.n>0x1000000 || a.k<=0 || (a.k&7) || a.k>512 ||\n"

A_HEAD = """        u.counts.SetValue(q,0);
    }
    int used=0;
"""
S_HEAD = """        u.counts.SetValue(q,0);
    }
    // ===== [v780 · 本包唯一变量·上半] 开跑前整行铺 -1 =====
    //   这部分查询的两行恰由本次调用写一次（见文件头论证）⇒ 先铺底、命中随后覆盖，
    //   末尾的空槽回填就整段不需要了。
    if (nq > 0) {
        GlobalTensor<int64_t> gw0;
        GlobalTensor<int64_t> gw1;
        gw0.SetGlobalBuffer(a.o0);
        gw1.SetGlobalBuffer(a.o1);
        LocalTensor<int32_t> st32 = u.stage;
        LocalTensor<int64_t> stg  = st32.ReinterpretCast<int64_t>();   // [0,k) = o0 行, [512,512+k) = o1 行
        DataCopyExtParams cr;
        cr.blockCount = (uint16_t)1u;
        cr.blockLen   = (uint32_t)(a.k * 8);      // 整行，512 B 的整数倍
        cr.srcStride  = 0u;
        cr.dstStride  = 0u;
        cr.rsv        = 0u;
        Duplicate(st32, (int32_t)-1, (uint32_t)2048);
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
        SetFlag<HardEvent::S_MTE3>(0);
        WaitFlag<HardEvent::S_MTE3>(0);
        for (int q=0; q<nq; ++q) {
            const int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;
            DataCopyPad(gw0[slot], stg,      cr);
            DataCopyPad(gw1[slot], stg[512], cr);
        }
        SetFlag<HardEvent::MTE3_S>(0);
        WaitFlag<HardEvent::MTE3_S>(0);
    }
    int used=0;
"""

A_TAIL = """    for (int q=0; q<nq; ++q) {
        int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;
        for (int64_t j=u.counts.GetValue(q); j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }
    }
"""
S_TAIL = """    // [v780] 尾部空槽回填已整段删除：本轮查询的行在开跑前已整体铺 -1，命中覆盖 [0,count)。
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
    for i, (a, b) in enumerate(((A_STRUCT, S_STRUCT), (A_GATE, S_GATE),
                                (A_HEAD, S_HEAD), (A_TAIL, S_TAIL))):
        n = text.count(a)
        assert n == 1, f"锚点 {i} 命中 {n} 次"
        text = text.replace(a, b, 1)
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    (dst / "NOTES.md").write_text(
        f"# {NEW}\n\n"
        f"- 血统：`{BASE}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`）⇒ 本包 md5 `{hashlib.md5(out).hexdigest().upper()}`，"
        f"{len(out)} B（{len(out)-len(raw):+d}）。\n"
        f"- 唯一变量：`RadiusCellGroup` —— 删掉末尾 `for (j=counts[q]; j<k; ++j) o0/o1=-1` 的逐槽标量回填，"
        f"改成开跑候选前把这批查询的两行整行铺 `int32 -1`（一次 `Duplicate(stage,2048)` + 每查询 2 次 `DataCopyPad`）。"
        f"另加 `RadiusCellUB.stage`（178*1024，8 KB）与入口 `a.k>512` fail-closed 闸。\n"
        f"- 为什么成立：一查询只属一格 ⇒ 一行恰被一次 Group 调用写一次；`counts` 只在同一次调用的候选分包间累积。\n"
        f"- 依据：`2_roxy/qianyucloud/DECOMP_1124.md` 实测 标量写回 56%（其中 84% 是尾部空槽，≈108 次标量 GM 存/查询）。\n"
        f"- 真机预演（千域云 910B2，`driver2` 40 reps，pipe_sparse m=6000 K=64 n=20000 D=2 fp32）：\n"
        f"  同一机制的 32 B 子段版本 364.98 -> **212.68 µs（−41.7%）**但 verify 0.6% 错；"
        f"把 DMA 换回逐槽标量写即 0 mismatch ⇒ 错在子段落盘，故本包改成整行（512 B 对齐、一个落盘单位）。\n"
        f"- 预期：c4/c5 −25%~−40%，c6 同向；µs 四格零影响（代码不在其路径上）。\n"
        f"- 预登记判据：判题机 c4 **< 550 µs** 或 c5 **< 270 µs** 才算赢；任一 µs 格劣化 > 5% 视为税。\n"
        f"- 未发（等判题读数）。\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"{NEW}: md5 {hashlib.md5(out).hexdigest().upper()} {len(out)} B ({len(out)-len(raw):+d})")


if __name__ == "__main__":
    main()
