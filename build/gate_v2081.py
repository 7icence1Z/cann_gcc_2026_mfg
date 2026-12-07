#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2081-t14-combo 门禁：三改复合包（父包 = v2072-t11-combo）。

链路（只读复用冻结脚本，本文件是**新建**的，不改 build/ 里任何既有脚本）：
  [0/3] `RadiusCsrPrefixVec` 单元测试 —— 从**被测包自己的** radius.cpp 里抽出
        `RadiusCsrUB<DD>` 结构体 + 前缀和助手，用 shim 编译并重算 42 组
        （覆盖 `wcap` 新账、`ubEnd == 172288` 等全部 static_assert）。
  [1/3] prefire 静态差分体检，`--parent=ops/radius/v2072-t11-combo`。
  [2/3] 34 例 **40 线程真同步** CSR A/B 矩阵（A 列标量链 golden / B 列向量臂），
        逐字节对拍 + 每核 ok 计数 + Σnq == m。
  [3/3] `RadiusUbDirect<2,false>` 专项（c6 臂）—— **本文件新增**，因为 [2/3] 的驱动只调
        `RadiusGlobalCSR`，对改 3 的代码零覆盖（AGENTS §9 ⑳ 同类盲点）。

用法：
    python -X utf8 -B build/gate_v2081.py                # 全跑
    python -X utf8 -B build/gate_v2081.py --only=csr     # 只跑 [2/3]
    python -X utf8 -B build/gate_v2081.py --only=ub      # 只跑 [3/3]
"""
import importlib.util
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "v2081_gate"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2081-t14-combo"
PARENT = "v2072-t11-combo"
KER = ROOT / "ops" / "radius" / PKG / "op_kernel" / "radius.cpp"
OUTD = "os.path.join(ROOT, 'build', 'v2081_gate', '_out')"


def load_v2072():
    spec = importlib.util.spec_from_file_location(
        "g2072", str(ROOT / "build/v2072_gate/gate_v2072_csr.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.OUT = OUT
    m.PKG = PKG
    m.KER = KER
    m.OUTD = OUTD
    return m


# ============================================================ [0/3] UB 单元测试
def step_unit(m):
    print("================ [0/3] RadiusCsrUB / PrefixVec 单元测试 (%s) ================" % PKG,
          flush=True)
    g = m.load_v2071()          # v2071 定义 step_unit；KER/OUT 已由 load_v2071 指到本包
    g.step_unit()


# ============================================================ [1/3] prefire
def step_prefire():
    print("================ [1/3] prefire check (%s, parent = %s) ================" % (PKG, PARENT),
          flush=True)
    for extra in ([], ["--parent=ops/radius/%s" % PARENT]):
        r = subprocess.run([sys.executable, "-X", "utf8", "-B", "build/_prefire_check.py"]
                           + extra + ["ops/radius/%s" % PKG], cwd=str(ROOT))
        if r.returncode != 0:
            raise SystemExit("prefire check FAILED (rc=%d, extra=%r)" % (r.returncode, extra))
    return 0


# ============================================================ [2/3] CSR matrix
def step_matrix(m):
    orig = m.load_v2071

    def patched():
        g = orig()
        g.OUT = OUT
        g.PKG = PKG
        g.KER = KER
        g.OUTD = OUTD
        return g

    m.load_v2071 = patched
    _argv = sys.argv
    sys.argv = [sys.argv[0]]          # 别让 `--only=` 被下游当成用例筛选器
    try:
        rc = m.run_case_matrix()
    finally:
        sys.argv = _argv
    if rc != 0:
        raise SystemExit("CSR 矩阵 FAILED (rc=%d)" % rc)
    return rc


def main():
    only = ""
    for a in sys.argv[1:]:
        if a.startswith("--only="):
            only = a.split("=", 1)[1]
    m = load_v2072()
    rc_bad = 0
    if only in ("", "unit"):
        step_unit(m)
    if only in ("", "prefire"):
        step_prefire()
    if only in ("", "csr"):
        step_matrix(m)
    if only in ("", "ub"):
        r = subprocess.run([sys.executable, "-X", "utf8", "-B",
                            str(ROOT / "build" / "v2081_gate" / "_gate_ub.py")], cwd=str(ROOT))
        rc_bad += (r.returncode != 0)
    if rc_bad:
        print("\nGATE FAILED ON %s (ub arm)!" % PKG, flush=True)
        return 1
    print("\nGATE PASSED ON %s!" % PKG, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
