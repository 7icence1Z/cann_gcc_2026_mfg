# -*- coding: utf-8 -*-
"""v980-tabc2vec = v940-c2vec (+) (v971-tabfloat - v870-slim-mech)  —— 复合包，**零字节削减**。

    规格（lead 2026-11-25 口令，逐条落实）：
      1. 基线 = `v940-c2vec`（不是 v870）。
      2. 差分 = `v971` 相对 `v870` 的三处改动，**逐字搬**（新块文本直接从 v971 内核里取，不重写）。
      3. 不并入 `v970-tplkt` 的 `ASCENDC_TPL_KERNEL_TYPE_SEL(...)`（本地零校验力，单独发）。
      4. 不删任何注释、不改任何别的行 ⇒ 相对 v940 的 delta 必须**恰好**等于 v971 相对 v870 的 delta。
      5. 输出一律 LF。

    三处改动（与 `build/freesmall-tabfloat/patch_v971.py` 完全同形）：
      A. 删 `ix64` 声明（唯一消费者是被替换的标量造表循环）
      B. `(void)oIX;` -> 注释（oIX 从空槽改当 float 草稿）
      C. 造表块：ntab/2 次 64 位标量 SetValue -> 8 种子 + 浮点倍长 Adds + 1 次 float->int32 Cast
      D. 搬 `#if defined(FPGATE_LAND)` shim 块（非依赖调用只在定义点可见；真机构建里被宏关掉 = 零字节影响）
"""
import hashlib
import shutil
import sys
from pathlib import Path

V940 = Path("ops/radius/v940-c2vec")
DST = Path("ops/radius/v980-tabc2vec")
V971 = Path("ops/radius/v971-tabfloat/op_kernel/radius.cpp")

V940_MD5 = "3FDCDA816CE866E4E122719D2524F237"
V940_BYTES = 134063
V870_BYTES = 131316
V971_BYTES = 131446
COMPILE_CLIFF = 390 * 1024            # AGENTS §3：390 KB 正常 / 404 KB 超时

# ---- 0. 从 v971 里逐字取三条改动文本（保证"逐字搬"，不手抄）
v971 = V971.read_text(encoding="utf-8", newline="").split("\n")
NEW_BLOCK = v971[1083:1104]            # L1084..L1104（0-based 1083..1103）
assert NEW_BLOCK[0].lstrip().startswith("// ===== [v971"), NEW_BLOCK[0]
assert NEW_BLOCK[-1].strip() == "}", NEW_BLOCK[-1]
assert len(NEW_BLOCK) == 21, len(NEW_BLOCK)
LINE_A = v971[1017]                    # L1018：ix64 声明已被替换成注释
LINE_B = v971[980]                     # L981：(void)oIX 已被替换成注释
assert "ix64" in LINE_A and "oIX" in LINE_B, (LINE_A, LINE_B)

# ---- 1. 复制
if DST.exists():
    sys.exit("REFUSE: 目标包已存在（不许覆盖）: %s" % DST)
shutil.copytree(V940, DST)

SRC = DST / "op_kernel/radius.cpp"
raw = SRC.read_bytes()
if hashlib.md5(raw).hexdigest().upper() != V940_MD5:
    sys.exit("REFUSE: 起点内核 md5 不是 v940")
if len(raw) != V940_BYTES:
    sys.exit("REFUSE: 起点字节数 %d != %d" % (len(raw), V940_BYTES))
text = raw.decode("utf-8")
if "\r\n" in text:
    sys.exit("REFUSE: 起点含 CRLF")
lines = text.split("\n")

# ---- A: 删 ix64
hits = [i for i, L in enumerate(lines) if "ix64(" in L]
if len(hits) != 1:
    sys.exit("REFUSE: ix64 声明行命中 %d 次（期望 1）" % len(hits))
assert lines[hits[0]].strip().startswith("LocalTensor<int64_t>  ix64"), lines[hits[0]]
lines[hits[0]] = LINE_A

# ---- B: (void)oIX -> 注释
hits = [i for i, L in enumerate(lines) if "(void)oIX;" in L]
if len(hits) != 1:
    sys.exit("REFUSE: (void)oIX 命中 %d 次（期望 1）" % len(hits))
lines[hits[0]] = LINE_B

