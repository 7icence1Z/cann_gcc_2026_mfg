#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""tools/pack_gate.py 的自测：合成假提交包，断言门禁行为。

在 build/gate_selftest/<case>/ 下生成假包（每个都是一份完整的 8 文件提交包），
然后**真的调用** ``python tools/pack_gate.py <dir>``，解析它的 OK/WARN/FAIL 行，
逐条断言「期望 / 实际」。假包留在磁盘上方便复查。

用法::

    python tools/pack_gate_selftest.py          # 跑全部用例，打印 期望/实际，最后打印 SELFTEST: n/n PASS
    python tools/pack_gate_selftest.py -v       # 额外打印每个假包的门禁原始输出

退出码：0 = 全部断言通过，1 = 有断言失败。
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GATE = ROOT / "tools" / "pack_gate.py"
SANDBOX = ROOT / "build" / "gate_selftest"

ROW_RE = re.compile(r"^(OK|WARN|FAIL)\s+\[(\S+?)\s*\]\s+(.*)$")

# ---------------------------------------------------------------- 假包内容

HOST_CPP = """// Host侧Tiling实现（自测夹具）
#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"

#include "../op_kernel/radius_tiling.h"
#include "../op_kernel/tiling_key_radius.h"

namespace optiling {
    static ge::graphStatus TilingFunc(gert::TilingContext *context) {
        const gert::StorageShape *shape_x = context->GetInputShape(0);
        int64_t n = shape_x->GetStorageShape().GetDim(0);
        RadiusTilingData *tiling = context->GetTilingData<RadiusTilingData>();
        tiling->n = static_cast<uint32_t>(n);
        context->SetBlockDim(1);
        // workspace 严格 0
        size_t *currentWorkspace = context->GetWorkspaceSizes(1);
        currentWorkspace[0] = 0;
        return ge::GRAPH_SUCCESS;
    }
}  // namespace optiling

namespace ops {
    class Radius : public OpDef {
    public:
        explicit Radius(const char *name) : OpDef(name) {
            this->Input("x").ParamType(REQUIRED).DataType({ge::DT_FLOAT}).Format({ge::FORMAT_ND});
            this->Output("out").ParamType(REQUIRED).DataType({ge::DT_INT64}).Format({ge::FORMAT_ND});
            this->AICore().SetTiling(optiling::TilingFunc).AddConfig("ascend910b");
        }
    };
    OP_ADD(Radius);
}  // namespace ops
"""

KERNEL_CPP = """// Kernel侧核函数实现（自测夹具）
#include "kernel_operator.h"

#include "radius_tiling.h"
#include "tiling_key_radius.h"

using namespace AscendC;

extern "C" __global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR out, GM_ADDR workspace) {
    GET_TILING_DATA(tilingData, workspace);
    (void)tilingData.n;
}
"""

TILING_H = """// Tiling结构体定义的头文件（自测夹具）
#pragma once

#include <cstdint>

struct RadiusTilingData {
    uint32_t n;
    uint32_t m;
};
"""

TILING_KEY_H = """// TilingKey模板定义的头文件（自测夹具）
#pragma once

#include "ascendc/host_api/tiling/template_argument.h"

ASCENDC_TPL_ARGS_DECL(Radius,
    ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
);

ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
    ),
);
"""

BASE_FILES = {
    "CMakeLists.txt": "cmake_minimum_required(VERSION 3.16.0)\n"
                      "project(custom_project)\n"
                      "find_package(ASC REQUIRED)\n"
                      "set(package_name custom)\n"
                      "add_subdirectory(op_host)\n"
                      "add_subdirectory(op_kernel)\n",
    "README.md": "# 算子编译\n\nsource /path/to/cann/set_env.sh\n",
    "op_host/CMakeLists.txt": "file(GLOB host_src ./*.cpp)\n"
                              "npu_op_library(cust_optiling TILING ${host_src})\n",
    "op_kernel/CMakeLists.txt": "npu_op_kernel_sources(ascendc_kernels\n    KERNEL_DIR ./\n)\n",
    "op_host/radius.cpp": HOST_CPP,
    "op_kernel/radius.cpp": KERNEL_CPP,
    "op_kernel/radius_tiling.h": TILING_H,
    "op_kernel/tiling_key_radius.h": TILING_KEY_H,
    "NOTES.md": "# 本地笔记（不上传）\n",
}


def write_pack(dest: Path, extra=None, override=None, sparse=None):
    """在 dest 写一份假包：BASE_FILES + extra + override（换内容）+ sparse（稀疏大文件）。"""
    if dest.exists():
        shutil.rmtree(dest)
    files = dict(BASE_FILES)
    files.update(override or {})
    files.update(extra or {})
    for rel, content in files.items():
        p = dest / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(content.encode("utf-8"))
    for rel, size in (sparse or {}).items():
        p = dest / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "r+b" if p.exists() else "wb") as fh:
            fh.seek(size - 1)
            fh.write(b"\n")  # 稀疏文件：逻辑大小 = size
    return dest


