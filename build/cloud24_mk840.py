"""v840-rowbatch —— cells 臂 `RadiusCellExact` 内层从「逐查询串行」改成「按行批（row-batch）向量化」

血统：`v810-rowdma2-nof2`（当前纪录，内核 md5 90E5445CA0792DA1BBB4E034989BDB11，131379 B）。
**整目录复制后只改 `RadiusCellExact` 一个函数**（外加删掉它里面一道背靠背重复的 `PIPE_ALL`）。

## 唯一变量

`RadiusCellExact<DD>`（v810 的 L1520-1594）里那个 `for (int q=0; q<nq; ++q)` 逐行循环：
把 `RB` 行**批起来**共用一份距离算术与屏障。

改造前（每行）：
  6 × `PipeBarrier<PIPE_V>` + 3 × `PipeBarrier<PIPE_ALL>` + 1 × `CompareScalar`（al lane）
  + 1 × `GatherMask` + 最多 k 次标量 `GetValue` + 最多 2k 次标量 GM 存 + 标量行循环控制

改造后（每批 RB 行）：
  `3*DD-1` 组向量算术（每组内 RB 条指令、1 道 `PIPE_V`）：DD=2 ⇒ 5 道 PIPE_V
  + 1 道 `PIPE_V`（CompareScalar 之后）+ RB 次 `GatherMask` + 1 道 `PIPE_ALL`
  + RB ×（标量写回，原样）+ 1 道 `PIPE_ALL`（批尾）
  ⇒ 每行 PIPE_V 6→6/RB、PIPE_ALL 3→2/RB、CompareScalar 1→1/RB、GatherMask 1→1（**故意不减**，
    每行必须单独拿命中计数，混成一个总数会破坏题面按行的 first-K 截断）。

## 开关

  python -X utf8 -B build\\cloud24_mk840.py                       # 默认：只做行批，**写回路径逐字保留 v810**
  python -X utf8 -B build\\cloud24_mk840.py --no-dma-writeback     # 行批行内只留标量逐槽写（摘掉 v809 快路）
                                                                  #   ⇒ 包名 v840-rowbatch-nodma（多一个变量，
                                                                  #     只留给后续 A/B 归因，不是候选）
  python -X utf8 -B build\\cloud24_mk840.py --dbl-only             # 只删那道重复 `PIPE_ALL`（零机制），
                                                                  #   给行批做 A/B 归因 ⇒ 包名 v840-dblonly
  python -X utf8 -B build\\cloud24_mk840.py --sabotage             # 反证包 v840b-sabotage：把行批第 2 行的
                                                                  #   查询坐标 +1e6 ⇒ 只污染新路径，用来证明
                                                                  #   `_suite_cells.py` 真的跑到了新分支

为什么默认**带着** v809 快路：v810 基线本来就在写回段里有那条"整行 DMA"快路。要"唯一变量"，
行批的行内就必须把它**逐字**保留（写回段一个字节不动）；摘掉它反而变成两个变量。
`--no-dma-writeback` 才是"行批行内只标量逐槽写"的那一版，留给要单独量写回价的时候用。

用法（默认那一发就是本包）：
  python -X utf8 -B build/cloud24_mk840.py
"""
import hashlib
import pathlib
import shutil
import sys

BASE = "v810-rowdma2-nof2"
NEW = "v840-rowbatch"
NEW_NODMA = "v840-rowbatch-nodma"
NEW_SAB = "v840b-sabotage"

# ---------------------------------------------------------------- 锚点
OLD_PROLOGUE = (
    "    const int al = (used+63)&~63;\n"
    "    int pending = 0;\n"
    "    for (int q=0; q<nq; ++q) {\n"
)

# v810 里 L1542/L1543 是**背靠背**两道 PIPE_ALL（第二道前面管道已排空 ⇒ 它的价只是一条指令发射）。
# 纯删除、语义零变化；**不计入收益**（见 NOTES「账」一节的第 4 行）。
DBL_OLD = (
    "        PipeBarrier<PIPE_ALL>();\n"
    "        PipeBarrier<PIPE_ALL>();\n"
)
DBL_NEW = "        PipeBarrier<PIPE_ALL>();\n"

