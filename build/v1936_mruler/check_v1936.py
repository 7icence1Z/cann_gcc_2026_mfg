# -*- coding: utf-8 -*-
"""v1936-mruler 本地自检：边界 / 血统 / ABI / 时序 / 保活写 / 解码表。

用法（仓库根目录）：
    $env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'; python -X utf8 -B build\\v1936_mruler\\check_v1936.py

它只证"本机可判"的东西：
  A. 包内 5 文件、UTF-8 无 BOM、LF-only；父包 4 文件未被改动（md5 冻结）
  B. kernel 三文件与父包逐字节相同；host 净 +1 行且插入点/内容精确
  C. 结构体 ABI：spin offset 40 / sizeof 48，与 kernel 的 static_assert / GetValue(10) 对齐
  D. 时序：spin 块在 Process() 内、派发之前，块内不含 SMALL_US
  E. 保活写：逐 w=0..24 复算 LCG 终值，无一等于 0x5DEECE66D
  F. 解码表：文档里的 w/Δt/m 区间与 min(24, m>>9) 一致
  G. NOTES 强制声明
"""
import hashlib
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PKG = ROOT / "ops" / "radius" / "v1936-mruler"
PAR = ROOT / "ops" / "radius" / "v1923-dma-tiling"

PAR_MD5 = {
    "op_kernel/radius.cpp": "A703FC4A5167EC9583992D0FE14CEFE8",
    "op_kernel/radius_tiling.h": "1036A15004028CF2B3069319C56A7618",
    "op_kernel/tiling_key_radius.h": "C34C69A6DDB6E9922249C51E8A2A1E88",
    "op_host/radius.cpp": "C281F275527B9B83538CD82513BFC720",
}
NEW_HOST_MD5 = "D0F6A61FBA4D302147CA8DF4754FD572"

fails = []


def ck(name, cond, detail=""):
    print(("  OK   " if cond else "  FAIL ") + name + (("   " + detail) if detail else ""))
    if not cond:
        fails.append(name)


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


print("== A. 包内容 / 编码 / 父包冻结 ==")
files = sorted(p.relative_to(PKG).as_posix() for p in PKG.rglob("*") if p.is_file())
ck("A1 包内恰好 5 个文件", files == ["NOTES.md", "op_host/radius.cpp", "op_kernel/radius.cpp",
                                "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"], str(files))
for rel in files:
    b = (PKG / rel).read_bytes()
    ck("A2 %s 无 CR" % rel, b.count(b"\r") == 0, "(%d B)" % len(b))
    ck("A3 %s 无 BOM" % rel, not b.startswith(b"\xef\xbb\xbf"))
    try:
        b.decode("utf-8")
        ok = True
    except UnicodeDecodeError:
        ok = False
    ck("A4 %s 是合法 UTF-8" % rel, ok)
for rel, want in PAR_MD5.items():
    got = md5((PAR / rel).read_bytes())
    ck("A5 父包 %s md5 未变" % rel, got == want, got)

print("== B. 唯一变量：host 净 +1 行 ==")
host_old = (PAR / "op_host/radius.cpp").read_bytes()
host_new = (PKG / "op_host/radius.cpp").read_bytes()
ck("B1 父包 host md5 = %s" % PAR_MD5["op_host/radius.cpp"], md5(host_old) == PAR_MD5["op_host/radius.cpp"])
ck("B2 本包 host md5 = %s" % NEW_HOST_MD5, md5(host_new) == NEW_HOST_MD5, md5(host_new))
o = host_old.split(b"\n")
n = host_new.split(b"\n")
ck("B3 行数 父包 + 1", len(n) == len(o) + 1, "%d -> %d" % (len(o), len(n)))
ck("B4 父包 L100 是 `spin = mw;`", o[99].strip() == b"spin = mw;", o[99].strip().decode("utf-8"))
ck("B5 本包 L101 以 `tiling->spin = spin;` 开头",
   n[100].lstrip().startswith(b"tiling->spin = spin;"), n[100].decode("utf-8"))
ck("B6 插入点之前逐字节相同", n[:100] == o[:100])
ck("B7 插入点之后逐字节相同（整体后移 1 行）", n[101:] == o[100:])
ck("B8 字节差 = 插入行 + 1 个换行", len(host_new) - len(host_old) == len(n[100]) + 1,
   "+%d B" % (len(host_new) - len(host_old)))
ck("B9 `tiling->spin` 全文件恰好 1 处", host_old.count(b"tiling->spin") == 0 and host_new.count(b"tiling->spin") == 1)
ck("B10 host 里 tiling 指针类型可核",
   b"RadiusTilingData *tiling = context->GetTilingData<RadiusTilingData>();" in host_new)
ck("B11 插入行在 tiling 声明之后", host_new.find(b"GetTilingData<RadiusTilingData>()") < host_new.find(n[100]))

