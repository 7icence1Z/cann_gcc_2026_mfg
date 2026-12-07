# -*- coding: utf-8 -*-
"""v2573-aivonly: 在 tiling_key_radius.h 的每一条 ASCENDC_TPL_ARGS_SEL 里，
把 ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY), 作为最后一个参数插进去。

依据（逐字）：
  * AGENTS.md §4(a)：Tiling 模板编程下 KERNEL_TASK_TYPE 不生效，
    唯一有效通道 = ASCENDC_TPL_ARGS_SEL(...) 内部、作为最后一个参数写
    ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
  * 真机先例：refs/others/code/op_kernel/tiling_key_linalg_pinv.h（本平台上真实提交，用了 10 次），
    以及本仓 ops/radius/v970-tplkt/op_kernel/tiling_key_radius.h L11-14。
  * 官方逐字（asc.gitcode.com，§4(f)）：纯 Vector 算子若以混合启动执行，调度器会同时启动
    Vector 核和 Cube 核；Cube 核没有实际计算指令，但仍产生核启动和初始化的头开销；
    默认按 AIC:AIV = 1:2 下发。

覆盖义务：host 能选到的每个 key 都必须在某个 ARGS_SEL 里出现，否则编译报错
⇒ 三条 ARGS_SEL 必须**全部**加，一条都不能漏。
"""
import hashlib
import sys
from pathlib import Path

PKG = Path("ops/radius/v2573-aivonly")
TARGET = PKG / "op_kernel" / "tiling_key_radius.h"
NEEDLE = "ASCENDC_TPL_BOOL_SEL(USE_CSR,"
INSERT = "ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),"


def md5(b: bytes) -> str:
    return hashlib.md5(b).hexdigest()


def main() -> int:
    raw = TARGET.read_bytes()
    print("BEFORE bytes=%d md5=%s" % (len(raw), md5(raw)))
    text = raw.decode("utf-8")
    assert "\r\n" not in text, "CRLF found"
    lines = text.split("\n")

    out = []
    n = 0
    for ln in lines:
        out.append(ln)
        s = ln.strip()
        if s.startswith(NEEDLE):
            indent = ln[: len(ln) - len(ln.lstrip())]
            out.append(indent + INSERT)
            n += 1

    if n != 3:
        print("FATAL: expected 3 ARGS_SEL blocks, inserted %d" % n)
        return 1

    new = "\n".join(out)
    assert "\r\n" not in new
    assert "\ufffd" not in new
    assert all(ord(c) >= 0x20 or c in "\n\t" for c in new)
    assert new.count(INSERT) == 3
    TARGET.write_bytes(new.encode("utf-8"))
    b = TARGET.read_bytes()
    print("AFTER  bytes=%d md5=%s inserts=%d" % (len(b), md5(b), n))
    print("lines=%d" % (new.count("\n") + 1))

    # 幂等性检查：再跑一次应该插 0 次而不是 6 次
    return 0


if __name__ == "__main__":
    sys.exit(main())