# ---------------------------------------------------------------- 新内层
# 注释口径：本包里数字只有两个来源 —— (a) 本仓 AGENTS.md §0.2 的向量 roofline 0.156 cycle/lane、
# (b) 本目录 `_suite_cells.py` 逐字节对拍。凡是"预期 µs"一律在 NOTES 里标 [UNVERIFIED]。
NEW_PROLOGUE = '''    const int al = (used+63)&~63;
    int pending = 0;
    int q = 0;
    // ===== [v840 · 本包唯一机制变量] 行批：一次算 RB 行的距离，把**每行一次**的固定开销摊成每批一次 =====
    //   为什么：v810 的逐行内层对**每一行**都要付 6 组 `PIPE_V`、3 道 `PIPE_ALL`、1 次
    //   `CompareScalar`、1 次 GatherMask 之后的 V→S 等待、以及一整圈标量行循环；而"有用"的算术
    //   只有 5 条向量指令 × al lane（DD=2）。行批把"每行一次"的东西变成"每批一次"。
    //   **GatherMask 不减**：每行必须单独拿命中计数（`nhs[i]`），把 RB 行混成一个总数会破坏
    //   题面按扫描序的前 `min(k, 命中数)` 截断（这是本包的语义红线，不为了速度让步）。
    //   布局：`bd/bt/bh` 三个 `[RB][al]` 连续段，段序 = 行序；一把 `CompareScalar` 出 RB*al 位掩码
    //   （掩码 LSB-first ⇒ 第 i 段的字起点 = i*al/32；al 恒为 64 的倍数 ⇒ 段边界永远字形对齐），
    //   再按段窗口分 RB 次 `GatherMask`（第 i 次的掩码子张量 = `mk[i*al/32]`）。
    //   暂存全部落在 **Exact 期间的死区**：`u.raw`(104K..128K)/`u.halves`(128K..140K)/
    //   `u.work`+`u.hits`(136K..152K) —— 它们只被 `RadiusCellLoad`（本函数之前）和 `RadiusCellGroup`
    //   的盒算（本函数之前）写过，下一块 slab 会**整块重写** ⇒ UB 末端 182272 一字节不增。
    //   （死区分配表见包内 NOTES §3；`u.mask` 在 152K，本函数自己要用，不占。）
    if (al <= 2048) {
        // 段跨距 `alw` 按 **256 lane** 对齐（不是 64）：GatherMask 的掩码是按行切的子张量
        // `mk[i*alw/32]`，256 lane ⇒ 掩码起点 = i*32 字节 ⇒ **恒 32 B 对齐**（AGENTS §4.1 的
        // 写粒度纪律；64 lane 的话 al=64 时掩码段只隔 8 B，真机没验过 ⇒ 不赌）。向量算术仍只算
        // `al` lane/行，`alw` 只是段间距 ⇒ 一根指令都不多。
        const int alw = (al+255)&~255;
        int rb = 4096/alw;         // 3*RB*alw floats <= 48 KiB（104K..152K 正好 48 KiB）
        if (rb > 8) rb = 8;        // 判题形状 al≈256(c4)/1536(c5) ⇒ rb=8/2
        if (rb < 2) rb = 2;        // alw 最大 2048 ⇒ rb=2 也放得下（3*2*2048*4 = 48 KiB 正好）
        const int seg = rb*alw;
        auto bd = LocalTensor<float>(TPosition::VECCALC, 104*1024, (uint32_t)seg);
        auto bt = LocalTensor<float>(TPosition::VECCALC, 104*1024+seg*4, (uint32_t)seg);
        auto bh = LocalTensor<int32_t>(TPosition::VECCALC, 104*1024+seg*8, (uint32_t)seg);
        for (; q+rb <= nq; q += rb) {
            float yv[3][8];
            for (int i=0; i<rb; ++i) {
                for (int d=0; d<DD; ++d) { yv[d][i] = u.ys.GetValue((uint32_t)(d*512+q+i)); }
            }
{SABOTAGE}            for (int d=0; d<DD; ++d) {
                auto v = d ? bt : bd;
                for (int i=0; i<rb; ++i) { Adds(v[i*alw], u.packed(d), -yv[d][i], (uint32_t)al); }
                PipeBarrier<PIPE_V>();
                for (int i=0; i<rb; ++i) { Mul(v[i*alw], v[i*alw], v[i*alw], (uint32_t)al); }
                PipeBarrier<PIPE_V>();
                if (d) {
                    for (int i=0; i<rb; ++i) { Add(bd[i*alw], bd[i*alw], bt[i*alw], (uint32_t)al); }
                    PipeBarrier<PIPE_V>();
                }
            }
            CompareScalar(u.mask, bd, a.r2, CMPMODE::LE, (uint32_t)seg);
            PipeBarrier<PIPE_V>();
            auto mk = u.mask.ReinterpretCast<uint32_t>();
            uint64_t nhs[8];
            for (int i=0; i<rb; ++i) {
                GatherMask(bh[i*alw], u.packed(3).ReinterpretCast<int32_t>(),
                           mk[(uint32_t)((i*alw)>>5)], true, (uint32_t)used, {1,1,0,0}, nhs[i]);
            }
            PipeBarrier<PIPE_ALL>();
            for (int i=0; i<rb; ++i) {
                const int qq = q+i;
                int count = u.counts.GetValue((uint32_t)qq);
                if (count == a.k) { continue; }
                int64_t rid = epoch + u.rows.GetValue((uint32_t)(first+qq));
                int nh = (int)nhs[i];
                auto ids = bh[i*alw].ReinterpretCast<float>();
{DMAWB}                for (int j=0; j<nh && count<a.k; ++j) {
                    int id = (int)ids.GetValue((uint32_t)j);
                    if (id<0 || (a.ignSame && id==rid)) { continue; }
                    a.o0[rid*a.k+count] = rid;
                    a.o1[rid*a.k+count] = id;
                    ++count;
                }
                u.counts.SetValue((uint32_t)qq, count);
                pending += count < a.k;
            }
            PipeBarrier<PIPE_ALL>();
        }
    }
    for (; q < nq; ++q) {
'''