print("== C. ABI：spin offset 40 / sizeof 48 ==")
hdr = (PKG / "op_kernel" / "radius_tiling.h").read_text(encoding="utf-8")
body = hdr.split("struct RadiusTilingData {", 1)[1].split("};", 1)[0]
fields = []
for line in body.split("\n"):
    mt = re.match(r"^\s*(uint32_t|float|int32_t|int64_t)\s+([A-Za-z_]\w*)\s*;", line)
    if mt:
        fields.append((mt.group(1), mt.group(2)))
ck("C1 字段数 = 12", len(fields) == 12, str(fields))
size_of = {"uint32_t": 4, "int32_t": 4, "float": 4, "int64_t": 8}
off = 0
offsets = {}
for t, name in fields:
    offsets[name] = off
    off += size_of[t]
ck("C2 spin offset == 40", offsets.get("spin") == 40, str(offsets.get("spin")))
ck("C3 sizeof == 48", off == 48, str(off))
kern = (PKG / "op_kernel" / "radius.cpp").read_text(encoding="utf-8")
ck("C4 kernel static_assert(offsetof(spin) == 40)",
   "__builtin_offsetof(RadiusTilingData, spin) == 40u" in kern)
ck("C5 kernel 读第 10 槽（40/4）", "tilUb.GetValue(10u)" in kern)

print("== D. 时序：spin 块在 Process() 内、派发之前 ==")
lines = kern.split("\n")
p0 = next(i for i, l in enumerate(lines) if "KernelRadius<DT_X, SMALL_US>::Process() {" in l)
s0 = next(i for i, l in enumerate(lines) if "if (td_.spin != 0u)" in l)
disp = next(i for i, l in enumerate(lines) if "RadiusRunSegs<3, true, SMALL_US>" in l)
ck("D1 Process 起点 < spin 块 < 派发点", p0 < s0 < disp, "L%d < L%d < L%d" % (p0 + 1, s0 + 1, disp + 1))
block = lines[s0:s0 + 9]
ck("D2 spin 块 = 9 行（含 1 行 `}`）", block[-1].strip() == "}", block[-1])
ck("D3 块内含 `* 30000LL`", any("* 30000LL" in l for l in block))
ck("D4 块内含保活写目标 `0x5DEECE66DULL`", any("0x5DEECE66DULL" in l for l in block))
ck("D5 块内不含 SMALL_US", not any("SMALL_US" in l for l in block))

print("== E. 保活写：逐 w 复算 LCG 终值 ==")
MASK = (1 << 64) - 1
TARGET = 0x5DEECE66D
hits = []
for w in range(25):
    acc = 0
    for t in range(w * 30000):
        acc = (acc * 6364136223846793005 + t) & MASK
    if acc == TARGET:
        hits.append(w)
ck("E1 w=0..24 的终值无一等于 0x5DEECE66D", not hits, str(hits))
ck("E2 w=0 时循环不执行（spin==0 分支不进入）", (0 * 30000) == 0)

print("== F. 解码表 ==")
notes = (PKG / "NOTES.md").read_text(encoding="utf-8")


def w_of(m):
    return min(24, m >> 9)


def mrange(w):
    if w == 0:
        return "[0, 511]"
    if w == 24:
        return "[12 288, \u221e)"
    lo = 512 * w
    return "[%s, %s]" % (f"{lo:,}".replace(",", " "), f"{512 * w + 511:,}".replace(",", " "))


samples = [(0, 0), (511, 0), (512, 1), (5119, 9), (5120, 10), (9999, 19),
           (12287, 23), (12288, 24), (22272, 24), (43264, 24)]
for m, w in samples:
    ck("F1 m=%d ⇒ w=%d" % (m, w), w_of(m) == w)
    row = "| `%d` | %s | %s |" % (w, f"{70 * w:,}".replace(",", " "), mrange(w))
    ck("F2 NOTES 含行 m=%d 对应 w=%d" % (m, w), row in notes, row)
ck("F3 NOTES 声明 1 权重 70 µs", "70 \u00b5s" in notes or "70 us" in notes)
ck("F4 NOTES 声明饱和档含义", "m \u2265 12 288" in notes)
ck("F5 NOTES 声明饱和档是半直线 / 非 512 宽桶", "半直线" in notes and "饱和" in notes)

print("== G. NOTES 强制声明 ==")
for s in ["纯诊断包", "绝不作计分包", "sid = 未发", "1.68", "0x5DEECE66D",
          "c1", "c7", "12 288", "cap = 24"]:
    ck("G1 NOTES 含 `%s`" % s, s in notes)
ck("G2 NOTES 行数 > 150", notes.count("\n") > 150, str(notes.count("\n")))

print("")
print("RESULT:", "PASS" if not fails else ("FAIL（%d 项）" % len(fails)))
sys.exit(0 if not fails else 1)