def fingerprint(pack: Path):
    """门禁必须只读：记录 (路径, 大小, mtime_ns, sha1)。"""
    out = []
    for p in sorted(pack.rglob("*")):
        if p.is_file():
            st = p.stat()
            out.append((p.relative_to(pack).as_posix(), st.st_size, st.st_mtime_ns,
                        hashlib.sha1(p.read_bytes()).hexdigest()))
    return out


# ---------------------------------------------------------------- 用例定义
# expect: {"result": "PASS"|"FAIL", "checks": {"A1": "FAIL", ...}, "check_ok": {...}}
#   checks[x] = "y" 表示「检查项 x 至少有一行状态是 y」；check_ok 是必须全 OK 的检查项。

CASES = []


def case(name, desc, expect, **pack_kw):
    CASES.append({"name": name, "desc": desc, "expect": expect, "pack": pack_kw})


case(
    "01_ok",
    "合法包（4 个逻辑文件 + 4 个平台固定件 + 本地 NOTES）",
    {"result": "PASS", "all_ok": ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A1i"]},
)

case(
    "02_extra_cpp",
    "多一个 op_kernel/foo_extra.cpp（不会被上传 ⇒ 只 WARN，不 FAIL）",
    {"result": "PASS", "checks": {"A1": "WARN"}, "all_ok": ["A2", "A3", "A6", "A1i"]},
    extra={"op_kernel/foo_extra.cpp": "// 放错目录的多余实现，不会被上传\n"},
)

case(
    "03_stray_header_included",
    "自造头文件 op_kernel/radius_helper.h 且被 radius.cpp include ⇒ 编译期 No such file",
    {"result": "FAIL", "checks": {"A1i": "FAIL", "A1": "WARN"}},
    extra={"op_kernel/radius_helper.h": "// 自造头文件，不会被上传\n#pragma once\n"},
    override={
        "op_kernel/radius.cpp": KERNEL_CPP.replace(
            '#include "kernel_operator.h"',
            '#include "kernel_operator.h"\n#include "radius_helper.h"'
        )
    },
)

case(
    "04_crlf",
    "tiling 头被写成 CRLF（远端 bash: $'\\r'）",
    {"result": "FAIL", "checks": {"A6": "FAIL"}, "all_ok": ["A2", "A3", "A1i"]},
    override={"op_kernel/radius_tiling.h": TILING_H.replace("\n", "\r\n")},
)

case(
    "05_workspace_nonzero",
    "workspace 非 0：currentWorkspace[0] = 1024",
    {"result": "FAIL", "checks": {"A3": "FAIL"}, "all_ok": ["A2", "A6", "A1i"]},
    override={"op_host/radius.cpp": HOST_CPP.replace("currentWorkspace[0] = 0", "currentWorkspace[0] = 1024")},
)

case(
    "06_workspace_missing",
    "完全没有 GetWorkspaceSizes ⇒ 无法保证 workspace=0",
    {"result": "FAIL", "checks": {"A3": "FAIL"}},
    override={
        "op_host/radius.cpp": HOST_CPP.replace(
            "        size_t *currentWorkspace = context->GetWorkspaceSizes(1);\n"
            "        currentWorkspace[0] = 0;\n",
            "",
        )
    },
)

case(
    "07_cookie",
    "NOTES.md 里粘了判题 cookie（eyJ1c + cannjudge_auth=）",
    {"result": "FAIL", "checks": {"A4": "FAIL"}, "all_ok": ["A2", "A3"]},
    override={
        "NOTES.md": "# 本地笔记\ncannjudge_auth=eyJ1c2VyIjp7ImlkIjoxMjM0NTY3ODkwfQ; acw_tc=abcdef0123456789abcdef\n"
    },
)

case(
    "08_huge_sparse",
    "op_kernel/radius.cpp 稀疏撑到 400 KB（上届 404 KB 编译超时 ⇒ 全 8 格 0）",
    {"result": "FAIL", "checks": {"A2": "FAIL"}, "all_ok": ["A3", "A6"]},
    sparse={"op_kernel/radius.cpp": 400 * 1024},
)

case(
    "09_printf",
    "上传 kernel 里出现 PRINTF（队规禁用 / 线上不可读）",
    {"result": "FAIL", "checks": {"A5": "FAIL"}},
    override={
        "op_kernel/radius.cpp": KERNEL_CPP.replace(
            "    (void)tilingData.n;",
            '    PRINTF("n=%u\\n", tilingData.n);\n    (void)tilingData.n;',
        )
    },
)

case(
    "10_getenv",
    "上传 host 里出现 getenv（读环境变量）",
    {"result": "FAIL", "checks": {"A5": "FAIL"}},
    override={
        "op_host/radius.cpp": HOST_CPP.replace(
            "        context->SetBlockDim(1);",
            '        const char *dbg = getenv("RADIUS_DEBUG");\n        context->SetBlockDim(1);',
        )
    },
)

case(
    "11_name_mismatch",
    "注册名 RadiusX 与文件名 radius 对不上 ⇒ 只 WARN（不阻塞）",
    {"result": "PASS", "checks": {"A7": "WARN"}, "all_ok": ["A2", "A3", "A6"]},
    override={"op_host/radius.cpp": HOST_CPP.replace("OP_ADD(Radius)", "OP_ADD(RadiusX)")},
)

case(
    "12_unknown_include",
    "include 了一个包内不存在、也不在 CANN 白名单的头",
    {"result": "FAIL", "checks": {"A1i": "FAIL"}},
    override={
        "op_kernel/radius.cpp": KERNEL_CPP.replace(
            '#include "kernel_operator.h"',
            '#include "kernel_operator.h"\n#include "nowhere_util.h"'
        )
    },
)

case(
    "13_auth_file",
    "包里放了凭据文件 auth.txt",
    {"result": "FAIL", "checks": {"A4": "FAIL"}},
    extra={"auth.txt": "cannjudge_auth=eyJ1c2VyIjp7fQ\n"},
)


# ---------------------------------------------------------------- 运行 + 断言

def run_gate(pack: Path):
    proc = subprocess.run(
        [sys.executable, str(GATE), str(pack)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    rows = []
    for ln in (proc.stdout or "").splitlines():
        m = ROW_RE.match(ln.strip())
        if m:
            rows.append((m.group(1), m.group(2), m.group(3)))
    result = None
    for ln in (proc.stdout or "").splitlines():
        if ln.strip().startswith("RESULT:"):
            result = ln.split(":", 1)[1].strip()
    return proc.returncode, result, rows, (proc.stdout or ""), (proc.stderr or "")


def evaluate(case_def, returncode, result, rows):
    """返回 (asserts:list[(desc, expect, actual, ok)])。"""
    asserts = []
    exp = case_def["expect"]

    asserts.append(("RESULT", exp["result"], result, result == exp["result"]))
    want_rc = 0 if exp["result"] == "PASS" else 1
    asserts.append(("退出码", str(want_rc), str(returncode), returncode == want_rc))

    for cid, want in (exp.get("checks") or {}).items():
        got = [s for s, c, _m in rows if c == cid]
        actual = ("含 %s（%s）" % (want, "/".join(got) or "无该行")) if want in got else ("/".join(got) or "无该行")
        asserts.append(("%s 状态" % cid, want, actual, want in got))

    for cid, want in (exp.get("check_ok") or {}).items():
        got = [s for s, c, _m in rows if c == cid]
        ok = bool(got) and all(s == "OK" for s in got)
        asserts.append(("%s 必须全 OK" % cid, "OK", "/".join(got) or "无该行", ok))

    for cid in (exp.get("all_ok") or []):
        got = [s for s, c, _m in rows if c == cid]
        ok = bool(got) and all(s == "OK" for s in got)
        asserts.append(("%s 全 OK" % cid, "OK", "/".join(got) or "无该行", ok))
    return asserts


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    verbose = "-v" in argv or "--verbose" in argv

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    if not GATE.exists():
        print("FATAL: 找不到 %s" % GATE)
        return 1

    SANDBOX.mkdir(parents=True, exist_ok=True)
    print("自测夹具根目录：%s" % SANDBOX.as_posix())
    print("被测试脚本：    %s" % GATE.as_posix())
    print()

    total_asserts = 0
    failed_asserts = 0
    bad_cases = []
    readstuff_ok = True

    for case_def in CASES:
        pack = SANDBOX / case_def["name"]
        write_pack(pack, **case_def["pack"])
        before = fingerprint(pack)
        rc, result, rows, out, err = run_gate(pack)
        after = fingerprint(pack)
        readonly_ok = before == after
        readstuff_ok = readstuff_ok and readonly_ok

        asserts = evaluate(case_def, rc, result, rows)
        asserts.append(("门禁只读（文件未被改动）", "未改动", "未改动" if readonly_ok else "被改动！", readonly_ok))
        if err.strip():
            asserts.append(("stderr", "空", err.strip().splitlines()[0][:80], False))

        ok = all(a[3] for a in asserts)
        if not ok:
            bad_cases.append(case_def["name"])
        total_asserts += len(asserts)
        failed_asserts += sum(1 for a in asserts if not a[3])

        print("%s %s —— %s" % ("PASS" if ok else "FAIL", case_def["name"], case_def["desc"]))
        for desc, want, actual, good in asserts:
            print("      %s %-22s 期望=%-14s 实际=%s" % ("✓" if good else "✗", desc, want, actual))
        if verbose and (not ok or True):
            print("      ---- 门禁原始输出 ----")
            for ln in out.splitlines():
                print("      | " + ln)
        print()

    print("SELFTEST: %d/%d 断言通过，%d/%d 用例通过"
          % (total_asserts - failed_asserts, total_asserts, len(CASES) - len(bad_cases), len(CASES)))
    print("门禁只读校验：%s" % ("全部用例通过" if readstuff_ok else "有文件被门禁改动！"))
    if bad_cases:
        print("失败用例：%s" % ", ".join(bad_cases))
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
