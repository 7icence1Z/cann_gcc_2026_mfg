# -*- coding: utf-8 -*-
"""v2162-c3-f16fast 的**编译/实例化**旁路检查（新建脚本，不是常设门禁）。

为什么需要
----------
`build/_suite_vec.py` 的 A/B 两列在本仓对**整个 CSR 家族**都不提供编译覆盖：
  · A 列：`radius_hostsim.extract_core()` 从 `[CORE-BEGIN]` 切起，而 `#define RADIUS_HAVE_VEC 1`
    在它**上一行**（kernel L10）⇒ 被切掉 ⇒ A TU 里 8 个 `#ifdef RADIUS_HAVE_VEC` 全部为假
    （`g++ -E` 后 `MrgSortSrcList` 出现 0 次，已核）⇒ 向量臂**一行都没编**。
  · B 列：宏被补在 core 之前 ⇒ 整条向量臂编进来 ⇒ 撞上 `shim2dt.h` **没有** `Sort32/MrgSort`
    （已 grep 确认零声明；AGENTS「仪器现状」也写着"无排序模型"）⇒ B 列必挂，且**与改了什么无关**。
  ⇒ `_suite_vec` 说"A 编译 OK"**不等于**"我的改动编得过"。

本脚本做的事：把 `shim2dt.h` 原样读进来、**在末尾追加**一组签名级排序桩（`Sort32` / `MrgSort` /
`MrgSortSrcList`，只有签名没有语义），再按 B 列的拼法生成 TU 并 `-O2` 编译。

**它能证明什么**：`if (f16s)` 里那两处改动（`u.halves.ReinterpretCast<uint16_t>()`、
`RadiusHalfFromBits<half>`、尾段 `SetValue` 循环）在 `RadiusGlobalCSR<2,true>` **真被实例化**时
语法/类型/模板实参全部成立（含 AICore 禁用 `unsigned<->浮点` 那条语法面）。
**它不能证明什么**：排序桩无语义 ⇒ 产物**不许运行**、不许当语义或性能证据。

跑法：python -B build/v2162_typecheck.py
"""
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
AB = os.path.join(HERE, "research", "2dtile", "ab2dt.py")
OUT = os.path.join(HERE, "devlab9502_out")
PKG = "v2162-c3-f16fast"
KERNEL = os.path.join(ROOT, "ops", "radius", PKG, "op_kernel", "radius.cpp")

spec = importlib.util.spec_from_file_location("ab2dt", AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

# 签名级排序桩：只在本地 shim 里补，模拟真机 kernel_operator.h 提供的 Sort32/MrgSort 面。
SORT_STUBS = r"""
// ===================== [v2162 旁路检查] 排序桩：只有签名，没有语义 =====================
//   真机由 CANN 的 kernel_operator.h 提供；本地 shim2dt.h 缺这一族（AGENTS「仪器现状」已记）。
//   ⚠️ 这些桩**不排序**，产物只能证明"编译得过"，禁止运行、禁止当语义/性能证据。
namespace AscendC {
template <typename T>
struct MrgSortSrcList {
    T t[4];
    __aicore__ inline MrgSortSrcList(const T &a, const T &b, const T &c, const T &d) {
        t[0] = a; t[1] = b; t[2] = c; t[3] = d;
    }
};
template <typename T = float, typename... A>
__aicore__ inline void Sort32(A &&...) {}
template <typename T = float, bool FULL = false, typename... A>
__aicore__ inline void MrgSort(A &&...) {}
}  // namespace AscendC
// ======================================================================================
"""


def build_shim():
    with io.open(ab.SHIM, encoding="utf-8") as f:
        shim = f.read()
    # 缺口 ①：`enum class HardEvent` 没有 `MTE2_S`（真机 CANN 有；kernel L2552-2553 / L5614-5615 在用）。
    #   桩里 SetFlag/WaitFlag 只计数，枚举值本身无语义，补 9 即可。
    anchor = "enum class HardEvent { MTE2_V = 0,"
    assert shim.count(anchor) == 1, "shim 的 HardEvent 锚点变了，先核对"
    shim = shim.replace(anchor, "enum class HardEvent { MTE2_S = 9, MTE2_V = 0,")
    # 缺口 ②：整族排序 API 没有声明（见 SORT_STUBS 注释）
    out = shim + "\n" + SORT_STUBS + "\n"
    p = os.path.join(OUT, "shim2dt_v2162.h")
    os.makedirs(OUT, exist_ok=True)
    with io.open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(out)
    return p


def compose(tag, vec, shim_path):
    with io.open(ab.DRV, encoding="utf-8") as f:
        drv = f.read()
    drv = "\n".join(l for l in drv.split("\n") if "shim_fp16.h" not in l)
    core = ab.SIM.extract_core(KERNEL)
    with io.open(shim_path, encoding="utf-8") as f:
        shim = f.read()
    parts = [
        "// 自动生成，勿手改（build/v2162_typecheck.py）  %s" % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        "using namespace AscendC;",
        "#define RADIUS_HAVE_VEC 1" if vec else "// 标量列",
        core, drv,
    ]
    tu = os.path.join(OUT, "_typecheck_%s.cpp" % tag)
    with io.open(tu, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(parts))
    return tu


def compile_tu(tu, tag):
    exe = os.path.join(OUT, "_typecheck_%s.exe" % tag)
    p = subprocess.run([ab.GXX, "-O2", "-std=c++17", "-w", "-o", exe, tu],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    err = (p.stdout or "") + (p.stderr or "")
    return p.returncode, exe, err


def main():
    shim_path = build_shim()
    print("=" * 78)
    print("v2162-c3-f16fast 向量臂编译/实例化旁路检查（排序桩无语义，不许运行）")
    print("=" * 78)
    print("补充 shim: %s" % shim_path)

    tu_b = compose("B_vec", True, shim_path)
    rc, exe, err = compile_tu(tu_b, "B_vec")
    if rc != 0:
        lines = [l for l in err.split("\n") if "error:" in l]
        print("编译失败：%d 条 error，前 25 条：" % len(lines))
        for l in lines[:25]:
            print("   ", l[:190])
        print("RESULT: FAIL（向量臂编不过 ⇒ 这一炮必 Compile Error，不许上机）")
        return 1
    sz = os.path.getsize(exe)
    print("编译 OK: %s  (-O2, %d B)" % (os.path.basename(exe), sz))

    # 产物必须真的包含被改的那两处（证明模板被实例化，不是被丢弃的一支）
    with io.open(tu_b, encoding="utf-8") as f:
        tu = f.read()
    checks = {
        "TU 含 `if (f16s)` 门": "if (f16s) {" in tu,
        "TU 含 ReinterpretCast<uint16_t>": "ReinterpretCast<uint16_t>" in tu,
        "TU 含 RadiusHalfFromBits": "RadiusHalfFromBits" in tu,
        "TU 含尾段补齐循环": "hbulk" in tu,
        "TU 显式实例化 <2,true>": bool(re.search(r"RadiusGlobalCSR<2,\s*true", tu)),
        "TU 定义了 RADIUS_HAVE_VEC": "#define RADIUS_HAVE_VEC 1" in tu,
    }
    bad = 0
    for k, v in checks.items():
        print("   %-28s %s" % (k, "OK" if v else "缺"))
        if not v:
            bad += 1
    if bad:
        print("RESULT: FAIL（TU 里缺少被改的构造，说明这一支没被编进来）")
        return 1
    print("-" * 78)
    print("RESULT: PASS（`RadiusGlobalCSR<2,true>` 整臂 -O2 编译通过；语义仍靠 v2162_verify.py 的位级证明）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
