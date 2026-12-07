# -*- coding: utf-8 -*-
"""v864-qt1-fix32 = v862(tile 臂关) + 修复2（DataCopyPad 长度 32 B 对齐）。第二刀二分：共用代码是否 WA。"""
import hashlib
import pathlib
import shutil

SRC = pathlib.Path("ops/radius/v862-qtile-qt1")
DST = pathlib.Path("ops/radius/v864-qt1-fix32")
if DST.exists():
    raise SystemExit("EXISTS - abort")
shutil.copytree(SRC, DST)
p = DST / "op_kernel/radius.cpp"
t = p.read_text(encoding="utf-8")
OLD = """    const int b0 = c0+head;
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
assert t.count(OLD) == 1, t.count(OLD)
NEW = """    const int b0 = c0+head;
    if (b0 >= c1) { return; }
    // [v864 · 修复 2 同 v863] `DataCopyPad` 长度必须 32 B 倍数（块长向下取 4 元素整倍，尾部 ≤3 槽标量写）。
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
t = t.replace(OLD, NEW)
p.write_text(t, encoding="utf-8", newline="\n")
b = p.read_bytes()
print("bytes", len(b), "CRLF", b.count(b"\r\n"), "md5", hashlib.md5(b).hexdigest().upper())
