# -*- coding: utf-8 -*-
"""[v782-o0row] cells 臂 `o0` 行：逐命中 int64 标量 GM 存 -> 整行一次 `DataCopyPad`。

血统 `v780-cellsfill`（已真机 verify PASS）。唯一变量 = `o0` 的写端：

  ① `RadiusCellExact` 两处 `a.o0[base+count]=i;` **整段删掉**（3 个站点，命中路径 −cnt 次 64 位 GM 存）；
  ② `RadiusCellGroup` 末尾按查询一次整行重建 `o0` 行：
     `Muls(st32[0..2k], tmpl[1,0,1,0...], (int32)i)` ⇒ 每个 64 位槽的低字 = i、高字 = 0（i < 2^31）；
     尾部 `[st,k)` 用 `Duplicate(st32[2*st], -1, 2*(k-st))` 打回 `-1`（`st = ceil4(cnt)` ⇒ 32 B 对齐）；
     `[cnt, st)` 这 0~3 槽用 ≤6 次标量 `SetValue`；最后一次 `DataCopyPad` 整行出去。
  ③ v780 的铺底只保留 `o1` 那一半（`o0` 行由本变量整行覆盖）。

为什么成立：
  · `o0` 行里**每个槽的值恒为 i**（该查询的全局行号），与命中/空槽无关 ⇒ 逐命中存 i 是纯冗余；
    空槽只要 `-1`，由 `[st,k)` 的 `Duplicate` 覆盖。
  · 真机已证（今天 `v781-probe-{muls32,adds32,cast32}` 三发各 `mismatches=0`）：`Muls(int32, 运行时标量)`、
    `Adds(int32, 运行时标量)`、`Cast(float→int32)` **都可用** —— AGENTS §0.5 那条「4/4 RE」是坏仪器 `driver27` 的假读数。
  · 模板 `[1,0,1,0,...]` 的倍增复用本仓 `u.serial` 已有形态（`Adds(tmpl[span], tmpl, 0, span)`，span 全是偶数 ⇒ 相位不变）。
  · 缓冲区：`o0` 工作区 int32 `[0,2k)`、模板 `[2k,4k)`、`o1` 行 `[1024,1024+2k)` ⇒ `2k` 最大 512 ⇒ 模板止于 1024 ⇒
    与 `o1` 行不撞；`4k <= 1024` 即 `k <= 256` ⇒ 入口新增 `a.k>256` fail-closed。

预期（千域云真机 pipe_dense 538 µs，写回占 56%，其中一半是 `o0`）：**−20%~−28%**；
`c4/c5/c6` 逐格看 µs，µs 四格不该动（cells 臂闸 `m>=512`，c1/c2/c7/c8 的 m=75/20 不进来）。

用法: python -X utf8 -B build/cloud24_mk782.py
"""
import hashlib
import pathlib
import shutil

BASE = "v780-cellsfill"
NEW = "v782-o0row"

A_PAIR = ("            if (id >= 0 && !(a.ignSame && id == i)) "
          "{ a.o0[base+count]=i; a.o1[base+count]=id; ++count; }\n")
S_PAIR = ("            if (id >= 0 && !(a.ignSame && id == i)) "
          "{ a.o1[base+count]=id; ++count; }\n")

A_ONE = ("            if (id < 0 || (a.ignSame && id == i)) { continue; }\n"
         "            a.o0[base+count]=i; a.o1[base+count]=id; ++count;\n")
S_ONE = ("            if (id < 0 || (a.ignSame && id == i)) { continue; }\n"
         "            a.o1[base+count]=id; ++count;\n")

A_GLINE = "            DataCopyPad(gw0[slot], stg,      cr);\n"
S_GLINE = "            // [v782] o0 行不再预铺：整行由本函数末尾一次重建。\n"

