# -*- coding: utf-8 -*-
"""int32 向量算术 / Cast 的**保语义**探针（血统 `v780-cellsfill`，已真机 verify PASS）。

今天之前的 4 条 "int32 向量算术 RE" 全部是假仪器（`driver27`）造成的：换 `driver2` 后同样的包 0 RE。
本探针用最便宜的方式重测：在铺底区已经填满 `-1` 之后，插一条**不改变内容**的 int32 向量指令：

  · `muls32`：`Muls(stage, stage, 1, 2048)`   —— 乘 1，内容不变
  · `adds32`：`Adds(stage, stage, 0, 2048)`   —— 加 0，内容不变
  · `cast32`：`Cast(stage, (float 视图), CAST_ROUND, 2048)` —— -1.0f 舍入成 -1，内容不变

判据：`verify=PASS / mismatches=0` ⇒ 该指令族在本内核真机可用（这才允许用它去删 `o0` 的逐命中存储）；
`RUN rc=507015 / vec error` ⇒ 真的不可用。

用法: python -X utf8 -B build/cloud24_mk781.py muls32|adds32|cast32
"""
import hashlib
import pathlib
import shutil
import sys

BASE = "v780-cellsfill"

A = """        Duplicate(st32, (int32_t)-1, (uint32_t)2048);
        SetFlag<HardEvent::V_S>(0);
"""

OPS = {
    "muls32": """        PipeBarrier<PIPE_V>();
        Muls(st32, st32, (int32_t)1, (int32_t)2048);
""",
    "adds32": """        PipeBarrier<PIPE_V>();
        Adds(st32, st32, (int32_t)0, (int32_t)2048);
""",
    "cast32": """        PipeBarrier<PIPE_V>();
        Cast(st32, st32.ReinterpretCast<float>(), RoundMode::CAST_ROUND, (int32_t)2048);
""",
}


def main():
    mode = sys.argv[1]
    assert mode in OPS, mode
    name = f"v781-probe-{mode}"
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{name}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    assert text.count(A) == 1
    text = text.replace(A, OPS[mode] + A, 1)
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    (dst / "NOTES.md").write_text(
        f"# {name}\n\n"
        f"- 血统：`{BASE}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`）⇒ 本包 md5 `{hashlib.md5(out).hexdigest().upper()}`，"
        f"{len(out)} B（{len(out)-len(raw):+d}）。\n"
        f"- 唯一变量：铺底区填完 `-1` 之后插一条**保语义**的 `{mode}`（内容恒不变）。\n"
        f"- 目的：今天早上 4 条「int32 向量算术 RE」全部由坏仪器 `driver27` 造成；换 `driver2` 后同类包 0 RE。\n"
        f"  本探针用 `verify` 判定该指令族是否真机可用（`mismatches=0` 才算可用）。\n"
        f"- 不发炮（只花云机时间，不花判题额度）。\n",
        encoding="utf-8", newline="\n")
    print(f"{name}: md5 {hashlib.md5(out).hexdigest().upper()} {len(out)} B ({len(out)-len(raw):+d})")


if __name__ == "__main__":
    main()
