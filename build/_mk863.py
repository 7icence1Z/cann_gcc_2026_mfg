# -*- coding: utf-8 -*-
"""v863-qtile-fix32 = v861 + 两处真机 RE 修复（掩码切片 256 对齐 + 落盘长度 32 B 对齐）。"""
import hashlib
import pathlib
import shutil

SRC = pathlib.Path("ops/radius/v861-qtile")
DST = pathlib.Path("ops/radius/v863-qtile-fix32")
if DST.exists():
    raise SystemExit("EXISTS - abort")
shutil.copytree(SRC, DST)
p = DST / "op_kernel/radius.cpp"
t = p.read_text(encoding="utf-8")

# ---------- 修复 1：alf 256 元素对齐（掩码切片步长 alf/8 B 必须 32 B 倍数） ----------
OLD1 = "    const int alf = (al < 256) ? 256 : al;"
assert t.count(OLD1) == 1, ("fix1", t.count(OLD1))
NEW1 = (
    "    // [v863 · 修复 1] `alf` 必须 **256 元素对齐**：掩码切片步长是 `alf/8` **字节**（下面 `tM()[…*(alf/8)]`），\n"
    "    //   而 `al=(used+63)&~63` 只保证 64 元素 ⇒ `al=320/384/448` 时步长 40/48/56 B，\n"
    "    //   **非 32 B 倍数 ⇒ `GatherMask` 掩码基址不合法 ⇒ 真机 Runtime Error**（c4 正是 `used` 在 256 附近的高发档）。\n"
    "    //   对齐到 256 后 `alf/8` 恒为 32 的倍数；`al=256`（c4 估算档）时 `alf` 不变 ⇒ `QT` 不变。\n"
    "    const int alf = (al < 256) ? 256 : ((al + 255) & ~255);"
)
t = t.replace(OLD1, NEW1)

# ---------- 修复 2：RowFlush 的 DataCopyPad 长度必须 32 B 倍数 ----------
OLD2 = """    const int b0 = c0+head;
    if (b0 >= c1) { return; }
    PipeBarrier<PIPE_ALL>();
    GlobalTensor<int64_t> g0;
    GlobalTensor<int64_t> g1;
    g0.SetGlobalBuffer(&a.o0[base+b0]);
    g1.SetGlobalBuffer(&a.o1[base+b0]);
    DataCopyPad(g0, r0[b0], {1, (uint32_t)((c1-b0)*8), 0, 0, 0});
    DataCopyPad(g1, r1[b0], {1, (uint32_t)((c1-b0)*8), 0, 0, 0});
    SetFlag<HardEvent::MTE3_V>(0);
    WaitFlag<HardEvent::MTE3_V>(0);
}"""
assert t.count(OLD2) == 1, ("fix2", t.count(OLD2))
NEW2 = """    const int b0 = c0+head;
    if (b0 >= c1) { return; }
    // [v863 · 修复 2] `DataCopyPad` **只对齐了起点、没对齐长度**：原式 `blen=(c1-b0)*8`，
    //   c4（k=64）实测命中数常为 1/3/7/21 ⇒ 长度 8/24/56/168 B，**非 32 B 倍数 ⇒ 真机 RE**
    //   （本仓唯一外发先例 v809 是 `kk*8`，k%8==0 ⇒ 恒 32 B 倍数，**没有"非 32 B 倍数长度"的先例**）。
    //   修法：块长向下取 4 元素（=32 B）的整数倍，尾部最多 3 槽改标量写。起点对齐由 head 保证。
    const int nb = ((c1-b0) >> 2) << 2;
    if (nb > 0) {
        PipeBarrier<PIPE_ALL>();
        GlobalTensor<int64_t> g0;
        GlobalTensor<int64_t> g1;
        g0.SetGlobalBuffer(&a.o0[base+b0]);
        g1.SetGlobalBuffer(&a.o1[base+b0]);
        DataCopyPad(g0, r0[b0], {1, (uint32_t)(nb*8), 0, 0, 0});
        DataCopyPad(g1, r1[b0], {1, (uint32_t)(nb*8), 0, 0, 0});
        SetFlag<HardEvent::MTE3_V>(0);
        WaitFlag<HardEvent::MTE3_V>(0);
        PipeBarrier<PIPE_ALL>();
    }
    for (int j=b0+nb; j<c1; ++j) {
        a.o0[base+j] = r0.GetValue((uint32_t)j);
        a.o1[base+j] = r1.GetValue((uint32_t)j);
    }
}"""
t = t.replace(OLD2, NEW2)
p.write_text(t, encoding="utf-8", newline="\n")
b = p.read_bytes()
print("bytes", len(b), "CRLF", b.count(b"\r\n"), "md5", hashlib.md5(b).hexdigest().upper())