# v810 的写回路径**逐字**搬进行批的行内（默认编进来）：行批只该改「算」，不该动「写」。
DMAWB = (
    "                // v810/v809 的整行 DMA 写回，**逐字**搬进来（含前缀「干跑」校验）：\n"
    "                if (count == 0 && (int)nh >= (int)a.k && a.k <= 256) {\n"
    "                    const int kk = (int)a.k;\n"
    "                    __gm__ int64_t *p0 = &a.o0[rid*a.k];\n"
    "                    __gm__ int64_t *p1 = &a.o1[rid*a.k];\n"
    "                    int ok = ((((uint64_t)(uintptr_t)p0) & 31u) == 0u && (((uint64_t)(uintptr_t)p1) & 31u) == 0u) ? 1 : 0;\n"
    "                    for (int j=0; ok && j<kk; ++j) {\n"
    "                        float v = ids.GetValue((uint32_t)j);\n"
    "                        if (!(v >= 0.0f)) { ok = 0; break; }\n"
    "                        if (a.ignSame && (int)v == (int)rid) { ok = 0; break; }\n"
    "                    }\n"
    "                    if (ok) {\n"
    "                        Duplicate(u.i32, (int32_t)rid, (uint32_t)kk);\n"
    "                        PipeBarrier<PIPE_V>();\n"
    "                        Cast(u.o0row, u.i32, RoundMode::CAST_NONE, kk);\n"
    "                        PipeBarrier<PIPE_V>();\n"
    "                        Cast(u.i32, ids, RoundMode::CAST_ROUND, kk);\n"
    "                        PipeBarrier<PIPE_V>();\n"
    "                        Cast(u.o1row, u.i32, RoundMode::CAST_NONE, kk);\n"
    "                        PipeBarrier<PIPE_ALL>();\n"
    "                        {\n"
    "                            GlobalTensor<int64_t> g0;\n"
    "                            GlobalTensor<int64_t> g1;\n"
    "                            g0.SetGlobalBuffer(p0);\n"
    "                            g1.SetGlobalBuffer(p1);\n"
    "                            DataCopyPad(g0, u.o0row, {1, (uint32_t)(kk*8), 0, 0, 0});\n"
    "                            DataCopyPad(g1, u.o1row, {1, (uint32_t)(kk*8), 0, 0, 0});\n"
    "                        }\n"
    "                        SetFlag<HardEvent::MTE3_V>(0);\n"
    "                        WaitFlag<HardEvent::MTE3_V>(0);\n"
    "                        u.counts.SetValue((uint32_t)qq, kk);\n"
    "                        continue;\n"
    "                    }\n"
    "                }\n"
)

