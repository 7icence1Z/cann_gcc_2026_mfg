# -*- coding: utf-8 -*-
"""建 v859-probe-gm8x：逐查询压实从 1 次 → 8 次，用 8× 放大器把压实的真实单价砸出噪声底。"""
import hashlib
import pathlib
import shutil

SRC = pathlib.Path("ops/radius/v848-clamp-gridpair")
DST = pathlib.Path("ops/radius/v859-probe-gm8x")
if DST.exists():
    raise SystemExit("EXISTS - abort")
shutil.copytree(SRC, DST)

p = DST / "op_kernel/radius.cpp"
t = p.read_text(encoding="utf-8")
OLD = """        uint64_t nh = 0;
        GatherMask(u.hits, u.packed(3).ReinterpretCast<int32_t>(), u.mask.ReinterpretCast<uint32_t>(),
                   true,(uint32_t)used,{1,1,0,0},nh);
        PipeBarrier<PIPE_ALL>();
        PipeBarrier<PIPE_ALL>();"""
assert t.count(OLD) == 1, t.count(OLD)

EXTRA = ""
for k in range(2, 9):
    EXTRA += (
        "        // [v859 · 探针] 第 %d 遍：与第 1 遍完全相同的压实（幂等 ⇒ 逐字节等价）\n"
        "        GatherMask(u.hits, u.packed(3).ReinterpretCast<int32_t>(), u.mask.ReinterpretCast<uint32_t>(),\n"
        "                   true,(uint32_t)used,{1,1,0,0},nh);\n"
        "        PipeBarrier<PIPE_ALL>();\n" % k
    )

NEW = (
    "        uint64_t nh = 0;\n"
    "        // ===== [v859 · 本包唯一变量] 逐查询压实 1 次 → **8 次**，把它的单价砸出窗口噪声底 =====\n"
    "        //   幂等：同一 src / 同掩码 / 同长度 / 同 dst ⇒ 写进去的内容逐字节相同 ⇒ 语义不变。\n"
    "        //   读法：Δ(c4) ÷ 7 = 一次压实的价。若单价 ~44 cyc，8 遍只多 +31%（可见且可算）；\n"
    "        //   若单价 ~420 cyc，7 遍多 +2940 cyc/查询 ⇒ c4 会翻到 ~1.5 ms，一眼就能判。\n"
    "        GatherMask(u.hits, u.packed(3).ReinterpretCast<int32_t>(), u.mask.ReinterpretCast<uint32_t>(),\n"
    "                   true,(uint32_t)used,{1,1,0,0},nh);\n"
    "        PipeBarrier<PIPE_ALL>();\n"
    + EXTRA
    + "        PipeBarrier<PIPE_ALL>();"
)
t = t.replace(OLD, NEW)
p.write_text(t, encoding="utf-8", newline="\n")

b = p.read_bytes()
print("bytes", len(b), "CRLF", b.count(b"\r\n"), "md5", hashlib.md5(b).hexdigest().upper())
print("GatherMask(u.hits, u.packed(3) count =", b.count(b"GatherMask(u.hits, u.packed(3)"))
