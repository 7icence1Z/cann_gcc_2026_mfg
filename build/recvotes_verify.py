# -*- coding: utf-8 -*-
"""12-04 登记自检：源文件 md5 未动 + 两个 NOTES 的原始前缀逐字节保留 + 编码体检。

只读，不写任何文件。用法：python -X utf8 -B build/recvotes_verify.py
"""
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
fails = []

SRC = {
    "ops/radius/v2354-ubal/op_kernel/radius.cpp": "3ec08da3f165932a26280352fe768ed8",
    "ops/radius/v2354-ubal/op_host/radius.cpp": "3a9117f4cbec71b55c9dc38203abcd38",
    "ops/radius/v2354-ubal/op_kernel/radius_tiling.h": "1036a15004028cf2b3069319c56a7618",
    "ops/radius/v2354-ubal/op_kernel/tiling_key_radius.h": "afada4ae46bf3485043760dd0bd40bde",
    "ops/radius/v2357-nq7/op_kernel/radius.cpp": "6c4387b2b496c7750af718932ce9b9d9",
    "ops/radius/v2357-nq7/op_host/radius.cpp": "d8e14a40a34f5e2b9d5f9938fc8d4503",
    "ops/radius/v2357-nq7/op_kernel/radius_tiling.h": "1036a15004028cf2b3069319c56a7618",
    "ops/radius/v2357-nq7/op_kernel/tiling_key_radius.h": "afada4ae46bf3485043760dd0bd40bde",
}

print("== 1. 源文件 md5（应与两包 NOTES 指纹表一致）")
for rel, want in SRC.items():
    got = hashlib.md5((ROOT / rel).read_bytes()).hexdigest()
    ok = got == want
    print(("OK  " if ok else "FAIL") + f" {rel}  {got}")
    if not ok:
        fails.append(f"md5 {rel}")

# 第一次追加时的原始长度（脚本两次运行的 before 值互相印证）
ORIG = {
    "ops/radius/v2354-ubal/NOTES.md": 11503,
    "ops/radius/v2357-nq7/NOTES.md": 6151,
}
HEAD = "## 判题机判决（2026-12-04 登记）".encode("utf-8")

print("== 2. NOTES 结构与编码")
for rel, olen in ORIG.items():
    p = ROOT / rel
    b = p.read_bytes()
    idx = b.find(HEAD)
    checks = {
        "orig_len": olen + 1 + 0 == idx,  # 原文件后紧跟 1 个分隔 LF，然后标题
        "sep_LF": b[idx - 1:idx] == b"\n",
        "prefix_tail_LF": b[olen - 1:olen] == b"\n",
        "no_CR": b"\r" not in b,
        "no_BOM": not b.startswith(b"\xef\xbb\xbf"),
        "no_FFFD": b"\xef\xbf\xbd" not in b,
        "ctrl": not [x for x in b if x < 0x20 and x not in (0x09, 0x0A)],
        "ends_LF": b.endswith(b"\n"),
        "head_once": b.count(HEAD) == 1,
    }
    for k, v in checks.items():
        print(("OK  " if v else "FAIL") + f" {rel} {k}")
        if not v:
            fails.append(f"{rel} {k}")
    print(f"     {rel}: orig={olen}  new={len(b)}  added={len(b) - olen}")

print("== 3. VERDICTS_1204.md 编码")
v = ROOT / "build" / "VERDICTS_1204.md"
b = v.read_bytes()
for k, ok in {
    "no_CR": b"\r" not in b,
    "no_BOM": not b.startswith(b"\xef\xbb\xbf"),
    "no_FFFD": b"\xef\xbf\xbd" not in b,
    "ctrl": not [x for x in b if x < 0x20 and x not in (0x09, 0x0A)],
}.items():
    print(("OK  " if ok else "FAIL") + f" {v.name} {k}")
    if not ok:
        fails.append(f"{v.name} {k}")

print("== 4. 判决节关键行")
HEAD_TXT = HEAD.decode("utf-8")
for rel in ORIG:
    txt = (ROOT / rel).read_text(encoding="utf-8")
    sec = txt.split(HEAD_TXT, 1)[1]
    print(f"-- {rel}")
    for line in sec.splitlines():
        if line.startswith("- **sid**") or line.startswith("- **唯一变量**") or line.startswith("**结论"):
            print("   " + line[:160])

print()
print("RESULT:", "ALL CHECKS PASS" if not fails else f"{len(fails)} FAILED: {fails}")