SABOTAGE = (
    "            // ===== [sabotage] 只污染**行批**第 2 行的查询坐标（+1e6）=====\n"
    "            //   目的：证明 `_suite_cells.py` 的 B 列真的跑到本包的**新分支**（旧逐行路径不受影响）。\n"
    "            //   该行因此一个命中都拿不到 ⇒ 槽位留 `-1` ⇒ 与 A 列（标量链）分岔 ⇒ 套件必须 FAIL。\n"
    "            yv[0][1] = yv[0][1] + 1000000.0f;\n"
)

NOTES_TAIL = """

## 落盘指纹

- 血统：`{base}`（内核 md5 `90E5445CA0792DA1BBB4E034989BDB11`，131379 B）
- 本包内核 md5 `{md5}`，{size} B（基线 {raw} B，**{delta:+d} B**；UB 末端 **182272 不变**）
- 生成：`build/cloud24_mk840.py`{flag}；**未发**（`[UNVERIFIED]`：本机无 NPU/CANN，一切 µs 都是预期值）
"""


def patch(text, nodma, sabotage, dbl_only=False):
    if not dbl_only:
        assert text.count(OLD_PROLOGUE) == 1, ("prologue", text.count(OLD_PROLOGUE))
        new = NEW_PROLOGUE.replace("{DMAWB}", "" if nodma else DMAWB)
        new = new.replace("{SABOTAGE}", SABOTAGE if sabotage else "")
        text = text.replace(OLD_PROLOGUE, new, 1)
    assert text.count(DBL_OLD) == 1, ("dblbar", text.count(DBL_OLD))
    text = text.replace(DBL_OLD, DBL_NEW, 1)
    return text


def build(new, nodma=False, sabotage=False, dbl_only=False):
    src = pathlib.Path("ops/radius") / BASE
    dst = pathlib.Path("ops/radius") / new
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    text = patch(text, nodma, sabotage, dbl_only)
    out = text.encode("utf-8")
    assert b"\r\n" not in out, "CRLF 混进来了"
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    flag = ""
    if nodma:
        flag = " `--no-dma-writeback`（行批行内只留标量逐槽写 ⇒ 比基线多一个变量）"
    else:
        flag = "（行批行内**逐字保留** v810/v809 的写回路径）"
    if dbl_only:
        flag = " `--dbl-only`（只删那道重复 `PIPE_ALL`，**没有行批**，用来给行批做 A/B 归因）"
    if sabotage:
        flag += " `--sabotage`"
    note = dst / "NOTES.md"
    tail = NOTES_TAIL.format(base=BASE, md5=md5, size=len(out), raw=len(raw),
                             delta=len(out) - len(raw), flag=flag)
    if sabotage:
        note.write_text(
            "# v840b-sabotage —— **反证包，不是候选**\n\n"
            "把 `v840-rowbatch` 行批内层里**第 2 行的查询坐标 `yv[0][1]` 加 1e6**。\n"
            "只污染新分支（v810 的逐行路径一行未动）⇒ `_suite_cells.py` FAIL 就证明新分支真的被执行；\n"
            "若仍 PASS ⇒ 新路径在本地套件里没跑到 ⇒ 行批方案作废。\n" + tail,
            encoding="utf-8", newline="\n")
    elif new == NEW and pathlib.Path("build/cloud24_mk840_NOTES.md").exists():
        # 完整 NOTES 单独放在 build/ 下，原样拷进包（不走 .format，避免花括号打架）
        note.write_text(pathlib.Path("build/cloud24_mk840_NOTES.md").read_text(encoding="utf-8"),
                        encoding="utf-8", newline="\n")
    else:
        note.write_text(
            (pathlib.Path(__file__).read_text(encoding="utf-8").split('"""')[1]
             .replace("v840-rowbatch —— ", "# v840-rowbatch —— ", 1)) + tail,
            encoding="utf-8", newline="\n")
    print("%-22s %6d B (%+d)  md5 %s" % (new, len(out), len(out) - len(raw), md5))
    return md5, len(out)


def main():
    args = sys.argv[1:]
    nodma = "--no-dma-writeback" in args
    sabotage = "--sabotage" in args
    if "--dbl-only" in args:
        build("v840-dblonly", False, False, True)
        return
    if sabotage:
        build(NEW_SAB, nodma, True)
        return
    build(NEW_NODMA if nodma else NEW, nodma, False)


if __name__ == "__main__":
    main()
