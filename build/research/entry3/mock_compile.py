# -*- coding: utf-8 -*-
"""entry3 本地语法门禁 —— 把生成包的**入口片段**抠出来，在 mock TU 里用 g++ -fsyntax-only 编一遍。

能证明什么：锚点文本是合法 C++17、字段名/类型与 `radius_tiling.h` 的 ABI 对得上、
`reinterpret_cast<__gm__ T*>` 在 `__gm__` 为空宏时语法成立、没有残留的 `GET_TILING_DATA*` 调用。
**不能证明**什么：AscendC 的地址空间语义、`REGISTER_TILING_DEFAULT` 的框架行为、真机可跑。
⇒ 它只是一道"别把拼写错误发到判题机"的门禁，不是性能或语义证据。

用法：python -X utf8 -B build\\research\\entry3\\mock_compile.py [包目录]
"""

import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "pkg", "v466-tilread")
KER = os.path.join(PKG, "op_kernel", "radius.cpp")
TIL = os.path.join(PKG, "op_kernel", "radius_tiling.h")
OUT = os.path.join(HERE, "_mock")
GXX = r"C:\mingw64\bin\g++.exe"


def read(p):
    with io.open(p, "r", encoding="utf-8", newline="") as fh:
        return fh.read()


def main():
    if not os.path.isfile(KER):
        print("SKIP: 找不到 %s" % KER)
        return 0
    if not os.path.isfile(GXX):
        print("SKIP: 本机没有 %s" % GXX)
        return 0

    ker = read(KER)
    # 只抠**本包改动的 13 行**（`RadiusTilingData tiling_data;` + 12 条逐字段读），
    # 其余入口骨架（REGISTER_TILING_DEFAULT / KernelRadius<DT_X> / op.Init）不在 mock 范围里。
    snip = re.search(r"([ \t]*__gm__ RadiusTilingData \*td_g[^\n]*\n"
                     r"[ \t]*RadiusTilingData tiling_data;\n"
                     r"(?:[ \t]*tiling_data\.\w+ = td_g->\w+;\n?)+)", ker)
    if not snip:
        print("FAIL: 没抠到 13 行字段赋值（这是 P1 才有的形态；基线包应为 FAIL —— 对照项）")
        return 2
    snippet = snip.group(1)
    n_assign = len(re.findall(r"tiling_data\.(\w+) = td_g->\w+;", snippet))
    if n_assign != 12:
        print("FAIL: 抠到 %d 条赋值（应为 12）" % n_assign)
        return 2
    if not re.search(r"__gm__ RadiusTilingData \*td_g", ker):
        print("FAIL: 没有 `__gm__ RadiusTilingData *td_g` 取址行")
        return 2
    if ker.count("REGISTER_TILING_DEFAULT(RadiusTilingData);") != 1:
        print("FAIL: `REGISTER_TILING_DEFAULT(RadiusTilingData);` 不是恰好 1 处")
        return 2

    # 头文件里的结构体定义原样复用（保证是同一份 ABI）
    til = read(TIL)
    sm = re.search(r"struct\s+RadiusTilingData\s*\{.*?\n\};", til, re.S)
    if not sm:
        print("FAIL: 抠不到 RadiusTilingData 定义")
        return 2

    tu = "\n".join([
        "// 自动生成，勿手改（build/research/entry3/mock_compile.py）",
        "#include <cstdint>",
        "#define __gm__",
        "#define __aicore__",
        "#define GM_ADDR void *",
        sm.group(0),
        "void entry(void *tiling) {",
        snippet.rstrip("\n"),
        "    (void)tiling_data;",
        "}",
        "",
    ])

    if not os.path.isdir(OUT):
        os.makedirs(OUT)
    tu_path = os.path.join(OUT, "entry_mock.cpp")
    with io.open(tu_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(tu)

    cmd = [GXX, "-std=c++17", "-fsyntax-only", "-Wall", "-Wextra", tu_path]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("[mock] %s" % " ".join(cmd))
    if r.stdout.strip():
        print(r.stdout)
    if r.stderr.strip():
        print(r.stderr)
    print("RESULT: %s (rc=%d)" % ("MOCK COMPILE OK" if r.returncode == 0 else "MOCK COMPILE FAIL", r.returncode))
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