# ---- C: 换造表块
anchor_if = [i for i, L in enumerate(lines) if L.strip() == "#if !NRC_GM_PLANE"]
anchor_st = [i for i, L in enumerate(lines) if L.strip() == "const uint32_t st = (uint32_t)(DD * 4);"]
anchor_lp = [i for i, L in enumerate(lines) if L.strip() == "ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));"]
anchor_end = [i for i, L in enumerate(lines) if L.strip() == "if (e < ntab) { ix.SetValue(e, e * st); }"]
if not (len(anchor_st) == 1 and len(anchor_lp) == 1 and len(anchor_end) == 1 and anchor_if):
    sys.exit("REFUSE: 造表块锚点不唯一 st=%d lp=%d end=%d if=%d"
             % (len(anchor_st), len(anchor_lp), len(anchor_end), len(anchor_if)))
j_st, j_end = anchor_st[0], anchor_end[0]
above = [i for i in anchor_if if i < j_st]
if not above:
    sys.exit("REFUSE: 造表块上方找不到 #if !NRC_GM_PLANE")
j_if = above[-1]
i_open, i_close = j_st - 1, j_end + 1
assert lines[i_open].strip() == "{", repr(lines[i_open])
assert lines[i_close].strip() == "}", repr(lines[i_close])
assert lines[i_close + 1].strip() == "#endif", repr(lines[i_close + 1])
assert "v429" in lines[j_if + 2], repr(lines[j_if + 2])
assert i_open - j_if == 8, "v940 侧注释行数与 v870 不同（%d）" % (i_open - j_if)

OLD_HUNK = lines[j_if:i_close + 1]
out = lines[:j_if + 1] + NEW_BLOCK + lines[i_close + 1:]   # 保留 `#if`（否则 #endif 落单）

# ---- D: 搬 FPGATE_LAND shim
gate = [i for i, L in enumerate(out) if L.strip() == "#if defined(FPGATE_LAND)"]
guard = [i for i, L in enumerate(out) if L.strip() == "#ifdef RADIUS_HAVE_VEC"]
assert len(gate) == 1, gate
assert len(guard) >= 3, guard          # v940 比 v870 多一处 ⇒ 只要求"第一处在 RadiusGridScan 之前"
g = gate[0]
assert out[g - 1].lstrip().startswith("// ===== [v809]"), out[g - 1]
end = next(i for i in range(g + 1, g + 20) if out[i].strip() == "#endif")
assert end - g == 11, (g, end)
block = out[g - 1:end + 1]
assert len(block) == 13
rest = out[:g - 1] + out[end + 1:]
ins = rest.index("#ifdef RADIUS_HAVE_VEC") + 1
out = rest[:ins] + [""] + block + [""] + rest[ins:]

newtext = "\n".join(out)
if "\r\n" in newtext:
    sys.exit("REFUSE: 产物含 CRLF")
if any(("ix64.SetValue" in L) or ("[v429" in L) for L in out):
    sys.exit("REFUSE: 旧机制残留")
nif = sum(1 for L in out if L.lstrip().startswith("#if"))
nendif = sum(1 for L in out if L.lstrip().startswith("#endif"))
pif = sum(1 for L in lines if L.lstrip().startswith("#if"))
pendif = sum(1 for L in lines if L.lstrip().startswith("#endif"))
if not (nif == pif and nendif == pendif):
    sys.exit("REFUSE: 预处理配对失衡 #if %d->%d  #endif %d->%d" % (pif, nif, pendif, nendif))
SRC.write_text(newtext, encoding="utf-8", newline="")

raw = SRC.read_bytes()
delta940 = len(raw) - V940_BYTES
print("v940  : %6d B  md5 %s" % (V940_BYTES, V940_MD5))
print("v980  : %6d B  md5 %s" % (len(raw), hashlib.md5(raw).hexdigest().upper()))
print("delta vs v940 : %+d B   (v971 vs v870 = %+d B)" % (delta940, V971_BYTES - V870_BYTES))
print("delta vs v870 : %+d B" % (len(raw) - V870_BYTES))
print("CRLF = %d   lines = %d   compile-cliff headroom = %d B"
      % (raw.count(b"\r\n"), newtext.count("\n"), COMPILE_CLIFF - len(raw)))
i_shim = next(i for i, L in enumerate(out) if "Cast(LocalTensor<int32_t> dst, const LocalTensor<float>" in L)
i_call = next(i for i, L in enumerate(out) if L.strip() == "Cast(ixt, ft, RoundMode::CAST_ROUND, (int32_t)ntab);")
print("shim_line = %d  call_line = %d  %s" % (i_shim + 1, i_call + 1, "OK" if i_shim < i_call else "BAD"))
print("old hunk lines = %d, new hunk lines = %d" % (len(OLD_HUNK), len(NEW_BLOCK)))
assert len(raw) < COMPILE_CLIFF