A_TAIL = "    // [v780] 尾部空槽回填已整段删除：本轮查询的行在开跑前已整体铺 -1，命中覆盖 [0,count)。\n"
S_TAIL = """    // ===== [v782 · 本包唯一变量] `o0` 行：逐命中 64 位标量 GM 存 -> 整行一次 `DataCopyPad` =====
    //   值恒为 i（查询的全局行号）⇒ 逐命中存它是纯冗余；空槽 `[st,k)` 打回 -1，`[cnt,st)` 这 0~3 槽用标量补齐。
    if (nq > 0) {
        GlobalTensor<int64_t> gw0;
        gw0.SetGlobalBuffer(a.o0);
        LocalTensor<int32_t> st32 = u.stage;
        LocalTensor<int64_t> stg  = st32.ReinterpretCast<int64_t>();
        LocalTensor<int32_t> tmpl = st32[(uint32_t)(2 * a.k)];      // [1,0,1,0,...]，与 o1 行不重叠（k<=256）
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
        bool firstQ = true;
        for (int q=0; q<nq; ++q) {
            if (!firstQ) { SetFlag<HardEvent::MTE3_S>(0); WaitFlag<HardEvent::MTE3_S>(0); }
            firstQ = false;
            const int64_t i = epoch + u.rows.GetValue(first+q);
            const int64_t slot = i * a.k;
            int cnt = (int)u.counts.GetValue(q);
            if (cnt > (int)a.k) { cnt = (int)a.k; }
            int st = (cnt + 3) & ~3;
            if (st > (int)a.k) { st = (int)a.k; }
            Muls(st32, tmpl, (int32_t)i, (int32_t)(2 * a.k));
            if (st < (int)a.k) {
                Duplicate(st32[2*st], (int32_t)-1, (uint32_t)(2 * ((int)a.k - st)));
            }
            PipeBarrier<PIPE_V>();
            for (int j=cnt; j<st; ++j) { st32.SetValue(2*j,(int32_t)-1); st32.SetValue(2*j+1,(int32_t)-1); }
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);
            SetFlag<HardEvent::S_MTE3>(0);
            WaitFlag<HardEvent::S_MTE3>(0);
            DataCopyPad(gw0[slot], stg, cr);
        }
        SetFlag<HardEvent::MTE3_S>(0);
        WaitFlag<HardEvent::MTE3_S>(0);
    }
"""

A_GATE = "a.k<=0 || (a.k&7) || a.k>512 ||\n"
S_GATE = "a.k<=0 || (a.k&7) || a.k>256 ||\n"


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
    for a, b, want in ((A_ONE, S_ONE, 1), (A_GLINE, S_GLINE, 1), (A_TAIL, S_TAIL, 1), (A_GATE, S_GATE, 1)):
        got = text.count(a)
        assert got == want, f"锚点命中 {got} != {want}: {a[:40]!r}"
        text = text.replace(a, b, 1)
    assert "a.o0[base+count]" not in text, "还有残留 o0 逐命中存"
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    (dst / "NOTES.md").write_text(
        f"# {NEW}\n\n"
        f"- 血统：`{BASE}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`）⇒ 本包 md5 `{hashlib.md5(out).hexdigest().upper()}`，"
        f"{len(out)} B（{len(out)-len(raw):+d}）。\n"
        f"- 唯一变量：`RadiusCellExact` 删掉 3 处 `a.o0[base+count]=i;`（命中路径 −cnt 次 64 位 GM 存），"
        f"改为 `RadiusCellGroup` 末尾按查询整行重建 `o0` 行（int32 模板 `[1,0,1,0...]` × `Muls` ⇒ 低字 i / 高字 0，"
        f"尾部 `Duplicate(-1)`，≤3 槽标量补，最后一次整行 `DataCopyPad`）。v780 的铺底只留 `o1` 半边。"
        f"新增入口闸 `a.k>256` fail-closed（模板区止于 int32 1024，不与 `o1` 行撞）。\n"
        f"- 前置事实（今日真机）：`v781-probe-{{muls32,adds32,cast32}}` 三发各 `mismatches=0/768000` ⇒ "
        f"int32 `Muls`/`Adds` 运行时标量 + `Cast(float→int32)` 全部可用（AGENTS §0.5「4/4 RE」是 `driver27` 假读数）。\n"
        f"- 预期：pipe_dense 538 µs 中写回占 56%、其中一半是 `o0` ⇒ 目标 **−20%~−28%**；稀疏档同理（按命中数比例）。\n"
        f"- 预登记判据：pipe_dense **< 480 µs** 且 pipe_sparse **< 200 µs**，两例 `mismatches=0`；"
        f"判题机 c4 **< 560 µs** 或 c5 **< 270 µs** 才算赢；µs 四格劣化 > 5% 视为税（cells 臂不进它们的路，理论 0）。\n"
        f"- 未发（等真机 A/B）。\n",
        encoding="utf-8", newline="\n")
    print(f"{NEW}: md5 {hashlib.md5(out).hexdigest().upper()} {len(out)} B ({len(out)-len(raw):+d})")


if __name__ == "__main__":
    main()
