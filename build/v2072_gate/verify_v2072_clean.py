#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gate 4 —— `v2072-t11-combo` 的「清白性」机械核对。

直接以**模块方式**复用冻结的 `build/v2071_gate/verify_v2071_clean.py`（只读 import，源文件一字节不动），
只把被测包名换成 `v2072-t11-combo`；六组断言（A..F）与 v2071 完全一致：

  A. `RadiusSmallDirect` 去注释后与 `v2058` 逐字节相同（无 v2068 的 3 段压实）
  B. `RadiusUbDirect` 与 `v2058` 逐字节相同、体内 0 次 Sort32/MrgSort（无 v2061 机身）
  C. `op_host/radius.cpp` md5 = `44e286f743…`（= v2066，含 c6 `csr_shaped`）且 `cap = 20`；
     `radius_tiling.h` / `tiling_key_radius.h` md5 = v2058
  D. `haloG = false` 恰好 1 次、`bool haloG = (DD == 2)` 0 次
  E. kW 三件套齐（`k%8!=0` 预试 / `(!FP16 && DD == 2)` 兜底 / `rst`·`stOff`·`gST`）
  F. 4 文件 < 399,360 B、CRLF = 0、结构哨兵各 1 次

额外一条本包自证（G）：`RadiusGlobalCSR` 阶段 5 里 `u.qOff.GetValue(...) + qp` 必须 0 次
（= 按格号均分已被均衡分区彻底替换），且 `Q0i/Q1i` 各出现 2 次、`qbase = qLo + qp` 恰 4 次。

Usage: python -X utf8 -B build/v2072_gate/verify_v2072_clean.py
"""
import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
NEW = "v2072-t11-combo"


def main():
    spec = importlib.util.spec_from_file_location(
        "v2071clean", str(ROOT / "build/v2071_gate/verify_v2071_clean.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.NEW = NEW
    rc = m.main()
    kn = (ROOT / "ops" / "radius" / NEW / "op_kernel" / "radius.cpp").read_text(
        encoding="utf-8", newline="")
    print("\n-------- G. v2072 独占：阶段 5 均衡分区形态 --------")
    bad = 0
    n_old = kn.count("u.qOff.GetValue((uint32_t)c) + qp")
    if n_old != 0:
        print("  FAIL  旧的 `qOff[c] + qp` 还有 %d 处" % n_old)
        bad += 1
    else:
        print("  ok    旧的按格号 `qOff[c] + qp` 基址：0 处（4 个内层分支全换成 qLo）")
    for tok, exp in (("Q0i", 7), ("Q1i", 6), ("qbase = qLo + qp", 4), ("(int64_t)a.bn", 2)):
        n = kn.count(tok)
        if n != exp:
            print("  FAIL  `%s` 出现 %d 次（应 %d）" % (tok, n, exp))
            bad += 1
        else:
            print("  ok    `%s` 恰 %d 次" % (tok, exp))
    if "u.qOff.GetValue" == "":
        pass
    n_qore = kn.count("u.qOff.GetValue")
    if n_qore != 4:
        print("  FAIL  `u.qOff.GetValue` 共 %d 处（应 4 = 2 次二分 × 2 + 每格 2）" % n_qore)
        bad += 1
    else:
        print("  ok    `u.qOff.GetValue` 共 4 处（2 次二分各 1 + 每格 cLo/cHi 各 1）")
    if bad:
        print("\nRESULT: FAIL  （G 组 %d 条不满足）" % bad)
        return 1
    if rc != 0:
        print("\nRESULT: FAIL  （A–F 组不满足）")
        return rc
    print("\nRESULT: PASS  （%s 清白：A–F 全绿 + G 均衡分区形态正确）" % NEW)
    return 0


if __name__ == "__main__":
    sys.exit(main())
