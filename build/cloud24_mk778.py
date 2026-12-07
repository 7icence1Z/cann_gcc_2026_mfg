# -*- coding: utf-8 -*-
"""[v778-probe-*] 三条"整行铺底"API 的隔离探针（插在 burst 臂空槽铺底**之前**，随后真铺底覆盖 ⇒ 语义不变）。

背景（11-24 16:1x 三条真机判定）：int32 **数据**上的 `Adds` / `Gather` / `And` 全部 RE 507015，
而 `Duplicate(int32, 常量)` 与 `GatherMask(dst_i32, src_i32 表, mask)` 可用（生产内核 8/8 Pass）。
⇒ 整行铺底只剩「`Duplicate` 运行时标量」与「UB→UB 广播 `DataCopy`」两条候选原语。

- `dup64` : `Duplicate(LocalTensor<int64_t>, (int64_t)运行时值, 64)` —— 若可用，u0 整行 = 1 条指令。
- `dup32` : `Duplicate(LocalTensor<int32_t>, (int32_t)运行时值, 64)` —— 退路。
- `ubcopy`: UB→UB `DataCopy(dst, src, {blockCount, blockLen=1(32B), srcStride=0, dstStride=0})`
            —— `srcStride=0` = 重复读同一 32 B 块（把 `[qi,0]×4` 摊满整行）的广播拷贝。

用法: python -X utf8 -B build/cloud24_mk778.py dup64|dup32|ubcopy
"""
import hashlib
import pathlib
import shutil
import sys

BASE = "v776-pairgrid"
ANCHOR = """        if (bs) {
            LocalTensor<int32_t> w0v = sk.u0.ReinterpretCast<int32_t>();
            LocalTensor<int32_t> w1v = sk.u1.ReinterpretCast<int32_t>();
"""

PROBE = {
    "dup64": [
        "            Duplicate(sk.u0, (int64_t)(a.k + 3), (uint32_t)64);   // [probe] int64 运行时标量铺底",
        "            SetFlag<HardEvent::V_S>(0);",
        "            WaitFlag<HardEvent::V_S>(0);",
        "",
    ],
    "dup32": [
        "            Duplicate(w0v, (int32_t)(a.k + 3), (uint32_t)64);      // [probe] int32 运行时标量铺底",
        "            SetFlag<HardEvent::V_S>(0);",
        "            WaitFlag<HardEvent::V_S>(0);",
        "",
    ],
    "ubcopy": [
        "            {   // [probe] UB->UB DataCopy 广播（srcStride=0 重复读同一 32 B 块）",
        "                LocalTensor<int32_t> stg(TPosition::VECCALC, oW1, (uint32_t)8);",
        "                for (int32_t e = 0; e < 8; ++e) { stg.SetValue((uint32_t)e, e); }",
        "                SetFlag<HardEvent::S_MTE3>(0);",
        "                WaitFlag<HardEvent::S_MTE3>(0);",
        "                DataCopyParams pc;",
        "                pc.blockCount = (uint16_t)4; pc.blockLen = (uint16_t)1;",
        "                pc.srcStride = (uint16_t)0; pc.dstStride = (uint16_t)0;",
        "                DataCopy(w0v, stg, pc);",
        "                SetFlag<HardEvent::MTE3_S>(0);",
        "                WaitFlag<HardEvent::MTE3_S>(0);",
        "            }",
        "",
    ],
}


def main():
    op = sys.argv[1]
    assert op in PROBE, f"未知 op: {op}"
    NEW = f"v778-probe-{op}"
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")
    assert text.count(ANCHOR) == 1, "锚点不唯一"
    text = text.replace(ANCHOR, ANCHOR + "\n".join(PROBE[op]) + "\n", 1)
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    (dst / "NOTES.md").write_text(
        f"# {NEW}\n\n- 血统：`{BASE}`（`{hashlib.md5(raw).hexdigest().upper()}`）。\n"
        f"- 唯一变量：burst 臂空槽铺底**之前**插入单条 API 探针 `{op}`（随后真铺底整段覆盖 ⇒ 语义逐字节不变）。\n"
        f"- 判：`RUN rc=0` ⇒ 该 API 真机可用；`507015 / vec error` ⇒ 不可用。\n"
        f"- md5 `{hashlib.md5(out).hexdigest().upper()}`，{len(out)} B（{len(out)-len(raw):+d}）。\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"{NEW}: md5 {hashlib.md5(out).hexdigest().upper()} {len(out)} B")


if __name__ == "__main__":
    main()
