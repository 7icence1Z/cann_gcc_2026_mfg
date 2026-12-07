# -*- coding: utf-8 -*-
"""v971 第二刀：把「本地门禁 shim 补丁」块（`#if defined(FPGATE_LAND)` 内的
   `Cast<int64_t,int32_t>` / `Cast<int32_t,float>`）从 L1396-1408 搬到 `#ifdef RADIUS_HAVE_VEC` 开处（L474 之后）。

   为什么必须搬：造表新路在 `RadiusGridScan`（L939 起）里调用 `Cast(int32_t, float, ...)`，
   而 C++ 的非依赖调用只在**定义点**可见；shim 原来在 L1398（函数体之后）⇒ 门禁编不过。
   真机侧该块整体被 `#if defined(FPGATE_LAND)` 关掉 ⇒ **对真机构建逐字节零影响**。
"""
import hashlib
from pathlib import Path

SRC = Path("ops/radius/v971-tabfloat/op_kernel/radius.cpp")
text = SRC.read_text(encoding="utf-8", newline="")
assert "\r\n" not in text
lines = text.split("\n")

gate = [i for i, L in enumerate(lines) if L.strip() == "#if defined(FPGATE_LAND)"]
guard = [i for i, L in enumerate(lines) if L.strip() == "#ifdef RADIUS_HAVE_VEC"]
assert len(gate) == 1, gate
assert len(guard) == 3, guard
g = gate[0]
top = guard[0]

# 块 = 注释行 + #if .. #endif（共 13 行：1396..1408 1-based）
assert lines[g - 1].lstrip().startswith("// ===== [v809]"), lines[g - 1]
end = None
for i in range(g + 1, g + 20):
    if lines[i].strip() == "#endif":
        end = i
        break
assert end is not None and end - g == 11, (g, end)
block = lines[g - 1: end + 1]
assert block[0].lstrip().startswith("// ===== [v809]")
assert block[-1].strip() == "#endif"
assert any("Cast(LocalTensor<int32_t> dst, const LocalTensor<float>" in L for L in block)
assert len(block) == 13, len(block)

rest = lines[:g - 1] + lines[end + 1:]
# 插到 (第一处) `#ifdef RADIUS_HAVE_VEC` 之后
ins = rest.index("#ifdef RADIUS_HAVE_VEC") + 1
out = rest[:ins] + [""] + block + [""] + rest[ins:]

newtext = "\n".join(out)
assert "\r\n" not in newtext
SRC.write_text(newtext, encoding="utf-8", newline="")
raw = SRC.read_bytes()
print("md5   =", hashlib.md5(raw).hexdigest().upper())
print("bytes =", len(raw), " (parent 131316, delta %+d)" % (len(raw) - 131316))
print("CRLF  =", raw.count(b"\r\n"), " lines =", newtext.count("\n"))
# 校验：搬完后 shim 定义行必须在 RadiusGridScan 正文里 Cast(int32_t,float) 调用点之前
i_shim = next(i for i, L in enumerate(out) if "Cast(LocalTensor<int32_t> dst, const LocalTensor<float>" in L)
i_call = next(i for i, L in enumerate(out) if L.strip() == "Cast(ixt, ft, RoundMode::CAST_ROUND, (int32_t)ntab);")
print("shim_line =", i_shim + 1, " call_line =", i_call + 1, " OK" if i_shim < i_call else " BAD")
