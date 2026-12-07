# -*- coding: utf-8 -*-
"""v799o0 / v799o1 —— 把 v799 的「整行两次 DMA」拆成**单平面**版本，用来定位 7/768000 坏槽来源。

## 为什么要拆

`v799-hitrow` 在判题代理（`ab24_c4_fp32_20000_6000_64_2`，稠密 r=2.0）上：
v735 `618.4` → v799 **`171.5` µs（−72%）**，但 `verify=FAIL mismatches=7/768000`；
c5 稠密 `584.3` → **`195.3`（−67%）**，`mismatches=5037/652800`；稀疏档 381.8 → 369.0（−3%，PASS）。
⇒ 机制成立、量级远超预期，**只剩一个极稀疏的错值**，必须先定位再谈发炮。

未越界已排除：全文件 `VECCALC` 偏移占用上界 = `170*1024+6144+512*4 = 182272`，v799 三个缓冲在
`182272 / 183296 / 185344` ⇒ **不与任何既有张量重叠**（这是本脚本先做的一步排查）。

## 两个变体（各自唯一变量）

- `v799o0`：快路径**只** `Duplicate`+`Cast`+`DataCopyPad` 铺 `o0`（查询号常量行），`o1` 仍逐命中标量写。
- `v799o1`：快路径**只**铺 `o1`（前 k 个 id），`o0` 仍逐命中标量写。

判读：哪个变体出坏槽 ⇒ 问题在那个平面；两个都 0 坏槽 ⇒ 问题是**两条 DMA 相邻**（UB 复用/flag 复用）。

用法: python -X utf8 -B build/cloud24_mk799b.py
"""
import hashlib
import pathlib
import shutil

BASE = "v735-qcells-ncby-n"
KMD5_BASE = "DEDA94B5A45279914314F687E144A922"

SHIM = '''
// ===== [v799] 本地门禁 shim 补丁（只对本地 shim 生效，真机不编）—— 抄 v580 L1209-1223 =====
#if defined(FPGATE_LAND)
namespace AscendC {
inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count)
{
    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }
}
inline void Cast(LocalTensor<int32_t> dst, const LocalTensor<float> &src, RoundMode, int32_t count)
{
    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }
}
}
#endif

'''

UB_OLD = '    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n'
UB_NEW = (
    '    LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};\n'
    '    LocalTensor<int32_t> i32{TPosition::VECCALC, 182272, 256};\n'
    '    LocalTensor<int64_t> o0row{TPosition::VECCALC, 183296, 256};\n'
    '    LocalTensor<int64_t> o1row{TPosition::VECCALC, 185344, 256};\n'
)
ASSERT_OLD = 'static_assert(170*1024+6144+512*4 <= 192512, "query-cell UB end");\n'
ASSERT_NEW = (
    'static_assert(170*1024+6144+512*4 <= 192512, "query-cell UB end");\n'
    'static_assert(185344+256*8 <= 192512, "v799 hit-row buffers");\n'
)
HIT_OLD = (
    '        PipeBarrier<PIPE_ALL>();\n'
    '        auto ids = u.hits.ReinterpretCast<float>();\n'
    '        for (int j=0; j<(int)nh && count<a.k; ++j) {\n'
)
COND = '!a.ignSame && count == 0 && (int)nh >= (int)a.k && a.k <= 256 && (a.k & 3) == 0'

BODY_O0 = f'''        if ({COND}) {{
            const int kk = (int)a.k;
            Duplicate(u.i32, (int32_t)i, kk);
            PipeBarrier<PIPE_V>();
            Cast(u.o0row, u.i32, RoundMode::CAST_NONE, kk);
            PipeBarrier<PIPE_ALL>();
            {{
                GlobalTensor<int64_t> g0;
                g0.SetGlobalBuffer(&a.o0[i*a.k]);
                DataCopyPad(g0, u.o0row, {{1, (uint32_t)(kk*8), 0, 0, 0}});
            }}
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
            for (int j=0; j<(int)nh && count<a.k; ++j) {{
                int id = (int)ids.GetValue(j);
                if (id<0) {{ continue; }}
                a.o1[i*a.k+count] = id;
                ++count;
            }}
            u.counts.SetValue(q,count);
            pending += count < a.k;
            PipeBarrier<PIPE_ALL>();
            continue;
        }}
'''

BODY_O1 = f'''        if ({COND}) {{
            const int kk = (int)a.k;
            Cast(u.i32, ids, RoundMode::CAST_ROUND, kk);
            PipeBarrier<PIPE_V>();
            Cast(u.o1row, u.i32, RoundMode::CAST_NONE, kk);
            PipeBarrier<PIPE_ALL>();
            {{
                GlobalTensor<int64_t> g1;
                g1.SetGlobalBuffer(&a.o1[i*a.k]);
                DataCopyPad(g1, u.o1row, {{1, (uint32_t)(kk*8), 0, 0, 0}});
            }}
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
            for (int j=0; j<(int)nh && count<a.k; ++j) {{
                int id = (int)ids.GetValue(j);
                if (id<0) {{ continue; }}
                a.o0[i*a.k+count] = i;
                ++count;
            }}
            u.counts.SetValue(q,count);
            pending += count < a.k;
            PipeBarrier<PIPE_ALL>();
            continue;
        }}
'''

VARIANTS = [
    ("v799o0", BODY_O0, "快路径只整行铺 `o0`（查询号常量行），`o1` 保持逐命中标量写"),
    ("v799o1", BODY_O1, "快路径只整行铺 `o1`（前 k 个命中 id），`o0` 保持逐命中标量写"),
]


def main():
    src = pathlib.Path(f"ops/radius/{BASE}")
    for name, body, why in VARIANTS:
        dst = pathlib.Path(f"ops/radius/{name}")
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
        kp = dst / "op_kernel" / "radius.cpp"
        raw = kp.read_bytes()
        assert hashlib.md5(raw).hexdigest().upper() == KMD5_BASE
        text = raw.decode("utf-8")
        for old, new in (('struct RadiusCellUB {', SHIM + 'struct RadiusCellUB {'),
                         (UB_OLD, UB_NEW), (ASSERT_OLD, ASSERT_NEW),
                         (HIT_OLD, HIT_OLD + body)):
            assert text.count(old) == 1, old[:40]
            text = text.replace(old, new, 1)
        out = text.encode("utf-8")
        assert b"\r\n" not in out
        kp.write_bytes(out)
        md5 = hashlib.md5(out).hexdigest().upper()
        (dst / "NOTES.md").write_text(
            f"# {name}\n\n- 血统：`{BASE}`（内核 md5 `{KMD5_BASE}`）；内核 md5 `{md5}`，{len(out)} B"
            f"（{len(out)-len(raw):+d} B）。**未发**。\n"
            f"- **唯一变量**：{why}。诊断 v799 的 `mismatches=7/768000`（c4 稠密）与 `5037/652800`（c5 稠密）"
            f"来自哪个平面。\n"
            "- 箱子读数（已测，v799 本体）：c4 稠密 618.4 → **171.5 µs（−72%）**、c5 稠密 584.3 → **195.3（−67%）**、"
            "c4 稀疏 381.8 → 369.0（−3%）。\n"
            "- 预登记判据：本变体若 `mismatches=0` 且仍比 v735 快 ≥20% ⇒ 该平面可单独立项；"
            "两个变体都0坏槽 ⇒ 问题是两条相邻 DMA（UB/flag 复用）。\n"
            "- 生成：`build/cloud24_mk799b.py`。\n",
            encoding="utf-8", newline="\n")
        print(f"{name} kernel {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
