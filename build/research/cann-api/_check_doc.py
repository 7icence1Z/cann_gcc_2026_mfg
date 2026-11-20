# -*- coding: utf-8 -*-
"""只读体检：build/research/cann-api/API_CHEATSHEET.md 的编码/换行/控制字符/骨架行数/引用文件存在性。"""
import re
import sys
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
DOC = ROOT / "build/research/cann-api/API_CHEATSHEET.md"

raw = DOC.read_bytes()
try:
    text = raw.decode("utf-8")
except UnicodeDecodeError as e:
    print(f"FAIL utf-8 decode: {e}")
    sys.exit(1)

crlf = raw.count(b"\r\n")
lone_cr = raw.count(b"\r") - crlf
ctrl = [c for c in text if ord(c) < 0x20 and c not in "\n\t"]
lines = text.split("\n")
print(f"bytes           = {len(raw)}")
print(f"lines (LF)      = {len(lines) - (1 if lines[-1] == '' else 0)}")
print(f"CRLF            = {crlf}   lone CR = {lone_cr}   ctrl chars = {len(ctrl)}")
print(f"utf-8 strict    = OK")

# §A 代码块行数
m = re.search(r"## §A .*?```cpp\n(.*?)```\n", text, re.S)
if not m:
    print("FAIL 找不到 §A 代码块")
    sys.exit(1)
code = m.group(1)
code_lines = code.rstrip("\n").split("\n")
print(f"§A code lines   = {len(code_lines)}  (要求 60-120)  {'OK' if 60 <= len(code_lines) <= 120 else 'OUT OF RANGE'}")

# 骨架里出现的 API 组
groups = {
    "LocalTensor": r"\bLocalTensor<",
    "GlobalTensor": r"\bGlobalTensor<",
    "TBuf": r"\bTBuf<",
    "InitBuffer": r"InitBuffer\(",
    "DataCopy": r"\bDataCopy\(",
    "DataCopyPad": r"\bDataCopyPad\(",
    "Cast": r"\bCast\(",
    "Adds/Muls/Add/Mul": r"\b(Adds|Muls|Add|Mul)\(",
    "Duplicate": r"\bDuplicate\(",
    "Compare": r"\bCompare(Scalar)?\(",
    "Gather": r"\bGather\(",
    "PipeBarrier": r"PipeBarrier<",
    "SetFlag/WaitFlag": r"\b(SetFlag|WaitFlag)<",
    "GetValue/SetValue": r"\b(GetValue|SetValue)\(",
    "GetBlockNum/GetBlockIdx": r"GetBlock(Num|Idx)\(",
}
used = [k for k, p in groups.items() if re.search(p, code)]
print(f"§A API groups   = {len(used)}/15 -> {', '.join(used)}")

# 引用的仓内文件是否存在（只看以 refs/ build/ ops/ docs/ 开头的路径）
paths = set(re.findall(r"(?:refs|build|ops|docs)/[A-Za-z0-9_\-./]+\.(?:h|cpp|md)", text))
missing = sorted(p for p in paths if not (ROOT / p).exists())
print(f"cited files     = {len(paths)}   missing = {len(missing)}")
for p in missing:
    print(f"  MISSING {p}")

# 二手标注检查
print(f"'二手' 出现      = {text.count('二手')}")
print(f"'仓内无证据'/'【无】' = {text.count('仓内无证据')} / {text.count('【无】')}")
