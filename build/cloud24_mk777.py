# -*- coding: utf-8 -*-
"""[v777-probe-int32] 隔离探针：**每次只放一个 int32 向量运算**，索引全部界内。

上一发 v774-api32 把 `Adds<int32>` + `Gather(int32,int32)` 放在同一段里，结果 rc=507015
"fftsplus aivector error" —— 无法区分是哪个运算不行；而且 `Gather` 的索引取的是 `u.stride[e]=e*DD`，
DD=3 时最大 6141 > 缓冲容量 4096 ⇒ **探针自己越界**，判定无效。

本包按 `RADIUS_PROBE` 宏只开一个运算，语义一律**保持**（每个 probe 之后重建真值），
索引封顶在 64 以内（远小于容量），确保"RE = 该运算在真机不可用"，"Pass = 可用"。

用法: python -X utf8 -B build/cloud24_mk777.py <op>   op ∈ {adds, gather, and, none}
"""
import hashlib
import pathlib
import shutil
import sys

BASE = "v735-qcells-ncby-n"

PROBE = {
    # Adds<int32>：dst=u.hits(int32,4096) ← src=u.stride(int32 view of uint32,2048) + 1，只动前 64 槽
    "adds": [
        "        // [probe] Adds<int32>：64 槽，界内",
        "        Adds(u.hits, u.stride.ReinterpretCast<int32_t>(), (int32_t)1, (uint32_t)64);",
        "        PipeBarrier<PIPE_V>();",
    ],
    # Gather(int32 dst, int32 src, uint32 idx)：idx 取 u.stride[0..64) ⇒ 值 = e*DD ≤ 189 < 2048，界内；
    # src 与 dst 不同张量（u.stride 2048 槽 → u.hits 4096 槽），排除原地别名歧义。
    "gather": [
        "        // [probe] Gather(int32,int32)：索引 = stride[e] ≤ 189，界内；dst≠src",
        "        Gather(u.hits, u.stride.ReinterpretCast<int32_t>(), u.stride, 0u, (uint32_t)64);",
        "        PipeBarrier<PIPE_V>();",
    ],
    # And<int32>：dst=u.hits ← u.stride & u.stride，64 槽（不读写 u.hits 旧值）
    "and": [
        "        // [probe] And(int32)：64 槽，src 全取 u.stride，dst 分离",
        "        And(u.hits, u.stride.ReinterpretCast<int32_t>(), u.stride.ReinterpretCast<int32_t>(),",
        "            (uint32_t)64);",
        "        PipeBarrier<PIPE_V>();",
    ],
    "none": [],
}

ANCHOR = "        auto ids = u.hits.ReinterpretCast<float>();\n"


def main():
    op = sys.argv[1] if len(sys.argv) > 1 else "none"
    assert op in PROBE, f"未知 op: {op}"
    NEW = f"v777-probe-{op}"
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")
    n = text.count(ANCHOR)
    assert n == 1, f"锚点出现 {n} 次"
    block = "\n".join(PROBE[op]) + ("\n" if PROBE[op] else "")
    # 探针插在"命中 id 取出"之前；随后原样重建真值（GatherMask 重置 u.hits），故输出不变。
    text = text.replace(
        ANCHOR,
        block
        + "        // [probe] 重建真值（与基线同位同形），保证语义逐字节不变\n"
        + "        GatherMask(u.hits, u.packed(3).ReinterpretCast<int32_t>(), u.mask.ReinterpretCast<uint32_t>(),\n"
        + "                   true,(uint32_t)used,{1,1,0,0},nh);\n"
        + "        PipeBarrier<PIPE_ALL>();\n"
        + ANCHOR,
    )
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    (dst / "NOTES.md").write_text(
        f"# {NEW}\n\n"
        f"- 血统：`{BASE}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`）\n"
        f"- 唯一变量：在 `RadiusCellExact` 的命中取出前插入**单个** int32 向量运算 `{op}`（探针），"
        f"随后立刻用 `GatherMask` 重建真值 ⇒ 语义与基线逐字节相同。\n"
        f"- 目的：分离 v774 的 rc=507015 到底来自哪个运算（那一发把 `Adds<int32>` 与 `Gather` 放在同一段，且索引越界）。\n"
        f"- 索引/长度全部封顶 64 槽，界内。\n"
        f"- `Pass` ⇒ 该运算真机可用；`RE/507015` ⇒ 不可用。\n"
        f"- md5 `{hashlib.md5(out).hexdigest().upper()}`，{len(out)} B（{len(out)-len(raw):+d}）。\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"{NEW}: md5 {hashlib.md5(out).hexdigest().upper()} {len(out)} B ({len(out)-len(raw):+d})")


if __name__ == "__main__":
    main()
